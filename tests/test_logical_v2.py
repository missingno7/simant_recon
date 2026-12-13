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
                for key in ("snapshots", "schedule", "logical_trace", "invariants", "original_hits",
                            "line_hits", "extra_line_hits"):
                    self.assertRegex(row[key + "_sha256"], r"^[0-9a-f]{64}$")

    def test_directed_admission_is_bounded(self):
        for game, cmd in (("quick", {"command": "tool", "tool": "dig"}),
                          ("experimental", {"command": "tool", "tool": "return"}),
                          ("experimental", {"command": "experiment", "x": 1, "y": 2}),
                          ("quick", {"command": "recruit", "count": 10}),
                          ("quick", {"command": "release", "all": 1}),
                          ("quick", {"command": "edit_scent", "layer": "surface"}),
                          ("quick", {"command": "switch_tools", "window": "edit", "experimental": False}),
                          ("quick", {"command": "center_tile", "x": 128, "y": 2}),
                          ("quick", {"command": "info_link", "x": 9, "y": 6, "resource": -912}),
                          ("quick", {"command": "info_popup", "x": 9, "y": 200, "resource": 912}),
                          ("experimental", {"command": "experiment_alt", "x": 2, "y": 2}),
                          ("experimental", {"command": "inspect", "x": 2, "y": 2}),
                          ("experimental", {"command": "alarm_toggle"}),
                          ("experimental", {"command": "center"}),
                          ("quick", {"command": "quit", "discard": True}),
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

    def test_map_center_clamps_and_requires_exact_origin(self):
        cmd = dict(command="center_tile", x=127, y=2)
        before = dict(windows=["map"])
        after = dict(windows=["edit"], MapPlane=1, MapPnt=106, MapY=0,
                     edit_view_columns_tiles=22, edit_view_rows_tiles=21)
        self.assertTrue(logical.command_result(cmd, before, after))
        for delta in (dict(MapPnt=105), dict(MapY=1), dict(windows=["map"])):
            self.assertFalse(logical.command_result(cmd, before, {**after, **delta}))

    def test_quit_needs_last_boundary_and_discard(self):
        scenario = self.scenario()
        cmd = dict(command="quit", after_step=scenario["steps"], discard=True)
        scenario["commands"].append(cmd)
        logical.prepare(scenario)
        for changes in (dict(discard=False), dict(idle_passes=1), dict(after_step=0)):
            scenario["commands"][-1] = {**cmd, **changes}
            with self.assertRaises(ValueError):
                logical.prepare(scenario)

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
                terminal = dict(scenario, commands=scenario["commands"] + [
                    dict(command="quit", after_step=2, discard=True)])
                pumps = [f"T 2 2 {1065+i} main+2e3" for i in range(1, 4)]
                end = rows + pumps + ["F 2 2 1068", "A 0 2 0 3 1068"]
                for tail in ([], ["J 2 3 1068 1"], ["J 2 2 1068 0"], ["J 2 3 1069 0"]):
                    trace.read_text.return_value = "\n".join(end + tail)
                    with self.assertRaises(ValueError):
                        logical.schedule(terminal, trace)
                trace.read_text.return_value = "\n".join(end + ["J 2 3 1068 0"])
                self.assertEqual(logical.schedule(terminal, trace)["commands"][-1]["exit_status"], 0)
            else:
                with self.assertRaises(ValueError):
                    logical.schedule(scenario, trace)


class CaptureChecks:
    """Check that the intended situations occurred, independently of digest equality."""

    def samples(self, name, *ticks):
        source = HANDOFF / name / "snapshots.jsonl"
        self.assertEqual(logical.capture.sha(source), json.loads(EXPECTED.read_text())[name]["snapshots_sha256"])
        with source.open() as stream:
            return [json.loads(line) for i, line in enumerate(stream, 1) if i in ticks]

    def hits(self, case, step, *functions):
        source = HANDOFF / case / "logical-hits.log"
        self.assertEqual(logical.capture.sha(source), json.loads(EXPECTED.read_text())[case]["original_hits_sha256"])
        lines = set(source.read_text().splitlines())
        for name in functions:
            self.assertIn(f"{step} fn:{name}", lines)


@unittest.skipUnless((HANDOFF / "queen-live-tail/snapshots.jsonl").is_file(), "requires queen live captures")
class QueenLiveTest(CaptureChecks, unittest.TestCase):
    def test_tail_rewrites_x_but_leaves_the_move_and_scent_in_other_grids(self):
        case = "queen-live-tail"
        self.hits(case, 19, "CheatKeys")
        before, hit, moved, compact, again, last, gone = self.samples(case, 123, 124, 125, 128, 256, 620, 621)
        self.assertEqual(len(before["ants"]["surface"]), 96)
        self.assertEqual([(a["x"], a["y"]) for a in hit["ants"]["red_nest"] if a and a["x"] >= 64],
                         [(66, 32), (65, 32)] * 2)
        self.assertEqual([(r["ants"]["surface"][i]["x"], r["ants"]["surface"][i]["y"])
                          for r, i in [(hit, 96), (moved, 96), (compact, 29), (again, 1), (last, 1)]],
                         [(234, 17), (234, 17), (233, 16), (233, 13), (234, 8)])
        self.assertEqual([(r["world"]["life"]["red_nest"][41][17],
                           r["world"]["pheromones"]["surface"]["black_trail"][52][8])
                          for r in (hit, moved)], [(0, 0), (22, 119)])
        self.assertEqual([(r["world"]["life"]["red_nest"][42][8],
                           r["world"]["life"]["red_nest"][41][9])
                          for r in (last, gone)], [(22, 133), (0, 133)])
        self.assertIsNone(gone["ants"]["surface"][1])

    def test_homing_worker_walks_back_into_range(self):
        case = "queen-live-homing"
        self.hits(case, 2, "CheatKeys")
        hit, turn, shifted, edge, valid = self.samples(case, 47, 48, 512, 815, 816)
        ant = hit["ants"]["surface"][1]
        self.assertEqual((ant["x"], ant["y"], ant["mode"], ant["direction"]), (226, 29, 4, "S"))
        self.assertEqual([r["world"]["life"]["red_nest"][34][29] for r in (hit, turn)], [148, 147])
        self.assertEqual([a["mode"] for a in shifted["ants"]["surface"][:2]], [4, 2])
        self.assertEqual([r["ants"]["surface"][0]["x"] for r in (shifted, edge, valid)], [226, 128, 127])

    def test_row_wrap_follows_the_untruncated_life_store(self):
        case = "queen-live-row"
        self.hits(case, 1, "CheatKeys")
        hit, turn, shifted, edge, wrap = self.samples(case, 52, 53, 128, 198, 199)
        ant = hit["ants"]["surface"][12]
        self.assertEqual((ant["x"], ant["y"], ant["mode"], ant["direction"]), (22, 226, 2, "SE"))
        self.assertEqual([r["world"]["life"]["surface"][25][34] for r in (hit, turn)], [0, 52])
        self.assertEqual([r["ants"]["surface"][4]["y"] for r in (shifted, edge, wrap)], [226, 255, 0])
        self.assertEqual(wrap["ants"]["surface"][4]["x"], 48)
        self.assertEqual([wrap["world"]["life"]["surface"][x][0] for x in (48, 52)], [0, 52])


@unittest.skipUnless((HANDOFF / "load-yard-over-map/schedule.json").is_file(), "requires edge captures")
class EdgeTest(CaptureChecks, unittest.TestCase):
    def commands(self, case):
        path = HANDOFF / case / "schedule.json"
        self.assertEqual(logical.capture.sha(path), json.loads(EXPECTED.read_text())[case]["schedule_sha256"])
        return json.loads(path.read_text())["commands"]

    def test_outlying_queens_survive_reload(self):
        for color, make in (("black", "MakeBlkQueen"), ("red", "MakeRedQueen")):
            case = f"cheat-{color}-queen-edge"
            self.hits(case, 0, "CheatKeys", make)
            self.hits(case, 4, "LoadGame", "DoLoadInitializations")
            frames = self.samples(case, *range(1, 21))
            self.assertEqual([s["clocks"]["game_time"] for s in frames[3:5]], [4, 3])
            for s in frames:
                pair = s["ants"][color + "_nest"][2:4]
                self.assertEqual([(a["x"], a["y"], a["caste"], a["mode"], a["direction"]) for a in pair],
                                 [(66, 32, 12, 9, "E"), (65, 32, 13, 9, "E")])
                if color == "black":
                    red = s["world"]["life"]["red_nest"]
                    self.assertEqual((red[2][32], red[1][32]), (98, 106))

    @unittest.skipUnless((HANDOFF / "cheat-queen-crossing/schedule.json").is_file(), "requires queen crossing")
    def test_westward_queen_reversal(self):
        case = "cheat-queen-crossing"
        self.hits(case, 52, "CheatKeys")
        self.hits(case, 56, "DoLoadInitializations")
        left, right, pair, loaded, before, turn, restored = self.samples(case, 52, 53, 54, 57, 187, 188, 189)
        self.assertEqual([(s["player"]["plane"], s["player"]["x"]) for s in (left, right)], [(1, 62), (1, 63)])
        for s in (pair, loaded, before, turn, restored):
            red = s["ants"]["red_nest"][5:7]
            self.assertEqual([(a["x"], a["y"]) for a in red], [(65, 32), (64, 32)])
        for s, expected in ((before, [(64, "E"), (63, "E")]), (turn, [(63, "W"), (64, "W")])):
            black = s["ants"]["black_nest"][5:7]
            self.assertEqual([(a["x"], a["direction"]) for a in black], expected)
        life = [s["world"]["life"] for s in (before, turn, restored)]
        self.assertEqual([(g["black_nest"][63][32], g["red_nest"][0][32]) for g in life],
                         [(106, 98), (0, 110), (102, 110)])

    def test_surface_click_from_either_nest(self):
        for case, nest in (("walk-across-planes", 2), ("walk-from-red-nest", 3)):
            plane, walk = self.commands(case)[-2:]
            for cmd in (plane, walk):
                state = cmd["result"]
                self.assertEqual((state["MapPlane"], state["MePlane"]), (1, nest))
            self.assertEqual(walk["end"] - walk["start"], 6)
            self.assertEqual([walk["result"][k] for k in ("MeCmd", "MeMoveMe", "MeGoalPlane", "MeGoalX", "MeGoalY")],
                             [0, 1, 1, 66, 32])
        self.hits("walk-across-planes", 0, "processEdit", "IsItYellow", "SetGoalsY")

    def test_yard_load_over_open_map(self):
        case = "load-yard-over-map"
        saved, reset = self.samples(case, 1, 2)
        self.assertEqual((saved["game"]["map_mode"], reset["game"]["type"]), (0, 1))
        self.assertEqual(saved["colonies"]["red"]["population_by_caste"][5], 1)
        self.assertFalse(any(a and a["caste"] == 12 for a in saved["ants"]["red_nest"]))
        save, opened, load, pause, choice = self.commands(case)[-5:]
        self.assertEqual(save["result"]["windows"], ["yard", "edit", "behavior", "caste"])
        self.assertEqual(opened["result"]["windows"], ["map", "edit", "behavior", "caste"])
        self.assertEqual(load["result"]["windows"], ["edit", "map", "behavior", "caste"])
        self.assertEqual((load["result"]["GamePaused"], pause["result"]["GamePaused"]), (1, 0))
        self.assertEqual((load["start"], load["end"]), (1873, 2413))
        self.assertEqual(choice["outcome"], dict(black_won=True, chooser_tick=4213))
        self.hits(case, 1, "LoadGame", "DoLoadInitializations", "FullCount", "MapToYard")


@unittest.skipUnless((HANDOFF / "rain-drowning/logical-hits.log").is_file() and
                     (HANDOFF / "results.json").is_file(), "requires local directed DOS handoff")
class EncounterTest(CaptureChecks, unittest.TestCase):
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

    def test_nest_floods_and_colony_starvation(self):
        for side, entry, step in (("black", "DoDrownB", 19), ("red", "DoDrownR", 24)):
            case = "rain-" + side + "-residents"
            self.hits(case, step, entry)
            flooded, drained = self.samples(case, 32, 380)
            self.assertEqual(flooded["yard"]["rain_on"], 1)
            self.assertTrue(any(ant and ant["mode"] == 17 and ant["y"] == 61
                                for ant in flooded["ants"][side + "_nest"]))
            self.assertEqual(drained["yard"]["rain_on"], 0)
        first, starving, lost = [s["colonies"]["black"] for s in
                                 self.samples("colony-starvation", 1, 3200, 3550)]
        self.assertEqual((first["health"], starving["health"]), (100, 0))
        self.assertGreater(starving["population"], 0)
        self.assertEqual((lost["health"], lost["population"], lost["yard_colony_total"],
                          lost["queen_and_eggs"]["queens"]), (0, 0, 0, 0))

    def test_founded_full_game_loss(self):
        case = "full-red-victory"
        founded, exhausted, last, reset = self.samples(case, 56, 81, 192, 193)
        self.assertEqual(founded["colonies"]["black"]["queen_and_eggs"]["queens"], 1)
        self.assertEqual(exhausted["colonies"]["black"]["health"], 0)
        self.assertEqual([last["colonies"][side]["queen_and_eggs"]["queens"]
                          for side in ("black", "red")], [0, 1])
        self.assertEqual([s["game"]["type"] for s in (last, reset)], [2, 1])
        self.hits(case, 192, "EndGameDialog", "CalcScore")
        schedule = json.loads((HANDOFF / case / "schedule.json").read_text())
        self.assertIs(schedule["commands"][-1]["outcome"]["black_won"], False)

    def test_yard_and_ant_encounters(self):
        self.hits("yard-rain", 1, "DrawRain")
        self.hits("yard-cat", 2, "FollowCatDir")
        self.hits("yard-cat", 4, "DrawSimCat", "DrawDog")
        self.hits("yard-mower-view", 1342, "MowerFall")
        approaching, departing = self.samples("yard-bird-swarm", 928, 936)
        self.assertEqual([s["creatures"]["bird"]["active"] for s in (approaching, departing)], [1, 2])
        self.assertEqual([s["yard"]["swarm"]["black"]["count"] for s in (approaching, departing)], [5, 3])
        self.hits("red-emergency-attack", 3, "StartAttack")
        self.hits("red-emergency-attack", 12, "DoAttackAnt")
        self.hits("isolated-raiders", 2, "RaidOutB")
        self.hits("isolated-raiders", 4, "RaidOutR")
        self.hits("surface-pursuit", 22, "GetDefendDir")
        self.hits("experimental-alarm", 3, "DoToAlarm")
        self.hits("experimental-pit-removal", 1, "FindInLionList")
        self.hits("full-house-combat", 65, "FillMapLegs", "DigOutRNest")
        room, surface = self.samples("full-house-combat", 72, 128)
        self.assertEqual(room["yard"]["active_patch"], [0, 8])
        self.assertEqual((room["player"]["plane"], surface["player"]["plane"]), (2, 1))

    def test_release_in_each_nest(self):
        self.hits("nest-return", 5, "UnRecruit")
        returned, = self.samples("nest-return", 6)
        self.assertEqual(sum(bool(ant and ant["mode"] == 0) for ant in returned["ants"]["black_nest"]), 2)
        self.hits("nest-pursuit", 169, "StayInR")
        self.hits("nest-pursuit", 184, "UnRecruit")
        before, after = self.samples("nest-pursuit", 184, 185)
        self.assertEqual(before["player"]["plane"], 3)
        def black_modes(step):
            return [ant["mode"] for ant in step["ants"]["red_nest"] if ant and ant["colony"] == "black"]
        self.assertIn(6, black_modes(before))
        self.assertNotIn(6, black_modes(after))
        self.assertIn(7, black_modes(after))

    def test_window_controls_and_terminal_exit(self):
        self.hits("edit-minimap", 1, "OpenMiniMapWin")
        self.hits("info-navigation", 4, "PopUpInfoWindow")
        self.hits("help-and-population", 1, "DoWinHelp")
        self.hits("help-and-population", 4, "DrawCastePopUp")
        self.hits("inspect-ant", 2, "MagnifyMenu")
        self.hits("player-help", 1, "AntMenu", "YellowHelp")
        self.hits("player-centering", 1, "CenterAnt")
        self.hits("player-centering", 2, "DoTab")
        self.hits("map-scrolling", 1, "MapAreaEvent")
        self.hits("walk-alarm", 1, "SetAlarmDropState")
        self.assertEqual([s["player"]["drop_alarm"] for s in self.samples("walk-alarm", 1, 8, 16)], [0, 1, 0])
        self.hits("edit-scent-layers", 1, "EditScentMenu")
        self.hits("release-followers", 5, "UnRecruit")
        self.hits("switch-tools", 4, "MapToolsMenu")
        self.hits("quit-game", 2, "MenuQuit")
        self.hits("quit-game", 24, "app_cleanup_and_exit")
        trace = (HANDOFF / "quit-game/logical.log").read_text().splitlines()
        self.assertEqual(trace[-1], "J 24 25 1068 0")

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
