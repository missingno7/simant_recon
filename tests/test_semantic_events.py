"""Original event queue and dispatch contracts; runs in the reconstruction gate."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('semantic_events_verify', ROOT/'evidence/semantic/events/verify.py')
events = importlib.util.module_from_spec(spec)
spec.loader.exec_module(events)


class EventRegistry(unittest.TestCase):
    def test_citations_and_classifications(self):
        self.assertGreaterEqual(events.check_registry(), 8)


@unittest.skipUnless((ROOT/'assets/SIMANT.EXE').is_file(), 'requires original executable')
class OriginalEvents(unittest.TestCase):
    def test_ring(self):
        self.assertGreater(events.ring()['dropped'], 0)

    def test_inherited_fifth_word(self):
        events.inherited_word()

    def test_translation_lookahead(self):
        events.translation()

    def test_do_event_order(self):
        events.do_event()


if __name__ == '__main__':
    unittest.main()
