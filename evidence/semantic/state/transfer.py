"""Reproduce the six bounded original-to-original transfers on a private desktop.

python -m oracle.ideal --out build/workers/recon-state/observer
python evidence/semantic/state/transfer.py --observer build/workers/recon-state/observer/observer-build.json --out build/workers/recon-state/new

Each recipe runs a donor and an independent preflight. A third process gets
only the portable value writes after recreating the same interface by commands.
"""
import argparse
import hashlib
import json
import sys
from itertools import zip_longest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from oracle import capture, checkpoint, compare, events, fixtures, semantic
from oracle import portable_state as portable

CASES = (
    ("quick", 16, "statistics-quick", "quick", [2, 2]),
    ("yard-rain", 63, "event-yard-open", "short-rain", [1, 1]),
    ("pending-release", 62, "event-yard-open", "short-rain", [1, 1]),
    ("paused-walk", 37, "event-paused-walk", "walk", [1, 2]),
    ("speech", 31, "event-planes-balloons", "speech", [2, 2]),
    ("loaded", 38, "event-yard-open", "loaded", [1, 2]),
)


def read(path):
    return json.loads(path.read_bytes())


def load(path, step):
    doc = checkpoint.export(path, step)
    return doc, portable.project(doc, (path / f"guest/semantic-full.{step}.bin").read_bytes())


def check_boundary(case, projection, scenario):
    def value(group, name):
        return int.from_bytes(bytes.fromhex(projection[group]["values"][name]), "little")

    commands = projection["input"]["commands"]
    if case == "quick":
        witness = dict(CurGameType=value("gameplay", "CurGameType"), GamePaused=value("schedule", "GamePaused"))
        valid = value("gameplay", "CurGameType") == 1 and not value("schedule", "GamePaused")
    elif case == "yard-rain":
        sprites = projection["presentation"]["animations"]["yard"]
        witness = dict(front_to_back=projection["presentation"]["windows"]["front_to_back"],
                       RainOn=value("gameplay", "RainOn"), RainCnt=value("gameplay", "RainCnt"),
                       drops=sum(r.startswith("rain.") for s in sprites for r in s["roles"]))
        valid = 25 in witness["front_to_back"] and witness["RainOn"] == 1 and witness["drops"] == 14
    elif case == "pending-release":
        transitions, _ = events.schedule(read(scenario))
        witness = dict(due=[dict(x, command=transitions[x["transition"]][1].line()) for x in commands["due"]])
        valid = any(x["command"].endswith("keyup lctrl") for x in witness["due"])
    elif case == "paused-walk":
        witness = dict(GamePaused=value("schedule", "GamePaused"), MeMoveMe=value("gameplay", "MeMoveMe"))
        valid = witness["GamePaused"] and witness["MeMoveMe"]
    elif case == "speech":
        witness = dict(QueenBalloonTicks=value("schedule", "QueenBalloonTicks"),
                       software_tick=value("schedule", "runtime:software_tick"))
        valid = witness["QueenBalloonTicks"] > witness["software_tick"]
    elif case == "loaded":
        witness = dict(load_completed=sum(x["count"] for x in commands["occurrences"]
                                          if x["event"] == "load_completed"))
        valid = witness["load_completed"]
    else:
        raise ValueError(case)
    if not valid:
        raise ValueError(f"Missing boundary condition for {case}")
    return witness


def intervention(donor, recipient, path):
    doc, logical = donor
    target, existing = recipient
    guard = doc["machine"]["external_guard"]
    if not guard or guard != target["machine"]["external_guard"]:
        raise ValueError("Recipient phase differs")
    if doc["identity"] != target["identity"] or doc["step"] != target["step"]:
        raise ValueError("Recipient binding differs")
    for kind in ("input", "presentation", "pending", "schedule"):
        for name in logical[kind].keys() - {"values"}:
            if logical[kind][name] != existing[kind][name]:
                raise ValueError(f"Recipient must recreate {kind}.{name} by ordinary commands")
    # Use the recipient's scalar bindings. Payload data comes exclusively from
    # the projection, including the two integer RNG states. SCP2 retains the
    # recipient's clock/device phase and refuses a mismatch before any writes.
    registry = read(portable.REGISTRY)
    classes = portable.classify(target["inventory"], target["fields"], registry)
    writes = []
    for kind, name, original, field in portable.scalar_views(target, classes, registry):
        if kind == "rng":
            raw = logical[kind][name.removeprefix("runtime:")].to_bytes(len(original), "little")
        else:
            raw = bytes.fromhex(logical[kind]["values"][name])
        if len(raw) != len(original):
            raise ValueError("Incompatible extent " + name)
        writes.append(dict(field, bytes=len(raw), hex=raw.hex()))
    filtered = dict(target, fields=writes, inventory=[],
                    machine=dict(boundary_registers=None, main_stack=None, external_guard=guard))
    path.write_text(json.dumps(filtered))
    return len(writes)


