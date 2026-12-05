"""Level-3 scheduling cases with independently executed DOS and SDL3 inputs."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct

from verify import (HERE, RECIPE, bind, build_observer, capture, compare, dos_clock_stats,
                    record, sha)

from oracle.decode import bind_image, decode_save
from oracle.checkpoint import far_address, far_subtract
from oracle.events import WINDOWS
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
        "window_order": ("clip_window_z_order", 64),
        "MapPlane": ("MapPlane", 2),
        "yard_clip_pixels": ("scheduling_yard_clip_pixels", 4),
    },
}
DOS_FULL_VIEW_FIELDS = {"balloon_left": ("balTileRect.left", 2),
                        "WantSpiderBalloon": ("WantSpiderBalloon", 2)}


def original_yard_clip(memory, dgroup, handles):
    handle = handles + (WINDOWS["yard"] >> 8) * 4
    index, segment = struct.unpack_from("<HH", memory, handle)
    if not (index or segment):
        return 0
    if segment == 0xF0F:
        # Same original master-table binding as oracle.checkpoint.heap_fields.
        table_end = memory[dgroup + 0x2f46:dgroup + 0x2f4a]
        master = far_subtract(table_end, 4 * (index + 1))
    else:
        master = far_address(memory[handle:handle + 4])
    start = far_address(memory[master:master + 4])
    area = 0
    for i in range(256):
        left, top, right, bottom = struct.unpack_from("<hhhh", memory, start + i * 8)
        if top == -32768:
            return area
        if not (left < right and top < bottom):
            raise ValueError("Invalid DOS Yard clip rectangle")
        area += (right - left) * (bottom - top)
    raise ValueError("Missing DOS Yard clip terminator")


def original_case_fields(directory, steps, fields):
    symbols = json.loads((capture.ROOT / "layout/symbols.json").read_text())["data"]
    image = bind_image()
    # sample_timer.asm decrements DS:74A3. DrawBalloons at 0250:4C8F writes
    # its empty-composite sentinel to DS:8BAE (the left word of balTileRect).
    private = {"old_int08_remaining": 0x74a3, "balloon_left": 0x8bae}
    ranges = {}
    for name, (_, width) in fields.items():
        if name == "yard_clip_pixels":
            continue
        if name == "bios_midnight_flag":
            address = 0x470 # BDA 40:70 is absolute, outside the loaded game.
        elif name in private:
            address = image.dgroup + private[name]
        else:
            row = symbols[fields[name][0]]
            address = row["seg"] * 16 + row["off"]
        ranges[name] = address, width, name == "bios_midnight_flag"
    result = []
    for step in range(1, steps + 1):
        memory = (directory / "guest" / f"semantic-full.{step}.bin").read_bytes()
        base = image.load_base(memory)
        result.append({name: int.from_bytes(memory[(0 if absolute else base) + address:
                                                  (0 if absolute else base) + address + width], "little")
                       for name, (address, width, absolute) in ranges.items()})
        if "yard_clip_pixels" in fields:
            handles = image.binding.addresses["clip_window_list_handles"]
            result[-1]["yard_clip_pixels"] = original_yard_clip(memory, base + image.dgroup, base + handles)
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
    result = []
    for row in rows:
        windows = []
        data = row["window_order"].to_bytes(64, "little")
        for (window,) in struct.iter_unpack("<H", data):
            if window == 0x8000:
                break
            windows.append(window)
        result.append({"yard_open": WINDOWS["yard"] in windows,
                       "yard_clip_pixels": row["yard_clip_pixels"],
                       "spider_composite": (bool(windows) and windows[0] == WINDOWS["edit"] and row["MapPlane"] == 1
                                            and row["spider_redraw_tile_left"] != 500)})
    return result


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
    native_fields = fields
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
            dos_fields = original_case_fields(original, report["original"]["steps"],
                                                fields | (DOS_FULL_VIEW_FIELDS if name == "full-views" else {}))
            if name == "full-views":
                extra = {
                    "balloon_composite_steps": sum(row["balloon_left"] != 500 for row in dos_fields),
                    "spider_balloon_requested_steps": sum(bool(row["WantSpiderBalloon"]) for row in dos_fields),
                }
                if not all(extra.values()):
                    raise ValueError("Full Game replay missed an active or requested balloon")
                report["dos_coverage"].update(extra)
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
            if name == "full-views":
                dos_fields, samples = display_coverage(dos_fields), display_coverage(samples)
                for lane, rows in (("dos", dos_fields), ("native", samples)):
                    overlap = [step for step, row in enumerate(rows, 1) if all(row.values())]
                    report[f"{lane}_coverage"]["yard_and_spider_steps"] = overlap
            report["case_field_comparison"] = compare_case_fields(dos_fields, samples)
    capture.write_json(out / "report.json", report)
    if name == "full-views" and args.lane is None:
        if not all(report[f"{lane}_coverage"]["yard_and_spider_steps"] for lane in ("dos", "native")):
            raise ValueError("Full Game replay missed simultaneous visible Yard and surface spider composite")
        if any(report[key]["status"] != "EQUAL" for key in ("comparison", "case_field_comparison")):
            raise ValueError("Full Game replay differs. See report.json for the first divergence")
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
