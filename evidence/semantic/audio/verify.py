"""Check game-facing audio coverage, resource identities and optional original behavior.

    python evidence/semantic/audio/verify.py --negative-controls --original

The complementary caller and RNG probes run in tests/test_logical_operations.py.
"""
import argparse
from copy import deepcopy
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import audio
import csrc


CLASSES = {"essential gameplay behaviour", "logical presentation behaviour", "serialization requirement",
           "historical implementation artifact", "original bug", "unreachable or irrelevant condition",
           "unresolved semantic dependency"}
PHASES = {"simulation", "drawing", "input", "interface", "lifecycle", "simulation/input", "simulation/drawing"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


@lru_cache(None)
def source(path):
    require(path.startswith("src/") and ".." not in Path(path).parts, f"invalid source path {path}")
    raw = (ROOT / path).read_text(encoding="latin1")
    return raw.splitlines(), csrc.Source(raw) if path.endswith(".c") else None


@lru_cache(None)
def span(path, fn):
    lines, src = source(path)
    if src:
        body = src.function(fn)
        return src.text.count("\n", 0, body.s) + 1, src.text.count("\n", 0, body.e) + 1
    labels = [(i, m[1]) for i, line in enumerate(lines, 1)
              if (m := re.match(r"^_(snd_\w+)(?::|\s+proc\b)", line))]
    start = next(i for i, name in labels if name == fn)
    return start, next((i-1 for i, _ in labels if i > start), len(lines))


def citation(c):
    path, line, fn = c["path"], c["line"], c["function"]
    lines, _ = source(path)
    require(1 <= line <= len(lines) and lines[line - 1].strip() == c["anchor"],
            f"stale citation {path}:{line}")
    if fn:
        start, end = span(path, fn)
        require(start <= line <= end, f"{path}:{line} outside {fn}")
    else:
        require("=" in c["anchor"] or c["anchor"].startswith("{"), "missing function citation")


def request_ids(site, names):
    api = site["api"]
    if api == "snd_start_effect_one_if_music":
        return [1]
    if api not in ("myBeginSong", "myBeginSound", "myBeginSoundReverse"):
        return None
    arg = site["args"][0]
    if arg in names:
        require(arg.startswith("SONG_" if api == "myBeginSong" else "SND_"), f"wrong ID kind {arg}")
        return [names[arg]]
    if site["function"] == "myBeginSoundReverse" and arg == "a":
        return None  # forwarding, no new ID
    if arg == "song" and site["function"] == "DrawSimPayoff":
        return list(range(names["SONG_HUMANS_LEAVE_AND_PAYOFF_BASE"], names["SONG_FULL_GAME_WIN"]))
    if arg == "LastThemeSong + SONG_ANT_THEME_BASE":
        return [names["SONG_ANT_THEME_BASE"] + i for i in range(3)]
    if arg == "SRand2() + SONG_ANT_THEME_BASE":
        return [names["SONG_ANT_THEME_BASE"] + i for i in range(2)]
    if arg == "SRand1(5) + SONG_DEATH_VARIATION_BASE":
        return [names["SONG_DEATH_VARIATION_BASE"] + i for i in range(5)]
    require(api != "myBeginSong" and re.fullmatch(r"0x[\da-f]+|\d+", arg), f"unknown audio ID {arg}")
    return [int(arg, 0)]  # DOS also uses unnamed effect literals


def check(doc, calls, names, data, songs):
    require(doc["schema"] == "simant-semantic-export-audio-v1", "audio schema")
    require(all((ROOT / path).is_file() for path in doc["references"]), "missing linked evidence")
    requests = doc["requests"]
    require(len(requests) == len(calls), "request count")
    for row, actual in zip(requests, calls, strict=True):
        label = f"{actual['path']}:{actual['line']}"
        require(all(row.get(k) == v for k, v in actual.items()), f"request coverage {label}")
        require(row["phase"] in PHASES and row["trigger"].strip() and isinstance(row["conditions"], list)
                and all(g.strip() for g in row["conditions"]), f"missing trigger {label}")
        require(row.get("ids") == request_ids(actual, names), f"ID mismatch {label}")
        for value in row.get("ids", []):
            if row["api"] == "myBeginSong":
                require(songs is None or value in songs, f"missing SONG {value}")
            else:
                require(0 <= value < len(data["effects"]), f"missing effect {value}")

    rules = doc["rules"] + doc["open_points"]
    keys = {r["id"] for r in rules}
    require(len(keys) == len(rules) and doc["open_points"], "missing or repeated rule")
    operations = json.loads((HERE.parent / "logical-ops/operations.json").read_text(encoding="utf-8"))
    checks = {"logical-ops/" + op["id"] for op in operations["operations"]}
    checks.update("original/" + fn for fn in re.findall(r"^def (\w+)\(", (HERE / "original.py").read_text(), re.M))
    for rule in rules:
        require(rule["classification"] in CLASSES and rule["citations"] and rule["behavior"].strip(),
                f"unclassified rule {rule['id']}")
        for c in rule["citations"]:
            citation(c)
        require(set(rule.get("checks", [])) <= checks, f"unknown probe {rule['id']}")
    require(all(r.get("checks") for r in rules if r["classification"] in
                 ("essential gameplay behaviour", "serialization requirement")), "missing feedback check")
    resources = doc["resources"]
    require(set(resources["citations"]) <= keys and resources["database"] == "SOUND", "resource source")
    if songs is not None:
        aliases = {r["id"]: r for r in resources["song_overrides"]}
        require(aliases.keys() <= songs.keys(), "missing song alias")
        for number, row in songs.items():
            binding = aliases.get(number, dict(midi=number, transpose=0))
            require(all(row[key] == binding[key] for key in ("midi", "transpose")), f"song binding {number}")
    require(sorted(row["mode"] for row in doc["modes"]) == [0, 1, 2, 3, 4, 5, 5, 6, 7, 8, 8],
            "driver modes")
    for mode in doc["modes"]:
        if mode["bank"] is None:
            require(mode["mode"] in (0, 3), "missing bank")
            continue
        for item in data["banks"][mode["bank"]]:
            if item:
                require(item["kind"][4:] in mode["voices"], f"missing voice type {item}")
    for effect in data["effects"]:
        require(0 <= effect["instrument"] < 55, "effect index outside assigned bank")
    require(all(0 <= s["pcm"] < 57 and s["looped"] == 0 for s in data["samples"].values()), "sample map")


def negative_controls(doc, calls, names, data, songs):
    def reject(change, reason):
        bad = deepcopy(doc)
        change(bad)
        try:
            check(bad, calls, names, data, songs)
        except ValueError as exc:
            if reason in str(exc):
                return
            raise
        raise ValueError(f"negative control accepted: {reason}")

    reject(lambda d: d["modes"].pop(), "driver modes")
    reject(lambda d: d["requests"].pop(), "request count")
    reject(lambda d: d["requests"].__setitem__(1, d["requests"][0]), "request coverage")
    reject(lambda d: d["requests"][1].update(ids=[0]), "ID mismatch")
    reject(lambda d: d["rules"][0]["citations"][0].update(line=1), "stale citation")
    reject(lambda d: d["open_points"][0].update(classification="maybe"), "unclassified")
    if songs is not None:
        reject(lambda d: d["resources"]["song_overrides"][0].update(transpose=7), "song binding")
    try:
        request_ids(dict(api="myBeginSound", function="test", args=["SND_MISSING"]), names)
    except ValueError as exc:
        require("unknown audio ID" in str(exc), "missing ID control failed")
    else:
        raise ValueError("accepted unknown audio ID")
    print("Audio negative controls passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--negative-controls", action="store_true")
    parser.add_argument("--original", action="store_true")
    args = parser.parse_args()
    doc = json.loads(audio.MODEL.read_text(encoding="utf-8"))
    calls = list(audio.calls())
    names, data = audio.ids(), audio.compiled()
    api = source("src/sound/game_interface.c")[1]
    require({fn.name for fn in api.functions()} <= audio.INTERFACE, "new request interface")
    songs = None
    if args.original:
        lock = json.loads((ROOT / "layout/oracle.lock.json").read_text())["inputs"]
        for file in ("SIMANT.EXE", "SOUND.NDX", "SOUND.DAT"):
            digest = hashlib.sha256((ROOT / "assets" / file).read_bytes()).hexdigest()
            require(digest == lock[file]["sha256"], f"oracle mismatch {file}")
        songs = {s["id"]: s for s in audio.songs()}
    check(doc, calls, names, data, songs)
    print(f"{len(calls)} calls, {len(doc['rules'])} rules, {len(doc['open_points'])} classifications verified")
    if args.negative_controls:
        negative_controls(doc, calls, names, data, songs)
    if args.original:
        import original
        original.verify(calls)


if __name__ == "__main__":
    main()
