"""Regression checks independent of the external DOS suite.

Run python -m oracle.lifecycle PATH/TO/suite-83 for full boundary replay.
"""
from pathlib import Path
import hashlib
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from oracle import lifecycle as life


class Lifecycle(unittest.TestCase):
    def test_anchors_and_direct_writers(self):
        sources = {}
        covered = set()
        for key, op in life.OPS.items():
            name, start, end = re.fullmatch(r'(\w+):(\d+)-(\d+)', key).groups()
            start, end = int(start), int(end)
            path = op["path"]
            if path not in sources:
                sources[path] = (ROOT / path).read_text(encoding="utf-8").splitlines()
            lines = sources[path]
            body = "\n".join(lines[start-1:end])
            self.assertEqual(hashlib.sha256(body.encode()).hexdigest()[:16], op["anchor"], key)
            self.assertTrue(any(re.search(r'\b' + name + r'\s*\(', line)
                                for line in lines[:start]), key)
            self.assertTrue(op["VERIFIED"] and op["INFERRED"]["rule"] and op["order"])
            self.assertTrue(op["reads"] and op["writes"])
            self.assertTrue(set(op["INFERRED"]["identity"]) <=
                            {"proxied", "created", "destroyed", "same", "aggregated"})
            covered.update((path, i) for i in range(start, end + 1))

        # Direct column writes only. Pointers (YellowFight), bulk copies,
        # serialized fields and cross-object aliases need separate evidence.
        store = re.compile(r'\b(?:[ABR]list[TSXYM]|LionList[TSXYM]|ListIndex[ABR]|'
                           r'SwarmCnt[BR]|MeType|MeMode|PillarState|Starg|SpidOn|YMapPop[BR])'
                           r'(?:\[.*\])? *(?:[+&|-]?=[^=]|\+\+|--)')
        for folder in ("simulation", "ui", "startup"):
            for file in (ROOT / "src" / folder).glob("*.c"):
                code = re.sub(r'/\*.*?\*/', lambda m: '\n' * m[0].count('\n'),
                              file.read_text(encoding="utf-8"), flags=re.S)
                for n, line in enumerate(code.splitlines(), 1):
                    if line.startswith(" ") and store.search(line):
                        self.assertIn((file.relative_to(ROOT).as_posix(), n), covered, line)

    def test_no_swapping_or_hole_reuse(self):
        self.assertEqual(life.pack([None, 0, None, 2, 3]), [0, 2, 3])
        self.assertEqual(life.operation("DoSmells")[1]["pack"],
                         {"surface": 0, "black_nest": 32, "red_nest": 96})
        with self.assertRaises(life.Gap):
            life.operation("CompactListA", "created")

    def test_accounting_rejects_bad_witnesses(self):
        log = life.Ledger({"a": 1, "b": 2}, {"DoAntSimA": 0}, 3)
        log.move("a", "x")
        with self.assertRaisesRegex(life.Gap, "unbalanced"):
            log.finish({"x": None})
        with self.assertRaises(life.Gap):
            log.birth("y", "DoAntSimA")
        with self.assertRaisesRegex(life.Gap, "no original hit"):
            log.birth("y", "ExpAddAnt")
        log.move("a", "y")
        with self.assertRaisesRegex(life.Gap, "duplicate"):
            log.finish({"x": None, "y": None})

    def test_pack_leaves_bytes_but_no_owner_above_bound(self):
        plane = "black_nest"
        queen, tail, egg = ({"caste": c} for c in (12, 13, 0))
        p = {"ants": {plane: [queen, tail, None, egg]}}
        d = {"ants": {plane: [queen, tail, egg]}, "clocks": {"cycle": 160}}
        before = {(plane, 0): 1, (plane, 3): 2}
        log = life.Ledger(before, {"CompactListB": 32, "YellowDeath": 166}, 168)
        row = life.rows(log, p, d, {})[plane]
        self.assertEqual(row, [(plane, 0), (plane, 1), (plane, 3)])
        self.assertEqual(log.excluded, {(plane, 3): egg})
        log.move(row[0], (plane, 0))
        log.move(row[2], (plane, 2))
        log.birth("player", "YellowDeath")
        after = log.finish({(plane, 0): queen, (plane, 2): egg, "player": egg})
        self.assertEqual(after[plane, 2], 2)
        self.assertNotEqual(after["player"], 2)
        d["clocks"]["cycle"] += 1
        with self.assertRaisesRegex(life.Gap, "unexplained shrink"):
            life.rows(log, p, d, {})

    def test_parts_and_proxies(self):
        d = {"ants": {"black_nest": [{"caste": 12}, {"caste": 13}, None, {"caste": 1}]},
             "player": {"mode": 1}, "creatures": {
                 "ant_lions": {"x": [3], "y": [2], "limit": 0},
                 "sow_bugs": {"x": [0, 0, 0]}, "dog": {}, "boy": {},
                 "spider": {"present": True}, "pillar": {"present": False},
                 "cat": {"active": False}, "bird": {"active": False}}}
        places = life.owners(d)
        self.assertEqual(set(places), {
            ("black_nest", 0), ("black_nest", 3), ("cargo", ("black_nest", 3)),
            "dog", "boy", "spider", ("sow", 0), ("sow", 1), ("sow", 2)})

    def test_custody_and_retirement(self):
        log = life.Ledger({"egg": 1, "body": 2}, {"PickupMyEgg": 0, "DoRepoFly": 1}, 2)
        log.move("egg", ("cargo", "player"), "PickupMyEgg", "proxied")
        log.retire("body", "DoRepoFly", "aggregated")
        self.assertEqual(log.finish({("cargo", "player"): None}), {("cargo", "player"): 1})


if __name__ == "__main__":
    unittest.main()
