"""Build, verify and pin the reimplementation handoff. Only build needs the checkout."""
import argparse
from contextlib import contextmanager, ExitStack
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from jsonschema import Draft202012Validator, validators
from jsonschema.exceptions import SchemaError, ValidationError
from referencing import Registry
from referencing.exceptions import Unresolvable


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "build/current/handoff"
FORMAT = 1
EXE = "assets/SIMANT.EXE"
PROFILE = "evidence/semantic/scheduling/profile-v2.json"
RECIPES = "oracle/scenarios/logical-v2/"
VECTOR_COVERAGE = "build/current/handoff/vectors/coverage.json"
VECTOR_TOPICS = ("functions.json", "types.json", "globals.json")
EXPORT_SCHEMA = "evidence/semantic/export-schema.json"
# Each directory owns its inventory. The paths here are the entry points only.
COMPONENTS = {
    "export": ("index.json", EXPORT_SCHEMA, "tools/export.py"),
    "vectors": ("manifest.json", "oracle/schema/function-vectors-v1.json", "oracle/vectors.py"),
    "scenarios-v2": ("results.json", "oracle/schema/snapshot-v1.json", "oracle/logical_suite.py"),
}
REFRESH = ("python -m oracle.logical_suite --observer build/workers/logical/observer/observer-build.json "
           "--work build/workers/logical/runs --out build/workers/logical/results\n"
           "then python tools/handoff.py build --scenarios build/workers/logical/results")
ERRORS = (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, Unresolvable)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def hashes(directory):
    files = {}
    require(directory.is_dir() and not directory.is_symlink(), f"missing directory {directory}")
    for path in directory.rglob("*"):
        require(not path.is_symlink(), f"unexpected link {path}")
        if not path.is_dir():
            require(path.is_file(), f"unexpected entry {path}")
            files[path.relative_to(directory).as_posix()] = sha(path)
    return files


def compare(actual, expected, label):
    for key in sorted(actual.keys() | expected.keys()):
        if key not in actual:
            raise ValueError(f"{label} missing {key}")
        if key not in expected:
            raise ValueError(f"{label} unexpected {key}")
        if actual[key] != expected[key]:
            raise ValueError(f"{label} changed {key}")


def integer_items(validator, items, instance, schema):
    # Hundreds of millions of terrain and vector integers. Batch only this
    # exact subset of 'items'. Delegate all failures and other schemas.
    if (isinstance(items, dict) and items.keys() <= {"type", "minimum", "maximum"}
            and items.get("type", "integer") == "integer" and isinstance(instance, list)
            and all(type(x) is int for x in instance)
            and (not instance or (min(instance) >= items.get("minimum", -float("inf"))
                                  and max(instance) <= items.get("maximum", float("inf"))))):
        return
    yield from Draft202012Validator.VALIDATORS["items"](validator, items, instance, schema)


Validator = validators.extend(Draft202012Validator, {"items": integer_items})


def check_schema(path):
    schema = read(path)
    require(schema["$schema"] == Draft202012Validator.META_SCHEMA["$id"], f"wrong dialect {path.name}")
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as error:
        raise ValueError(f"{path.name} invalid schema at {error.json_path}") from error
    # Resolve local references only, even when verifying a copied package.
    return Validator(schema, registry=Registry())


def validate(validator, data, path):
    if validator:
        try:
            validator.validate(data)
        except ValidationError as error:
            raise ValueError(f"{path} fails {error.validator} at {error.json_path}") from error


