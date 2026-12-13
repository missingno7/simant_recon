"""Offline controls for the phase 3 verification methods."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from oracle import conditional, events, invariants, statistics


def sample(offset=0, count=12):
    return {"schema": statistics.SCHEMA, "command_sha256": "test", "clock": "ideal-v1", "steps": 2,
            "runs": [{"seed": [i + 1, i], "metrics": {
                key: (0.25 if key == "forage_occupancy" else i % 2)
                + (offset if key == "net_food_gain" else 0)
                for key in statistics.MARGINS}} for i in range(count)]}


def row():
    return {
        "schema": "simant-snapshot-v1", "phase": "after_step", "tick": 1,
        "ants": {"surface": [None], "black_nest": [], "red_nest": []},
        "player": {"mode": 0, "colony": "black", "caste": 2, "health": 100},
        "colonies": {col: {"population": int(col == "black"),
                           "population_by_caste": [0, int(col == "black"), 0, 0, 0, 0],
                           "health": 100, "food": 0,
                           "queen_and_eggs": {"queens": 0, "stored_queens": 0,
                                              "last_egg_tile": [-1, -1]}} for col in ("black", "red")},
        "world": {layer: {name: [[0] * 64 for _ in range(128 if name == "surface" else 64)]
                         for name in invariants.PLANES}
                  for layer in ("terrain", "life")} | {
                      "surface_food": 0, "pheromones": {},
                      "nest_holes": {name: [0] * 64 for name in ("black_nest", "red_nest")}},
        "creatures": {"bird": {"active": 0}, "cat": {"active": 0}},
        "yard": {"generation_seeds": [[0] * 12 for _ in range(16)]}, "game": {"type": 1}, "options": {"paused": 1},
        "clocks": {"game_time": 1},
        "score": {col: {"ants_killed": 0} for col in ("black", "red")},
    }


class ConditionalTests(unittest.TestCase):
    def test_reference_covers_current_case_inventory(self):
        cases = list(conditional.directed_cases())
        path = ROOT / "evidence/semantic/verification/conditional-v1.json"
        reference = json.loads(path.read_text())
        self.assertEqual(reference["cases_sha256"], conditional.cases_digest(cases))
        self.assertEqual(set(reference["outputs"]), {case["id"] for case in cases})

    def test_role_is_checked_even_for_same_primitive(self):
        draws = conditional.Draws([conditional.draw("initial_best_heading", "SRand8", 8, 3)])
        with self.assertRaisesRegex(ValueError, "no_trail_turn"):
            draws.take("no_trail_turn", "SRand8", 8)
        draws = conditional.Draws([conditional.draw("route", "SRand8", 8, 8)])
        with self.assertRaisesRegex(ValueError, "Out-of-range"):
            draws.take("route", "SRand8", 8)

    def test_missing_and_unused_draws_fail(self):
        with self.assertRaisesRegex(ValueError, "Unexpected draw"):
            conditional.Draws([]).take("sit", "SRand16", 16)
        with self.assertRaisesRegex(ValueError, "Unused draw"):
            conditional.Draws([conditional.draw("sit", "SRand16", 16, 0)]).finish()


class StatisticsTests(unittest.TestCase):
    def test_perturbation_and_small_sample(self):
        self.assertEqual(statistics.compare(sample(), sample())["status"], "PASS")
        result = statistics.compare(sample(), sample(10))
        self.assertEqual(result["status"], "FAIL")
        food = result["metrics"]["net_food_gain"]
        self.assertAlmostEqual(food["distance"], 10)
        self.assertTrue(food["detected_difference"])
        self.assertEqual(statistics.compare(sample(count=1), sample(count=1))["status"], "INSUFFICIENT_RUNS")

    def test_metric_projection(self):
        first = row()
        second = copy.deepcopy(first)
        second["tick"] = second["clocks"]["game_time"] = 2
        second["creatures"]["cat"]["active"] = 1
        second["colonies"]["black"]["food"] = 3
        _, measured = statistics.metrics([first, second])
        self.assertEqual(measured["cat_appearances"], 1)
        self.assertEqual(measured["net_food_gain"], 3)
        second["clocks"]["game_time"] = 0
        with self.assertRaisesRegex(ValueError, "continuous"):
            statistics.metrics([first, second])

    def test_replayed_samples_cannot_pass_as_independent(self):
        from oracle.verification import CONTROLLED, REPLAYED

        observed = sample()
        result = statistics.compare(observed, observed, inputs=(CONTROLLED, REPLAYED))
        self.assertEqual(result["status"], "REPLAY_MATCH")
        self.assertEqual(result["verification"]["level"], 5)
        self.assertFalse(result["verification"]["independent_equivalence"])

    def test_unpaired_distance_and_holm(self):
        candidate = sample(10)
        for run in candidate["runs"]:
            run["seed"][1] += 100
        result = statistics.compare(sample(), candidate)
        self.assertFalse(result["paired"])
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(statistics.holm({"a": 0.01, "b": 0.03, "c": 0.04}),
                         {"a": 0.03, "b": 0.06, "c": 0.06})
        self.assertAlmostEqual(statistics.wasserstein([0, 2], [1]), 1)


class InvariantTests(unittest.TestCase):
    def test_surface_spill_requires_the_addressed_slot_axis_and_byte(self):
        for col, y, caste, direction, slot, axis, value in (
                (65, 32, 13, "E", 96, "x", 234), (64, 1, 12, "E", 1, "x", 226),
                (79, 53, 12, "E", 12, "y", 226), (64, 3, 13, "W", 3, "x", 238)):
            queen = dict(colony="red", mode=9, caste=caste, direction=direction, x=col, y=y)
            deposits = invariants.surface_deposits({"red_nest": [None, queen]})
            self.assertEqual(deposits, {(slot, axis, value)})
            ant = dict(x=22, y=26)
            ant[axis] = value
            self.assertTrue(invariants.live_position("surface", ant, slot, deposits))
            self.assertFalse(invariants.live_position("surface", ant, slot+1, deposits))
            for other in (value-1, float(value), 256):
                self.assertFalse(invariants.live_position("surface", {**ant, axis: other}, slot, deposits))
            self.assertFalse(invariants.live_position("surface", dict(x=value, y=value), slot, deposits))

    def test_spill_can_move_after_compaction_but_cannot_jump_or_change_colour(self):
        a = row()
        a["clocks"]["cycle"] = 127
        for side in a["score"].values():
            side["ants_eaten"] = 0
        worker = dict(plane="surface", colony="black", x=234, y=17, caste=2, mode=2)
        a["ants"]["surface"] = [None, worker]
        a["ants"]["red_nest"] = [dict(plane="red_nest", colony="red", mode=9, caste=13,
                                       direction="E", x=64, y=1)]
        b = copy.deepcopy(a)
        b.update(tick=2, clocks=dict(game_time=2, cycle=128))
        def failures(**changes):
            b["ants"]["surface"] = [{**worker, "x": 233, "y": 16, **changes}]
            return invariants.report([a, b])["checks"]["live_position"]["violations"]
        self.assertEqual(failures(), 0)
        self.assertEqual(failures(x=232), 1)
        self.assertEqual(failures(colony="red"), 1)
        b["clocks"]["cycle"] = 129
        self.assertEqual(failures(), 1)
        b["score"]["black"]["ants_eaten"] += 1
        self.assertEqual(failures(), 0)
        b["clocks"]["game_time"] = 3
        self.assertEqual(failures(), 1)

    def test_only_queen_spills_extend_nest_columns(self):
        for color in ("black", "red"):
            nest = color + "_nest"
            head = dict(colony=color, mode=9, caste=12, direction="E", x=66, y=32)
            for x in (64, 65, 66, 129):
                self.assertTrue(invariants.live_position(nest, dict(head, x=x)))
            for change in (dict(x=130), dict(x=64.0), dict(y=64), dict(y=-1),
                           dict(mode=1), dict(caste=2), dict(direction="W"),
                           dict(caste=13, x=129), dict(x=65, caste=13, direction="W")):
                self.assertFalse(invariants.live_position(nest, {**head, **change}), change)
            self.assertTrue(invariants.live_position(nest, dict(head, caste=13, x=64, direction="W")))
            self.assertFalse(invariants.live_position("surface", dict(head, x=128)))
            self.assertFalse(invariants.live_position(
                "black_nest" if color == "red" else "red_nest", head))

    def test_egg_sentinel_and_stale_census(self):
        snapshot = row()
        self.assertEqual(invariants.census(snapshot)["black"], [0, 1, 0, 0, 0, 0])
        snapshot["colonies"]["black"]["population_by_caste"][1] = 0
        report = invariants.report([snapshot])["checks"]
        self.assertEqual(report["last_egg_position"]["violations"], 0)
        self.assertEqual(report["live_caste_census"]["violations"], 1)
        self.assertEqual(report["live_caste_census"]["scope"], "hypothesis")

    def test_roundtrip_reports_only_changed_preserved_fields(self):
        saved, loaded = row(), row()
        saved.update(phase="save", tick=None)
        loaded.update(phase="memory", tick=None)
        self.assertTrue(all(result[2] for result in invariants.roundtrip(saved, loaded)))
        loaded["world"]["terrain"]["black_nest"][0][0] = 42
        violations = [result[1] for result in invariants.roundtrip(saved, loaded) if not result[2]]
        self.assertEqual(violations, ["world.terrain"])


class SeedReceiptTests(unittest.TestCase):
    def test_seed_record_must_precede_first_observation(self):
        class Trace:
            def __init__(self, value):
                self.value = value

            def read_text(self):
                return self.value

        final = events.Admission("step", 1, 1)
        commands = [{"command": "end_replay", "when": {"event": "step", "step": 1}}]
        from oracle.commands import Event
        transitions = [(0, Event(events.SLOT_START, "exit", ()))]
        body = "S 1 77.0 0 0\nB step 1 1 1\nA 0 1\nI 0 1 0\nX 1\n"
        events.read_trace(Trace("Z 123 456\n" + body), commands, transitions, {0: final}, seeds=(123, 456))
        with self.assertRaisesRegex(ValueError, "Missing RNG"):
            events.read_trace(Trace(body), commands, transitions, {0: final}, seeds=(123, 456))


class LiveVerificationTests(unittest.TestCase):
    def call(self, module, *args):
        process = subprocess.run([sys.executable, "-m", module, *map(str, args)], cwd=ROOT,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=360)
        self.assertEqual(process.returncode, 0, process.stdout)

    @unittest.skipUnless(os.environ.get("SIMANT_ORACLE_IDEAL_OBSERVER"), "opt-in ideal DOS verification")
    def test_original_and_canonical_ideal_planes(self):
        out = Path("build/scratch") / "oracle-ideal-test" / uuid4().hex
        observer = Path(os.environ["SIMANT_ORACLE_IDEAL_OBSERVER"]).resolve()
        args = ("capture", "--commands", "oracle/scenarios/event-planes-spider.json", "--event-observer", observer)
        self.call("oracle", *args, "--out", out / "original")
        self.call("oracle", *args, "--out", out / "canonical",
                  "--build-report", "build/current/dos/build-report.json")
        self.call("oracle", "compare", out / "original/snapshots.jsonl", out / "canonical/snapshots.jsonl",
                  "--inputs", "controlled_external_inputs")

    @unittest.skipUnless(os.environ.get("SIMANT_ORACLE_ROUNDTRIP_CAPTURE"), "opt-in original DOS load check")
    def test_original_load_roundtrip(self):
        out = Path("build/scratch") / "oracle-roundtrip-test" / uuid4().hex
        prior = Path(os.environ["SIMANT_ORACLE_ROUNDTRIP_CAPTURE"]).resolve()
        self.call("oracle.invariants", "--capture-roundtrip", prior, "--out", out)
        checks = json.loads((ROOT / out / "invariants.json").read_text())["checks"]
        self.assertEqual(checks["roundtrip_preserved"]["checks"], 6)
        self.assertEqual(checks["roundtrip_preserved"]["violations"], 0)
        self.assertEqual(checks["roundtrip_pause"]["violations"], 0)


if __name__ == "__main__":
    unittest.main()
