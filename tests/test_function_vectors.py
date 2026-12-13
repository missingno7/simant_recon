"""Offline contracts plus the original-only smoke tests when assets are available."""
from copy import deepcopy
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from jsonschema import Draft202012Validator, ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from function_vector_consumer import audit_draws, check, unpack
from oracle import vectors
from oracle.vector_blocks import Coverage
from oracle.vector_cases import Spec, random_cases
from oracle.vector_layout import EXPORT, Layout, document, project, sha

SCHEMA = document(ROOT / "oracle/schema/function-vectors-v1.json")
VALIDATOR = Draft202012Validator(SCHEMA)


def fixture():
    # Pick up the last unit. S=1 advances to 2, exposing floor 2.
    return {
        "schema": "simant-function-vectors-v1", "function": "PickupFoodB",
        "source": "src/simulation/food_water_counts.c", "cases": [{
            "id": "last-unit", "portable": True,
            "arguments": [{"name": "x", "type": "i16", "value": 4},
                          {"name": "y", "type": "i16", "value": 2}],
            "outputs": {}, "return_type": "void", "return": None,
            "pre": [{"name": "MapB", "index": 258, "type": "u8", "values": [16]},
                    {"name": "FoodB", "index": 0, "type": "i16", "values": [3]}],
            "post": [{"name": "MapB", "index": 258, "type": "u8", "values": [2]},
                     {"name": "FoodB", "index": 0, "type": "i16", "values": [2]}],
            "rng_before": {"S": 1, "R": 23}, "rng_after": {"S": 2, "R": 23},
            "draws": [{"stream": "S", "primitive": "SRand8", "mask": 7, "result": 2}],
            "effects": [], "unchanged_writes": [], "unbound": [], "dispatch": [], "inputs": [],
            "executed": ["PickupFoodB", "SRand8"], "references": ["MapB"],
            "blocks": {"PickupFoodB": [0], "SRand8": [0]}, "stack_check": False,
        }]
    }


def negative_controls(test, case):
    check("PickupFoodB", case)
    for field in ("pre", "draws", "post"):
        changed = deepcopy(case)
        row = changed[field][0]
        if field == "draws":
            row["result"] ^= 1
        else:
            row["values"][0] ^= 1
        with test.subTest(field=field), test.assertRaises(AssertionError):
            check("PickupFoodB", changed)


