"""Generate typed, per-function observations from an original DoAntSim capture."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import subprocess

from . import vector_branches as branches
from . import vector_cases as directed
from .vector_layout import EXPORT, ROOT, document, sha

VERSION = "1.1"
DEFAULT_OUT = ROOT / "build/current/handoff/vectors"


def cases():
    for family in (directed.random_cases, directed.generation_cases, directed.scent_cases,
                   directed.food_cases, directed.list_cases, directed.life_cases,
                   directed.surface_cases, directed.nest_cases, directed.player_cases,
                   directed.dig_cases, directed.strategy_cases, directed.spider_cases,
                   directed.yard_cases, directed.creature_cases, branches.platform,
                   branches.spider, branches.nest, branches.surface, branches.strategy,
                   branches.yard, branches.player, branches.deaths, branches.hazards,
                   branches.red_initiator):
        yield from family()


def custom(path):
    rows = document(path)
    if not isinstance(rows, list):
        raise ValueError("--specs requires an array")
    for spec in rows:
        if not isinstance(spec["id"], str) or not spec["id"]:
            raise ValueError("spec requires a nonempty string id")
        changes = {}
        for record in spec.get("changes", []):
            key = record["name"], record.get("index", 0), record.get("field", "")
            if key in changes or not isinstance(record["values"], list) or not record["values"]:
                raise ValueError(f"duplicate or empty directed change {key}")
            changes[key] = record["values"]
        yield directed.Spec(spec["function"], tuple(spec["arguments"]), changes,
                            (spec["seed"]["S"], spec["seed"]["R"]),
                            clock=spec.get("clock", 0x1234), returns=spec.get("returns", {}),
                            label=spec["id"], overlay=spec.get("overlay", {}), inputs=spec.get("inputs", {}))


def encode(data):
    return (json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def generate(env, specs, out, *, cross_check=False):
    from .vector_machine import Canonical

    out = out.resolve()
    if not out.is_relative_to((ROOT / "build").resolve()):
        raise ValueError("vector output must be under build/")
    groups = defaultdict(list)
    for spec in specs:
        if spec.name not in env.targets:
            raise ValueError(f"unknown function {spec.name}")
        group = groups[spec.name]
        if not spec.label:
            spec.label = f"{spec.name}-{len(group) + 1:03}"
        if any(s.label == spec.label for s in group):
            raise ValueError(f"duplicate case {spec.name}/{spec.label}")
        group.append(spec)
    if not groups:
        raise ValueError("no selected cases")
    names = {name + ".json" for name in groups} | {"coverage.json", "manifest.json"}
    if any(p.name not in names or p.is_symlink() for p in out.glob("*.json")):
        raise ValueError("output has unrelated files, select a separate --out directory")
    out.mkdir(parents=True, exist_ok=True)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    manifest = dict(schema="simant-function-vectors-manifest-v1", oracle_sha256=env.exe.sha256,
                    git_revision=revision, generator_version=VERSION, capture=env.frame,
                    generator_sha256={p.name: sha(p.read_bytes()) for p in Path(__file__).parent.glob("vector*.py")},
                    files={}, canonical_checks={}, cross_check="portable" if cross_check else "none")
    canonical = Canonical(env) if cross_check else None

    # Serialize before replacing anything so a failed execution, binding or
    # control comparison leaves an earlier verified handoff intact.
    pending = {}

    def publish(name, data):
        raw = encode(data)
        pending[name] = raw
        manifest["files"][name] = sha(raw)

    for name, group in groups.items():
        control = None
        rows = []
        for spec in group:
            case = env.run(spec)
            if canonical and case["portable"]:
                if control is None:
                    control = canonical.prepare(name)
                replay = env.run(spec, control)
                differences = [k for k in case if k != "blocks" and case[k] != replay[k]]
                if differences:
                    raise ValueError(f"canonical disagreement {name}/{spec.label}: {differences}")
            rows.append(case)
        if control:
            manifest["canonical_checks"][name] = dict(cases=sum(c["portable"] for c in rows), **control.identity)
        publish(name + ".json", dict(schema="simant-function-vectors-v1", function=name,
                                     source=env.functions[name]["source"]["path"], cases=rows))
    report = env.coverage.report(env.functions)
    publish("coverage.json", report)
    for filename, raw in pending.items():
        (out / filename).write_bytes(raw)
    (out / "manifest.json").write_bytes(encode(manifest))
    return report


def options(parser):
    parser.add_argument("--capture", type=Path, required=True, help="original V1 capture directory")
    parser.add_argument("--tick", type=int, default=1, help="one-based DoAntSim return ordinal")
    parser.add_argument("--export", type=Path, default=EXPORT, help="semantic export directory")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--function", action="append", help="select a function, repeatable")
    parser.add_argument("--specs", type=Path, help="use a JSON array of directed inputs instead of built-ins")
    parser.add_argument("--cross-check", action="store_true", help="also replay every portable case on compiled C")


def run(args):
    from .vector_machine import Environment
    env = Environment(args.export, args.capture, args.tick)
    specs = list(custom(args.specs) if args.specs else cases())
    if args.function:
        missing = set(args.function) - {s.name for s in specs}
        if missing:
            raise ValueError(f"no cases for {sorted(missing)}")
        specs = [s for s in specs if s.name in args.function]
    report = generate(env, specs, args.out, cross_check=args.cross_check)
    for source, row in sorted(report["by_source"].items()):
        print(f"{Path(source).name:24} {len(row['functions']):3} functions  {row['cases']:4} cases  "
              f"{row['portable']:4} portable  {row['blocks_covered']}/{row['blocks_total']} blocks")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options(parser)
    try:
        return run(parser.parse_args())
    except (ValueError, KeyError, OSError, RuntimeError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