def check_export(directory, index, component, manifest, validator):
    require(index["source_revision"]["git_head"] == manifest["git_revision"], "export revision differs")
    require(index["generator"] == "tools/export.py" and index["semantic_graph"]["verified_object_fixups"]
            and not index["missing_inputs"], "incomplete export")
    pins = index["input_hashes"]
    sources = component["generator_sha256"] | component["inputs_sha256"]
    compare({k: sources[k] for k in pins}, pins, "export index input")
    require(pins[EXE] == manifest["original_sha256"], "export original differs")
    coverage = manifest["components"]["vectors"]["files"]["coverage.json"]
    require(pins[VECTOR_COVERAGE] == coverage, "export uses different vector coverage")
    topics = {row["name"]: row["file"] for row in index["topics"]}
    require(len(topics) == len(index["topics"]) and topics
            and all(file == name + ".json" for name, file in topics.items())
            and set(component["files"]) == {"index.json", *topics.values()}, "export topic inventory differs")
    data = {name: read(directory / file) for name, file in topics.items()}
    require(data["coverage"]["original_basic_blocks"]["sha256"] == coverage, "coverage topic differs")
    validate(validator, {"index": index, "topics": data}, "export")
    return {"topics": len(topics)}


def check_vectors(directory, index, component, manifest, validator):
    require(index["schema"] == "simant-function-vectors-manifest-v1"
            and index["git_revision"] == manifest["git_revision"]
            and index["oracle_sha256"] == manifest["original_sha256"], "vector provenance differs")
    generators = component["generator_sha256"]
    compare({Path(k).name: v for k, v in generators.items() if k.startswith("oracle/vector")},
            index["generator_sha256"], "vector generator")
    inputs = component["inputs_sha256"]
    frame = index["capture"]
    require(frame["tick"] == 1 and frame["dump_sha256"] == inputs["capture/guest/exec-post.1.bin"]
            and frame["registers_sha256"] == inputs["capture/guest/exec-post.1.json"], "capture differs")
    for file in VECTOR_TOPICS:
        require(inputs["export/" + file] == manifest["components"]["export"]["files"][file],
                f"vector input differs from export/{file}")
    compare({k: v for k, v in component["files"].items() if k != "manifest.json"},
            index["files"], "vector manifest")
    rows = read(directory / "coverage.json")["functions"]
    direct = {name: row for name, row in rows.items() if row["cases"]}
    require(direct and set(index["files"]) == {"coverage.json", *(n + ".json" for n in direct)},
            "vector coverage inventory differs")
    require(index["cross_check"] == "portable", "missing vector cross-check")
    compare({name: row["cases"] for name, row in index["canonical_checks"].items()},
            {name: row["portable"] for name, row in direct.items() if row["portable"]}, "canonical checks")
    for name, row in direct.items():
        file = name + ".json"
        data = read(directory / file)
        validate(validator, data, file)
        require(data["function"] == name and data["source"] == row["source"]
                and len(data["cases"]) == row["cases"]
                and sum(c["portable"] for c in data["cases"]) == row["portable"], f"{name} coverage differs")
    return {"functions": len(direct), "cases": sum(row["cases"] for row in direct.values()),
            "generator_version": index["generator_version"]}


