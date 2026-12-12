"""Offline checks for the logical-v2 command and trace contracts."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from oracle import logical_v2 as logical
from oracle.logical_suite import CASES, EXPECTED, HANDOFF, check_difference


class LogicalTest(unittest.TestCase):
    def scenario(self):
        return json.loads((CASES / "quick-normal.json").read_text())

    def test_scenarios_have_no_physical_input(self):
        cases = list(CASES.glob("*.json"))
        self.assertTrue(cases)
        for path in cases:
            with self.subTest(path=path):
                scenario = json.loads(path.read_text())
                seeds, script = logical.prepare(scenario)
                self.assertEqual(len(seeds), 2)
                self.assertEqual(script["commands"], [{"command": "end_replay",
                                                        "when": {"event": "step", "step": scenario["steps"]}}])

    def test_bad_inputs(self):
        for command in ({"command": "pause", "at_ms": 10},
                        {"command": "pause", "after_step": 400},
                        {"command": "walk", "x": -1, "y": 2, "after_step": 0},
                        {"command": "open", "window": "missing", "after_step": 0}):
            scenario = self.scenario()
            scenario["commands"].append(command)
            with self.assertRaises(ValueError):
                logical.prepare(scenario)
        for key, value in (("S", 0), ("R", -1), ("startup_ticks", [1, 2])):
            scenario = self.scenario()
            scenario["seeds"][key] = value
            with self.assertRaises(ValueError):
                logical.prepare(scenario)

    def test_tracked_results_bind_every_recipe(self):
        pins = json.loads(EXPECTED.read_text())
        self.assertEqual(set(pins), {p.stem for p in CASES.glob("*.json")})
        for path in CASES.glob("*.json"):
            with self.subTest(path=path):
                row = pins[path.stem]
                self.assertEqual(row["command_stream_sha256"], logical.capture.sha(path))
                self.assertEqual(row["steps"], json.loads(path.read_text())["steps"])
                for key in ("snapshots", "schedule", "logical_trace", "invariants", "original_hits"):
                    self.assertRegex(row[key + "_sha256"], r"^[0-9a-f]{64}$")

    def test_directed_admission_is_bounded(self):
        for game, cmd in (("quick", {"command": "tool", "tool": "dig"}),
                          ("experimental", {"command": "tool", "tool": "return"}),
                          ("experimental", {"command": "experiment", "x": 1, "y": 2}),
                          ("quick", {"command": "recruit", "count": 10}),
                          ("quick", {"command": "behavior", "preset": True}),
                          ("quick", {"command": "caste", "preset": 3}),
                          ("quick", {"command": "caste_weights", "weights": [0, 0, 65535]}),
                          ("quick", {"command": "mating_flight"}),
                          ("quick", {"command": "exchange", "x": 0, "y": 64}),
                          ("full", {"command": "queen_become_worker", "key": "2"}),
                          ("quick", {"command": "place_queen", "x": 1, "y": 2}),
                          ("full", {"command": "transfer_patch", "x": 12, "y": 0}),
                          ("full", {"command": "save"}),
                          ("full", {"command": "save", "path": "../A.ANT"}),
                          ("full", {"command": "load", "path": "A.ANT", "discard": True}),
                          ("quick", {"command": "new_game", "game": "quick", "on_game_over": True}),
                          ("unlisted", {"command": "pause"})):
            with self.subTest(game=game, cmd=cmd), self.assertRaises(ValueError):
                scenario = self.scenario()
                scenario["commands"] = [{"command": "new_game", "game": game}, dict(cmd, after_step=1)]
                logical.prepare(scenario)

    def test_file_pair_and_terminal_choice_are_single_use(self):
        scenario = self.scenario()
        save = dict(command="save", after_step=1, path="A.ANT")
        load = dict(command="load", after_step=2, path="A.ANT", discard=True)
        end = dict(command="new_game", game="quick", on_game_over=True, after_step=scenario["steps"] - 1)
        start = scenario["commands"][0]
        logical.prepare(dict(scenario, commands=[start, save, load, end]))
        for commands in ([save, save], [save, load, load], [save, dict(load, discard=False)],
                         [end, dict(command="pause", after_step=end["after_step"])]):
            with self.assertRaises(ValueError):
                logical.prepare(dict(scenario, commands=[start, *commands]))

    def test_catalogue_domains(self):
        path = logical.ROOT / "evidence/semantic/commands/catalogue.json"
        catalogue = {c["id"]: c for c in json.loads(path.read_text())["commands"]}
        def choices(key, field):
            return catalogue[key]["parameters"][field]["schema"]["enum"]
        self.assertEqual(list(logical.GAMES), choices("session.new_game", "game"))
        self.assertEqual(list(logical.TOOLS), choices("experiment.select_tool", "tool")[1:])
        for name in (*logical.PLAYER_KEYS, *logical.INTERACTIONS, "exchange", "recruit"):
            self.assertIn("player." + name, catalogue)
        self.assertIn(1000, choices("player.recruit", "count"))
        self.assertIn("view.focus_player", catalogue)
        self.assertIn("caste.weights", catalogue)
        self.assertIn("yard.mating_flight", catalogue)
        for key in ("yard.place_queen", "yard.transfer_patch", "session.save", "session.load",
                    "file.name", "file.accept", "file.select", "dialog.save_decision"):
            self.assertIn(key, catalogue)

    def test_command_effect_is_checked(self):
        cmd = {"command": "dig", "x": 10, "y": 7}
        before = {"MapPlane": 2}
        after = dict(MeCmd=2, MeMoveMe=1, MeGoalX=10, MeGoalY=7, MeGoalPlane=2)
        self.assertTrue(logical.command_result(cmd, before, after))
        for key in after:
            self.assertFalse(logical.command_result(cmd, before, {**after, key: 0}))

    def test_first_difference_preserves_element_and_step(self):
        with tempfile.TemporaryDirectory() as directory:
            case = Path(directory)
            for lane, value in (("original", 4), ("canonical", 5)):
                out = case / lane
                out.mkdir()
                rows = [dict(schema="simant-snapshot-v1", phase="after_step", tick=tick,
                             ants={"positions": [3, v]}) for tick, v in enumerate([1, value, value], 1)]
                (out / "snapshots.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
            with self.assertRaisesRegex(ValueError, "first difference"):
                check_difference(case / "canonical")
            failure = json.loads((case / "canonical-difference.json").read_text())["first_difference"]
            self.assertEqual((failure["tick"], failure["field"]), (2, "ants.positions[1]"))
            self.assertEqual((failure["reference"], failure["candidate"]), (4, 5))

    def test_terminal_step_and_deadline(self):
        # Synthetic parser input only, never a snapshot or a game reference.
        scenario = self.scenario()
        scenario["steps"] = 2
        scenario["commands"] = scenario["commands"][:1]
        trace = Mock()
        data = {"CurGameType": 1, "GameSpeed": 1, "CurGameTool": -1}

        def state(tag, step, tick):
            data["main_cycle_phase"] = step
            words = " ".join(str(data.get(k, 0)) for k in logical.VIEW)
            return f"{tag} {step} {step+1} {tick} {words} 0 256"

        lines = [f"Z {i} 0 {t}" for i, t in enumerate(scenario["seeds"]["startup_ticks"])]
        sites = ["IBMInitStuff+3bd"]*72 + ["ShowIntro+249"]*720 + ["PictureDialog+18f"]*270
        lines += [f"T 0 0 {i} {site}" for i, site in enumerate(sites, 1)]
        lines += ["Q 1062"] + [state(tag, 0, 1062) for tag in "HPE"]
        for n in (1, 2, 3, 4):
            rows = lines + [f"T 1 1 {1062+i} main+2e3" for i in range(1, n+1)]
            rows += [f"F 1 1 {1062+n}", state("P", 1, 1062+n), state("E", 1, 1062+n)]
            trace.read_text.return_value = "\n".join(rows)
            if n == 3:
                log = logical.schedule(scenario, trace)
                self.assertEqual(log["pump_counts"], {"normal/step/3": 1})
            else:
                with self.assertRaises(ValueError):
                    logical.schedule(scenario, trace)


@unittest.skipUnless((HANDOFF / "rain-drowning/logical-hits.log").is_file() and
                     (HANDOFF / "results.json").is_file(), "requires local directed DOS handoff")
class EncounterTest(unittest.TestCase):
    """Check that the intended situations occurred, independently of digest equality."""

    def samples(self, name, *ticks):
        source = HANDOFF / name / "snapshots.jsonl"
        self.assertEqual(logical.capture.sha(source), json.loads(EXPECTED.read_text())[name]["snapshots_sha256"])
        with source.open() as stream:
            return [json.loads(line) for i, line in enumerate(stream, 1) if i in ticks]

    def test_water_at_death_and_rebirth(self):
        for case, tick, submerged in (("rain-drowning", 240, True), ("rain-starvation", 286, False)):
            before, after = self.samples(case, tick, tick + 1)
            p = before["player"]
            self.assertEqual((p["plane"], p["health"], p["health_countdown"]), (2, 0, 99))
            tile = before["world"]["terrain"]["black_nest"][p["x"]][p["y"]]
            self.assertEqual(tile >= 0x4e, submerged)  # DoAntSimY's death branch
            self.assertEqual(after["player"]["health"], 100)

    def test_brood_and_flight(self):
        carry, dropped, restored = self.samples("brood-carry", 351, 361, 367)
        self.assertEqual(carry["player"]["carrying_egg"], 1)
        self.assertEqual(dropped["player"]["caste"], 2)
        self.assertEqual(restored["player"]["carrying_egg"], 1)
        self.assertEqual(restored["clocks"]["game_time"], 354)
        worker, flight, returned = self.samples("full-founding-flight", 56, 731, 902)
        self.assertEqual((worker["player"]["nest_started"], worker["player"]["caste"]), (1, 2))
        self.assertEqual(flight["colonies"]["black"]["queen_and_eggs"]["flight_cooldown"], 199)
        self.assertGreater(returned["colonies"]["black"]["queen_and_eggs"]["stored_queens"], 0)

    def test_house_and_game_over(self):
        first, kitchen = self.samples("full-house", 3557, 5011)
        self.assertEqual(first["yard"]["active_patch"], [2, 0])
        self.assertEqual(kitchen["yard"]["active_patch"], [0, 0])
        self.assertEqual(kitchen["world"]["terrain_set"], 1)
        for case, won in (("full-loss", False), ("player-queen-victory", True), ("save-before-combat", True)):
            path = HANDOFF / case / "schedule.json"
            self.assertEqual(logical.capture.sha(path), json.loads(EXPECTED.read_text())[case]["schedule_sha256"])
            armed = json.loads(path.read_text())["commands"][-1]
            self.assertIs(armed["outcome"]["black_won"], won)


if __name__ == "__main__":
    unittest.main()
