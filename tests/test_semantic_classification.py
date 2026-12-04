"""Semantic inventory coverage and DOS-backed boundary observations."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import semantic


class ClassificationValidation(unittest.TestCase):
    def test_rejects_missing_classification_and_stale_review(self):
        with self.assertRaisesRegex(ValueError, "unclassified function root:0000:0000"):
            semantic.validate_classifications({"root:0000:0000": {"category": "pure_presentation"}})
        with self.assertRaisesRegex(ValueError, "unclassified data object missing"):
            semantic.validate_classifications({"missing": {}}, data=True)
        with self.assertRaisesRegex(ValueError, "override names an absent entry"):
            semantic.apply_overrides({}, {"stale": {"category": "unknown"}})

    def test_explicit_unknown_needs_a_resolution_question(self):
        row = semantic.classification("unknown", "roles disagree", "review")
        with self.assertRaisesRegex(ValueError, "unknown entry lacks a way to resolve it"):
            semantic.validate_classifications({"unresolved": row})
        row["unknown_resolution"] = "Find a caller that consumes the return value."
        semantic.validate_classifications({"unresolved": row})


class SemanticProgram(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (ROOT / "assets/SIMANT.EXE").exists():
            raise unittest.SkipTest("requires the pinned DOS oracle")
        cls.program, cls.boundaries = semantic.build()
        cls.functions = {row["name"]: row for row in cls.program["functions"]}
        cls.data = {row["id"]: row for row in cls.program["data"]}
        cls.edges = {(edge["source"], edge["target"], edge["kind"]): edge
                     for edge in cls.program["edges"]}

    def test_inventories_and_boundary_projection_cover_the_registries(self):
        function_ids = {row["id"] for row in self.program["functions"]}
        expected = {semantic.address(row) for row in semantic.functions.table()["functions"]}
        self.assertEqual(function_ids, expected)
        self.assertEqual(len(function_ids), len(self.program["functions"]))
        aliases = self.program["data_aliases"]
        self.assertEqual(set(self.data) | set(aliases), set(semantic.symbols.load()["data"]))
        self.assertTrue(set(aliases.values()) <= set(self.data))
        self.assertTrue(set(self.data).isdisjoint(aliases))
        for (start, end, kind) in self.edges:
            self.assertIn(start, function_ids)
            self.assertIn(end, function_ids if kind in {"call", "tail_call", "code_address"} else self.data)
        for boundary in self.boundaries["edges"]:
            self.assertNotEqual(boundary["source_category"], boundary["target_category"])
            self.assertEqual(boundary["count"], len(boundary["dependencies"]))
            self.assertEqual(boundary["functions"], sorted({a for a, _ in boundary["dependencies"]}))
            for start, end in boundary["dependencies"]:
                self.assertIn((start, end, boundary["kind"]), self.edges)

    def test_rain_advances_rng_and_swarm_writes_are_serialized(self):
        rain = self.functions["DrawRain"]
        rand = self.functions["SRand1"]
        self.assertEqual(rain["category"], "presentation_with_sim_effects")
        call = self.edges[rain["id"], rand["id"], "call"]
        self.assertIn("dos_relocation", call["evidence"])
        self.assertEqual(len(call["evidence"]["source"]), 2)
        self.assertEqual(rain["rng"]["streams"]["lfsr"], [rain["id"], rand["id"]])
        swarm = self.functions["DrawSwarm"]
        self.assertEqual(swarm["disposition"], "extract_side_effects")
        self.assertIn("SwarmXB", swarm["simulation_access"]["saved_writes"])
        self.assertIn("source", self.edges[swarm["id"], "SwarmXB", "write"]["evidence"])
        load, save = (self.functions[name]["id"] for name in ("LoadGame", "SaveGame"))
        record = self.data["SwarmXB"]["save_records"][0]["index"]
        self.assertIn(record, self.edges[load, "SwarmXB", "write"]["evidence"]["save_record"])
        self.assertIn(record, self.edges[save, "SwarmXB", "read"]["evidence"]["save_record"])

    def test_reads_commands_and_animation_are_classified_by_behaviour(self):
        tile = self.functions["DoCalcTile"]
        self.assertEqual(tile["category"], "pure_presentation")
        self.assertIn("MapA", tile["simulation_access"]["reads"])
        self.assertNotIn((tile["id"], "MapA", "write"), self.edges)
        self.assertNotIn("rng", self.functions["DrawBalloons"])
        self.assertEqual(self.functions["SubtractFood"]["category"], "player_control")
        self.assertEqual(self.functions["TryAntTheme"]["category"], "audio_logic")
        self.assertEqual(self.functions["AnimYellowInsane"]["category"], "presentation_with_sim_effects")


if __name__ == "__main__":
    unittest.main()