def check_scenarios(directory, index, component, manifest, validator):
    inputs = component["inputs_sha256"]
    require(component["source_basis"] == "observed_at_import", "missing scenario source baseline")
    require(index["profile"] == "logical-v2" and index["original_sha256"] == manifest["original_sha256"]
            and index["profile_sha256"] == inputs[PROFILE], "original or logical-v2 profile differs")
    cases = index["cases"]
    compare({RECIPES + k + ".json": v["command_stream_sha256"] for k, v in cases.items()},
            {k: v for k, v in inputs.items() if k.startswith(RECIPES)}, "scenario recipes")
    fields = {"scenario.json": "command_stream_sha256", "schedule.json": "schedule_sha256",
              "snapshots.jsonl": "snapshots_sha256", "logical.log": "logical_trace_sha256",
              "invariants.json": "invariants_sha256"}
    # logical-hits.log: first hits of the original's function entries and RNG calls, the
    # measurement tools/coverage.py joins to behaviour rows. Its digest is in the summary only.
    expected = {"results.json"} | {f"{case}/{f}" for case in cases
                                   for f in [*fields, "receipt.json", "logical-hits.log"]}
    require(cases and set(component["files"]) == expected, "scenario file inventory differs")
    for name, summary in cases.items():
        base = directory / name
        receipt = read(base / "receipt.json")
        scenario = read(base / "scenario.json")
        require(receipt["target"] == "original" and receipt["clock_contract"] == scenario["profile"] == index["profile"]
                and receipt["profile_sha256"] == index["profile_sha256"]
                and receipt["observer_executable_sha256"] == index["observer_sha256"]
                and receipt["scenario"] == scenario and receipt["steps"] == scenario["steps"]
                and summary["steps"] == receipt["steps"] > 0, f"{name} receipt differs")
        for key in summary.keys() - {"lanes", "verification", "original_hits_sha256"}:
            require(summary[key] == receipt[key], f"{name} {key} differs")
        require(summary["original_hits_sha256"] == component["files"][f"{name}/logical-hits.log"],
                f"{name} logical-hits.log differs")
        for key in ("line_hits", "extra_line_hits"):
            if key + "_sha256" in summary:
                tape = receipt.get(key)
                require(isinstance(tape, str) and (tape or key == "extra_line_hits") and tape.isascii()
                        and hashlib.sha256(tape.encode("ascii")).hexdigest() == summary[key + "_sha256"],
                        f"{name} statement hits differ")
        require(set(fields.values()) - {"logical_trace_sha256"} <= summary.keys(), f"{name} missing digest")
        for filename, key in fields.items():
            require(receipt[key] == component["files"][f"{name}/{filename}"], f"{name} {filename} differs")
        for lane in ("original", "repeat", "canonical"):
            record = summary["lanes"][lane]
            require(record["target"] == ("canonical" if lane == "canonical" else "original"),
                    f"{name} wrong {lane} target")
            for key in ("snapshots_sha256", "logical_trace_sha256"):
                require(record[key] == receipt[key], f"{name} {lane} {key} differs")
        if validator:
            count = 0
            with (base / "snapshots.jsonl").open("rb") as stream:
                for count, line in enumerate(stream, 1):
                    snapshot = json.loads(line)
                    validate(validator, snapshot, f"{name} step {count}")
                    require(snapshot["tick"] == count and snapshot["phase"] == "after_step",
                            f"{name} unexpected step {count}")
            require(count == summary["steps"], f"{name} step count differs")
    return {"scenarios": len(cases), "steps": sum(c["steps"] for c in cases.values())}


def check_component(package, manifest, name, full):
    component = manifest["components"][name]
    entry, schema, script = COMPONENTS[name]
    require(component["manifest"] == entry and component["schema"] == "schemas/" + Path(schema).name
            and component["recorded_original_state"] is (name != "export"), "wrong component contract")
    for key in ("generator_sha256", "inputs_sha256"):
        require(all(re.fullmatch("[0-9a-f]{64}", v) for v in component[key].values()), f"invalid {key}")
    require(script in component["generator_sha256"] and component["inputs_sha256"][EXE]
            == manifest["original_sha256"], "missing generator or different executable")
    schema_path = package / component["schema"]
    require(sha(schema_path) == component["inputs_sha256"][schema] == manifest["schemas"][schema_path.name],
            "schema digest differs")
    directory = package / name
    compare(hashes(directory), component["files"], name)
    checker = {"export": check_export, "vectors": check_vectors, "scenarios-v2": check_scenarios}[name]
    return checker(directory, read(directory / entry), component, manifest,
                   check_schema(schema_path) if full else None)


