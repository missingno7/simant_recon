"""Replay controlled DOS exposures and measure animation-entry and retention rates."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import random
import subprocess
import sys

from capstone import Cs, CS_ARCH_X86, CS_MODE_16

from oracle import capture, decode, ideal, semantic
from oracle.build_observer import replace_once
from oracle.fixtures import with_words
from oracle.snapshot import records
from oracle.spans import SpanPlan
from evidence.semantic.presentation.yard_cohort import SITES
from tools import exe, functions


KINDS = ("fight", "insanity", "birth")
SCENARIOS = ("combat", "nest", "founding")


def fixture(source, kind):
    words = {}
    if kind == "combat":
        words.update(MeNestStarted=1, MeType=0x18, ListIndexB=0)
    elif kind == "nest":
        words.update(MePlane=2, MapPlane=2, MapMode=2, MeLocX=29, MeLocY=13,
                     MeDir=2, MeHealth=0, MeHealthCntDwn=85, MeNestStarted=1,
                     MeGoalX=29, MeGoalY=13, MeGoalPlane=2, ListIndexB=0)
    elif kind == "founding":
        words.update(MePlane=2, MapPlane=2, MapMode=2, MeLocX=29, MeLocY=13,
                     MeDir=2, MeType=0x40, MeNestStarted=0,
                     MeGoalX=29, MeGoalY=13, MeGoalPlane=2)
    result = with_words(source, words)
    layout = records()

    def put(name, index, value):
        offset, length, size = layout[name]
        if size != 1 or not 0 <= index < length:
            raise ValueError(f"Unexpected fixture layout for {name}[{index}]")
        result[offset + index] = value

    if kind == "combat":
        for name, value in zip("XYMTS", (31, 29, 13, 0x90, 0), strict=True):
            put("Alist" + name, 0, value)
        for x in range(29, 34):
            for y in range(28, 31):
                put("MapA", x * 64 + y, 0)
    if kind in ("nest", "combat"):
        for name, value in zip("XYMTS", (31, 13, 8, 1, 0), strict=True):
            put("Blist" + name, 0, value)
        for x in range(27, 33):
            for y in range(11, 16):
                put("MapB", x * 64 + y, 0)
    decode.decode_save(result)
    return result


def recipe(kind, end):
    commands = [
        {"at_ms": ms, "command": "dismiss_dialog"} for ms in (5000, 7000, 9000)
    ]
    commands.extend((
        {"at_ms": 15000, "command": "new_game", "game": "full",
         "dos": {"dos_route": "keyboard_center", "confirm_ms": 2000}},
        {"command": "load", "name": "A.ANT", "when": {"event": "step", "step": 35},
         "dos": {"select_ms": 2500, "file_row_pixel": [194, 130],
                 "discard_ms": 1300, "discard_pixel": [183, 215]}},
    ))
    if kind == "combat":
        commands.extend((
            {"command": "dig", "when": {"event": "load_completed"},
             "tile": {"plane": "surface", "x": 31, "y": 29},
             "dos": {"dos_viewport": {"plane": "surface", "tile_x": 15, "tile_y": 15,
                                      "columns": 22, "rows": 20, "left": 64, "top": 41, "tile_size": 16},
                     "hold_ms": 55}},
            {"command": "dos_key", "key": "lshift", "transition": "keydown",
             "when": {"event": "step", "step": 36}},
            {"command": "dos_key", "key": "0", "when": {"event": "step", "step": 36}},
            {"command": "dos_key", "key": "lshift", "transition": "keyup",
             "when": {"event": "step", "step": 37}},
        ))
    else:
        commands.extend((
            {"command": "pause_toggle", "when": {"event": "load_completed"}},
            {"at_ms": 26500, "command": "yellow_command", "action": "center"},
        ))
    if kind == "nest":
        commands.extend((
            {"at_ms": 27000, "command": "dos_pointer", "delta": [-1280, -960]},
            {"at_ms": 27100, "command": "dos_pointer", "delta": [496, 482]},
            {"at_ms": 27300, "command": "dos_pointer", "button": "left", "transition": "down"},
            {"at_ms": 27355, "command": "dos_pointer", "button": "left", "transition": "up"},
        ))
    if kind == "founding":
        commands.append({"at_ms": 27900, "command": "yellow_command", "action": "context_two"})
    dismiss_until = 30700 if kind == "combat" else 34600
    commands.extend({"at_ms": ms, "command": "dismiss_dialog"}
                    for ms in range(29000, dismiss_until, 800))
    commands.append({"command": "end_replay", "when": {"event": "step", "step": end}})
    return {"schema": "simant-commands-v2", "commands": commands}


def extension(out):
    inputs = ideal.extension(out)
    observer = out / ideal.OBSERVER.name
    source = observer.read_text(encoding="utf-8")
    source = replace_once(source, '        if (match) fprintf(semantic_log,',
                          '''        if (match && site.name.compare(0, 5, "anim.") == 0) {
            static unsigned serial;
            auto path = "animation." + std::to_string(++serial) + "." + site.name + ".bin";
            FILE *image = fopen(path.c_str(), "wb");
            if (!image) abort();
            for (const auto &span : semantic_spans) SemanticWrite(image, span.address, span.length);
            if (fclose(image)) abort();
        }
        if (match) fprintf(semantic_log,''')
    observer.write_text(source, encoding="utf-8")
    inputs[str(Path(__file__).resolve())] = ideal.ideal_build.sha(Path(__file__))
    return inputs


def run(job):
    kind, out, save, commands, observer, seed = job
    config_text = semantic.config_text

    def config(image, base, plan, frames, limit, transitions, conditions, build_report):
        original = exe.load()
        decoder = Cs(CS_ARCH_X86, CS_MODE_16)
        rows = []
        for name in ("AnimYellowFight", "AnimYellowInsane", "YellowBirth"):
            function = functions.get(name)
            segment = function["seg"] * 16
            start = segment + function["off"]
            instructions = {i.address: i for i in decoder.disasm(
                original.read(function["unit"], start, function["size"]), start)}
            for offset, label in SITES[name].items():
                address = segment + offset
                ins = instructions[address]
                expected = "push" if label.endswith("_enter") else "retf"
                if ins.mnemonic != expected:
                    raise ValueError(f"{name}: expected {expected} at {offset:04x}")
                rows.append(f"DRAW {base + address:X} anim.{label} {ins.bytes.hex()}")
        return (config_text(image, base, plan, frames, limit, transitions, conditions, build_report)
                + "\n".join(rows) + "\n")

    semantic.config_text = config
    try:
        receipt = semantic.record(out, semantic=commands, observer=observer, saved_game=save,
                                  seeds=seed, sound_off=True, host_seconds=65, full_every=64)
    finally:
        semantic.config_text = config_text

    raw = json.loads((out / "rng.json").read_bytes())
    sites = [event for event in raw["attributed_draws"] if event["site"].startswith("anim.")]
    admission = json.loads((out / "admission.json").read_bytes())
    load, = [b["step"] for b in admission["boundaries"] if b["event"] == "load_completed"]
    steps = receipt["steps"]
    snapshots = {}
    with (out / "snapshots.jsonl").open(encoding="utf-8") as stream:
        needed = {step for e in sites if e["site"].endswith("_return")
                  for step in (e["step"] + 1, e["step"] + 5)}
        for line in stream:
            row = json.loads(line)
            if row["tick"] in needed:
                snapshots[row["tick"]] = row
    memory = (out / "binding/dump-binding.bin").read_bytes()
    image = decode.bind_image()
    plan = SpanPlan.from_binding(image.binding, image.load_base(memory))
    entries = []
    if len(sites) % 2:
        raise ValueError("Unreturned animation at capture end")
    for i, (start, end) in enumerate(zip(sites[::2], sites[1::2], strict=True)):
        category = start["site"].removeprefix("anim.").removesuffix("_enter")
        if start["site"] != f"anim.{category}_enter" or end["site"] != f"anim.{category}_return":
            raise ValueError("Unpaired animation trace")
        before, after = (plan.decode((out / "guest" / f"animation.{j + 1}.{e['site']}.bin").read_bytes(),
                                     e["step"]) for j, e in enumerate((start, end), i * 2))
        if start["step"] != end["step"]:
            raise ValueError("Animation spans a complete step")
        if start["step"] < load:
            continue
        changes = {}
        for layer in ("terrain", "life"):
            cells = []
            for plane, old_grid in before["world"][layer].items():
                new_grid = after["world"][layer][plane]
                for x, (old_row, new_row) in enumerate(zip(old_grid, new_grid, strict=True)):
                    cells.extend([plane, x, y, old, new]
                                 for y, (old, new) in enumerate(zip(old_row, new_row, strict=True))
                                 if old != new)
            changes[layer] = cells
        persistence = {}
        for ahead in (1, 5):
            state = snapshots.get(end["step"] + ahead)
            if state is None:
                raise ValueError("Animation follow-up was censored")
            persistence[str(ahead)] = {
                layer: sum(state["world"][layer][p][x][y] == new for p, x, y, _, new in cells)
                for layer, cells in changes.items()
            }
            persistence[str(ahead)]["occupant_clears"] = sum(
                old not in (0, 0xfe, 0xff) and new == 0 and state["world"]["life"][p][x][y] == 0
                for p, x, y, old, new in changes["life"])
        entries.append({"kind": category, "after_step": start["step"],
                        "player_origin": [before["player"][k] for k in ("plane", "x", "y")],
                        "player_command": before["player"]["command"], "net_changes": changes,
                        "persistent_cells": persistence})
    return {"scenario": kind, "seed": seed, "steps": steps - load, "load_step": load,
            "trace_sha256": receipt["event_trace_sha256"], "snapshot_sha256": receipt["snapshots_sha256"],
            "seconds": (raw["steps"][-1]["emulated_ms"] - raw["steps"][load - 1]["emulated_ms"]) / 1000,
            "entries": entries}


def wilson(success, total):
    if not total:
        return None
    z = 1.959963984540054
    p = success / total
    mid = (p + z * z / (2 * total)) / (1 + z * z / total)
    radius = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return [round(max(0., mid - radius), 4), round(min(1., mid + radius), 4)]


def rates(runs):
    output = {}
    rng = random.Random(20261205)
    for scenario in SCENARIOS:
        cohort = [r for r in runs if r["scenario"] == scenario]
        if not cohort:
            continue
        output[scenario] = {}
        for kind in KINDS:
            counts = [sum(e["kind"] == kind for e in r["entries"]) for r in cohort]
            sample = list(zip(counts, [r["steps"] for r in cohort], strict=True))
            samples = []
            for _ in range(4000):
                picks = rng.choices(sample, k=len(cohort))
                samples.append(1000 * sum(c for c, _ in picks) / sum(n for _, n in picks))
            samples.sort()
            entered = sum(c > 0 for c in counts)
            exposed = [[e for e in row["entries"] if e["kind"] == kind] for row in cohort]
            retention = {}
            for ahead in ("1", "5"):
                retention[ahead] = {}
                for layer in ("terrain", "life", "occupant_clears"):
                    kept = sum(any(e["persistent_cells"][ahead][layer] for e in events) for events in exposed)
                    retention[ahead][layer] = {"runs": kept, "among_entered": entered, "wilson_95": wilson(kept, entered)}
            output[scenario][kind] = {
                "entries": sum(counts), "runs_with_entry": entered, "runs": len(cohort),
                "run_entry_wilson_95": wilson(entered, len(cohort)),
                "occurrences_per_1000_steps": round(1000 * sum(counts) / sum(r["steps"] for r in cohort), 3),
                "whole_run_bootstrap_95": [round(samples[100], 3), round(samples[3899], 3)],
                "retention": retention,
            }
    return output


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--build-observer":
        ideal.ideal_build.build(ideal.observation_path(Path(sys.argv[2])), extension=extension)
        return 0
    if len(sys.argv) == 3 and sys.argv[1] == "--job":
        specification = Path(sys.argv[2])
        kind, out, save, commands, observer, seed = json.loads(specification.read_bytes())
        capture.write_json(specification.with_suffix(".result.json"),
                           run((kind, Path(out), Path(save), Path(commands), Path(observer), tuple(seed))))
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--observer", type=Path, required=True)
    parser.add_argument("--base-save", type=Path, required=True)
    parser.add_argument("--samples", type=int, default=8)
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--scenarios", choices=SCENARIOS, nargs="+", default=SCENARIOS)
    args = parser.parse_args()
    out = capture.run.observation_path(args.out)
    out.mkdir(parents=True)
    initial = args.base_save.read_bytes()
    seed_rng = random.Random(20261205)
    seeds = [(s, seed_rng.getrandbits(32)) for s in seed_rng.sample(range(1, 65536), args.samples)]
    jobs = []
    inputs = {}
    for kind in args.scenarios:
        source = out / kind
        source.mkdir()
        save, commands = source / "A.ANT", source / "recipe.json"
        save.write_bytes(fixture(initial, kind))
        capture.write_json(commands, recipe(kind, 60 if kind == "combat" else 128))
        inputs[kind] = {"save_sha256": capture.sha(save), "commands_sha256": capture.sha(commands)}
        jobs.extend((kind, source / f"seed-{i}", save, commands, args.observer.resolve(), seed)
                    for i, seed in enumerate(seeds))
    results, failures = [], []
    def launch(job):
        kind, output, *rest = job
        spec = output.with_suffix(".json")
        capture.write_json(spec, [kind, *(str(p) for p in (output, *rest[:-1])), rest[-1]])
        log = spec.with_suffix(".log")
        with log.open("wb") as stream:
            subprocess.run([sys.executable, "-m", __spec__.name, "--job", str(spec)],
                           stdout=stream, stderr=subprocess.STDOUT, check=True, timeout=100)
        return json.loads(spec.with_suffix(".result.json").read_bytes())

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = [pool.submit(launch, job) for job in jobs]
        for job, future in zip(jobs, futures, strict=True):
            try:
                results.append(future.result())
                print(job[1].name, job[0], Counter(e["kind"] for e in results[-1]["entries"]), flush=True)
            except Exception as error:
                failures.append({"scenario": job[0], "seed": job[-1], "error": str(error)})
                print(job[1].name, job[0], error, flush=True)
    receipt = json.loads(args.observer.read_bytes())
    report = {"schema": "simant-active-animations-v1", "clock": "ideal-v1", "sound_mode": 0,
              "base_save_sha256": capture.sha(args.base_save), "observer_sha256": receipt["sha256"],
              "inputs": inputs, "results": results, "failures": failures, "rates": rates(results)}
    capture.write_json(out / "report.json", report)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
