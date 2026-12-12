"""Registry and original-machine controls for independent logical operations."""
from dataclasses import replace
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "evidence/semantic/logical-ops"
spec = importlib.util.spec_from_file_location("logical_operations_verify", DIRECTORY / "verify.py")
verify = importlib.util.module_from_spec(spec)
sys.path.insert(0, str(DIRECTORY))
try:
    spec.loader.exec_module(verify)
finally:
    sys.path.remove(str(DIRECTORY))

INVENTORY = list(verify.cases.directed())
ORACLE = ROOT / "assets/SIMANT.EXE"


class LogicalOperationRegistry(unittest.TestCase):
    def test_inventory_and_all_dos_citations(self):
        doc = verify.read(DIRECTORY / "operations.json")
        self.assertEqual(verify.registry(doc, INVENTORY), 27)

    def test_registry_rejects_missing_family(self):
        doc = verify.read(DIRECTORY / "operations.json")
        doc["operations"].pop()
        with self.assertRaisesRegex(ValueError, "inventory differs"):
            verify.registry(doc, INVENTORY)

    def test_registry_rejects_changed_citation(self):
        doc = verify.read(DIRECTORY / "operations.json")
        doc["operations"][0]["dos_sources"]["operation"][0]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "DOS citation changed"):
            verify.registry(doc, INVENTORY)


@unittest.skipUnless(ORACLE.is_file(), "requires the original DOS executable")
class LogicalOperationOracle(unittest.TestCase):
    def test_modal_edges(self):
        verify.special_xfer()
        verify.eating_dialog()

    def test_all_directed_operations_on_original(self):
        for case in INVENTORY:
            with self.subTest(operation=case.effect, case=case.label):
                verify.compare(case)

    def chosen(self, case_name):
        return next(case for case in INVENTORY if case.label == case_name)

    def test_missing_rng_draw_fails(self):
        case = self.chosen("full-width")
        self.assertEqual(case.effect, "yard-rain")
        with self.assertRaisesRegex(ValueError, "RNG trace"):
            verify.compare(replace(case, operation=lambda *_: None))

    def test_changed_deadline_fails_even_without_rng(self):
        case = self.chosen("message-22")

        def incorrect_deadline(out, rng, clock, args):
            case.operation(out, rng, clock, args)
            out.state["BoyMsgCnt"] -= 1

        with self.assertRaisesRegex(ValueError, "BoyMsgCnt"):
            verify.compare(replace(case, operation=incorrect_deadline))

    def test_renderer_visibility_cannot_replace_the_cat_view_gate(self):
        case = self.chosen("yard-meow-skips-sit")

        def incorrect_view(out, rng, clock, args):
            out.state["MapMode"] = 1
            case.operation(out, rng, clock, args)
            out.state["MapMode"] = 0

        with self.assertRaisesRegex(ValueError, "CatOn|RNG trace"):
            verify.compare(replace(case, operation=incorrect_view))


if __name__ == "__main__":
    unittest.main()