def verify(package, manifest, *, full=True, report=print):
    require(manifest["format_version"] == FORMAT and type(manifest["format_version"]) is int
            and re.fullmatch("[0-9a-f]{40}", manifest["git_revision"])
            and type(manifest["tree_clean"]) is bool and re.fullmatch("[0-9a-f]{64}", manifest["original_sha256"])
            and isinstance(manifest["components"], dict), "invalid handoff manifest")
    failures = []
    try:
        require(manifest["components"].keys() == COMPONENTS.keys(), "component list differs")
        require({p.name for p in package.iterdir()} == {*COMPONENTS, "schemas", "manifest.json"},
                "unexpected or missing top-level entry")
        compare(hashes(package / "schemas"), manifest["schemas"], "schemas")
        pins = manifest["components"]["export"]["inputs_sha256"]
        compare(manifest["schemas"], {Path(k).name: v for k, v in pins.items()
                                     if k == EXPORT_SCHEMA or k.startswith("oracle/schema/")}, "export schemas")
        for file in manifest["schemas"]:
            check_schema(package / "schemas" / file)
    except ERRORS as error:
        failures.append(f"package {error}")
    for name in COMPONENTS:
        try:
            summary = check_component(package, manifest, name, full)
            compare(summary, manifest["components"][name]["summary"], "summary")
            counts = ", ".join(f"{key}={value}" for key, value in summary.items())
            report(f"{name} PASS {counts}")
        except ERRORS as error:
            failures.append(name)
            reason = str(error).partition("\n")[0]
            report(f"{name} FAIL {reason}")
    require(not failures, "verification failed for " + ", ".join(failures))


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def paths(*patterns):
    return {p.relative_to(ROOT).as_posix() for pattern in patterns for p in ROOT.glob(pattern) if p.is_file()}


def identity(name, files, extra=None):
    entry, schema, _ = COMPONENTS[name]
    generators, inputs = {}, dict(extra or {})
    for path in sorted(files | {schema, EXE}):
        target = generators if path.endswith((".py", ".inc", ".patch")) else inputs
        target[path] = sha(ROOT / path)
    return dict(manifest=entry, schema="schemas/" + Path(schema).name, recorded_original_state=name != "export",
                generator_sha256=generators, inputs_sha256=inputs)


# Both the compiler bindings and canonical replay depend on the complete modules.
def common():
    layout = paths("layout/*.json") - {"layout/repository.json"}
    return layout | paths(
        "src/**/*.c", "src/**/*.h", "src/**/*.asm", "src/program.json", "include/**/*.h",
        "dos/*.py", "portable/tests/acceptance/state_schema.py", "portable/tests/acceptance/capture_dos_steps.py",
        "tools/exe.py", "tools/omf.py", "tools/modules.py", "tools/compiler.py", "tools/functions.py",
        "tools/csrc.py", "tools/lockfile.py", "oracle/decode.py", "oracle/snapshot.py", "oracle/verification.py")


def export_identity():
    import export
    # Include the static graph and compiler helpers behind the export's own pins.
    helpers = paths("tools/dataref.py", "tools/inventory.py", "tools/match.py", "tools/modctx.py",
                    "tools/canonical.py", "tools/runtime.py", "tools/symbols.py", "tools/srcrules.py")
    return identity("export", set(export.input_paths()) | common() | helpers)


def capture_inputs(capture):
    try:
        return {"capture/" + f: sha(capture / f)
                for f in ("receipt.json", "guest/exec-post.1.bin", "guest/exec-post.1.json")}
    except OSError as error:
        raise ValueError(f"vectors stale ({error}). Restore the V1 frame and run "
                         "python tools/handoff.py build --capture PATH") from error


def vector_identity(frame, directory):
    # vector_layout.registries reads these topics and checks their source pins.
    # The full index would introduce a cycle through coverage.json.
    extra = {"export/" + f: sha(directory / f) for f in VECTOR_TOPICS}
    files = common() | paths(
        "oracle/vector*.py", "oracle/conditional.py", "oracle/__main__.py",
        "evidence/semantic/declarations/inventory.json", "tools/behavior.py", "tools/canonical.py",
        "tools/modctx.py", "tools/match.py", "tools/dataref.py", "tools/symbols.py", "tools/runtime.py")
    return identity("vectors", files, frame | extra)


