"""Offline checks for the logical-v2 command and trace contracts."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from oracle import logical_v2 as logical
from oracle.logical_suite import CASES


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

    def test_command_effect_is_checked(self):
        cmd = {"command": "dig", "x": 10, "y": 7}
        before = {"MapPlane": 2}
        after = dict(MeCmd=2, MeMoveMe=1, MeGoalX=10, MeGoalY=7, MeGoalPlane=2)
        self.assertTrue(logical.command_result(cmd, before, after))
        for key in after:
            self.assertFalse(logical.command_result(cmd, before, {**after, key: 0}))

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


if __name__ == "__main__":
    unittest.main()
