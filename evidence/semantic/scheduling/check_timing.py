"""Offline checks for the PC clock comparison. No game files or captures needed."""

import argparse
from functools import lru_cache
import json
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PAGE = ROOT / "docs/cross-version-timing.md"


def require(condition, context):
    if not condition:
        raise ValueError(f"Timing evidence mismatch in {context}")


@lru_cache(None)
def source_lines(path):
    return path.read_text(encoding="utf-8").splitlines()


def excerpt(ref, root, targets):
    match = re.fullmatch(r"(src/[\w./-]+):(\d+)-(\d+)::(\w+)", ref)
    require(match, ref)
    path, first, last, symbol = match.groups()
    start, stop = int(first) - 1, int(last)
    require(0 <= start < stop, ref)
    if root is None:
        return ""
    if targets is not None:
        # The file-local save table has no standalone recovery target.
        key = "LoadGame" if symbol == "save_record_table" else symbol
        require((key.lower(), path) in targets, ref)
    lines = source_lines(root / path)
    require(stop <= len(lines), ref)
    # Check that the range starts in the cited function, table or ASM procedure.
    for line in reversed(lines[:start + 1]):
        if line.startswith("}"):
            raise ValueError(f"Outside the cited function in {ref}")
        if not line[:1].isspace() and re.search(rf"\b_?{symbol}\s*(?:\(|\[|proc\b)", line):
            break
    else:
        raise ValueError(f"Missing symbol in {ref}")
    return "\n".join(lines[start:stop])


def check_deadlines(rows, sources, passes):
    for key, clock, field in (("bird", passes, "strict_after_P"),
                              ("cat", "MacTickCount()", "strict_after_M")):
        text = sources[key]
        name = key.title() + "Delay"
        require(f"{clock} > {name}" in text, key)
        offsets = rows[key][field]
        for event in ("retry", "departure"):
            require(f"{name} = {clock} + {offsets[event]}L" in text, key)
    require("++Cycle > 0x1000" in sources["step"], "Cycle wrap")
    require("++TutorCnt > TUTOR_COUNTER_LAST" in sources["tutorial"], "TutorCnt wrap")
    require("while (MacTickCount() <= t)" in sources["combat"], "fight wait")
    require("TickCount() + 300" in sources["birth"] and
            "MacTickCount() + 10" in sources["birth"], "birth wait units")
    require("DialogWaitInit(10)" in sources["payoff"] and
            "MacTickCount() + 0x258L" in sources["payoff"], "payoff limits")
    load = sources["load"]
    require((load.index("PauseGame(") < load.index("DoLoadInitializations();"))
            == (passes == "main_iteration_count"), "load pause order")


def check(win_root=None):
    clocks = json.loads((HERE / "clocks.json").read_text(encoding="utf-8"))
    comparison = clocks["cross_edition"]
    rows = comparison["records"]
    page = PAGE.read_text(encoding="utf-8")
    groups = re.findall(r"\((`[a-z-]+`(?:,\s*`[a-z-]+`)*)\)", page)
    keys = {key for group in groups for key in re.findall(r"`([a-z-]+)`", group)}
    require(keys == rows.keys(), f"documented records {keys ^ rows.keys()}")
    for revision in comparison["revisions"].values():
        require(revision[:8] in page, "inspected revisions")
    targets = None
    if win_root:
        recovery = json.loads((win_root / "src/recovery.json").read_text(encoding="utf-8"))
        targets = {(k.strip("_").lower(), t.get("source")) for k, t in recovery["targets"].items()}
    for edition, root in (("dos", ROOT), ("win16", win_root)):
        sources = {}
        for key, row in rows.items():
            require(row["group"] in clocks["groups"] and row["shared"], key)
            refs = row["sources"][edition]
            require(refs and len(refs) == len(set(refs)), key)
            sources[key] = "\n".join(excerpt(ref, root, targets if edition == "win16" else None)
                                     for ref in refs)
        if root:
            check_deadlines(rows, sources, "main_iteration_count" if edition == "dos" else "gameCycles")
    pacing = rows["pacing"]
    profile = json.loads((HERE / "profile.json").read_text(encoding="utf-8"))
    speeds = profile["speeds"]
    require(pacing["speed_order"] == [s["name"].title() for s in speeds], "speed order")
    require(pacing["dos_offset_M"] == [s["delay_mac_ticks"] for s in speeds], "DOS pacing")
    require(pacing["dos_redraw_divisor"] == [s["redraw_period_passes"] for s in speeds], "DOS redraw")
    logical = json.loads((HERE / "profile-v2.json").read_text(encoding="utf-8"))
    require(pacing["dos_offset_M"] == logical["time"]["offsets"], "logical-v2 pacing")
    for label, field in (("DOS,", "dos_offset_M"), ("Win16,", "win16_credits")):
        line, = [line for line in page.splitlines() if line.startswith("| " + label)]
        require([int(cell.split()[0].replace("−", "-")) for cell in line.split("|")[2:6]]
                == pacing[field], label)
    if win_root:
        values = ", ".join(map(str, pacing["win16_credits"]))
        require(f"SpeedDelayVals[4] = {{ {values} }}" in sources["pacing"], "Win16 pacing")
        for interval in pacing["win16_timer_ms"].values():
            require(f"SetTimer(rootWnd, 0, {interval:#x}," in sources["pacing"], "Win16 interval")
        for speed, period in enumerate(pacing["win16_redraw_divisor"]):
            gate = f"GameSpeed == {speed}"
            if period > 1:
                gate += f" && !(UDcntr & {period - 1})"
            require(gate in sources["pacing"], "Win16 redraw")
    # At least one three-unit pump on each admitted redraw. Strict > excludes equality.
    for offset in pacing["dos_offset_M"][:3]:
        increment = 3 * max(1, (offset + 2) // 3)
        first = rows["cat"]["strict_after_M"]["retry"] // increment + 1
        require(f"{first} passes" in page or f"takes {first}." in page, "cat retry arithmetic")
    return len(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--win-root", type=Path, help="Also check the inspected Win16 sources")
    args = parser.parse_args()
    count = check(args.win_root)
    scope = "DOS and Win16 sources" if args.win_root else "DOS sources only"
    print(f"Timing: {count} static records checked ({scope}), no runtime comparison")
