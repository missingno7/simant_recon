"""Capture the logical-v2 handoff on DOS, repeat on DOS, and check the canonical build."""
import argparse
import contextlib
import json
from pathlib import Path
import shutil

from . import capture, compare, logical_hits, logical_v2, semantic
from .verification import CONTROLLED, INDEPENDENT, describe

CASES = Path(__file__).parent / "scenarios/logical-v2"
HANDOFF = capture.ROOT / "build/current/handoff/scenarios-v2"
EXPECTED = capture.ROOT / "evidence/semantic/scheduling/logical-results.json"


def check_difference(out):
    """Keep the first field even if the differing lane failed an invariant."""
    candidate = out / "snapshots.jsonl"
    if out.name == "original" or not candidate.is_file():
        return
    result = compare.compare(compare.sequence(out.parent / "original/snapshots.jsonl"),
                             compare.sequence(candidate), inputs=(INDEPENDENT, CONTROLLED))
    if result["first_difference"]:
        capture.write_json(out.parent / f"{out.name}-difference.json", result)
        raise ValueError(f"{out.parent.name} {out.name} first difference {result['first_difference']}")


def run_case(scenario, observer, report, work, destination, cited_sites):
    case = scenario.stem
    records = {}
    for lane, build in (("original", None), ("repeat", None), ("canonical", report)):
        out = work / case / lane
        print(f"{case} {lane}", flush=True)
        out.parent.mkdir(parents=True, exist_ok=True)
        with (out.parent / (lane + ".log")).open("w") as log, contextlib.redirect_stdout(log):
            try:
                receipt = semantic.record(out, semantic=scenario, observer=observer,
                                          build_report=build, sound_off=True, logical=True, cited_sites=cited_sites)
            except ValueError:
                check_difference(out)
                raise
        records[lane] = receipt
        if lane == "repeat" and (not receipt.get("line_hits") or
                                 any(receipt[k] != records["original"][k]
                                     for k in ("line_hits", "extra_line_hits"))):
            raise ValueError(f"{case} original statement hits differ on repeat or are missing")
        if lane == "repeat" and capture.sha(out / "guest/logical-hits.log") != capture.sha(
                out.parent / "original/guest/logical-hits.log"):
            raise ValueError(f"{case} original first hits differ on repeat")
        for key in ("snapshots_sha256", "schedule_sha256", "logical_trace_sha256", "profile_sha256",
                    "command_stream_sha256", "invariants_sha256", "observer_executable_sha256"):
            if receipt[key] != records["original"][key]:
                if key == "snapshots_sha256":
                    check_difference(out)
                raise ValueError(f"{case} {lane} differs in {key}, compare the captures in {work / case}")
    ref = records["original"]
    summary = {k: ref[k] for k in ("steps", "passes", "first_tick", "last_tick", "ticks", "pump_counts",
                                   "visibility", "hypothesis_violations", "command_stream_sha256",
                                   "schedule_sha256", "snapshots_sha256", "invariants_sha256",
                                   "line_hits_sha256", "extra_line_hits_sha256")}
    summary["lanes"] = {name: {"target": record["target"], "snapshots_sha256": record["snapshots_sha256"],
                               "logical_trace_sha256": record["logical_trace_sha256"]}
                        for name, record in records.items()}
    summary["verification"] = describe(3, (INDEPENDENT, CONTROLLED), exact_scope=True, equal=True)
    source = work / case / "original"
    target = destination / case
    target.mkdir(parents=True)
    for name in ("receipt.json", "schedule.json", "snapshots.jsonl", "invariants.json"):
        shutil.copyfile(source / name, target / name)
    shutil.copyfile(scenario, target / "scenario.json")
    shutil.copyfile(source / "guest/logical.log", target / "logical.log")
    shutil.copyfile(source / "guest/logical-hits.log", target / "logical-hits.log")
    summary["original_hits_sha256"] = capture.sha(target / "logical-hits.log")
    if capture.sha(target / "snapshots.jsonl") != ref["snapshots_sha256"]:
        raise ValueError("Handoff digest differs from the original capture")
    print(case, ref["steps"], "EQUAL", ref["snapshots_sha256"], flush=True)
    return summary


def digests(summary):
    """Keep only reproducible checks, without paths or recorded original state."""
    return {name: {**{k: row[k] for k in ("steps", "command_stream_sha256", "snapshots_sha256",
                                          "schedule_sha256", "invariants_sha256", "original_hits_sha256",
                                          "line_hits_sha256", "extra_line_hits_sha256")},
                   "logical_trace_sha256": row["lanes"]["original"]["logical_trace_sha256"]}
            for name, row in summary["cases"].items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observer", type=Path, required=True)
    parser.add_argument("--build-report", type=Path, default=capture.ROOT / "build/current/dos/build-report.json")
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=HANDOFF)
    parser.add_argument("--write-expected", action="store_true",
                        help="After all comparisons pass, refresh the tracked digest file")
    args = parser.parse_args()
    capture.hidden_desktop.install()
    work = capture.run.observation_path(args.work)
    destination = args.out.resolve()
    if not destination.is_relative_to(capture.ROOT / "build") or destination.exists() or work.exists():
        parser.error("Choose fresh work and handoff directories under build/")
    build = json.loads(args.build_report.read_text())["link"]["candidate_executable"]
    observer = json.loads(args.observer.read_text())
    inputs = {p: capture.sha(capture.ROOT / p) for p in logical_hits.INPUTS}
    for p in ("oracle/logical_observer.inc", "oracle/semantic_observer.inc", "oracle/ideal.py"):
        if observer["inputs"].get(str(capture.ROOT / p)) != inputs[p]:
            raise ValueError(f"Rebuild the observer for {p}")
    summary = dict(profile="logical-v2", profile_sha256=capture.sha(logical_v2.PROFILE),
                   original_sha256=capture.sha(capture.ROOT / "assets/SIMANT.EXE"),
                   canonical_sha256=build["sha256"],
                   observer_sha256=observer["sha256"], input_hashes=inputs, cases={})
    sites = tuple(logical_hits.cited_sites())
    print(f"{len(sites)} cited statement sites before overlay filtering", flush=True)
    for path in sorted(CASES.glob("*.json")):
        summary["cases"][path.stem] = run_case(path, args.observer, args.build_report, work, destination, sites)
        capture.write_json(work / "results.json", summary)
    if not summary["cases"]:
        parser.error("Missing logical-v2 scenarios")
    if args.write_expected:
        current = digests(summary)
        if EXPECTED.exists():
            for name, previous in json.loads(EXPECTED.read_text()).items():
                for key, value in previous.items():
                    if current.get(name, {}).get(key) != value:
                        raise ValueError(f"Refusing to overwrite {name} {key}, see {work / 'results.json'}")
        EXPECTED.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8", newline="\n")
    elif digests(summary) != json.loads(EXPECTED.read_text()):
        raise ValueError(f"Logical results differ from {EXPECTED}, see {work / 'results.json'}")
    capture.write_json(destination / "results.json", summary)


if __name__ == "__main__":
    main()
