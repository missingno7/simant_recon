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
                for key in ("snapshots", "schedule", "logical_trace", "invariants", "original_hits", "line_hits"):
                    self.assertRegex(row[key + "_sha256"], r"^[0-9a-f]{64}$")

    def test_directed_admission_is_bounded(self):
        for game, cmd in (("quick", {"command": "tool", "tool": "dig"}),
                          ("experimental", {"command": "tool", "tool": "return"}),
                          ("experimental", {"command": "experiment", "x": 1, "y": 2}),
                          ("quick", {"command": "recruit", "count": 10}),
                          ("quick", {"command": "behavior", "preset": True}),
                          ("quick", {"command": "caste", "preset": 3}),
                          ("quick", {"command": "caste_weights", "weights": [0, 1, 65535]}),
                          ("quick", {"command": "behavior_weights", "weights": [False, 0, 65535]}),
                          ("quick", {"command": "player_health_warning", "percent": 101}),
                          ("quick", {"command": "colony_health_warning", "percent": True}),
                          ("quick", {"command": "relocate_after_death", "x": 1, "y": 2}),
                          ("full", {"command": "relocate_after_death", "x": 2, "y": -1}),
                          ("full", {"command": "queen_placement_mode", "mode": "auto"}),
                          ("experimental", {"command": "spider_laser_toggle"}),
                          ("quick", {"command": "spider_target", "x": 128, "y": 1}),
                          ("experimental", {"command": "tool", "tool": "food", "subtype": 2}),
                          ("experimental", {"command": "tool", "tool": "scent", "subtype": 5}),
                          ("experimental", {"command": "tool", "tool": "magnify", "subtype": 0}),
                          ("quick", {"command": "cheat", "name": "add_ants"}),
                          ("quick", {"command": "cheat", "name": "remove_ants", "color": "yellow"}),
                          ("quick", {"command": "cheat", "name": "add_food", "color": "red"}),
                          ("quick", {"command": "cheat", "name": "unknown"}),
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
        self.assertEqual({"cheat." + k for k in (*logical.MAP_CHEATS, "mystery", *logical.cheat_rows())},
                         {k for k in catalogue if k.startswith("cheat.")})
        used = {c["name"] for path in CASES.glob("cheat-*.json")
                for c in json.loads(path.read_text())["commands"] if c["command"] == "cheat"}
        self.assertEqual({"cheat." + k for k in used}, {k for k in catalogue if k.startswith("cheat.")})
        self.assertEqual(set(logical.cheat_rows().values()), set(range(23)))
        for key in (*logical.SPIDER_KEYS, "spider_walk", "spider_target", *logical.WARNINGS, *logical.WEIGHTS):
            self.assertIn(key.replace("_", ".", 1), catalogue)
        for key in (*logical.PATCHES, "queen_placement_mode"):
            self.assertIn("yard." + key, catalogue)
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


    def hits(self, case, step, *functions):
        source = HANDOFF / case / "logical-hits.log"
        self.assertEqual(logical.capture.sha(source), json.loads(EXPECTED.read_text())[case]["original_hits_sha256"])
        lines = set(source.read_text().splitlines())
        for name in functions:
            self.assertIn(f"{step} fn:{name}", lines)

    @unittest.skipUnless((HANDOFF / "full-victory/schedule.json").is_file(), "requires Full victory")
    def test_full_victory_before_the_world_resets(self):
        case = "full-victory"
        red, eliminated, waiting, reset = self.samples(case, 4672, 4673, 8384, 8385)
        self.assertEqual([s["colonies"]["red"]["yard_colony_total"] for s in (red, eliminated)], [1, 0])
        self.assertEqual(eliminated["yard"]["house_colonies"], 5)
        self.assertEqual((waiting["yard"]["house_colonies"], waiting["yard"]["for_sale"]), (24, 0))
        self.assertEqual((waiting["game"]["type"], reset["game"]["type"]), (2, 1))
        path = HANDOFF / case / "schedule.json"
        self.assertEqual(logical.capture.sha(path), json.loads(EXPECTED.read_text())[case]["schedule_sha256"])
        last = json.loads(path.read_text())["commands"][-1]
        self.assertEqual(last["victory"], dict(house_colonies=25, for_sale=1, red_colonies=0,
                                                score=3712990, score_tick=6073))
        self.assertEqual(last["outcome"], dict(black_won=True, chooser_tick=7873))
        self.hits(case, 8384, "DrawSimPayoff", "DrawForSale", "EndGameDialog", "CalcScore")

    @unittest.skipUnless((HANDOFF / "full-relocation/schedule.json").is_file(), "requires Full relocation")
    def test_loss_and_relocation_in_one_step(self):
        case = "full-relocation"
        before, after = [s["yard"] for s in self.samples(case, 44, 45)]
        self.assertEqual((before["active_patch"], after["active_patch"]), ([11, 8], [8, 6]))
        self.assertEqual([s["black_populations"][11][8] for s in (before, after)], [1, 0])
        self.assertEqual([s["black_populations"][8][6] for s in (before, after)], [7, 7])
        self.hits(case, 44, "YellowDeath", "SpecialXfer", "XferPatch")
        trace = (HANDOFF / case / "logical.log").read_text()
        scenario = json.loads((CASES / (case + ".json")).read_text())
        marker = "X 44 45 1562 8 6\n"
        self.assertIn(marker, trace)
        for replacement in ("", marker * 2, marker.replace("8 6", "8 7")):
            bad = Mock()
            bad.read_text.return_value = trace.replace(marker, replacement)
            with self.assertRaises(ValueError):
                logical.schedule(scenario, bad)

    @unittest.skipUnless((HANDOFF / "spider-commands/schedule.json").is_file(), "requires catalogue cases")
    def test_catalogue_effects(self):
        case = "spider-commands"
        frames = self.samples(case, 5, 281, 341, 451)
        self.assertEqual([s["player"]["special_mode"] for s in frames], [7, 6, 8, 0])
        spider = frames[1]["creatures"]["spider"]
        self.assertEqual((spider["target"], spider["mode"]), (1, 2))
        self.hits(case, 340, "SpiderScan")
        self.hits(case, 345, "DoLaserFire")
        self.hits("experimental-subtypes", 24, "ClearLifeB", "FillDirtB")
        self.hits("experimental-subtypes", 34, "ClearLifeR", "FillDirtR")
        self.hits("experimental-red-raid", 2, "StealFoodB")
        self.hits("experimental-red-raid", 5, "DoNestFightB")
        self.hits("cheat-map", 8, "MysteryButton")
        self.hits("cheat-keys", 1, "CheatKeys")
        self.hits("health-warnings", 1, "DoHealthSetY")
        self.hits("health-warnings", 2, "DoWarnSetB")
        self.assertEqual(self.samples("health-warnings", 2)[0]["player"]["warning_health"], 100)
        view, move = [s["yard"] for s in self.samples("full-yard-controls", 908, 917)]
        self.assertEqual((view["active_patch"], view["viewed_patch"]), ([11, 8], [8, 5]))
        self.assertEqual(move["active_patch"], [8, 5])
        levels = [s["colonies"]["allocation"] for s in self.samples("colony-weights", 3, 4, 5, 7, 8)]
        self.assertEqual([a["mode"] for a in levels[:3]], [[0, 65535, 0], [0, 0, 65535], [65535, 0, 0]])
        self.assertEqual([a["ideal_caste"] for a in levels[3:]], [[100, 0, 0, 0], [0, 100, 0, 0]])


if __name__ == "__main__":
    unittest.main()
