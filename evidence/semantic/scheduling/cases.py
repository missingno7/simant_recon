"""Level-3 scheduling cases with independently executed DOS and SDL3 inputs."""
import argparse
from collections import Counter
import json
from pathlib import Path

from verify import (HERE, RECIPE, bind, build_observer, capture, compare, dos_clock_stats,
                    record, sha)

from oracle.decode import bind_image, decode_save
from oracle.semantic import record as record_dos
from oracle.verification import CONTROLLED, INDEPENDENT, describe

KEEP = 0xffffffff
PROVENANCE = (INDEPENDENT, CONTROLLED)
CASES = {
    "paused-walk": (HERE / "paused-walk.json", {}),
    "full-views": (HERE / "full-views.json", {}),
    "mode-6": (HERE / "normal.json", {"sound_mode": 6}),
    "logical-video": (RECIPE, {"logical_video": True}),
    "bios-day": (HERE / "normal.json", {"clock_case": (90, 0x1800ae, KEEP)}),
    "bios-day-mode-6": (HERE / "normal.json", {"clock_case": (90, 0x1800ae, KEEP), "sound_mode": 6}),
    "private-wrap": (HERE / "normal.json", {"clock_case": (90, KEEP, 0xfffffffe)}),
    "signed-private": (HERE / "normal.json", {"clock_case": (90, KEEP, 0x7ffffffe)}),
    "signed-mac": (HERE / "normal.json", {"clock_case": (90, KEEP, 0x2aaaaaa9)}),
    "load-deadline": (HERE / "load-deadline.json", {}),
}
CASE_FIELDS = {
    "bios-day": {"bios_midnight_flag": ("app.bios_clock.bios_midnight_flag", 1)},
    "bios-day-mode-6": {"bios_midnight_flag": ("app.bios_clock.bios_midnight_flag", 1)},
    "mode-6": {
        "old_int08_remaining": ("app.audio.provider.chain_remaining", 2),
        "midi_service_countdown": ("midi_service_countdown", 2),
        "midi_current_track": ("midi_current_track", 2),
        "midi_last_event_ticks": ("midi_last_event_ticks", 4),
        "midi_playback_state": ("midi_playback_state", 2),
    },
    "full-views": {
        "spider_redraw_tile_left": ("spider_redraw_tile_left", 2),
        "balloon_left": ("balTileRect.left", 2),
        "SpidBalloonTicks": ("SpidBalloonTicks", 4),
        "WantSpiderBalloon": ("WantSpiderBalloon", 2),
    },
}


def original_case_fields(directory, steps, fields):
    symbols = json.loads((capture.ROOT / "layout/symbols.json").read_text())["data"]
    image = bind_image()
    # sample_timer.asm decrements DS:74A3. DrawBalloons at 0250:4C8F writes
    # its empty-composite sentinel to DS:8BAE (the left word of balTileRect).
    private = {"old_int08_remaining": 0x74a3, "balloon_left": 0x8bae}
    ranges = {}
    for name, (_, width) in fields.items():
        if name == "bios_midnight_flag":
            address = 0x470 # BDA 40:70 is absolute, outside the loaded game.
        elif name in private:
            address = image.dgroup + private[name]
        else:
            row = symbols[name]
            address = row["seg"] * 16 + row["off"]
        ranges[name] = address, width, name == "bios_midnight_flag"
    result = []
    for step in range(1, steps + 1):
        memory = (directory / "guest" / f"semantic-full.{step}.bin").read_bytes()
        base = image.load_base(memory)
        result.append({name: int.from_bytes(memory[(0 if absolute else base) + address:
                                                  (0 if absolute else base) + address + width], "little")
                       for name, (address, width, absolute) in ranges.items()})
    capture.write_json(directory / "case-fields.json", result)
    return result


def compare_case_fields(original, native):
    for step, (left, right) in enumerate(zip(original, native, strict=True), 1):
        if left != right:
            return {"status": "DIFFERS", "step": step,
                    "verification": describe(3, PROVENANCE),
                    "fields": {name: [left[name], right[name]] for name in left if left[name] != right[name]}}
    return {"status": "EQUAL", "observations_compared": len(original),
            "verification": describe(3, PROVENANCE, exact_scope=True, equal=True)}


def display_coverage(rows):
    return {
        "spider_composite_steps": [i for i, row in enumerate(rows, 1)
                                   if row["spider_redraw_tile_left"] != 500],
        "balloon_composite_steps": [i for i, row in enumerate(rows, 1) if row["balloon_left"] != 500],
        "spider_balloon_requested_steps": [i for i, row in enumerate(rows, 1) if row["WantSpiderBalloon"]],
    }