def scenario_identity():
    from dos import run
    from oracle.logical_hits import INPUTS
    lock = read(ROOT / "layout/oracle.lock.json")
    resources = {}
    for name in run.RESOURCES:
        _, pin = run.pinned_resource(name, lock)
        resources[pin["path"]] = pin["sha256"]
    files = common() | paths(RECIPES + "*.json", PROFILE, "evidence/semantic/execution-model/rng.json",
                             "dos/scenarios/keyboard-environment.conf", "oracle/*.inc",
                             "portable/tests/hidden_desktop.py", "portable/tests/acceptance/ideal/*",
                             "portable/tests/acceptance/compact_observer.inc",
                             "portable/tests/acceptance/event_context_rule.h",
                             "portable/tests/acceptance/animation_identity.h")
    for module in ("logical_suite", "logical_v2", "semantic", "capture", "compare", "spans",
                   "commands", "events", "invariants", "ideal", "build_observer"):
        files.add(f"oracle/{module}.py")
    for module in ("ideal_build", "build_observer", "audio_bindings", "modifier_reads", "sound_off", "event_context"):
        files.add(f"portable/tests/acceptance/{module}.py")
    return identity("scenarios-v2", files | set(INPUTS), resources)


def reusable(name, expected, old, revision):
    try:
        require(old.get("format_version") == FORMAT, "no matching handoff manifest")
        # Both generators embed HEAD in their own output. logical_suite does not.
        if name != "scenarios-v2":
            require(old["git_revision"] == revision, "revision changed")
        previous = old["components"][name]
        for key in ("generator_sha256", "inputs_sha256"):
            compare(expected[key], previous[key], key)
        compare(hashes(PACKAGE / name), previous["files"], "output")
        print(f"{name} reuse", flush=True)
        return True
    except ERRORS as error:
        print(f"{name} stale ({error})", flush=True)
        return False


@contextmanager
def install(source, target):
    """Keep the previous directory until the new package passes all checks."""
    backup = source.with_name(source.name + ".previous")
    if target.exists():
        target.rename(backup)
    try:
        source.rename(target)
        yield
    except BaseException:
        if target.exists():
            target.rename(source)
        if backup.exists():
            backup.rename(target)
        raise


def generate(name, *args):
    print(f"{name} rebuilding", flush=True)
    try:
        subprocess.run([sys.executable, *args], cwd=ROOT, check=True)
    except (OSError, subprocess.CalledProcessError) as error:
        command = subprocess.list2cmdline(sys.argv)
        raise ValueError(f"{name} stale, fix the generator error and retry python {command}") from error


