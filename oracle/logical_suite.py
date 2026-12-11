"""Capture the logical-v2 handoff on DOS, repeat on DOS, and check the canonical build."""
import argparse
import contextlib
import json
from pathlib import Path
import shutil

from . import capture, logical_v2, semantic
from .verification import CONTROLLED, INDEPENDENT, describe

CASES = Path(__file__).parent / "scenarios/logical-v2"
HANDOFF = capture.ROOT / "build/current/handoff/scenarios-v2"


def run_case(scenario, observer, report, work, destination):
    case = scenario.stem
    records = {}
    for lane, build in (("original", None), ("repeat", None), ("canonical", report)):
        out = work / case / lane
        print(f"{case} {lane}", flush=True)
        out.parent.mkdir(parents=True, exist_ok=True)
        with (out.parent / (lane + ".log")).open("w") as log, contextlib.redirect_stdout(log):
            receipt = semantic.record(out, semantic=scenario, observer=observer,
                                      build_report=build, sound_off=True, logical=True)
        records[lane] = receipt
        for key in ("snapshots_sha256", "schedule_sha256", "logical_trace_sha256", "profile_sha256",
                    "command_stream_sha256", "invariants_sha256", "observer_executable_sha256"):
            if receipt[key] != records["original"][key]:
                raise ValueError(f"{case} {lane} differs in {key}, compare the captures in {work / case}")
    ref = records["original"]
    summary = {k: ref[k] for k in ("steps", "passes", "first_tick", "last_tick", "ticks", "pump_counts",
                                   "visibility", "hypothesis_violations", "command_stream_sha256",
                                   "schedule_sha256", "snapshots_sha256", "invariants_sha256")}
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
    if capture.sha(target / "snapshots.jsonl") != ref["snapshots_sha256"]:
        raise ValueError("Handoff digest differs from the original capture")
    print(case, ref["steps"], "EQUAL", ref["snapshots_sha256"], flush=True)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observer", type=Path, required=True)
    parser.add_argument("--build-report", type=Path, default=capture.ROOT / "build/current/dos/build-report.json")
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=HANDOFF)
    args = parser.parse_args()
    capture.hidden_desktop.install()
    work = capture.run.observation_path(args.work)
    destination = args.out.resolve()
    if not destination.is_relative_to(capture.ROOT / "build") or destination.exists() or work.exists():
        parser.error("Choose fresh work and handoff directories under build/")
    build = json.loads(args.build_report.read_text())["link"]["candidate_executable"]
    summary = dict(profile="logical-v2", profile_sha256=capture.sha(logical_v2.PROFILE),
                   original_sha256=capture.sha(capture.ROOT / "assets/SIMANT.EXE"),
                   canonical_sha256=build["sha256"],
                   observer_sha256=json.loads(args.observer.read_text())["sha256"], cases={})
    for path in sorted(CASES.glob("*.json")):
        summary["cases"][path.stem] = run_case(path, args.observer, args.build_report, work, destination)
        capture.write_json(work / "results.json", summary)
    if not summary["cases"]:
        parser.error("Missing logical-v2 scenarios")
    capture.write_json(destination / "results.json", summary)


if __name__ == "__main__":
    main()
