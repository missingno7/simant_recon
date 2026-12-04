"""Summarize bounded semantic captures without changing the strict comparator."""
from collections import Counter
import json
from pathlib import Path

from . import compare
from .verification import INPUTS, describe as verification


def rng_delta(reference, candidate, *, inputs=()):
    """Report observed draw counts and the first differing paired RNG state."""
    def trace(path):
        return json.loads((path / "rng.json").read_text())

    a, b = trace(reference), trace(candidate)
    counts = [dict(Counter(row["site"] for row in trace["attributed_draws"])) for trace in (a, b)]
    first = None
    for x, y in zip(a["steps"], b["steps"]):
        keys = ("simulation_lfsr", "runtime_lcg")
        if any(x[key] != y[key] for key in keys):
            first = {"step": x["tick"], "reference": {key: x[key] for key in keys},
                     "candidate": {key: y[key] for key in keys}}
            break
    return {"verification": verification(3, inputs),
            "reference_steps": len(a["steps"]), "candidate_steps": len(b["steps"]),
            "reference_draws": counts[0], "candidate_draws": counts[1], "first_rng_difference": first}


def caste_path(path):
    """Count carrier opportunities and target castes across ordinary-play frames."""
    carriers = Counter()
    produced = Counter()
    candidates = []
    steps = 0
    for frame in compare.observations(compare.sequence(path)):
        if frame["phase"] != "after_step":
            raise ValueError("Caste reach requires a per-step replay")
        steps += 1
        for plane, slots in frame["ants"].items():
            for slot, ant in enumerate(slots):
                if ant is None:
                    continue
                caste = ant["caste"]
                if caste == 1:
                    carriers[plane] += 1
                    scratch = ant["scratch"]["value"]
                    if plane == "surface" and ant["colony"] == "black" and scratch >> 3 in (10, 11, 15):
                        candidates.append({"step": frame["tick"], "slot": slot, "x": ant["x"],
                                           "y": ant["y"], "mode": ant["mode"], "scratch": scratch})
                elif caste in (10, 11, 15):
                    produced[caste] += 1
    return {"steps": steps, "carrier_slot_observations": dict(carriers),
            "surface_candidates": candidates, "target_caste_observations": dict(produced)}


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    summ = subs.add_parser("caste-path")
    summ.add_argument("snapshots", type=Path)
    rng = subs.add_parser("rng-delta")
    rng.add_argument("reference", type=Path)
    rng.add_argument("candidate", type=Path)
    rng.add_argument("--inputs", choices=INPUTS, action="append", required=True)
    args = parser.parse_args()
    result = (caste_path(args.snapshots) if args.action == "caste-path"
              else rng_delta(args.reference, args.candidate, inputs=args.inputs))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
