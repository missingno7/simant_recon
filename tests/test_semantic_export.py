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
            if consumer["reference_status"] == "resolved":
                self.assertIsNotNone(consumer["caller_id"], consumer)
                self.assertIsNotNone(consumer["callee_id"], consumer)
            elif consumer["reference_status"] == "resolved_runtime_public":
                self.assertIsNotNone(consumer["caller_id"], consumer)
                self.assertIsNone(consumer["callee_id"], consumer)
                self.assertTrue(consumer["callee_runtime_public"]["address"], consumer)
            else:
                self.assertIsNone(consumer["callee_id"], consumer)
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

    def test_function_sources_signatures_and_name_kinds_use_their_registries(self):
        functions = self.topics["functions"]["functions"]
        runtime = [row for row in functions if row["source_proof"] == "runtime_member"]
        self.assertEqual(len(runtime), 90)
        self.assertTrue(all(row["source"]["status"] == "runtime_library_member" for row in runtime))
        self.assertTrue(all(row["signature"]["status"] == "from_runtime_member_public" for row in runtime))
        for row in runtime:
            signature = row["signature"]["type"]
            self.assertTrue(signature["library"], row["id"])
            self.assertTrue(signature["member"], row["id"])
            self.assertTrue(signature["public"] or signature["publics"], row["id"])
        self.assertFalse([row["id"] for row in functions if row["source"]["status"] == "missing"])
        self.assertFalse([row["id"] for row in functions if row["name_kind"] == "unrecorded"])
        commented_purposes = [row for row in functions if row["purpose"]["status"] == "source_comment"]
        self.assertGreater(len(commented_purposes), 100)
        for row in commented_purposes:
            self.assertTrue(row["purpose"]["text"])
            self.assertTrue(row["purpose"]["evidence"][0]["path"])
        asm = [row for row in functions if row["signature"]["status"] == "from_assembly_source"]
        self.assertGreater(len(asm), 200)
        for row in asm:
            self.assertEqual(row["source"]["origin"], "assembly_manifest_claim", row["id"])
            self.assertEqual(row["signature"]["source"]["path"], row["source"]["path"])
            self.assertIsInstance(row["signature"]["type"]["register_interface_comments"], list)
        documented_assembly_interfaces = [
            row for row in functions
            if row["signature"].get("assembly_source", {}).get("type", {}).get(
                "register_interface_comments")
        ]
        self.assertGreaterEqual(len(documented_assembly_interfaces), 2)
        for row in documented_assembly_interfaces:
            self.assertEqual(row["signature"]["status"], "from_declaration_census")

    def test_global_types_owners_comments_and_name_kinds_carry_provenance(self):
        globals_ = self.topics["globals"]["globals"]
        self.assertFalse([row["id"] for row in globals_ if row["name_kind"] == "unrecorded"])
        source_comments = [row for row in globals_ if row["meaning"]["status"] == "source_comment"]
        self.assertGreater(len(source_comments), 100)
        for row in source_comments:
            self.assertEqual(row["meaning"]["evidence"][0]["source"], "source_comment")
            self.assertTrue(row["meaning"]["evidence"][0]["path"])
        asm_owned = [row for row in globals_ if row["owner"]["status"] == "assembler_definition"]
        self.assertGreater(len(asm_owned), 100)
        self.assertTrue(all(row["owner"]["canonical_source"].endswith(".asm") for row in asm_owned))
        self.assertTrue(all(row["type"]["status"] in {
                                "from_assembler_definition", "from_assembler_declaration"}
                            for row in globals_ if row["type"].get("assembler_type")))

    def test_stale_rng_c_names_resolve_to_runtime_publics_without_fake_function_rows(self):
        rng = self.topics["rng-consumers"]["consumers"]
        rand = [row for row in rng if row["callee_name"] == "rand"]
        self.assertEqual(len(rand), 2)
        self.assertTrue(all(row["reference_status"] == "resolved_runtime_public" for row in rand))
        for row in rand:
            runtime = row["callee_runtime_public"]
            self.assertEqual(runtime["public"], "_rand")
            self.assertEqual(runtime["member"], "rand.c")
            self.assertIsNone(row["callee_id"])

    def test_every_non_guard_identifier_header_define_is_exported_once(self):
        import re

        expected = []
        for path in (ROOT / "include").glob("*_ids.h"):
            lines = path.read_text(encoding="cp1252").splitlines()
            for index, line in enumerate(lines):
                match = re.match(r"^\s*#\s*define\s+([A-Za-z_]\w*)", line)
                if match:
                    if (index and not line[match.end():].strip() and
                            re.fullmatch(r"#\s*ifndef\s+" + re.escape(match[1]) + r"\s*", lines[index - 1].strip())):
                        continue
                    expected.append(match[1])
        actual = [row["name"] for row in self.topics["constants"]["constants"]]
        self.assertEqual(len(actual), len(set(actual)))
        self.assertCountEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
