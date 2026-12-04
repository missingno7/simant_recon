"""Summarize directed DOS captures and enumerate the cat's controlled S inputs."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def next_s(state):
    return ((state << 1) & 0xFFFF) ^ (0x1BF5 if state & 0x8000 else 0)


def cat_control():
    """Enumerate every nonzero pre-meow state with sit/dog prerequisites held true."""
    outcomes = {"yard": Counter(), "elsewhere": Counter()}
    for seed in range(1, 0x10000):
        first = next_s(seed)
        if first & 63:
            outcomes["yard"]["sit" if next_s(first) & 15 == 0 else "chase"] += 1
        else:
            outcomes["yard"]["return_before_sit_or_chase"] += 1
        outcomes["elsewhere"]["sit" if first & 15 == 0 else "chase"] += 1
    return {"pre_gate_states": 65535, "outcomes": outcomes}


def projection(path):
    with (path / "snapshots.jsonl").open(encoding="utf-8") as file:
        for line in file:
            row = json.loads(line)
            yield {
                "tick": row["tick"],
                "game": row["game"],
                "rng": row["rng"],
                "cat": row["creatures"]["cat"],
                "bird": row["creatures"]["bird"],
                "bark_deadline": row["creatures"]["dog"]["bark_deadline"],
                "swarm": row["yard"]["swarm"],
                "weather": [row["yard"]["rain_on"], row["yard"]["rain_count"]],
                "software_tick": row["clocks"]["software_tick"],
                "player": row["player"],
                "score": row["score"]["overall"],
            }


def zero_roll(draw):
    return next_s(draw["simulation_lfsr_before"]) & 63 == 0


def summarize(run, start, end):
    receipt = read(run / "receipt.json")
    rows = list(projection(run))
    trace = read(run / "rng.json")
    if len(rows) != receipt["steps"] or end > len(rows):
        raise ValueError(f"{run}: incomplete observation window")
    draws = [d for d in trace["attributed_draws"] if start - 1 <= d["step"] < end]
    counts = Counter(d["site"] for d in draws)
    if counts["DrawRain"] % 28:
        raise ValueError(f"{run}: selected interval cuts through a rain draw")
    meows = [d for d in draws if d["site"] == "SimCat.SRand64"]
    keys = ("cat", "bird")
    state_steps = {name: Counter() for name in keys}
    transitions = {name: Counter() for name in keys}
    gate_steps = elapsed_ticks = cat_spawn_polls = bark_deadline_updates = 0
    for a, b in zip(rows[start - 2:end - 1], rows[start - 1:end], strict=True):
        elapsed_ticks += b["software_tick"] - a["software_tick"]
        gate_steps += b["game"]["map_mode"] == 0 and b["game"]["yard_mode"] < 2
        for name in keys:
            old, new = a[name]["active"], b[name]["active"]
            state_steps[name][str(new)] += 1
            if old != new:
                transitions[name][f"{old}->{new}"] += 1
        if a["cat"]["active"] == 0 and a["cat"]["deadline"] != b["cat"]["deadline"]:
            cat_spawn_polls += 1
        if a["bark_deadline"] != b["bark_deadline"]:
            bark_deadline_updates += 1
    rates = []
    for lo in range(start, end + 1, 100):
        hi = min(end, lo + 99)
        this_block = [d for d in draws if lo - 1 <= d["step"] < hi]
        rates.append({"steps": [lo, hi], "draws": Counter(d["site"] for d in this_block),
                      "meow_returns": sum(zero_roll(d) for d in this_block if d["site"] == "SimCat.SRand64"),
                      "cat_appearances": sum(a["cat"]["active"] == 0 and b["cat"]["active"] == 1
                                             for a, b in zip(rows[lo - 2:hi - 1], rows[lo - 1:hi], strict=True))})
    admission = read(run / "admission.json")
    return {
        "capture_steps": receipt["steps"],
        "capture_sha256": receipt["event_trace_sha256"],
        "snapshot_sha256": receipt["snapshots_sha256"],
        "full_projection_checks": [r["step"] for r in receipt["full_projection_controls"]],
        "cohort": [start, end],
        "gate_steps_at_boundary": gate_steps,
        "elapsed_software_ticks": elapsed_ticks,
        "counts": counts,
        "cat_spawn_polls_by_deadline_change": cat_spawn_polls,
        "bark_deadline_updates": bark_deadline_updates,
        "cat_meow_returns": sum(map(zero_roll, meows)),
        "rain_draw_invocations": counts["DrawRain"] // 28,
        "post_step_states": state_steps,
        "transitions": transitions,
        "blocks": rates,
        "yard_window_events": [b for b in admission["boundaries"] if b.get("window") == "yard"],
    }


def first_differences(a, b):
    result = {}
    for left, right in zip(projection(a), projection(b), strict=True):
        for key in ("rng", "cat", "bird", "bark_deadline", "swarm", "weather", "player", "software_tick"):
            if key not in result and left[key] != right[key]:
                result[key] = {"tick": left["tick"]}
                if key != "swarm":
                    result[key].update(control=left[key], treatment=right[key])
    return result


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def score(run):
    rows = list(projection(run))
    return {
        "snapshot_sha256": read(run / "receipt.json")["snapshots_sha256"],
        "steps": len(rows),
        "changes": [{"step": b["tick"], "before": a["score"], "after": b["score"]}
                    for a, b in zip(rows, rows[1:]) if a["score"] != b["score"]],
        "final": rows[-1]["score"],
    }


def speech(run):
    from oracle import decode

    image = decode.bind_image()
    sizes = {"BoyMessOn": 2, "BoyMsgCnt": 4, "BoyMsgOffset": 2, "BoyFrame": 2,
             "BoyHere": 2, "MapMode": 2, "GamePaused": 2}
    receipt = read(run / "receipt.json")
    changes = []
    previous_flag = None
    armed_steps = 0
    for step in range(36, receipt["steps"] + 1):
        memory = (run / "guest" / f"semantic-full.{step}.bin").read_bytes()
        base = image.load_base(memory)
        values = {name: int.from_bytes(decode.read(memory, base + image.binding.addresses[name],
                                                  size, name), "little", signed=True)
                  for name, size in sizes.items()}
        flag = values["BoyMessOn"]
        if flag != previous_flag:
            changes.append({"step": step, **values})
            previous_flag = flag
        if step >= 39 and flag:
            armed_steps += 1
    return {"changes_after_load": changes, "armed_steps_39_through_48": armed_steps,
            "capture_sha256": receipt["event_trace_sha256"],
            "full_checkpoints": len(receipt["full_projection_controls"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    work = args.work
    out = {"schema": "simant-presentation-measurements-v1", "cat-control": cat_control()}
    for name, lanes, window, fixture in (
        ("yard", ("closed", "open"), (61, 650), "fixture"),
        ("spider", ("hidden", "visible"), (47, 74), "spider-fixture"),
    ):
        a, b = (work / f"{name}-{lane}" for lane in lanes)
        out[name] = {
            "fixture_sha256": file_hash(work / fixture / "A.ANT"),
            "control": summarize(a, *window),
            "treatment": summarize(b, *window),
            "first_differences": first_differences(a, b),
        }
    out["score"] = {"control": score(work / "score-control"), "treatment": score(work / "score-probe")}
    out["speech"] = {"fixture_sha256": file_hash(work / "speech-fixture/A.ANT"),
                     "control": speech(work / "speech-closed"), "treatment": speech(work / "speech-open")}
    balloons = read(work / "balloons" / "receipt.json")
    out["balloons"] = {"steps": balloons["steps"], "counts": balloons["attributed_rng_draws"],
                       "snapshot_sha256": balloons["snapshots_sha256"]}
    args.out.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
