"""Consistency and optional raw-receipt checks for the ordinary-play sample."""
import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def require(condition, message):
    if not condition:
        raise ValueError("Ordinary presentation incidence: " + message)


def check(doc, families, raw_root=None):
    require(doc["schema"] == "simant-ordinary-presentation-incidence-v1", "unknown schema")
    require(set(doc["event_units"]) == set(doc["rates"]) == families, "effect coverage differs")
    require(doc["clock"] == "ideal-v1" and doc["observer_extension_regenerated_equal"], "observer scope differs")
    for path, digest in doc["measurement_sources"].items():
        require(hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest, f"measurement source changed: {path}")
    runs = doc["runs"]
    require(bool(runs), "empty cohort")
    identities = [(r["profile"], tuple(r["seed"]), r["sound_off"]) for r in runs]
    require(len(set(identities)) == len(runs), "duplicate exposure")
    require(all(set(r["events"]) == families and r["steps"] > 0 for r in runs), "run coverage differs")
    require(all(all(isinstance(n, int) and n >= 0 for n in r["events"].values()) for r in runs), "invalid count")
    require(all(len(s) == 64 and set(s) <= set("0123456789abcdef") for r in runs for s in r["sha256"].values()), "invalid raw hash")
    seeds = {tuple(r["seed"]) for r in runs}

    def counts(rows, key):
        return (sum(r["events"][key] for r in rows), sum(r["steps"] for r in rows),
                [sum(r["direct_rng"].get(key, [0, 0])[i] for r in rows) for i in (0, 1)])

    def rate(row, rows, key):
        events, steps, draws = counts(rows, key)
        require(row["events"] == events and row["direct_rng"] == dict(zip(("S", "R"), draws)), f"count drift: {key}")
        require(abs(row["per_1000_steps"] - 1000 * events / steps) < 0.000001, f"rate drift: {key}")
        lo, hi = row["seed_cluster_bootstrap_95"]
        require(0 <= lo <= hi and all(math.isfinite(x) for x in (lo, hi)), f"interval drift: {key}")

    for key, row in doc["rates"].items():
        rate(row, runs, key)
        require(row["steps"] == sum(r["steps"] for r in runs), f"denominator drift: {key}")
        for i, stream in enumerate(("S", "R")):
            total = sum(r["rng"][stream] for r in runs)
            value = row["direct_rng"][stream] / total if total else 0
            require(math.isclose(row["draw_fraction"][stream], value, abs_tol=1e-12), f"draw share drift: {key}/{stream}")
            require(0 <= row["draw_fraction"][stream] <= 1, f"invalid draw share: {key}/{stream}")
        total = sum(sum(r["rng"].values()) for r in runs)
        require(math.isclose(row["fraction_of_all_draws"], sum(row["direct_rng"].values()) / total, abs_tol=1e-12), f"combined draw share drift: {key}")
        require(row["changed_calls"] == sum(r["changed_calls"].get(key, 0) for r in runs), f"mutation count drift: {key}")
        require(math.isclose(row["changed_calls_per_1000_steps"], 1000 * row["changed_calls"] / row["steps"], abs_tol=1e-12), f"mutation rate drift: {key}")
        lo, hi = row["changed_call_rate_bootstrap_95"]
        require(0 <= lo <= hi and math.isfinite(hi), f"mutation interval drift: {key}")
        require(row["complete_watched_call_rng"] == {stream: sum(r["containing_call_rng"].get(key, [0, 0])[i] for r in runs) for i, stream in enumerate(("S", "R"))}, f"containing-call draw drift: {key}")
        require(row["runs_with_event"] == sum(r["events"][key] > 0 for r in runs), f"run count drift: {key}")
        require(row["seed_clusters_with_event"] == sum(any(r["events"][key] for r in runs if tuple(r["seed"]) == seed) for seed in seeds), f"seed count drift: {key}")
        if not row["events"]:
            bound = row["zero_event_bounds"]
            require(bound["independent_seed_clusters"] == len(seeds), f"zero-count sample drift: {key}")
            require(math.isclose(bound["any_event_in_this_policy_mix_one_sided_95_upper"], 1 - .05 ** (1 / len(seeds))), f"zero-run bound drift: {key}")
            require(math.isclose(bound["homogeneous_poisson_only_per_1000_steps_one_sided_95_upper"], -1000 * math.log(.05) / row["steps"]), f"Poisson-only bound drift: {key}")
    for key, row in doc["rule_outcome_rates"].items():
        count = sum(r["details"].get(row["family"], {}).get(row["detail"], 0) for r in runs)
        require(row["count"] == count and row["steps"] == sum(r["steps"] for r in runs), f"conditional outcome drift: {key}")
        require(math.isclose(row["per_1000_steps"], 1000 * count / row["steps"], abs_tol=1e-12), f"conditional outcome rate drift: {key}")
    by_directory = {r["directory"]: r for r in runs}
    for repeat in doc["control_endpoint_repeat_checks"]:
        run = by_directory[repeat["repeat_directory"]]
        require(run["input_endpoint_pairs"] > 0 and repeat["steps"] == run["steps"] + 1, "endpoint repeat coverage differs")
        require(repeat["span_sha256"] == run["sha256"]["guest/semantic-spans.bin"], "endpoint repeat span digest differs")
    for kind in ("profiles", "sound"):
        for key, group in doc[kind].items():
            selected = [r for r in runs if r["profile"] == key] if kind == "profiles" else [r for r in runs if r["sound_off"] == (key == "0")]
            require(group["runs"] == len(selected) and group["steps"] == sum(r["steps"] for r in selected), f"group exposure drift: {kind}/{key}")
            require(group["rng"] == {s: sum(r["rng"][s] for r in selected) for s in ("S", "R")}, f"group draw drift: {kind}/{key}")
            require(set(group["rates"]) == families, f"group coverage drift: {kind}/{key}")
            for family, row in group["rates"].items():
                rate(row, selected, family)
    for run in runs:
        for key, row in run["retention"].items():
            require(row["observed_1"] <= run["changed_calls"][key] and row["observed_5"] <= run["changed_calls"][key], f"retention denominator drift: {key}")
            require(0 <= row["retained_same_field_at_1_and_5"] <= min(row["retained_1"], row["retained_5"]), f"retention intersection drift: {key}")
    if raw_root is not None:
        import sys
        sys.path.insert(0, str(ROOT))
        from evidence.semantic.presentation.incidence_summary import compact_run, run_summary
        for run in runs:
            relative = Path(run["directory"].replace("\\", "/"))
            directory = raw_root / relative
            if not directory.is_dir():
                directory = raw_root / relative.name
            actual = compact_run(run_summary(directory.resolve()))
            # A local copy of the receipt tree can have a different root name.
            actual["directory"] = run["directory"]
            require(actual == run, f"raw observations differ: {directory.name}")
    print(f"Verified ordinary incidence: {len(runs)} captures, {len(seeds)} seed clusters, {sum(r['steps'] for r in runs)} step intervals.")