class Offline(unittest.TestCase):
    def test_only_exact_switch_reads_are_code(self):
        cfg = Coverage(None)
        row = dict(name="Test")
        cfg.graphs["Test"] = (row, {10: (), 30: (), 50: ()})
        cfg.dispatch["Test"][12] = (16, (50, 30))
        self.assertEqual(cfg.switch(row, 12, 18, 30), dict(function="Test", table=0, index=1, block=1))
        for pc, addr in ((11, 18), (12, 15), (12, 17), (12, 20)):
            self.assertIsNone(cfg.switch(row, pc, addr, 30))
        with self.assertRaises(ValueError):
            cfg.switch(row, 12, 18, 50)

    def test_platform_width(self):
        data = fixture()
        flags = dict(name="bios_keyboard_flags", width=8, value=255)
        data["cases"][0]["inputs"].append(flags)
        VALIDATOR.validate(data)
        for width, value in ((32, 1), (8, 256), (8, -1)):
            flags.update(width=width, value=value)
            with self.assertRaises(ValidationError):
                VALIDATOR.validate(data)

    def test_schema_and_controls(self):
        Draft202012Validator.check_schema(SCHEMA)
        data = fixture()
        VALIDATOR.validate(data)
        case = data["cases"][0]
        negative_controls(self, case)
        case["draws"][0]["stream"] = "R"
        with self.assertRaises(ValidationError):
            VALIDATOR.validate(data)
        case["draws"][0]["stream"] = "S"
        case["unbound"].append(dict(segment=20, offset=0, size=1, read=True, write=False))
        with self.assertRaises(ValidationError):
            VALIDATOR.validate(data)
        case["portable"] = False
        VALIDATOR.validate(data)
        case["pre"][0]["values"] = [256]
        with self.assertRaises(ValidationError):
            VALIDATOR.validate(data)

    def test_indices_and_record_members(self):
        def array(n, t):
            return dict(kind="array", dimension=str(n), of=t)

        def row(name, off, size, t):
            return dict(name=name, address=dict(segment=1, offset=off),
                        size_bytes=dict(bytes=size), type=dict(c_type=t))

        byte = dict(kind="scalar", name="unsigned char")
        pair = dict(kind="struct", record="point")
        records = {"point": dict(fields=[dict(name=axis, type=dict(kind="scalar", name="signed int"), bits=None)
                                         for axis in ("x", "y")])}
        data = [row("P", 0, 8, array(2, pair)), row("M", 8, 6, array(2, array(3, byte)))]
        layout = Layout(data, records, {"P": dict(seg=1, off=0), "M": dict(seg=1, off=8)})
        self.assertEqual(list(layout.patch(("P", 1, "y"), -2)), [(22, b"\xfe\xff")])
        self.assertEqual(layout.by_byte[29].index, 5)
        before = bytearray(32)
        before[22:24] = b"\xfe\xff"
        after = before.copy()
        after[29] = 45
        result = project(layout, {22, 23}, {22, 23, 29, 30, 31}, before, after)
        self.assertEqual(result["pre"], [dict(name="P", index=1, field="y", type="i16", values=[-2])])
        self.assertEqual(result["unchanged_writes"], result["pre"])
        self.assertEqual(result["post"], [dict(name="M", index=5, type="u8", values=[45])])
        self.assertFalse(result["portable"])
        self.assertEqual(result["unbound"], [dict(segment=1, offset=14, size=2, read=False, write=True)])
        with self.assertRaises(KeyError):
            list(layout.patch(("M", 6), 0))
        with self.assertRaises(ValueError):
            list(layout.patch(("M", 0), 256))
        # A partial overlap cannot establish either of two aliases.
        layout = Layout([row("P", 0, 4, pair), row("Q", 1, 1, byte)], records,
                        {"P": dict(seg=1, off=0), "Q": dict(seg=1, off=1)})
        self.assertNotIn(16, layout.by_byte)
        self.assertNotIn(17, layout.by_byte)
        self.assertEqual(layout.by_byte[18].field, "y")

    def test_all_game_types_have_three_seed_pairs(self):
        for name in ("RandYard", "RandWorld"):
            for game in range(4):
                seeds = {c.seed for c in vectors.cases() if c.name == name and c.changes["CurGameType"] == game}
                self.assertGreaterEqual(len(seeds), 3)

    def test_room_and_death_selectors(self):
        for name, count in (("MakeHousePatch", 38), ("YellowDeath", 11)):
            self.assertEqual({s.args[0] for s in vectors.cases() if s.name == name}, set(range(count)))

    @unittest.skipUnless(os.environ.get("SIMANT_VECTOR_DIR"), "set SIMANT_VECTOR_DIR for a complete handoff")
    def test_published_vectors(self):
        directory = Path(os.environ["SIMANT_VECTOR_DIR"])
        manifest = document(directory / "manifest.json")
        self.assertEqual(set(manifest["files"]) | {"manifest.json"}, {p.name for p in directory.glob("*.json")})
        functions = document(directory / "coverage.json")["functions"]
        hits = {name: set() for name in functions}
        for filename, digest in manifest["files"].items():
            path = directory / filename
            self.assertEqual(sha(path.read_bytes()), digest, filename)
            if filename == "coverage.json":
                continue
            data = document(path)
            VALIDATOR.validate(data)
            name, cases = data["function"], data["cases"]
            self.assertEqual(name, path.stem)
            self.assertEqual(len({case["id"] for case in cases}), len(cases))
            self.assertEqual(len(cases), functions[name]["cases"])
            portable = sum(case["portable"] for case in cases)
            self.assertEqual(portable, functions[name]["portable"])
            if manifest["cross_check"] == "portable" and portable:
                self.assertEqual(manifest["canonical_checks"][name]["cases"], portable)
            for case in cases:
                self.assertEqual(name, case["executed"][0])
                self.assertEqual(set(case["executed"]), set(case["blocks"]))
                self.assertEqual(len(case["inputs"]), len({v["name"] for v in case["inputs"]}))
                for event in case["dispatch"]:
                    owner = event["function"]
                    table = functions[owner]["dispatch_tables"][event["table"]]
                    self.assertLess(event["index"], table["words"])
                    self.assertIn(event["block"], case["blocks"][owner])
                for callee, ids in case["blocks"].items():
                    hits[callee].update(ids)
                self.assertTrue(all(e["callee"] not in case["executed"] for e in case["effects"]))
        for name, row in functions.items():
            self.assertEqual(len(hits[name]), row["blocks_covered"], name)
            missing = set(range(row["blocks_total"])) - hits[name]
            self.assertEqual(missing, {block["id"] for block in row["uncovered"]}, name)
            self.assertEqual(len(row["starts"]), row["blocks_total"])


