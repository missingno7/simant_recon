"""Summarize independent gameplay runs and compare their empirical distributions."""
import argparse
from collections import Counter
from itertools import product
import hashlib
import json
import math
from pathlib import Path
import random

from .compare import observations, sequence
from .verification import CONTROLLED, INPUTS, REPLAYED, describe as verification

SCHEMA = "simant-statistical-sample-v1"
# Practical margins in the units below. The scenario fixes the observation
# horizon and game type. Review these margins before interpreting a new scenario.
MARGINS = {"black_population_growth": 2.0, "red_population_growth": 2.0,
           "forage_occupancy": 0.10, "net_food_gain": 2.0, "black_fight_losses": 1.0,
           "red_fight_losses": 1.0, "cat_appearances": 0.5, "bird_appearances": 0.5}


def metrics(rows, *, start_step=1):
    occupancy = Counter()
    appearances = Counter()
    net_food_gain = 0
    first = prior = None
    for row in observations(rows):
        if row["phase"] != "after_step":
            raise ValueError("Statistics require after-step observations")
        if row["tick"] < start_step:
            continue
        if first is None:
            first = row
        for slots in row["ants"].values():
            occupancy.update(ant["mode"] for ant in slots if ant is not None)
        if prior is not None:
            if row["clocks"]["game_time"] != prior["clocks"]["game_time"] + 1:
                raise ValueError("Statistics need a continuous game-time window without resets")
            for creature in ("cat", "bird"):
                if not prior["creatures"][creature]["active"] and row["creatures"][creature]["active"]:
                    appearances[creature] += 1
            for colony in ("black", "red"):
                net_food_gain += max(0, row["colonies"][colony]["food"] - prior["colonies"][colony]["food"])
        prior = row
    if first is None or prior["tick"] < start_step + 1:
        raise ValueError("Statistics require at least two observations per run")
    values = {"forage_occupancy": occupancy[2] / max(1, sum(occupancy.values())),
              "net_food_gain": net_food_gain}
    for colony in ("black", "red"):
        values[colony + "_population_growth"] = (prior["colonies"][colony]["population"]
                                                   - first["colonies"][colony]["population"])
        deaths = prior["score"][colony]["ants_killed"] - first["score"][colony]["ants_killed"]
        if deaths < 0:
            raise ValueError("Fight counter reset or wrap in statistical window")
        values[colony + "_fight_losses"] = deaths
    values.update({creature + "_appearances": appearances[creature] for creature in ("cat", "bird")})
    return prior["tick"], values


def summarize(paths, *, start_step=1):
    if start_step < 1:
        raise ValueError("The first measured step must be positive")
    rows = []
    histories = set()
    recipe = None
    for path in paths:
        receipt = json.loads((path / "receipt.json").read_text())
        stream = path / "snapshots.jsonl"
        hasher = hashlib.sha256()
        with stream.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                hasher.update(chunk)
        if hasher.hexdigest() != receipt["snapshots_sha256"]:
            raise ValueError(f"{path}: snapshot receipt differs")
        identity = (receipt["command_stream_sha256"], receipt["clock_contract"], receipt["steps"],
                    receipt.get("staged_save_sha256"))
        if receipt["initial_draw_states"] is None:
            raise ValueError(f"{path}: a seeded capture is required")
        seeds = tuple(receipt["initial_draw_states"])
        if (recipe is not None and recipe != identity) or seeds in histories:
            raise ValueError(f"{path}: mixed scenario or repeated seeded run")
        recipe = identity
        histories.add(seeds)
        steps, values = metrics(sequence(stream), start_step=start_step)
        if steps != identity[2]:
            raise ValueError(f"{path}: incomplete snapshot window")
        rows.append({"seed": list(seeds), "metrics": values,
                     "snapshot_sha256": receipt["snapshots_sha256"],
                     "guest_wall_seconds": receipt["guest_wall_seconds"]})
    if not rows:
        raise ValueError("No captures supplied")
    return {"schema": SCHEMA, "command_sha256": recipe[0], "clock": recipe[1],
            "steps": recipe[2], "start_step": start_step, "staged_save_sha256": recipe[3], "runs": rows}


def wasserstein(left, right):
    """Integral of the absolute difference between the two empirical CDFs."""
    changes = Counter()
    for value in left:
        changes[value] += 1 / len(left)
    for value in right:
        changes[value] -= 1 / len(right)
    previous = min(changes)
    distance = cdf = 0.0
    for value in sorted(changes):
        distance += (value - previous) * abs(cdf)
        cdf += changes[value]
        previous = value
    return distance


