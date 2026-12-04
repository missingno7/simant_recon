"""Replay a paired Full Game cohort with a sparse ideal-v1 trace."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import struct
from types import SimpleNamespace

from oracle import capture, decode, events, ideal, semantic
from tools import exe


START = 64
SITES = {
    "main": {0x1AB: "outer_pass", 0x22B: "redraw_pass", 0x2CA: "yard_draw",
             0x2DA: "edit_draw"},
    "SimCat": {0x1566: "cat_walk", 0x1607: "cat_meow_roll", 0x1610: "cat_meow",
               0x1626: "cat_sit_roll", 0x1652: "cat_sit", 0x16A6: "cat_chase",
               0x177B: "cat_inactive", 0x17AC: "cat_spawn_roll", 0x17C5: "cat_appearance"},
    "SimBird": {0x13AB: "bird_sound_roll", 0x13CA: "bird_feeding",
                0x13D5: "bird_departure", 0x142A: "bird_poll",
                0x144B: "bird_spawn_roll", 0x14A5: "bird_flight"},
    "MakeBark": {0x1B2C: "bark_clock", 0x1B79: "bark", 0x1B8E: "bark_wait_roll"},
    "DrawSpider": {0x1D2B: "spider_clock", 0x1D4D: "spider_speech", 0x1E43: "spider_reset"},
    "DrawCurBalloons": {0x4622: "ant_black_fight", 0x46B5: "ant_red_fight",
                        0x485E: "ant_egg", 0x49BE: "ant_queen", 0x4B1E: "ant_rest"},
    "DrawSimKid": {0x0580: "human_clock", 0x059D: "human_clear_store"},
    "edit_render_viewport": {0x13F1: "edit_ribbon_clear"},
    "yard_update_message": {0x023B: "yard_ribbon_clear"},
    "map_render_immediate": {0x0D97: "map_ribbon_clear"},
    "TryAntTheme": {0x0EB7: "theme_try", 0x0EEF: "theme_update"},
    "AnimYellowFight": {0x0999: "fight_enter", 0x0C00: "fight_return"},
    "AnimYellowInsane": {0x0C01: "insanity_enter", 0x0DFA: "insanity_return"},
    "YellowBirth": {0x0900: "birth_enter", 0x0D20: "birth_return"},
    "DigMyTile": {0x0151: "dig"},
}
WORDS = ("GameSpeed", "GamePaused", "CurGameType", "MapMode", "YardMode",
         "BirdOn", "CatOn", "SwarmCntB", "SwarmCntR", "CurYardPnt", "BoyMessOn")
OUTCOMES = ("cat_appearance", "cat_sit", "cat_chase", "bird_flight", "bark")


def addresses(image, base):
    return {name: base + addr for name, addr in image.binding.addresses.items()}


def specification(path, image, memory, base, steps):
    from capstone import Cs, CS_ARCH_X86, CS_MODE_16
    from tools import functions

    original = exe.load()
    addrs = addresses(image, base)
    if base % 16:
        raise ValueError("Nonparagraph DOS load base")
    prefix, clock = ideal.bind(memory, base, image.binding.addresses, None)
    (path / "replay.clock").write_text(clock, encoding="ascii")
    fields = {name: (addrs[name], 2) for name in WORDS}
    for name in ("software_tick", "simulation_lfsr"):
        at, size = image.binding.runtime[name]
        fields[name] = (base + at, size)
    plan = SimpleNamespace(spans=tuple(fields.values()))
    config = semantic.config_text(image, base, plan, 1, steps + 1, [], {}, None)
    config = config.replace(f"1 {steps + 1}\n", f"0 {steps + 1}\n", 1)
    rows = []
    decoder = Cs(CS_ARCH_X86, CS_MODE_16)
    for fn, sites in SITES.items():
        f = functions.get(fn)
        frame = f["seg"] * 16
        begin = frame + f["off"]
        body = {i.address: i for i in decoder.disasm(original.read(f["unit"], begin, f["size"]), begin)}
        for offset, label in sites.items():
            index = frame + offset
            ins = body[index]
            binary = bytearray(ins.bytes)
            if binary[0] == 0x9a:
                segment = int.from_bytes(binary[3:5], "little")
                binary[3:5] = (segment + base // 16).to_bytes(2, "little")
            rows.append(f"DRAW {base + index:X} {label} {binary.hex()}")
    return prefix + config + "\n".join(rows) + "\n", fields


def bind(work, steps):
    boot = work / "boot.scr"
    boot.write_text("2500 dump 0 100000 binding.bin\n2501 exit\n", encoding="ascii")
    image = decode.bind_image()
    guest = work / "binding"
    capture.run_guest(guest, capture.runner_args(guest, boot, 10000, 60))
    memory = (guest / "dump-binding.bin").read_bytes()
    base = image.load_base(memory)
    config, fields = specification(work, image, memory, base, steps)
    addrs = addresses(image, base)
    return config, fields, addrs, base + image.step_entry


def document(open_yard, steps, clock_fixture):
    commands = [
        {"at_ms": ms, "command": "dismiss_dialog"} for ms in (5000, 7000, 9000)
    ]
    commands += [{"at_ms": 15000, "command": "new_game", "game": "full",
                  "dos": {"dos_route": "keyboard_center", "confirm_ms": 2000}}]
    if clock_fixture:
        commands.append({"command": "open_view", "view": "spider",
                         "when": {"event": "step", "step": START - 32},
                         "dos": {"pixel": [50, 139]}})
    if open_yard:
        commands.append({"command": "open_view", "view": "yard",
                         "when": {"event": "step", "step": START - 16}})
    commands.append({"command": "end_replay", "when": {"event": "step", "step": steps}})
    return {"schema": "simant-commands-v2", "commands": commands}


def trace_run(job):
    work, observer, bound, steps, seed, speed, open_yard, cadence, stocked, clock_fixture = job
    config, fields, addrs, start_pc = bound
    run = work / f"{speed}-{int(open_yard)}-{cadence}-{int(stocked)}-{seed[0]}"
    run.mkdir()
    docs = document(open_yard, steps, clock_fixture)
    timeline, conditions = events.schedule(docs)
    rows = [f"SEED {start_pc:X} {seed[0]:X} {seed[1]:X}",
            f"PROBE {start_pc:X} {addrs['main'] + 0x227:X} {addrs['main'] + 0x2E0:X} {START} {cadence}",
            f"WORD {addrs['GameSpeed']:X} {speed:X}"]
    if not clock_fixture:
        # The Events menu's optional modals require user acknowledgement.
        rows.append(f"WORD {addrs['OptionStates'] + 6:X} 0")
    if stocked:
        # A long-lived source of black swarm stock. Keep coordinates and all
        # individual movement rules from the original Full Game.
        words = {"SwarmCntB": 32, "QueenStorageB": 50}
        rows += [f"WORD {addrs[name]:X} {value:X}" for name, value in words.items()]
    if clock_fixture:
        # 2 enables drawing but bypasses only the == 1 candidate reset in
        # DoAntSim. The four fabricated candidates keep each timer eligible.
        words = {"SillySoundsOptionStorage": 2, "BoyMessOn": 1, "BoyMsgCnt": 0,
                 "BoyMsgOffset": 0, "editMessage": 1, "edit_message_deadline": 0,
                 "mapMessage": 1, "map_message_deadline": 0, "SpidBalloonTicks": 0}
        for channel in ("Fight", "Egg", "Queen", "Rest"):
            words.update({channel + "BalloonCnt": 1, "Cur" + channel + "Pnt": 20,
                          "Cur" + channel + "Plane": 1})
        for name, value in words.items():
            rows.append(f"WORD {addrs[name]:X} {value:X}")
            if name.startswith("Cur") and name.endswith("Pnt"):
                rows.append(f"WORD {addrs[name] + 2:X} 14")
            elif name in ("BoyMsgCnt", "editMessage", "mapMessage", "edit_message_deadline",
                          "map_message_deadline", "SpidBalloonTicks"):
                rows.append(f"WORD {addrs[name] + 2:X} 0")
    rows += [f"COMMAND {i} {when.kind} {when.value} {when.occurrence}"
             for i, when in conditions.items()]
    rows += [f"TIMED {i} {index}" for i, (index, _) in enumerate(timeline) if index not in conditions]
    spec = run / "observer.cfg"
    spec.write_text(config + "\n".join(rows) + "\n", encoding="ascii")
    script = run / "replay.scr"
    script.write_text("# clock: bios-ticks\n" + "\n".join(
        event.line() for _, event in timeline) + "\n", encoding="ascii")
    guest = run / "guest"
    args = capture.runner_args(guest, script, 10000, 180)
    args += ["--capture-observer", str(observer), "--observer-config", str(spec),
             "--ideal-clock", str(work / "replay.clock")]
    elapsed, log = capture.run_guest(guest, args)
    trace = guest / "semantic-events.log"
    observed, boundaries, _, dispatch, draws = events.read_trace(
        trace, docs["commands"], timeline, conditions, seeds=seed)
    if len(log) != len(dispatch) or any(
        tuple(line.split()[1:]) != (event["operation"], *map(str, event["args"]))
        for line, event in zip(log, dispatch, strict=True)
    ):
        raise ValueError("Invalid input receipt")
    frames = guest / "semantic-spans.bin"
    fmt = "<" + "".join({2: "H", 4: "I"}[size] for _, size in fields.values())
    snapshots = [dict(zip(fields, row, strict=True)) for row in struct.iter_unpack(fmt, frames.read_bytes())]
    if len(snapshots) != len(observed) or len(observed) != steps:
        raise ValueError("Truncated or repeated steps")
    window = snapshots[START:]
    if any(row["GameSpeed"] != speed or row["GamePaused"] or row["CurGameType"] != 2 for row in window):
        raise ValueError("Speed, pause, or Full Game check failed within measurement")
    if any((row["MapMode"] == 0 and row["YardMode"] < 2) != open_yard for row in window):
        raise ValueError(f"{run}: mixed logical yard gate {[{k: row[k] for k in ('MapMode', 'YardMode')} for row in window[:3]]}")
    log_window = [draw for draw in draws if START <= draw["step"] < steps]
    counts = Counter(draw["site"] for draw in log_window)
    nested = None
    animation_digs = Counter()
    for draw in log_window:
        site = draw["site"]
        if site.endswith("_enter") and site.split("_")[0] in ("fight", "insanity", "birth"):
            if nested is not None:
                raise ValueError("Nested animations")
            nested = site.removesuffix("_enter")
        elif site.endswith("_return"):
            if nested is not None and site != nested + "_return":
                raise ValueError("Animation return does not match entry")
            nested = None
        elif site == "dig" and nested:
            animation_digs[nested] += 1
    # An expiry store is also reached when the human flag is already zero.
    counts["human_clear_transition"] = sum(
        old["BoyMessOn"] != 0 and new["BoyMessOn"] == 0
        for old, new in zip(snapshots[START - 1:-1], window, strict=True))
    first_hits = {}
    for draw in log_window:
        first_hits.setdefault(draw["site"], draw["step"] - START)
    outcome = {"seed": seed, "speed": speed, "open": open_yard, "cadence": cadence,
               "stocked": stocked, "steps": steps - START,
               "ticks": snapshots[-1]["software_tick"] - snapshots[START - 1]["software_tick"],
               "elapsed_seconds": (observed[-1]["emulated_ms"] - observed[START - 1]["emulated_ms"]) / 1000,
               "stocked_steps": sum(row["SwarmCntB"] > 0 or row["SwarmCntR"] > 0 for row in window),
               "patch_x": sorted({row["CurYardPnt"] for row in window}),
               "counts": dict(counts), "first_hits": first_hits, "animation_digs": dict(animation_digs),
               "boundaries": boundaries, "host_seconds": round(elapsed, 2),
               "trace_sha256": capture.sha(trace), "frames_sha256": capture.sha(frames)}
    capture.write_json(run / "result.json", outcome)
    return outcome


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--observer", type=Path, required=True)
    parser.add_argument("--steps", type=int, default=384)
    parser.add_argument("--seeds", type=int, default=16)
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--speeds", nargs="+", type=int, default=[0, 1, 2, 3])
    parser.add_argument("--cadences", nargs="+", type=int, default=[1])
    parser.add_argument("--stocked", action="store_true")
    parser.add_argument("--clock-fixture", action="store_true")
    args = parser.parse_args()
    # dos.run uses SDL's dummy video and audio drivers unless --visible is passed.
    work = capture.run.observation_path(args.out)
    work.mkdir(parents=True)
    capture.run.KEYBOARD_ENVIRONMENT = capture.keyboard_pin(work)
    bound = bind(work, args.steps)
    rng = random.Random(20261204)
    seeds = [(s, rng.getrandbits(32)) for s in rng.sample(range(1, 65536), args.seeds)]
    jobs = [(work, args.observer.resolve(), bound, args.steps, seed, speed, view, cadence,
             args.stocked, args.clock_fixture)
            for seed in seeds for speed in args.speeds
            for cadence in args.cadences for view in (False, True)]
    failures = []
    results = []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for job, future in zip(jobs, [pool.submit(trace_run, job) for job in jobs], strict=True):
            try:
                results.append(future.result())
            except ValueError as error:
                failures.append({"job": list(job[4:]), "error": str(error)})
    capture.write_json(work / "results.json", results)
    if failures:
        capture.write_json(work / "failures.json", failures)
        raise SystemExit(f"{len(failures)} incomplete trials in {work}")


if __name__ == "__main__":
    main()