@unittest.skipUnless((ROOT / "assets/SIMANT.EXE").exists(), "requires original assets")
class Original(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from oracle.vector_machine import Environment
        # A previous checkout can leave an index with valid old hashes. Build
        # current inputs before vector_layout checks its registry bindings.
        subprocess.run([sys.executable, "tools/export.py", "--no-verify-fixups"], cwd=ROOT, check=True)
        cls.environment = Environment

    def test_original_rng(self):
        # No capture required for the pure register and seed contracts.
        env = self.environment(EXPORT, None, 1)
        for i, spec in enumerate(random_cases()):
            spec.label = f"rng-{i}"
            if spec.name == "GetRRandSeed":
                continue  # physical memory input
            case = env.run(spec)
            check(spec.name, case)
            VALIDATOR.validate(dict(schema="simant-function-vectors-v1", function=spec.name,
                                    source=env.functions[spec.name]["source"]["path"], cases=[case]))
        for bits in range(1, 9):
            name = f"SRand{1 << bits}"
            self.assertEqual(len(env.coverage.hits[name]), len(env.coverage.graphs[name][1]))

    @unittest.skipUnless(os.environ.get("SIMANT_VECTOR_CAPTURE"), "set SIMANT_VECTOR_CAPTURE for live state")
    def test_red_initiator(self):
        env = self.environment(EXPORT, Path(os.environ["SIMANT_VECTOR_CAPTURE"]), 1)
        cases = {}
        direct = {name: set() for name in ("MakeRedInitiator", "GetNewRedTask", "GetRedBestDirs",
                                          "DoRedInitiator")}
        for spec in vectors.branches.red_initiator():
            case = env.run(spec)
            self.assertTrue(case["portable"], spec.label)
            audit_draws(spec.name, case)
            self.assertNotIn(spec.label, cases)
            cases[spec.label] = case
            if spec.name in direct:
                direct[spec.name].update(case["blocks"][spec.name])
        for name, hits in direct.items():
            self.assertEqual(hits, set(range(len(env.coverage.graphs[name][1]))), name)

        def writes(label):
            case = cases[label]
            return {(name, i): v for (name, i, _), v in
                    unpack(case["post"] + case["unchanged_writes"]).items()}

        def draws(label):
            return [(d["primitive"], d.get("range"), d["result"]) for d in cases[label]["draws"]]

        # Include unchanged stores. Even a redundant Life or counter write matters.
        for label in ("below-thirty", "no-red"):
            self.assertEqual(writes(label), {("NextFeed", 2): 0, ("NextFeed", 3): 0})
        for label in ("last-red-carrier", "fight-survivor", "egg", "queen-tail-slot", "slot-zero"):
            i = int(label != "slot-zero")
            self.assertEqual(writes(label), {("AlistT", i): 0xb0, ("AlistM", i): 19, ("AlistS", i): 0,
                                             ("NextFeed", 2): 1, ("NextFeed", 3): 0, ("RedTask", 0): 0})
            self.assertEqual(draws(label), [])
            self.assertEqual(cases[label]["effects"], [])
        self.assertIn("MakeRedInitiator", cases["already-counted-0"]["executed"])
        self.assertNotIn("MakeRedInitiator", cases["already-counted-1"]["executed"])
        self.assertNotIn(("TemRModePop", 19), writes("lost-before-tally"))
        self.assertEqual(writes("lost-before-tally")["BAntsExpired", 0], 1)
        self.assertEqual(writes("lost-after-tally")["TemRModePop", 19], 1)
        self.assertEqual(writes("lost-after-tally")["AlistT", 0], 0)
        self.assertIn("DoRedInitiator", cases["imported-black-19"]["executed"])
        self.assertEqual(writes("imported-black-19")["TemBModePop", 19], 1)
        self.assertNotIn(("TemRModePop", 19), writes("imported-black-19"))

        gates = [("SRand1", 32, 2), ("SRand1", 10, 4)]
        for label, x, y, count, rolls in (("underground", 26, 19, 4, 0), ("x-equal", 30, 24, 2, 1),
                                          ("recruits-equal", 30, 36, 0, 2), ("lower-edge", 30, 20, 1, 2),
                                          ("upper-edge", 30, 40, 2, 1)):
            w = writes(label)
            self.assertEqual(draws(label), gates[:rolls])
            self.assertEqual((w["RedTask", 0], w["RedDestX", 0], w["RedDestY", 0]), (1, x, y))
            self.assertEqual(w["AlistM", 0], 0)
            self.assertEqual({i for name, i in w if name == "AlistS"}, set(range(5 - count, 5)))
        for label, count in (("one-recruit", 1), ("pursuit", 5), ("short-roster", 5)):
            w = writes(label)
            self.assertEqual(w["RedTask", 0], 2)
            self.assertFalse(any(name.startswith("RedDest") for name, _ in w))
            self.assertEqual({i for name, i in w if name == "AlistM" and w[name, i] == 6},
                             set(range(5 - count, 5)))
        for label, direction in (("at-goal", -1), ("imported-distance-wrap", -1), ("blocked", -2),
                                 ("yard-limit", 2), ("house-limit", 2), ("house-wall", -2),
                                 ("occupied", 2), ("clear-beats-nearer", 1), ("fallback-bars-worse", 2),
                                 ("first-equal", 1), ("clear-improves", 2)):
            self.assertEqual(cases[label]["return"], direction, label)
            self.assertFalse(writes(label) or draws(label))

        self.assertEqual(draws("new-pursuit-old-goal"), gates)
        self.assertEqual(draws("new-pursuit-immediate-retry"),
                         [("SRand1", 32, 10), ("SRand1", 10, 0), ("SRand1", 10, 0)])
        self.assertEqual(writes("new-pursuit-immediate-retry")["RedTask", 0], 0)
        for label, dx, dy, direction in (("new-pursuit-old-goal", 1, 0, 2), ("refresh-pursuit", 1, 1, 3),
                                         ("retain-underground", 1, 0, 2), ("new-food-step", 0, 1, 4),
                                         ("cross-food", 1, 0, 2), ("cross-hole", 1, 0, 2),
                                         ("imported-task", 1, 0, 2)):
            w = writes(label)
            self.assertEqual((w["RedLocX", 0], w["RedLocY", 0], w["RedPlane", 0]), (20, 20, 1))
            self.assertEqual((w["AlistX", 0], w["AlistY", 0]), (20 + dx, 20 + dy))
            self.assertEqual(w["LifeA", 1300], 0)
            self.assertEqual(w["LifeA", 1300 + dx * 64 + dy], 0xb0 | direction)
            self.assertFalse({"MapA", "FoodA", "AlistM"} & {name for name, _ in w})
        self.assertEqual(writes("at-goal-retry")["RedTask", 0], 0)
        self.assertNotIn(("RedTask", 0), writes("blocked-keep"))
        self.assertEqual(writes("blocked-keep")["LifeA", 1300], 0xb0)
        self.assertEqual(draws("red-turn"), [("SRand8", None, 2)])
        self.assertEqual(writes("red-turn")["LifeA", 1300], 0xb3)
        self.assertEqual(writes("black-stall"), {("RedLocX", 0): 20, ("RedLocY", 0): 20, ("RedPlane", 0): 1})

        self.assertEqual(writes("player-wins")["RedLost", 0], 1)
        self.assertEqual(draws("queen-tail"), [("SRand4", None, 2)])
        self.assertEqual(writes("queen-tail")["RAntsKilled", 0], 1)
        self.assertEqual(writes("player-drops-food")["FoodA", 0], 1)
        for label, notice in (("enemy-notice", 0x2730), ("events-off", None), ("imported-attack-flag", 0x272e)):
            self.assertEqual(draws(label), [("RRand", 10, 8), ("SRand4", None, 2), ("SRand1", 5, 4)])
            self.assertEqual(writes(label)["LifeA", 1300], 0xb0)
            self.assertEqual([e["arguments"] for e in cases[label]["effects"] if e["callee"] == "PictStrnDialog"],
                             [[0x23c4, notice, 1]] if notice else [])

    @unittest.skipUnless(os.environ.get("SIMANT_VECTOR_CAPTURE"), "set SIMANT_VECTOR_CAPTURE for live state")
    def test_controlled_platform_values(self):
        env = self.environment(EXPORT, Path(os.environ["SIMANT_VECTOR_CAPTURE"]), 1)
        for value in (0, 0xabcdef12):
            case = env.run(Spec("GetRRandSeed", inputs={"bios_tick_count": value}))
            self.assertEqual(case["inputs"], [dict(name="bios_tick_count", width=32, value=value)])
            self.assertEqual(case["return"], value)
            check("GetRRandSeed", case)
        for flags in (0, 1, 8, 11):
            spec = Spec("DropMyFood", (1, 20, 20, 21, 20),
                        {"MeType": 24, ("LifeA", 1384): 0, ("MapA", 1384): 0},
                        inputs={"bios_keyboard_flags": flags})
            case = env.run(spec)
            self.assertTrue(case["portable"])
            self.assertEqual(case["inputs"], [dict(name="bios_keyboard_flags", width=8, value=flags)])
            writes = [r["values"][0] for r in case["post"] if r["name"] == "MeType"]
            self.assertEqual(writes, [] if flags == 11 else [16])
        for overrides in ({"bios_keyboard_flags": 256}, {"bios_tick_count": -1}, {"unknown": 1}):
            with self.assertRaises(ValueError):
                env.run(Spec("GetRRandSeed", inputs=overrides))

    @unittest.skipUnless(os.environ.get("SIMANT_VECTOR_CAPTURE"), "set SIMANT_VECTOR_CAPTURE for live state")
    def test_original_capture(self):
        path = Path(os.environ["SIMANT_VECTOR_CAPTURE"])
        samples = [Spec("PickupFoodB", (20, 20), {("MapB", 1300): 16, "FoodB": 4}),
                   Spec("RandWorld", (7, 1, 1, 11, 8), {"TERRAINset": 0}),
                   Spec("RandYard", changes={"CurGameType": 2, "TERRAINset": 0}),
                   Spec("GetRRandSeed"), Spec("MakeHousePatch", (5,), {"TERRAINset": 1}),
                   next(s for s in vectors.cases() if s.name == "YellowDeath" and s.label == "cause-2-events-1"),
                   Spec("DropMyFood", (1, 20, 20, 21, 20),
                        {"MeType": 24, ("LifeA", 1384): 0, ("MapA", 1384): 0},
                        inputs={"bios_keyboard_flags": 11})]
        with tempfile.TemporaryDirectory(dir=ROOT / "build") as directory:
            result = []
            for run in ("first", "second"):
                out = Path(directory) / run
                env = self.environment(EXPORT, path, 1)
                vectors.generate(env, samples, out)
                manifest = document(out / "manifest.json")
                for name, digest in manifest["files"].items():
                    self.assertEqual(sha((out / name).read_bytes()), digest)
                result.append(manifest)
            self.assertEqual(result[0], result[1])
            for s in samples:
                data = document(out / (s.name + ".json"))
                VALIDATOR.validate(data)
                case, = data["cases"]
                self.assertTrue(case["portable"])
                if s.name == "GetRRandSeed":
                    check(s.name, case)
                    self.assertEqual(case["return"], int.from_bytes(env.memory[0x46c0:0x46c4], "little"))
                    case["inputs"][0]["value"] ^= 1
                    with self.assertRaises(AssertionError):
                        check(s.name, case)
                elif s.name == "MakeHousePatch":
                    event, = case["dispatch"]
                    self.assertEqual((event["function"], event["index"]), (s.name, 5))
                    self.assertIn(event["block"], case["blocks"][s.name])
                elif s.name == "YellowDeath":
                    event, = case["dispatch"]
                    self.assertEqual((event["function"], event["index"]), (s.name, 2))
                    self.assertIn("LionDialog", {e["callee"] for e in case["effects"]})
                    self.assertNotIn("LionDialog", case["executed"])
                    audit_draws(s.name, case)
                elif s.name == "DropMyFood":
                    self.assertEqual(case["inputs"], [dict(name="bios_keyboard_flags", width=8, value=11)])
                    self.assertNotIn("MeType", {r["name"] for r in case["post"]})
                elif s.name == "PickupFoodB":
                    negative_controls(self, case)
                else:
                    self.assertTrue(case["portable"])
                    audit_draws(s.name, case)
                    self.assertIn("MakeYardPatch", case["executed"])
                    self.assertNotIn("InvalEuMap", case["executed"])
                    self.assertEqual(case["effects"][-1]["callee"], "InvalEuMap")
                    self.assertFalse({"MapA", "MapB", "MapR"} & {r["name"] for r in case["pre"]})


if __name__ == "__main__":
    unittest.main()
