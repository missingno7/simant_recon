"""Compare SDL3 canonical-source snapshots with original DOS ideal-clock snapshots."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from oracle import capture, compare, events, snapshot, spans
from oracle.verification import CONTROLLED, INDEPENDENT
from portable.tests.acceptance.ideal_check import native_script
from portable.tests.acceptance.native_schema import symbols_for
from portable.tests.acceptance.sound_off import select_config
from portable.tests.acceptance.step_state import schema
from portable.tests.acceptance.state_schema import sha

HERE = Path(__file__).resolve().parent
RECIPE = ROOT / "oracle/scenarios/scheduling-quick.json"
CLOCK_FIELDS = {
    "simulation_lfsr": ("simulation_lfsr_state", 2),
    "runtime_lcg": ("runtime_rng_state", 4),
    "software_tick": ("app.game_clock.tick_count", 4),
    "bios_tick": ("app.bios_clock.tick_count", 4),
    "outer_iteration": ("main_iteration_count", 4),
    "outer_phase": ("main_cycle_phase", 2),
}
CHECK_FIELDS = {"app.replay_next": 8, "snd_requested_driver_mode": 2,
                "snd_interface_initialized": 2}


def verify_registry():
    clocks = json.loads((HERE / "clocks.json").read_text())
    base = json.loads((HERE.parent / "execution-model/schedule.json").read_text())
    if clocks["groups"].keys() != {row["variables"][0] for row in base["timers"]}:
        raise ValueError("Clock classification does not cover the current execution registry")
    for domain, _, *source in (*clocks["groups"].values(), *clocks["additional_domains"].values()):
        if domain is not None and domain not in clocks["categories"]:
            raise ValueError(f"Unknown clock category {domain}")
        if source and not (ROOT / source[0]).is_file():
            raise ValueError(f"Missing clock evidence {source[0]}")
    profile = json.loads((HERE / "profile.json").read_text())
    speed_row, = (row for row in base["outer_loop"] if row["id"] == "speeds")
    if [(row["value"], row["mac_ticks"]) for row in speed_row["entries"]] != [
            (row["value"], row["delay_mac_ticks"]) for row in profile["speeds"]]:
        raise ValueError("Profile speed delays differ from the DOS registry")
    return profile


def build_observer(build, out):
    report = json.loads((build / "report.json").read_text())
    if any(sha(ROOT / path) != digest for path, digest in report["input_pins"].items()):
        raise ValueError("Rebuild native canonical sources before observation")
    command = report["application_link"]["command"][:]
    obj = out / "observer.o"
    subprocess.run([command[0], "-std=c11", "-Wall", "-Wextra", "-Werror", "-g",
                    "-I", str(ROOT), "-c", str(HERE / "native_observer.c"), "-o", str(obj)], check=True)
    exe = out / "simant-scheduling.exe"
    wrapped = ("DoAntSim", "portable_machine_clock_read_charge", "portable_machine_video_write",
               "sim_vga_write", "sim_vga_store_color", "gfx_set_ega_palette", "gfx_set_dac_palette",
               "portable_sdl3_audio_open", "portable_sdl3_whole_audio_set_source_timer_observer",
               "snd_song_process_due_events", "LoadGame")
    command[1:1] = [str(obj), *(f"-Wl,--wrap={name}" for name in wrapped)]
    command[command.index("-o") + 1] = str(exe)
    subprocess.run(command, cwd=build, check=True)
    shutil.copyfile(build / "SDL3.dll", out / "SDL3.dll")
    shutil.copyfile(build / "simant-build-id.txt", out / "simant-build-id.txt")
    shutil.copytree(build / "runtime-bios-fonts", out / "runtime-bios-fonts")
    return exe


def bind(build, exe, extra_fields=None):
    items = {item["name"]: item for item in schema(build, executable=exe)["items"]}
    symbols = symbols_for(exe)
    fields = {}
    for name in spans.selected_records():
        _, width, _ = snapshot.records()[name]
        item, = (item for key, item in items.items() if key.startswith("save:")
                 and key.split(":", 2)[2] == name)
        if item["bytes"] != width:
            raise ValueError(f"Native SaveRec width differs for {name}")
        fields[name] = item["slices"]
    life = {field.symbol: (field.symbol, field.length) for field in snapshot.memory_fields(snapshot.TREE)}
    for name, (expression, width) in {**life, **CLOCK_FIELDS,
                                      **{key: (key, width) for key, width in CHECK_FIELDS.items()},
                                      **(extra_fields or {})}.items():
        address, size, pointer = symbols.expression(expression)
        if pointer or size != width and (name not in ("software_tick", "bios_tick") or size != 8):
            raise ValueError(f"Unexpected native width for {expression}")
        fields[name] = [[address, width]]
    return symbols.addresses["__wrap_DoAntSim"], fields


def inputs(recipe, out):
    document = json.loads(recipe.read_text())
    transitions, conditions = events.schedule(document)
    last = len(document["commands"]) - 1
    if set(conditions) != {last} or conditions[last].kind != "step":
        raise ValueError("Use timed external gestures and one terminal step boundary")
    timed = [event for index, event in transitions if index != last]
    rate, divisor = verify_registry()["time_inputs"]["bios_tick_rate_hz_sound_off"]
    denominator = divisor * 1000
    script = out / "gesture-ticks.scr"
    lines = ["# clock: bios-ticks"]
    for event in timed:
        tick = (event.ms * rate + denominator - 1) // denominator
        lines.append(" ".join((str(tick), event.operation, *map(str, event.args))))
    script.write_text("\n".join(lines) + "\n")
    destination = out / "native-input.txt"
    native_script(script, destination)
    aliases = {"lctrl": "Left Ctrl", "lshift": "Left Shift", "esc": "Escape",
               "enter": "Return", "kp_5": "Keypad 5"}
    lines = []
    for line in destination.read_text().splitlines():
        parts = line.split(maxsplit=2)
        if len(parts) == 3 and parts[1] in ("down", "up"):
            line = " ".join((*parts[:2], aliases.get(parts[2], parts[2])))
        lines.append(line)
    destination.write_text("\n".join(lines) + "\n")
    return destination, len(timed), conditions[last].value


def record(build, exe, binding, out, recipe, flat=False, *, sound_mode=0, saved_game=None,
           logical_video=False, clock_case=None, extra_fields=()):
    out.mkdir(parents=True)
    script, gestures, count = inputs(recipe, out)
    anchor, fields = binding
    ranges = [part for field in fields.values() for part in field]
    config = out / "native-views.txt"
    config.write_text(f"{count} {len(ranges)}\n" +
                      "".join(f"{address - anchor} {width}\n" for address, width in ranges))
    assets = out / "assets"
    shutil.copytree(build / "runtime-assets", assets)
    cfg = assets / "SIMANT.CFG"
    if sound_mode == 0:
        cfg.write_bytes(select_config(cfg.read_bytes()))
    elif sound_mode != 6 or b"Sound Mode: 6" not in cfg.read_bytes():
        raise ValueError("Expected the shipped Sound Mode 6 configuration")
    if saved_game is not None:
        shutil.copyfile(saved_game, assets / saved_game.name)
    raw = out / "native-spans.bin"
    env = {name: value for name, value in os.environ.items()
           if not name.startswith(("SIMANT_", "BUG"))}
    env.update(SIMANT_SCHEDULE_VIEWS=str(config), SIMANT_SCHEDULE_OUTPUT=str(raw))
    if "yard_clip_pixels" in extra_fields:
        env["SIMANT_SCHEDULE_YARD_CLIP"] = "1"
    if flat:
        env["SIMANT_SCHEDULE_FLAT"] = "1"
    if logical_video:
        env["SIMANT_SCHEDULE_LOGICAL_VIDEO"] = "1"
    if clock_case is not None:
        step, bios, software = clock_case
        bios_offset = fields["bios_tick"][0][0] - anchor
        software_offset = fields["software_tick"][0][0] - anchor
        env["SIMANT_SCHEDULE_CLOCK"] = f"{step} {bios_offset} {bios} {software_offset} {software}"
    command = [str(exe), "--headless", "--deterministic", "--assets", str(assets),
               "--input-script", str(script)]
    with (out / "native.log").open("w") as log:
        subprocess.run(command, cwd=out, env=env, stdout=log, stderr=subprocess.STDOUT,
                       timeout=180, check=True)
    widths = {name: sum(width for _, width in parts) for name, parts in fields.items()}
    snapshots = out / "snapshots.jsonl"
    widths_total = sum(widths.values())
    sound_states = Counter()
    extra_rows = []
    with raw.open("rb") as source, snapshots.open("w", encoding="utf-8", newline="\n") as target:
        for step in range(1, count + 1):
            frame = source.read(widths_total)
            if len(frame) != widths_total:
                raise ValueError(f"Truncated native observation at step {step}")
            offset, state = 0, {}
            for name, width in widths.items():
                state[name] = frame[offset:offset + width]
                offset += width
            values = {name: int.from_bytes(state[name], "little") for name in CLOCK_FIELDS.keys() | CHECK_FIELDS.keys()}
            runtime = {name: values[name] for name in CLOCK_FIELDS}
            result = snapshot.project(state, phase="after_step", tick=step, runtime=runtime)
            target.write(json.dumps(result, separators=(",", ":")) + "\n")
            if extra_fields:
                extra_rows.append({name: int.from_bytes(state[name], "little") for name in extra_fields})
            sound = values["snd_requested_driver_mode"], values["snd_interface_initialized"]
            sound_states[f"{sound[0]}/{sound[1]}"] += 1
            if sound_mode == 0 and any(sound):
                raise ValueError("Native game enabled sound in the fixed-rate experiment")
        if source.read(1) or values["app.replay_next"] != gestures:
            raise ValueError("Unexpected extra frame or undelivered external gesture")
    if sound_mode == 6 and not any(state.startswith("6/") and state != "6/0" for state in sound_states):
        raise ValueError(f"Native game did not initialize Mode 6: {sound_states}")
    lines = (out / "native.log").read_text(errors="replace").splitlines()
    marker = "Schedule sound work: "
    work, = (line[len(marker):].split() for line in lines if line.startswith(marker))
    sound_work = dict(zip(("fast_reloads", "slow_reloads", "chains", "midi_polls"), map(int, work)))
    if any((count > 0) != (sound_mode == 6) for count in sound_work.values()):
        raise ValueError(f"Unexpected native work for Sound Mode {sound_mode}: {sound_work}")
    marker = "Schedule load result: "
    loads = [list(map(int, line[len(marker):].split())) for line in lines if line.startswith(marker)]
    if saved_game is not None and not any(status == 1 for status, _ in loads):
        raise ValueError("Native game did not complete LoadGame")
    if extra_rows:
        capture.write_json(out / "case-fields.json", extra_rows)
    return {"steps": count, "gestures": gestures, "snapshots_sha256": capture.sha(snapshots),
            "sound_states": sound_states, "sound_work": sound_work, "loads": loads, "script_sha256": sha(script),
            "command": command}


def describe_timing(path, profile):
    speeds = {row["value"]: row for row in profile["speeds"]}
    counts = {row["name"]: {"steps": 0, "redraw_eligible": 0, "consecutive_pass_tick_deltas": Counter()}
              for row in speeds.values()}
    previous = None
    for frame in compare.observations(compare.sequence(path)):
        clock, speed = frame["clocks"], frame["options"]["speed"]
        rule = speeds[speed]
        summary = counts[rule["name"]]
        summary["steps"] += 1
        summary["redraw_eligible"] += clock["outer_phase"] % rule["redraw_period_passes"] == 0
        if previous is not None and speed == previous[0] and clock["outer_iteration"] == previous[1] + 1:
            summary["consecutive_pass_tick_deltas"][clock["software_tick"] - previous[2]] += 1
        previous = speed, clock["outer_iteration"], clock["software_tick"]
    return counts


def dos_clock_stats(path, sound_mode=0):
    with path.open() as trace:
        stats, = (line.split()[1:] for line in trace if line.startswith("STATS "))
    counters = {name: int(value) for name, value in (pair.split("=") for pair in stats)}
    for name in ("pit_reads", "vga_reads"):
        if counters[name] != 0:
            raise ValueError(f"Original replay reached {name}")
    if bool(counters["sound_isrs"]) != (sound_mode == 6):
        raise ValueError("Original sound ISR coverage differs from selected mode")
    return counters


def first_rng_difference(reference, candidate):
    for left, right in zip(compare.sequence(reference), compare.sequence(candidate)):
        if left["rng"] != right["rng"]:
            return {"step": left["tick"], "reference": left["rng"], "candidate": right["rng"]}
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--recipe", type=Path, default=RECIPE)
    parser.add_argument("--dos-observer", type=Path, required=True)
    args = parser.parse_args()
    from oracle.semantic import record as record_dos

    out = capture.run.observation_path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError(f"Scheduling output directory must be empty: {out}")
    original = out / "dos"
    reference = record_dos(original, semantic=args.recipe, observer=args.dos_observer,
                           sound_off=True, host_seconds=240)
    profile = verify_registry()
    original_rows = original / "snapshots.jsonl"
    timing = describe_timing(original_rows, profile)
    if args.recipe.resolve() == RECIPE and any(row["steps"] == 0 for row in timing.values()):
        raise ValueError("The four-speed test missed a speed")
    build = args.build.resolve()
    observer = out / "native-observer"
    observer.mkdir()
    exe = build_observer(build, observer)
    binding = bind(build, exe)
    report = {"profile": profile["id"], "recipe_sha256": sha(args.recipe), "original": reference,
              "native_test_executable_sha256": sha(exe),
              "clock_stats": dos_clock_stats(original / "guest/semantic-clock.log.ideal"),
              "timing": timing, "runs": {}}
    for mode in ("read-boundary", "flat-read-control"):
        native = out / mode
        report["runs"][mode] = record(build, exe, binding, native, args.recipe,
                                      flat=mode == "flat-read-control")
        report["runs"][mode]["comparison"] = compare.compare(
            compare.sequence(original_rows), compare.sequence(native / "snapshots.jsonl"),
            detail=16, inputs=(INDEPENDENT, CONTROLLED))
        if mode == "flat-read-control":
            report["runs"][mode]["first_rng_difference"] = first_rng_difference(
                original_rows, native / "snapshots.jsonl")
    result = out / "report.json"
    result.write_text(json.dumps(report, indent=2) + "\n")
    verdicts = [row["comparison"]["status"] for row in report["runs"].values()]
    print(result, *verdicts)
    return int(verdicts != ["EQUAL", "DIFFERS"])


if __name__ == "__main__":
    raise SystemExit(main())
