"""A tiny handoff with independent contracts and no DOS or reconstruction inputs."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import handoff as h


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(h.encode(value))
    return h.sha(path)


def fixture(root):
    digest = hashlib.sha256(b"fixture").hexdigest()
    revision = "b" * 40
    parts = {}
    schemas = {}
    for name, (entry, schema, script) in h.COMPONENTS.items():
        file = Path(schema).name
        schemas[schema] = write(root / "schemas" / file, {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object", "required": [{"export": "topics", "vectors": "cases",
                                            "scenarios-v2": "tick"}[name]],
        })
        parts[name] = dict(manifest=entry, schema="schemas/" + file, recorded_original_state=name != "export",
                           generator_sha256={script: digest}, inputs_sha256={h.EXE: digest, schema: schemas[schema]})

    vectors = root / "vectors"
    write(vectors / "Call.json", dict(function="Call", source="example.c", cases=[dict(portable=True)]))
    coverage = write(vectors / "coverage.json", dict(functions={
        "Call": dict(source="example.c", cases=1, portable=1)}))
    write(vectors / "manifest.json", dict(
        schema="simant-function-vectors-manifest-v1", git_revision=revision, oracle_sha256=digest,
        generator_version="test", generator_sha256={"vectors.py": digest}, files=h.hashes(vectors),
        cross_check="portable", canonical_checks={"Call": {"cases": 1}},
        capture=dict(tick=1, dump_sha256=digest, registers_sha256=digest)))
    parts["vectors"]["summary"] = dict(functions=1, cases=1, generator_version="test")
    inputs = parts["vectors"]["inputs_sha256"]
    inputs["capture/guest/exec-post.1.bin"] = inputs["capture/guest/exec-post.1.json"] = digest

    export = root / "export"
    topics = []
    for name in ("functions", "types", "globals", "coverage"):
        file = name + ".json"
        topics.append(dict(name=name, file=file))
        data = {"original_basic_blocks": {"sha256": coverage}} if name == "coverage" else {}
        pin = write(export / file, data)
        if name != "coverage":
            inputs["export/" + file] = pin
    pins = parts["export"]["inputs_sha256"]
    pins.update(schemas)
    pins[h.VECTOR_COVERAGE] = coverage
    write(export / "index.json", dict(source_revision=dict(git_head=revision), generator="tools/export.py",
                                     semantic_graph=dict(verified_object_fixups=True), topics=topics,
                                     input_hashes=pins, missing_inputs=[]))
    parts["export"]["summary"] = dict(topics=len(topics))

    case = root / "scenarios-v2/example"
    parts["scenarios-v2"]["source_basis"] = "observed_at_import"
    scenario = dict(steps=1, profile="logical-v2")
    commands = write(case / "scenario.json", scenario)
    parts["scenarios-v2"]["inputs_sha256"].update({h.RECIPES + "example.json": commands, h.PROFILE: digest})
    (case / "logical.log").write_bytes(b"trace\n")
    (case / "snapshots.jsonl").write_bytes(b'{"phase":"after_step","tick":1}\n')
    lane = dict(snapshots_sha256=h.sha(case / "snapshots.jsonl"), logical_trace_sha256=h.sha(case / "logical.log"))
    summary = dict(steps=1, command_stream_sha256=commands, snapshots_sha256=lane["snapshots_sha256"],
                   schedule_sha256=write(case / "schedule.json", {}), invariants_sha256=write(case / "invariants.json", {}))
    write(case / "receipt.json", dict(target="original", clock_contract="logical-v2", profile_sha256=digest,
                                      observer_executable_sha256=digest, scenario=scenario,
                                      logical_trace_sha256=lane["logical_trace_sha256"], **summary))
    (case / "logical-hits.log").write_bytes(b"hits\n")
    summary["original_hits_sha256"] = h.sha(case / "logical-hits.log")
    summary["lanes"] = dict(original=dict(lane, target="original"), repeat=dict(lane, target="original"),
                            canonical=dict(lane, target="canonical"))
    write(case.parent / "results.json", dict(profile="logical-v2", profile_sha256=digest,
                                             original_sha256=digest, observer_sha256=digest,
                                             cases={"example": summary}))
    parts["scenarios-v2"]["summary"] = dict(scenarios=1, steps=1)
    for name, part in parts.items():
        part["files"] = h.hashes(root / name)
    return dict(format_version=1, git_revision=revision, tree_clean=True, original_sha256=digest,
                components=parts, schemas=h.hashes(root / "schemas"))


class Handoff(unittest.TestCase):
    def setUp(self):
        scratch = ROOT / "build/scratch"
        scratch.mkdir(parents=True, exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.manifest = fixture(self.root)
        self.parts = self.manifest["components"]

    def run_cli(self, command="verify", success=False):
        write(self.root / "manifest.json", self.manifest)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            status = h.main([command, str(self.root)])
        self.assertEqual(status == 0, success, out.getvalue())
        return out.getvalue()

    def test_verify_and_pin_offline(self):
        with patch.object(h, "ROOT", self.root / "absent"):
            self.assertEqual(self.run_cli(success=True).count(" PASS "), 3)
            self.assertEqual(json.loads(self.run_cli("pin", success=True)),
                             dict(format_version=1, git_revision=self.manifest["git_revision"],
                                  manifest_sha256=h.sha(self.root / "manifest.json")))

    def test_changed_missing_and_extra_files(self):
        file = self.root / "vectors/Call.json"
        file.write_bytes(file.read_bytes() + b" ")
        self.assertIn("vectors FAIL", self.run_cli())
        file.unlink()
        self.assertIn("missing Call.json", self.run_cli())
        self.parts["vectors"]["files"]["Call.json"] = write(file, {})
        self.assertIn("vector manifest changed Call.json", self.run_cli())
        write(self.root / "export/extra.json", {})
        self.assertIn("unexpected extra.json", self.run_cli())

    def test_manifest_disagreement(self):
        self.manifest["git_revision"] = "0" * 40
        self.assertIn("export revision differs", self.run_cli())
        self.manifest["git_revision"] = "b" * 40
        self.parts["vectors"]["summary"]["cases"] += 1
        self.assertIn("summary changed cases", self.run_cli())
        self.assertNotIn("manifest_sha256", self.run_cli("pin"))

    def test_wrong_schema_even_with_consistent_digests(self):
        # A valid JSON Schema, bound everywhere, but wrong for this stream.
        source = h.COMPONENTS["scenarios-v2"][1]
        schema = self.root / self.parts["scenarios-v2"]["schema"]
        value = h.read(schema)
        value["required"] = ["missing"]
        digest = self.manifest["schemas"][schema.name] = write(schema, value)
        for name in ("export", "scenarios-v2"):
            self.parts[name]["inputs_sha256"][source] = digest
        index = self.root / "export/index.json"
        data = h.read(index)
        data["input_hashes"][source] = digest
        self.parts["export"]["files"]["index.json"] = write(index, data)
        self.assertIn("example step 1 fails required", self.run_cli())

    def test_receipt_mismatch_after_rehash(self):
        files = self.parts["scenarios-v2"]["files"]
        file = "example/schedule.json"
        files[file] = write(self.root / "scenarios-v2" / file, {"changed": True})
        self.assertIn("schedule.json differs", self.run_cli())

    def test_statement_tape_must_match_its_summary(self):
        part = self.parts["scenarios-v2"]
        base = self.root / "scenarios-v2"
        receipt = h.read(base / "example/receipt.json")
        results = h.read(base / "results.json")
        receipt["line_hits"] = "0 line:src/a.c:7:root:10\n"
        results["cases"]["example"]["line_hits_sha256"] = receipt["line_hits_sha256"] = "0" * 64
        part["files"]["results.json"] = write(base / "results.json", results)
        part["files"]["example/receipt.json"] = write(base / "example/receipt.json", receipt)
        self.assertIn("statement hits differ", self.run_cli())

    def test_reuse_requires_source_inputs_and_output(self):
        name = "scenarios-v2"
        part = self.parts[name]
        with patch.object(h, "PACKAGE", self.root), contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(h.reusable(name, part, self.manifest, "c" * 40))
            for key in ("inputs_sha256", "generator_sha256"):
                changed = {**part, key: {**part[key], "new": "0" * 64}}
                self.assertFalse(h.reusable(name, changed, self.manifest, "c" * 40))
            write(self.root / name / "example/scenario.json", {})
            self.assertFalse(h.reusable(name, part, self.manifest, "c" * 40))

    def test_integer_arrays_still_obey_the_schema(self):
        validator = h.Validator(dict(items=dict(type="integer", minimum=0, maximum=255)))
        self.assertTrue(validator.is_valid([0, 7, 255]))
        for invalid in (-1, 256, True, 0.1, "7"):
            self.assertFalse(validator.is_valid([0, invalid]))

    def test_reject_stale_suite_before_launching_generators(self):
        checkout = self.root / "checkout"
        (checkout / "assets").mkdir(parents=True)
        (checkout / h.EXE).write_bytes(b"fixture")
        write(checkout / "layout/oracle.lock.json", {"inputs": {"SIMANT.EXE": {
            "sha256": self.manifest["original_sha256"]}}})
        for _, schema, _ in h.COMPONENTS.values():
            write(checkout / schema, h.read(self.root / "schemas" / Path(schema).name))
        original = self.root / "scenarios-v2/example/scenario.json"
        original.write_bytes(original.read_bytes() + b" ")
        write(self.root / "manifest.json", self.manifest)
        before = h.hashes(self.root)
        with (patch.object(sys, "path", sys.path.copy()), patch.object(h, "ROOT", checkout),
              patch.object(h, "PACKAGE", self.root), patch.object(h, "git", return_value="b" * 40),
              patch.object(h, "scenario_identity", return_value=self.parts["scenarios-v2"].copy()),
              patch.object(h, "generate") as generate, contextlib.redirect_stdout(io.StringIO())):
            with self.assertRaisesRegex(ValueError, r"scenarios-v2 stale.*scenario.json differs.*\npython -m oracle.logical_suite"):
                h.build(self.root, self.root / "scenarios-v2")
            generate.assert_not_called()
        self.assertEqual(h.hashes(self.root), before)
