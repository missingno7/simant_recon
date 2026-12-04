"""Semantic oracle checks with synthetic DOS records and optional real replay."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import sys
import unittest
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dos import acceptance, run
from oracle import capture, commands, compare, decode, snapshot
FIXTURES = Path(__file__).parent / "fixtures/oracle"
ORACLE = ROOT / "oracle"


def fixture_save():
    spec = json.loads((FIXTURES / "projection.json").read_text())
    stream = bytearray(spec["length"])
    for offset, data in spec["patches"]:
        patch = bytes.fromhex(data)
        stream[offset:offset + len(patch)] = patch
    return bytes(stream)


def fixture_memory():
    """Place synthetic records at noncontiguous addresses in reverse SaveRec order."""
    base = 0x3000
    raw = bytearray(acceptance.DUMP_BYTES)
    addresses = {"gfx_screen_clip_list": 0x100}
    pattern = acceptance.SCREEN_CLIP_PATTERN
    raw[base + 0x100:base + 0x100 + len(pattern)] = pattern
    start = base + 0x1000
    for name, value in reversed(tuple(decode.save_records(fixture_save()).items())):
        if name == "(HistGraphColors + 20)":
            addresses["HistGraphColors"] = start - base - 20
        else:
            addresses[name] = start - base
        raw[start:start + len(value)] = value
        start += len(value) + 32

    addresses.update(LifeA=0x20000, LifeB=0x22000, LifeR=0x23000)
    raw[base + addresses["LifeA"] + 67] = 0xff
    raw[base + addresses["LifeB"] + 67] = 0x10
    raw[base + addresses["LifeR"] + 67] = 0x90
    live = {"simulation_lfsr": (0x24100, 2, 0x9abc), "runtime_lcg": (0x24104, 4, 0xf0f1f2f3),
            "outer_iteration": (0x24108, 4, 0x8123), "outer_phase": (0x2410c, 2, 0x3f),
            "software_tick": (0x24110, 4, 0xf1ff0102)}
    for offset, length, value in live.values():
        raw[base + offset:base + offset + length] = value.to_bytes(length, "little")
    raw[0x46c:0x470] = (0x1234).to_bytes(4, "little")
    raw[0x46c0:0x46c4] = b"\xe7\xe7\xe7\xe7"
    binding = decode.MemoryBinding(addresses, {key: value[:2] for key, value in live.items()})
    return raw, binding


class SnapshotTest(unittest.TestCase):
    def test_save_values_and_slot_identity(self):
        state = decode.decode_save(fixture_save())
        self.assertEqual(state["phase"], "save")
        self.assertIsNone(state["tick"])
        self.assertEqual(state["world"]["terrain"]["surface"][1][3], 0x51)
        self.assertEqual(state["world"]["pheromones"]["surface"]["red_trail"][1][4], 177)
        self.assertEqual(state["yard"]["red_populations"][2][3], 249)
        self.assertEqual(state["yard"]["generation_seeds"][3][2], 0x6123)
        fight, tombstone, egg = state["ants"]["surface"]
        self.assertEqual((fight["caste"], fight["direction"], fight["fight_frame"], fight["mode"]),
                         (14, None, 6, 10))
        self.assertEqual(fight["scratch"]["winner"],
                         {"colony": "red", "caste": 6, "direction": "E", "egg_age": None})
        self.assertIsNone(tombstone)
        self.assertIsNone(egg["direction"])
        self.assertEqual((egg["colony"], egg["caste"], egg["egg_age"]), ("red", 0, 5))
        nest = state["ants"]["black_nest"][0]
        self.assertEqual(nest["plane"], "black_nest")
        self.assertEqual(nest["scratch"]["nesting_phase"], 1)
        self.assertEqual(nest["scratch"]["carried_egg_age"], 5)
        self.assertEqual(state["player"]["goal_x"], -1)
        self.assertEqual((state["player"]["caste"], state["player"]["colony"]), (6, "red"))
        self.assertEqual(state["score"]["overall"], -2)
        self.assertEqual(state["clocks"]["game_time"], 0x875442f8)
        self.assertEqual(state["clocks"]["cycle"], 4096)
        self.assertEqual(state["options"]["music"], 0)
        self.assertEqual(state["options"]["sound_effects"], 1)
        self.assertEqual(state["presentation"]["show_caste_percent"], 1)
        self.assertIsNone(state["world"]["life"]["surface"])
        self.assertEqual(state["rng"], {"simulation_lfsr": None, "runtime_lcg": None})

    def test_memory_has_life_and_both_rngs_without_save_fallback(self):
        raw, binding = fixture_memory()
        state = binding.decode(raw)
        self.assertEqual(state["phase"], "memory")
        self.assertEqual([state["world"]["life"][plane][1][3] for plane in snapshot.PLANES],
                         [0xff, 0x10, 0x90])
        self.assertEqual(state["rng"], {"simulation_lfsr": 0x9abc, "runtime_lcg": 0xf0f1f2f3})
        self.assertEqual(state["clocks"]["outer_iteration"], 0x8123)
        self.assertEqual(state["clocks"]["software_tick"], 0xf1ff0102)
        self.assertEqual(state["clocks"]["bios_tick"], 0x1234)
        control = compare.compare([decode.decode_save(fixture_save())], [state], shared=True)
        self.assertEqual(control["status"], "EQUAL")
        self.assertIn("world.life.surface", control["skipped_unavailable"])
        self.assertIn("rng.runtime_lcg", control["skipped_unavailable"])

    def test_malformed_observations(self):
        save = fixture_save()
        for value in (save[:-1], save + b"\0"):
            with self.assertRaisesRegex(ValueError, "requires 48386 bytes"):
                decode.decode_save(value)
        invalid = bytearray(save)
        invalid[48132:48134] = (1001).to_bytes(2, "little")
        with self.assertRaisesRegex(ValueError, "slot bound"):
            decode.decode_save(invalid)
        raw, binding = fixture_memory()
        raw[0x5000:0x5010] = acceptance.SCREEN_CLIP_PATTERN
        with self.assertRaisesRegex(ValueError, "nonunique"):
            binding.decode(raw)

    @unittest.skipUnless(importlib.util.find_spec("jsonschema"), "JSON Schema validator missing")
    def test_public_schema_and_projection_match(self):
        from jsonschema import Draft202012Validator

        spec = json.loads((ORACLE / "schema/snapshot-v1.json").read_text())
        self.assertEqual(spec, snapshot.snapshot_schema())
        Draft202012Validator.check_schema(spec)
        raw, binding = fixture_memory()
        for item in (decode.decode_save(fixture_save()), binding.decode(raw, tick=1), binding.decode(raw)):
            Draft202012Validator(spec).validate(item)


class CompareTest(unittest.TestCase):
    def setUp(self):
        raw, binding = fixture_memory()
        self.original = [binding.decode(raw, tick=i) for i in (1, 2, 3)]

    def test_first_tick_and_paths(self):
        candidate = copy.deepcopy(self.original)
        candidate[1]["ants"]["surface"][0]["scratch"]["winner"]["direction"] = "SE"
        candidate[1]["world"]["terrain"]["surface"][1][3] = 157
        candidate[2]["clocks"]["cycle"] = 20
        result = compare.compare(iter(self.original), iter(candidate), detail=3)
        first = result["first_difference"]
        self.assertEqual(first, {"tick": 2, "subsystem": "ants",
                                 "field": "ants.surface[0].scratch.winner.direction",
                                 "reference": "E", "candidate": "SE"})
        second = result["differences_at_first_tick"][1]
        self.assertEqual((second["field"], second["reference"], second["candidate"]),
                         ("world.terrain.surface[1][3]", 81, 157))
        self.assertEqual(len(result["differences_at_first_tick"]), 2)

    def test_length_missing_and_role(self):
        candidate = copy.deepcopy(self.original)
        candidate[0]["presentation"]["show_mode_percent"] ^= 1
        self.assertEqual(compare.compare(self.original, candidate)["first_difference"]["subsystem"],
                         "presentation")
        visible = compare.compare(self.original, candidate, include_presentation=False)
        self.assertEqual(visible["status"], "EQUAL")
        shortened = compare.compare(self.original, self.original[:-1])
        self.assertEqual(shortened["first_difference"]["tick"], 3)
        self.assertEqual(shortened["first_difference"]["missing"], "candidate")

    def test_live_null_and_tombstone_have_different_meanings(self):
        candidate = copy.deepcopy(self.original)
        candidate[0]["rng"]["runtime_lcg"] = None
        self.assertEqual(compare.compare(self.original, candidate)["first_difference"]["field"],
                         "rng.runtime_lcg")
        candidate[0]["ants"]["surface"][0] = None
        scoped = compare.compare(self.original, candidate, shared=True)
        self.assertEqual(scoped["first_difference"]["field"], "ants.surface[0]")

    def test_bad_tick_cannot_create_an_equal_sequence(self):
        bad = copy.deepcopy(self.original)
        bad[1]["tick"] = 3
        with self.assertRaisesRegex(ValueError, "expected observation tick 2"):
            compare.compare(self.original, bad)

    def test_verification_scope_and_input_provenance(self):
        from oracle.verification import CONTROLLED, INDEPENDENT, REPLAYED

        inputs = (INDEPENDENT, CONTROLLED)
        exact = compare.compare(self.original, self.original, inputs=inputs)
        self.assertEqual(exact["verification"], {"level": 3, "inputs": list(inputs),
                                                "independent_equivalence": True})
        replay = compare.compare(self.original, self.original, inputs=(*inputs, REPLAYED))
        self.assertEqual(replay["status"], "REPLAY_MATCH")
        self.assertFalse(replay["verification"]["independent_equivalence"])
        filtered = compare.compare(self.original, self.original, inputs=inputs,
                                   include_presentation=False)
        self.assertFalse(filtered["verification"]["independent_equivalence"])
        saved = decode.decode_save(fixture_save())
        integration = compare.compare([saved], [saved], inputs=(CONTROLLED,))
        self.assertEqual(integration["verification"]["level"], 6)
        self.assertFalse(integration["verification"]["independent_equivalence"])


@unittest.skipUnless(importlib.util.find_spec("jsonschema"), "JSON Schema validator missing")
class CommandsTest(unittest.TestCase):
    def test_historical_event_order(self):
        from jsonschema import Draft202012Validator

        Draft202012Validator.check_schema(json.loads(commands.SCHEMA.read_text()))
        for name in ("new-game-save", "quick-game"):
            doc = json.loads((ORACLE / f"scenarios/{name}.json").read_text())
            expected = commands.raw_script(ROOT / f"dos/scenarios/{name}.scr")
            self.assertEqual([event.line() for _, event in commands.compile_commands(doc)],
                             [event.line() for event in expected])

    def test_tile_and_calibration(self):
        tile = {"plane": "surface", "x": 58, "y": 49}
        view = {"plane": "surface", "tile_x": 54, "tile_y": 46, "tile_size": 16,
                "left": 226, "top": 185, "columns": 15, "rows": 10}
        result = commands.adapt({"command": "dig", "at_ms": 65000,
                                 "tile": tile, "dos": {"dos_viewport": view}})
        self.assertEqual([row.line() for row in result], [
            "65000 mouse_move -1280 -960", "65100 mouse_move 596 482",
            "65300 mouse_button 0 down", "65450 mouse_button 0 up",
            "65520 mouse_button 0 down", "65600 mouse_button 0 up",
        ])
        with self.assertRaisesRegex(ValueError, "must already be displayed"):
            commands.tile_pixel(tile, {**view, "plane": "black_nest"})

    def test_speed_pause_options_and_load_bindings(self):
        for command, lines in (
            ({"command": "speed", "speed": "ultra"},
             ["1000 key f6", "2100 mouse_move 640 200", "2300 mouse_button 0 down"]),
            ({"command": "pause_toggle"},
             ["1100 mouse_move 80 350", "1300 mouse_button 0 down"]),
            ({"command": "toggle_option", "option": "auto_center",
              "dos": {"menu_ms": 2000, "item_pixel": [245, 30]}},
             ["1000 key f5", "3100 mouse_move 490 60"]),
            ({"command": "load", "name": "A.ANT",
              "dos": {"select_ms": 7000, "file_row_pixel": [194, 130]}},
             ["1000 keydown lctrl", "1100 key l", "8100 mouse_move 388 260",
              "8520 mouse_button 0 down"]),
        ):
            with self.subTest(command=command["command"]):
                actual = [event.line() for event in commands.adapt({"at_ms": 1000, **command})]
                self.assertEqual([line for line in actual if line in lines], lines)

    def test_dispatch_bracketing_and_equal_timestamps(self):
        events = [(0, commands.Event(100, "keydown", ("lctrl",))),
                  (1, commands.Event(300, "keyup", ("lctrl",)))]
        log = ["100.000000 keydown lctrl", "300.000000 keyup lctrl"]
        timings = capture.input_timing(log, events, [90.0, 100.0, 150.0])
        self.assertEqual((timings[0]["prior_steps_min"], timings[0]["prior_steps_max"]), (1, 2))
        capture.require_timing([{}, {"after_step": 3}], timings)
        with self.assertRaisesRegex(ValueError, "expected 2 prior steps"):
            capture.require_timing([{"after_step": 2}], timings)


def dos_available():
    if os.name != "nt" or os.environ.get("SIMANT_ORACLE_E2E") != "1":
        return False
    runners = json.loads((ROOT / "layout/toolchain.json").read_text())["runners"]
    return ((ROOT / "assets/SIMANT.EXE").is_file()
            and all((ROOT / "assets" / file).is_file() for file in run.RESOURCES)
            and all(Path(runners[name]["path"]).is_file()
                    for name in ("dosbox-x-acceptance", "dosbox-x-observation")))



@unittest.skipUnless(dos_available(), "enable SIMANT_ORACLE_E2E=1 with the original and pinned Windows DOSBox-X")
class ReplayTest(unittest.TestCase):
    def test_raw_and_semantic_original_replay(self):
        root = ROOT / "build/workers/oracle-1" / ("e2e-" + uuid4().hex[:8])
        # record() installs the existing private desktop for the opt-in test
        # process. Subsequent captures reuse it.
        capture.record(root / "raw", scenario=ROOT / "dos/scenarios/new-game-save.json", host_seconds=180)
        capture.record(root / "semantic", semantic=ORACLE / "scenarios/new-game-save.json", host_seconds=180)
        left, right = root / "raw", root / "semantic"
        verdict = compare.compare(compare.sequence(left / "snapshots.jsonl"),
                                  compare.sequence(right / "snapshots.jsonl"))
        self.assertEqual(verdict["status"], "EQUAL", verdict)
        self.assertGreater(verdict["observations_compared"], 35)
        raw_save = (left / "guest/A.ANT").read_bytes()
        self.assertEqual(raw_save, (right / "guest/A.ANT").read_bytes())
        saved = decode.decode_save(raw_save)
        memory = decode.decode_memory((right / "guest/exec-post.35.bin").read_bytes())
        shared = compare.compare([saved], [memory], shared=True)
        self.assertEqual(shared["status"], "EQUAL", shared)
        for path in (left, right):
            for item in compare.sequence(path / "snapshots.jsonl"):
                self.assertEqual(item["clocks"]["game_time"], item["tick"])
                self.assertEqual(item["game"]["type"], 2)
                self.assertIsNotNone(item["rng"]["runtime_lcg"])


if __name__ == "__main__":
    unittest.main()