def comparison(reference, candidate, step):
    """Exact JSONL equality, including presentation and RNG, after intervention."""
    hashes = [hashlib.sha256(), hashlib.sha256()]
    for path in (reference, candidate):
        if read(path / "receipt.json")["snapshots_sha256"] != capture.sha(path / "snapshots.jsonl"):
            raise ValueError("Snapshot receipt differs")
    with (reference / "snapshots.jsonl").open("rb") as a, (candidate / "snapshots.jsonl").open("rb") as b:
        for i, (left, right) in enumerate(zip_longest(a, b), 1):
            if i <= step:
                continue
            if left != right:
                if not left or not right:
                    return dict(first_difference=i, field="length")
                diff = next(compare.differences(json.loads(left), json.loads(right), (), False, set()))
                return dict(first_difference=i, field=compare.field_name(diff[0]))
            for digest, row in zip(hashes, (left, right)):
                digest.update(row)
    if i <= step or i != read(reference / "receipt.json")["steps"]:
        raise ValueError("Missing continuation")
    return dict(equal_following=i-step, end=i, sha256=[h.hexdigest() for h in hashes])


def full_frames(donor, actual, step):
    frames = [c["step"] for c in read(donor / "receipt.json")["full_projection_controls"]
              if c["step"] >= step]
    if not frames or frames[0] != step:
        raise ValueError("Missing intervention frame")
    for n in frames:
        ref, expected = load(donor, n)
        run, observed = load(actual, n)
        if ref["machine"]["external_guard"] != run["machine"]["external_guard"]:
            return dict(first_phase_difference=n)
        if expected != observed:
            path, _, _ = next(compare.differences(expected, observed, (), False, set()))
            return dict(first_portable_difference=n, portable_field=compare.field_name(path))
    return dict(equal_frames_including_boundary=len(frames))


def measure(donor, recipient, actual, step, count, witness, all_frames):
    before = read(recipient / "receipt.json")
    run = read(actual / "receipt.json")
    for key in ("initial_draw_states", "command_stream_sha256", "sound_off", "staged_save_sha256"):
        if run[key] != before[key]:
            raise ValueError("Rehydration preflight differs: " + key)
    receipt = run["checkpoint_intervention"]
    if (receipt["step"] != step or receipt["payload_sha256"] != capture.sha(actual / "restore.scp")
            or not receipt["external_phase_guard"] or receipt["machine_components_restored"]
            or not receipt["changed_bytes"]):
        raise ValueError("Not a contrasting guarded transfer")
    result = comparison(donor, actual, step)
    control = comparison(donor, recipient, step)
    if "first_difference" not in control:
        raise ValueError("Unmodified recipient also matched")
    if all_frames:
        result.update(full_frames(donor, actual, step))
    return dict(step=step, witness=witness, writes=count, spans=receipt["spans"],
                changed_bytes=receipt["changed_bytes"], payload_sha256=receipt["payload_sha256"],
                command_sha256=run["command_stream_sha256"], control=control, **result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--observer", type=Path, required=True)
    parser.add_argument("--all-frames", action="store_true", help="Also re-export each retained full frame")
    args = parser.parse_args()
    capture.hidden_desktop.install()
    out = capture.run.observation_path(args.out)
    out.mkdir(parents=True, exist_ok=False)

    def record(dest, scenario, seed, save=None, restore=None):
        return semantic.record(dest, semantic=scenario, observer=args.observer,
                               full_every=16 if scenario.stem == "statistics-quick" else 1,
                               seeds=seed, saved_game=save, restore_checkpoint=restore)

    scenarios = ROOT / "oracle/scenarios"
    record(out / "template", scenarios / "event-save-load.json", [1, 1])
    template = fixtures.yard_fixture((out / "template/guest/A.ANT").read_bytes())
    # The unmodified recipient must stop raining during the comparison.
    for label, duration in (("normal", 85), ("short", 32)):
        (out / label).mkdir()
        (out / label / "A.ANT").write_bytes(fixtures.with_words(template, {"RainCnt": duration}))
    report = {}
    for case, step, recipe, label, seeds in CASES:
        scenario = scenarios / (recipe + ".json")
        donor = out / ("donor-" + recipe)
        recipient = out / ("preflight-" + label)
        save = out / "normal/A.ANT" if recipe == "event-yard-open" else None
        other = out / "short/A.ANT" if label == "short-rain" else save
        if not donor.exists():
            record(donor, scenario, [1, 1], save)
        if not recipient.exists():
            record(recipient, scenario, seeds, other)
        source = load(donor, step)
        target = load(recipient, step)
        witness = check_boundary(case, source[1], scenario)
        check_boundary(case, target[1], scenario)
        payload = out / (case + ".json")
        count = intervention(source, target, payload)
        record(out / case, scenario, seeds, other, payload)
        report[case] = measure(donor, recipient, out / case, step, count, witness, args.all_frames)
        (out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
        print(case, report[case], flush=True)
    if any("equal_following" not in item or (args.all_frames and "equal_frames_including_boundary" not in item)
           for item in report.values()):
        raise SystemExit("Continuation mismatch. See summary.json for the first differing field or phase.")


if __name__ == "__main__":
    main()
