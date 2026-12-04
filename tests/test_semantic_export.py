"""Coverage and reference validation for the generated reimplementation export."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))

import modules
import semantic
import symbols
from jsonschema import Draft202012Validator


class SemanticExport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (ROOT / "assets/SIMANT.EXE").exists():
            raise unittest.SkipTest("requires the pinned DOS oracle to build the semantic graph")
        run = subprocess.run(
            [sys.executable, str(TOOLS / "export.py"), "--no-verify-fixups"],
            cwd=ROOT, text=True, capture_output=True,
        )
        if run.returncode:
            raise AssertionError(f"semantic export failed:\n{run.stdout}\n{run.stderr}")
        cls.output = ROOT / "build/current/semantic/export"
        cls.index = json.loads((cls.output / "index.json").read_text(encoding="utf-8"))
        cls.topics = {
            row["name"]: json.loads((cls.output / row["file"]).read_text(encoding="utf-8"))
            for row in cls.index["topics"]
        }
        cls.schema = json.loads((ROOT / "evidence/semantic/export-schema.json").read_text(encoding="utf-8"))
        program = semantic.read_json(ROOT / "src/program.json")
        manifest = modules.load_manifest()
        syms = symbols.load()
        rows, _, _, data, aliases, _ = semantic.registry(program, manifest, syms)
        cls.expected_functions = set(rows)
        cls.expected_globals = set(data)
        cls.expected_aliases = set(aliases)

    def test_schema_validates_index_and_all_topic_files(self):
        Draft202012Validator.check_schema(self.schema)
        package = {"index": self.index, "topics": self.topics}
        errors = sorted(Draft202012Validator(self.schema).iter_errors(package),
                        key=lambda e: list(map(str, e.absolute_path)))
        self.assertEqual(errors, [], "\n".join(error.message for error in errors[:20]))
        for item in self.index["topics"]:
            document = self.topics[item["name"]]
            topic = item["name"]
            if topic == "presentation-effects":
                actual_rows = (len(document["execution_model"]["effects"])
                               + len(document["cross_version_registry"]["effects"]))
            elif topic == "types":
                actual_rows = sum(len(document[key]) for key in
                                  ("typedefs", "records", "record_groups", "unresolved_records"))
            elif topic == "globals":
                actual_rows = len(document["globals"]) + len(document["aliases"])
            elif topic == "rng-consumers":
                actual_rows = len(document["consumers"])
            elif topic == "state-machines":
                actual_rows = len(document["machines"])
            elif topic == "constants":
                actual_rows = len(document["constants"])
            elif topic == "functions":
                actual_rows = len(document["functions"])
            elif topic == "save-records":
                actual_rows = len(document["records"])
            elif topic == "resources":
                actual_rows = len(document["resource_kinds"])
            else:
                actual_rows = len(document["artifacts"])
            self.assertEqual(item["row_count"], actual_rows, item["name"])

    def test_every_function_and_primary_global_appears_once(self):
        functions = self.topics["functions"]["functions"]
        globals_ = self.topics["globals"]["globals"]
        aliases = self.topics["globals"]["aliases"]
        function_ids = [row["id"] for row in functions]
        global_ids = [row["id"] for row in globals_]
        alias_names = [row["name"] for row in aliases]
        self.assertEqual(len(function_ids), len(set(function_ids)))
        self.assertEqual(set(function_ids), self.expected_functions)
        self.assertEqual(len(global_ids), len(set(global_ids)))
        self.assertEqual(set(global_ids), self.expected_globals)
        self.assertEqual(len(alias_names), len(set(alias_names)))
        self.assertEqual(set(alias_names), self.expected_aliases)

    def test_all_exported_references_resolve(self):
        functions = self.topics["functions"]["functions"]
        globals_ = self.topics["globals"]["globals"]
        function_ids = {row["id"] for row in functions}
        global_ids = {row["id"] for row in globals_}

        for row in functions:
            for field in ("callers", "callees", "address_references"):
                for reference in row[field]:
                    self.assertIn(reference["function_id"], function_ids, (row["id"], field, reference))
            for field in ("reads", "writes"):
                for reference in row[field]:
                    self.assertIn(reference["global_id"], global_ids, (row["id"], field, reference))
            for reference in row["rng_use"]["path"] + row["rng_use"]["direct_targets"]:
                self.assertIn(reference, function_ids, (row["id"], "rng_use", reference))

        for row in globals_:
            for field in ("readers", "writers"):
                for reference in row[field]:
                    self.assertIn(reference["function_id"], function_ids, (row["id"], field, reference))
        for alias in self.topics["globals"]["aliases"]:
            self.assertIn(alias["target_id"], global_ids, alias)
        for consumer in self.topics["rng-consumers"]["consumers"]:
            for field in ("caller_id", "callee_id"):
                if consumer[field] is not None:
                    self.assertIn(consumer[field], function_ids, consumer)
            self.assertEqual(consumer["reference_status"] == "resolved",
                             consumer["caller_id"] is not None and consumer["callee_id"] is not None)
        for record in self.topics["save-records"]["records"]:
            if record["global_id"] is not None:
                self.assertIn(record["global_id"], global_ids, record)

        type_topic = self.topics["types"]
        record_ids = {row["id"] for row in type_topic["records"]}
        unresolved = {row["id"] for row in type_topic["unresolved_records"]}

        def check_record_refs(value):
            if isinstance(value, dict):
                ref = value.get("record")
                if isinstance(ref, str):
                    self.assertIn(ref, record_ids | unresolved, ref)
                for child in value.values():
                    check_record_refs(child)
            elif isinstance(value, list):
                for child in value:
                    check_record_refs(child)

        check_record_refs([row["signature"].get("type") for row in functions])
        check_record_refs([row["type"].get("c_type") for row in globals_])

    def test_topic_counts_and_contract_links_are_current(self):
        self.assertEqual(len(self.topics["functions"]["functions"]),
                         self.index["semantic_graph"]["function_count"])
        self.assertEqual(len(self.topics["globals"]["globals"]),
                         self.index["semantic_graph"]["global_count"])
        self.assertEqual(self.topics["save-records"]["active_record_count"], 307)
        self.assertEqual(self.topics["save-records"]["stream_bytes"], 48386)
        for artifact in self.topics["contracts"]["artifacts"]:
            if artifact["status"] == "present":
                self.assertTrue((ROOT / artifact["path"]).is_file(), artifact["path"])

    def test_every_identifier_header_define_is_exported_once(self):
        import re

        expected = []
        for path in (ROOT / "include").glob("*_ids.h"):
            for line in path.read_text(encoding="cp1252").splitlines():
                match = re.match(r"^\s*#\s*define\s+([A-Za-z_]\w*)", line)
                if match:
                    expected.append(match[1])
        actual = [row["name"] for row in self.topics["constants"]["constants"]]
        self.assertEqual(len(actual), len(set(actual)))
        self.assertCountEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