def holm(pvalues):
    adjusted = {}
    high = 0.0
    ordered = sorted(pvalues, key=pvalues.get)
    for i, key in enumerate(ordered):
        high = max(high, min(1.0, (len(ordered) - i) * pvalues[key]))
        adjusted[key] = high
    return adjusted


def compare(reference, candidate, *, trials=1999, alpha=0.05, min_runs=8, inputs=(CONTROLLED,)):
    inputs = tuple(inputs)
    for key in ("schema", "command_sha256", "clock", "steps", "start_step", "staged_save_sha256"):
        if reference.get(key) != candidate.get(key):
            raise ValueError(f"Different statistical experiment {key}")
    if reference["schema"] != SCHEMA or trials < 1 or not 0 < alpha < 1:
        raise ValueError("Unsupported statistical comparison")
    left, right = [{tuple(r["seed"]): r["metrics"] for r in sample["runs"]}
                   for sample in (reference, candidate)]
    if len(left) != len(reference["runs"]) or len(right) != len(candidate["runs"]):
        raise ValueError("Repeated run identity")
    paired = left.keys() == right.keys()
    if not paired and left.keys() & right.keys():
        raise ValueError("Supply the same seed set or two disjoint seed sets")
    exact = paired and len(left) <= 12
    reports = {}
    for key, margin in MARGINS.items():
        a = [left[seed][key] for seed in sorted(left)]
        b = [right[seed][key] for seed in sorted(right)]
        if not a or not b or not all(type(v) in (int, float) and math.isfinite(v) for v in a + b):
            raise ValueError(f"{key}: require finite run values")
        statistic = wasserstein(a, b)
        rng = random.Random(20261204)
        exceed = 0
        if exact:
            swaps = product((False, True), repeat=len(a))
        else:
            swaps = (tuple(rng.getrandbits(1) for _ in a) if paired else () for _ in range(trials))
        for swap in swaps:
            if paired:
                sides = ((y, x) if change else (x, y) for x, y, change in zip(a, b, swap))
                perm_left, perm_right = zip(*sides)
            else:
                combined = a + b
                rng.shuffle(combined)
                perm_left, perm_right = combined[:len(a)], combined[len(a):]
            exceed += wasserstein(perm_left, perm_right) + 1e-12 >= statistic
        p_value = exceed / (2 ** len(a)) if exact else (exceed + 1) / (trials + 1)
        reports[key] = {"distance": statistic, "margin": margin, "p_value": p_value,
                        "original_range": [min(a), max(a)], "candidate_range": [min(b), max(b)]}
    adjusted = holm({key: row["p_value"] for key, row in reports.items()})
    for key, row in reports.items():
        row["holm_p_value"] = adjusted[key]
        row["within_sample_margin"] = row["distance"] <= row["margin"]
        row["detected_difference"] = adjusted[key] <= alpha
    enough = min(len(left), len(right)) >= min_runs
    passed = all(row["within_sample_margin"] and not row["detected_difference"] for row in reports.values())
    status = "INSUFFICIENT_RUNS" if not enough else "PASS" if passed else "FAIL"
    if REPLAYED in inputs and status == "PASS":
        status = "REPLAY_MATCH"
    return {"status": status, "verification": verification(5, inputs),
            "paired": paired, "alpha": alpha, "permutation": "exact" if exact else "monte-carlo",
            "assignments": 2 ** len(left) if exact else trials, "metrics": reports}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    summarize_parser = commands.add_parser("summarize")
    summarize_parser.add_argument("captures", nargs="+", type=Path)
    summarize_parser.add_argument("--start-step", type=int, default=1,
                                  help="First step in the measurement window, after any fixture load")
    compare_parser = commands.add_parser("compare")
    compare_parser.add_argument("reference", type=Path)
    compare_parser.add_argument("candidate", type=Path)
    compare_parser.add_argument("--inputs", choices=INPUTS, action="append", required=True)
    args = parser.parse_args()
    if args.action == "summarize":
        result = summarize(args.captures, start_step=args.start_step)
    else:
        result = compare(*(json.loads(path.read_text()) for path in (args.reference, args.candidate)),
                         inputs=args.inputs)
    print(json.dumps(result, indent=2))
    return int(result.get("status", "PASS") != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
