import copy
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from oracle import compare, events, fixtures, semantic
from oracle.snapshot import records
from oracle.spans import SpanPlan, coalesce

from test_semantic_oracle import ROOT, fixture_memory, fixture_save


class SpanTest(unittest.TestCase):
    def test_projected_spans_match_full_memory(self):
        raw, binding = fixture_memory()
        plan = SpanPlan.from_binding(binding, 0x3000)
        frame = b"".join(raw[start:start + size] for start, size in plan.spans)
        self.assertEqual(len(frame), plan.width)
        self.assertLess(plan.width, len(raw))
        self.assertEqual(plan.decode(frame, 7), binding.decode(raw, tick=7))
        with self.assertRaisesRegex(ValueError, "requires"):
            plan.decode(frame[:-1], 7)

    def test_adjacent_and_overlapping_spans(self):
        self.assertEqual(coalesce([(7, 2), (5, 3), (10, 1), (2, 3)]), ((2, 7), (10, 1)))
        with self.assertRaisesRegex(ValueError, "Invalid semantic span"):
            coalesce([(0x9ffff, 2)])

    def test_controlled_save_writes_only_documented_ranges(self):
        source = fixture_save()
        result = fixtures.yard_fixture(source)
        changed = {i for i, (left, right) in enumerate(zip(source, result)) if left != right}
        allowed = {records()[name][0] + i for name in fixtures.YARD_WORDS for i in range(2)}
        allowed.update(records()[name][0] for name in fixtures.SWARM_COORDINATES)
        self.assertTrue(changed)
        self.assertLessEqual(changed, allowed)
        self.assertEqual(len(result), len(source))
        spider = fixtures.spider_fixture(source)
        offset = records()["MeSMode"][0]
        self.assertEqual(spider[offset:offset + 2], b"\x06\x00")


@unittest.skipUnless(importlib.util.find_spec("jsonschema"), "JSON Schema validator missing")
class AdmissionTest(unittest.TestCase):
    def setUp(self):
        self.commands = [
            {"command": "dismiss_dialog", "at_ms": 5},
            {"command": "open_view", "view": "yard", "when": {"event": "step", "step": 1}},
            {"command": "pause_toggle", "when": {"event": "window_opened", "window": "yard"}},
            {"command": "dismiss_dialog", "when": {"event": "paused"}},
            {"command": "dismiss_dialog", "when": {"event": "load_completed", "occurrence": 2}},
            {"command": "end_replay", "when": {"event": "step", "step": 2}},
        ]
        self.document = {"schema": events.V2, "commands": self.commands}

    def test_schedule_preserves_gesture_offsets_and_event_occurrence(self):
        transitions, conditions = events.schedule(self.document)
        self.assertEqual(conditions[1], events.Admission("step", 1, 1))
        self.assertEqual(conditions[2], events.Admission("window_opened", 0x1900, 1))
        self.assertEqual(conditions[4], events.Admission("load_completed", 0, 2))
        slot = events.SLOT_START + events.SLOT_WIDTH
        self.assertEqual([(event.ms - slot, event.operation, event.args) for i, event in transitions if i == 1],
                         [(0, "keydown", ("lctrl",)), (100, "keydown", ("y",)),
                          (150, "keyup", ("y",)), (300, "keyup", ("lctrl",))])

    def test_ambiguous_malformed_or_early_exit_rejected(self):
        with self.assertRaisesRegex(ValueError, "one anchor"):
            events.schedule({**self.document, "commands": [{**self.commands[1], "at_ms": 5}]})
        bad = copy.deepcopy(self.document)
        bad["commands"][1]["when"] = {"event": "step", "step": 0}
        with self.assertRaisesRegex(ValueError, "Invalid admission"):
            events.schedule(bad)
        with self.assertRaisesRegex(ValueError, "final event-anchored"):
            events.schedule({**self.document, "commands": self.commands[:-1]})

    def test_admission_and_dispatch_are_separately_recorded(self):
        commands = [self.commands[0], self.commands[3], self.commands[-1]]
        transitions, conditions = events.schedule({**self.document, "commands": commands})
        with tempfile.TemporaryDirectory() as folder:
            trace = Path(folder) / "trace"
            transcript = ("I 0 0 0\nI 0 0 1\nS 1 77.0 0 0\nB step 1 1 1\n"
                          "B paused 0 1 1\nA 1 1\nI 1 1 2\nS 2 89.0 0 0\nB step 2 1 2\n"
                          "I 1 2 3\nA 2 2\nI 2 2 4\nX 2\n")
            trace.write_text(transcript)
            steps, boundaries, admission, dispatch, _ = events.read_trace(trace, commands, transitions, conditions)
            self.assertEqual(len(steps), 2)
            self.assertEqual(boundaries[0]["event"], "paused")
            self.assertEqual([row["step"] for row in admission], [0, 1, 2])
            self.assertEqual([row["step"] for row in dispatch if row["command_index"] == 1], [1, 2])
            trace.write_text(transcript.replace("B paused 0 1 1", "B resumed 0 1 1"))
            with self.assertRaisesRegex(ValueError, "Ambiguous command admission"):
                events.read_trace(trace, commands, transitions, conditions)

    def test_directed_recipes_validate_offline(self):
        for path in (ROOT / "oracle/scenarios").glob("event-*.json"):
            with self.subTest(path=path.name):
                events.schedule(json.loads(path.read_text()))


@unittest.skipUnless(os.environ.get("SIMANT_ORACLE_EVENT_OBSERVER"), "optional DOSBox-X V2 replay")
class EventReplayTest(unittest.TestCase):
    def test_save_reload_admission_and_full_projection(self):
        out = ROOT / "build/workers/oracle-2" / ("e2e-" + uuid4().hex[:8])
        recipe = ROOT / "oracle/scenarios/event-save-load.json"
        observer = Path(os.environ["SIMANT_ORACLE_EVENT_OBSERVER"]).resolve()
        report = ROOT / "build/current/dos/build-report.json"
        original = semantic.record(out / "original", semantic=recipe, observer=observer, full_every=20)
        canonical = semantic.record(out / "canonical", semantic=recipe, observer=observer,
                                    build_report=report, full_every=20)
        self.assertEqual(original["saves"], canonical["saves"])
        self.assertEqual(len(original["full_projection_controls"]), 6)
        a = compare.sequence(out / "original/snapshots.jsonl")
        b = compare.sequence(out / "canonical/snapshots.jsonl")
        self.assertEqual(compare.compare(a, b)["status"], "EQUAL")
        admission = json.loads((out / "original/admission.json").read_text())
        self.assertIn({"command_index": 8, "command": "pause_toggle",
                       "boundary": {"event": "load_completed"}, "step": 55}, admission["commands"])


if __name__ == "__main__":
    unittest.main()