def build(capture, scenarios):
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    PACKAGE.mkdir(parents=True, exist_ok=True)
    path = PACKAGE / "manifest.json"
    old = read(path) if path.exists() else {}
    revision = git("rev-parse", "HEAD")
    components = {}
    original = read(ROOT / "layout/oracle.lock.json")["inputs"]["SIMANT.EXE"]["sha256"]
    require((ROOT / EXE).is_file() and sha(ROOT / EXE) == original,
            "export, vectors and scenarios-v2 require the locked assets/SIMANT.EXE. "
            "Restore assets and run python tools/handoff.py build")
    manifest = dict(format_version=FORMAT, git_revision=revision, tree_clean=not git("status", "--porcelain", "-uall"),
                    original_sha256=original, components=components)
    with tempfile.TemporaryDirectory(dir=PACKAGE.parent) as temp, ExitStack() as stack:
        work = Path(temp)

        def publish(name):
            stack.enter_context(install(work / name, PACKAGE / name))

        schemas = work / "schemas"
        schemas.mkdir()
        for file in [ROOT / EXPORT_SCHEMA, *(ROOT / "oracle/schema").glob("*.json")]:
            shutil.copyfile(file, schemas / file.name)
            check_schema(schemas / file.name)
        manifest["schemas"] = hashes(schemas)
        publish("schemas")

        # A legacy suite binds its EXE, profile and commands but lacks generator
        # hashes. Only an explicit import may establish that initial baseline.
        name = "scenarios-v2"
        try:
            suite = components[name] = scenario_identity()
            suite["source_basis"] = "observed_at_import"
            if scenarios is None:
                require(reusable(name, suite, old, revision), "missing or changed suite")
                suite["files"] = old["components"][name]["files"]
            else:
                suite["files"] = hashes(scenarios)
                previous = old.get("components", {}).get(name)
                if previous and previous["files"] == suite["files"]:
                    for key in ("generator_sha256", "inputs_sha256"):
                        compare(suite[key], previous[key], key)
                print(f"{name} importing, generator source hashes first observed here", flush=True)
                check_scenarios(scenarios, read(scenarios / "results.json"), suite, manifest, None)
                if scenarios.resolve() != (PACKAGE / name).resolve():
                    shutil.copytree(scenarios, work / name)
                    publish(name)
            suite["summary"] = check_component(PACKAGE, manifest, name, scenarios is not None)
        except ERRORS as error:
            raise ValueError(f"{name} stale ({error}). Use a fresh private-desktop suite:\n{REFRESH}") from error

        # The export reads vector coverage at its fixed public path. Discard
        # unverified coverage before bootstrapping the three vector inputs.
        frame = capture_inputs(capture)
        vectors = PACKAGE / "vectors"
        coverage = vectors / "coverage.json"
        prior = old.get("components", {}).get("vectors", {}).get("files", {})
        if coverage.exists() and sha(coverage) != prior.get("coverage.json"):
            (work / "empty").mkdir()
            stack.enter_context(install(work / "empty", vectors))
        export = PACKAGE / "export"
        semantic = export_identity()
        current = reusable("export", semantic, old, revision)
        source = export if current else work / "export"
        if not current:
            generate("export", "tools/export.py", "--output", source)
        vector = components["vectors"] = vector_identity(frame, source)
        current_vectors = reusable("vectors", vector, old, revision)
        if not current_vectors:
            generate("vectors", "-m", "oracle", "vectors", "--cross-check", "--capture", capture,
                     "--export", source, "--out", work / "vectors")
            publish("vectors")
        vector["files"] = hashes(vectors)
        if semantic["inputs_sha256"].get(VECTOR_COVERAGE) != vector["files"]["coverage.json"]:
            semantic = export_identity()
            generate("export", "tools/export.py", "--output", work / "export")
            current = False
        if not current:
            publish("export")
        components["export"] = semantic
        semantic["files"] = hashes(export)
        for name, reused in (("export", current), ("vectors", current_vectors)):
            if not reused:
                print(f"{name} validating", flush=True)
            components[name]["summary"] = check_component(PACKAGE, manifest, name, not reused)

        require(git("rev-parse", "HEAD") == revision, "HEAD changed during build")
        require((not git("status", "--porcelain", "-uall")) == manifest["tree_clean"],
                "checkout cleanliness changed during build")
        for name, actual in (("export", export_identity()), ("vectors", vector_identity(capture_inputs(capture), export)),
                             ("scenarios-v2", scenario_identity())):
            for key in ("generator_sha256", "inputs_sha256"):
                compare(actual[key], components[name][key], name)
        (work / path.name).write_bytes(encode(manifest))
        publish(path.name)
        verify(PACKAGE, manifest, full=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="action", required=True)
    make = modes.add_parser("build")
    make.add_argument("--capture", type=Path, default=ROOT / "build/workers/oracle-1/original",
                      help="original V1 capture directory with frame 1")
    make.add_argument("--scenarios", type=Path, help="import trusted output from oracle.logical_suite")
    modes.add_parser("verify").add_argument("path", type=Path)
    modes.add_parser("pin").add_argument("path", type=Path, nargs="?", default=PACKAGE)
    args = parser.parse_args(argv)
    try:
        if args.action == "build":
            build(args.capture.resolve(), args.scenarios)
        else:
            raw = (args.path / "manifest.json").read_bytes()
            manifest = json.loads(raw)
            if args.action == "verify":
                verify(args.path, manifest)
            else:
                verify(args.path, manifest, full=False, report=lambda line: None)
                pin = dict(format_version=manifest["format_version"], git_revision=manifest["git_revision"],
                           manifest_sha256=hashlib.sha256(raw).hexdigest())
                print(encode(pin).decode(), end="")
    except (*ERRORS, subprocess.CalledProcessError, ImportError) as error:
        print(f"handoff: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
