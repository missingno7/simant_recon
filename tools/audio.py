"""Derive the logical audio joins from canonical DOS data and the SOUND directory."""
from pathlib import Path
import re

import csrc
import formats

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "evidence/semantic/audio/model.json"
INTERFACE = {
    "myBeginSong", "myBeginSound", "myBeginSoundReverse", "mySoundIsDone", "mySongIsDone",
    "snd_cheat_request_noop", "snd_yellow_ant_hook_noop", "snd_antlion_effect_noop",
    "snd_init_driver_once", "snd_start_effect_one_if_music", "snd_log_music_init", "snd_log_beep",
    "StopSong", "snd_service_pending", "snd_shutdown_device_channels", "TryAntTheme", "MakeBark",
}
PATTERN = re.compile(r"\b(?:" + "|".join(sorted(INTERFACE)) + r")\b")


def ids():
    header = (ROOT / "include/audio_ids.h").read_text()
    return {name: int(number, 0) for name, number in
            re.findall(r"^#define ((?:SND|SONG)_\w+) (\w+)", header, re.M)}


def calls():
    """Use the same C parser as semantic.scan_source. Preserve individual sites."""
    typedefs = set()
    for path in (ROOT / "include").rglob("*.h"):
        try:
            typedefs.update(csrc.Source(path.read_text(encoding="latin1")).typedefs)
        except csrc.ParseError:
            continue
    for path in sorted((ROOT / "src").rglob("*.c")):
        raw = path.read_text(encoding="latin1")
        if not PATTERN.search(raw):
            continue
        src = csrc.Source(raw)
        src.typedefs.update(typedefs)
        for fn in src.functions():
            for node in csrc.walk(fn.body):
                if not isinstance(node, csrc.Call):
                    continue
                target = csrc.strip_paren(node.f)
                if not isinstance(target, csrc.Id) or target.name not in INTERFACE:
                    continue
                yield dict(path=path.relative_to(ROOT).as_posix(), function=fn.name,
                           line=raw.count("\n", 0, node.s) + 1,
                           anchor=raw[node.s:node.e], api=target.name,
                           args=[raw[a.s:a.e] for a in node.args])


def compiled():
    """Join effect -> instrument -> backend descriptor -> optional kind 5 object."""
    path = "src/sound/instruments.c"
    raw = (ROOT / path).read_text()
    samples = {}
    for match in re.finditer(r"static struct Sample (\w+) = \{ (.*?) \};", raw):
        fields = match[2].split(", ")
        samples[match[1]] = dict(pcm=int(fields[8]), loop=int(fields[2]), looped=int(fields[3]),
                                 octave=int(fields[4]), tune=int(fields[5]),
                                 line=raw.count("\n", 0, match.start()) + 1)
    effects = []
    table = re.search(r"struct EffectNote snd_effect_note_table\[56\] = \{(.*?)\};", raw, re.S)
    for m in re.finditer(r"\{ (\d+), (\d+), (\d+), (\d+) \}", table[1]):
        note, priority, instrument, volume = map(int, m.groups())
        effects.append(dict(id=len(effects), note=note, priority=priority, instrument=instrument,
                            volume=volume, line=raw.count("\n", 0, table.start(1) + m.start()) + 1))
    banks = {}
    for match in re.finditer(r"struct Instr (\w+)\[56\] = \{(.*?)\};", raw, re.S):
        bank = []
        for m in re.finditer(r"\{ (SND_\w+), &?(\S+) \}", match[2]):
            kind, descriptor = m.groups()
            row = dict(kind=kind, descriptor=descriptor,
                       line=raw.count("\n", 0, match.start(2) + m.start()) + 1)
            if kind == "SND_DAC":
                row["pcm"] = samples[descriptor]["pcm"]
            bank.append(row)
        if len(bank) != 55:
            raise ValueError(f"{match[1]}: expected 55 explicit entries and zero tail")
        banks[match[1]] = bank + [None]
    theme = (ROOT / "src/sound/theme_song.c").read_text()
    maps = re.search(r"g_0068 = \{\s*\{ (.*?) \},\s*\{ (.*?) \}", theme)
    channels = [dict(channel=i, priority=int(p), instrument=int(n)) for i, (p, n) in
                enumerate(zip(maps[1].split(", "), maps[2].split(", "), strict=True))]
    if len(channels) != 14 or len(effects) != 56 or len(banks) != 9 or len(samples) != 58:
        raise ValueError("audio table extent changed")
    pitch_path = "src/sound/sample_voices.c"
    raw = (ROOT / pitch_path).read_text()
    steps = re.search(r"unsigned g_74C2\[\] = \{ (.*?) \};", raw)
    pitch = dict(path=pitch_path, line=raw.count("\n", 0, steps.start()) + 1,
                 steps=[int(v, 0) for v in steps[1].split(", ")])
    if len(pitch["steps"]) != 12:
        raise ValueError("sample pitch table extent changed")
    return dict(path=path, effects=effects, banks=banks, samples=samples, channels=channels, sample_pitch=pitch,
                channel_source="src/sound/theme_song.c")


def schedule(stream):
    """Service intervals through end-of-track, independent of PIT phase.

    All shipped tracks have zero initial delta. DOS breaks equal-tick ties by
    track index, flooring each interval separately, even across tempo changes.
    """
    midi = formats.midi(stream)
    events = []
    for i, track in enumerate(midi["tracks"]):
        if track[0]["delta"]:
            raise ValueError("outside the shipped zero initial delta domain")
        tick = 0
        for event in track:
            tick += event["delta"]
            events.append((tick, i, event))
    scale = 500 * 1194 // 480 // 13
    last = 0
    for tick, _, event in sorted(events, key=lambda e: e[:2]):
        delay = (tick - last) * scale >> 8
        last = tick
        if event["meta"] == 0x51:
            tempo = int.from_bytes(event["data"], "big")
            scale = tempo // 1000 * 1194 // midi["division"] // 13
        yield delay, event


def records():
    return formats.database(*[(ROOT / "assets" / ("SOUND." + suffix)).read_bytes()
                              for suffix in ("NDX", "DAT")], name="SOUND")


def songs():
    rows = records()
    streams = {r.id: r.payload for r in rows if r.kind == 20}
    result = []
    for r in rows:
        if r.kind == 18:
            header = formats.words(r.payload, ">", signed=True)
            if len(header) != 9:
                raise ValueError("unexpected SONG length")
            events = list(schedule(streams[header[0]]))
            channels = {e["status"] & 15 for _, e in events if 0x80 <= e["status"] <= 0x9f}
            result.append(dict(id=r.id, midi=header[0], transpose=header[3],
                               note_channels=sorted(channels),
                               completion_countdowns=5 + sum(delay for delay, _ in events)))
    if (len(result) != 33 or {r.id for r in rows if r.kind == 20} != {s["midi"] for s in result}
            or {r.id for r in rows if r.kind == 5} != set(range(57))):
        raise ValueError("SOUND directory changed")
    return result