def coverage(path):
    rows = compare.sequence(path)
    modes, planes, paused = Counter(), Counter(), []
    clocks = []
    previous = None
    for row in rows:
        tick = row["tick"]
        modes[row["game"]["type"]] += 1
        planes[row["game"]["viewed_plane"]] += 1
        clock = row["clocks"]
        if row["options"]["paused"]:
            paused.append({"step": tick, "xy": [row["player"]["x"], row["player"]["y"]],
                           "moving": row["player"]["moving"], "outer": clock["outer_iteration"]})
        if 88 <= tick <= 97:
            clocks.append({"step": tick, "private": clock["software_tick"], "bios": clock["bios_tick"],
                           "outer": clock["outer_iteration"], "cat_deadline": row["creatures"]["cat"]["deadline"]})
        if previous is not None and clock["game_time"] <= previous:
            clocks.append({"step": tick, "game_time": clock["game_time"], "previous_game_time": previous,
                           "private": clock["software_tick"], "cat_deadline": row["creatures"]["cat"]["deadline"]})
        previous = clock["game_time"]
    return {"game_types": modes, "viewed_planes": planes, "paused_steps": paused, "clock_samples": clocks}


def run_case(out, name, args):
    recipe, options = CASES[name]
    sound_mode = options.get("sound_mode", 0)
    clock_case = options.get("clock_case")
    fields = CASE_FIELDS.get(name, {})
    native_fields = fields if name != "full-views" else {}
    saved_game = args.saved_game if name == "load-deadline" else None
    if name == "load-deadline" and saved_game is None:
        raise ValueError("load-deadline requires the same staged A.ANT in each runner")
    original = out / "dos"
    native = out / "native"
    report = {"case": name, "recipe_sha256": sha(recipe), "controlled_profile": options}
    if saved_game is not None:
        save = decode_save(saved_game.read_bytes())
        report["save"] = {"sha256": sha(saved_game), "game_time": save["clocks"]["game_time"],
                          "cat_deadline": save["creatures"]["cat"]["deadline"]}
    if args.lane != "native":
        report["original"] = record_dos(original, semantic=recipe, observer=args.dos_observer,
                                        sound_off=sound_mode == 0, host_seconds=args.host_seconds,
                                        saved_game=saved_game, clock_case=clock_case,
                                        full_every=1 if fields else 256)
        report["clock_stats"] = dos_clock_stats(original / "guest/semantic-clock.log.ideal", sound_mode)
        admissions = json.loads((original / "admission.json").read_text())
        report["dos_boundaries"] = admissions["boundaries"]
        report["dos_dispatch"] = admissions["dispatch"]
        report["dos_coverage"] = coverage(original / "snapshots.jsonl")
        if fields:
            dos_fields = original_case_fields(original, report["original"]["steps"], fields)
            if name == "full-views":
                display = display_coverage(dos_fields)
                if not all(display.values()) or not any(
                        row["event"] == "window_opened" and row["window"] == "yard"
                        for row in report["dos_boundaries"]):
                    raise ValueError("Full Game replay missed the spider, balloons, or yard")
                report["dos_coverage"].update(display)
    if args.lane != "dos":
        exe = build_observer(args.build, out)
        report["native_test_executable_sha256"] = sha(exe)
        report["native"] = record(args.build, exe, bind(args.build, exe, native_fields), native, recipe,
                                  saved_game=saved_game, extra_fields=native_fields, **options)
        report["native_coverage"] = coverage(native / "snapshots.jsonl")
    if args.lane is None:
        report["comparison"] = compare.compare(
            compare.sequence(original / "snapshots.jsonl"), compare.sequence(native / "snapshots.jsonl"),
            detail=16, inputs=PROVENANCE)
        if native_fields:
            samples = json.loads((native / "case-fields.json").read_text())
            report["case_field_comparison"] = compare_case_fields(dos_fields, samples)
    capture.write_json(out / "report.json", report)
    print(out / "report.json", report.get("comparison", {}).get("status", "RECORDED"), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dos-observer", type=Path, required=True)
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--saved-game", type=Path)
    parser.add_argument("--host-seconds", type=int, default=240)
    parser.add_argument("--lane", choices=("dos", "native"))
    args = parser.parse_args()
    capture.hidden_desktop.install()
    out = capture.run.observation_path(args.out)
    args.build = args.build.resolve()
    out.mkdir(parents=True)
    run_case(out, args.case, args)


if __name__ == "__main__":
    main()
