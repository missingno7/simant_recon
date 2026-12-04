"""tools/citations.py re-points moved citations and refuses to guess."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import citations


class Citations(unittest.TestCase):
    def run_on(self, registry, write):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'r.json'
            file.write_text(json.dumps(registry), encoding='utf-8')
            counts, problems = citations.process(file, write, citations.Sources(), citations.renames())
            return counts, problems, json.loads(file.read_text(encoding='utf-8'))

    def test_definition_moved_to_another_file_is_relocated(self):
        stale = {'c': {'path': 'src/unresolved/state/remaining_ant_state.c', 'line': 3, 'text': 'int far YellowDied;'}}
        counts, problems, after = self.run_on(stale, write=True)
        self.assertEqual((counts['relocated'], problems), (1, []))
        self.assertEqual(after['c']['path'], 'src/simulation/state/yellow_movement.c')
        lines = (ROOT / after['c']['path']).read_text(encoding='utf-8').splitlines()
        self.assertEqual(lines[after['c']['line'] - 1].strip(), 'int far YellowDied;')

    def test_text_in_several_files_is_reported_not_guessed(self):
        stale = {'c': {'file': 'src/unresolved/state/remaining_ant_state.c', 'line': 1, 'anchor': 'SRand1('}}
        counts, problems, after = self.run_on(stale, write=True)
        self.assertEqual(counts['ambiguous'], 1)
        self.assertEqual(after['c']['file'], 'src/unresolved/state/remaining_ant_state.c')

    def test_citation_into_another_checkout_is_not_repointed(self):
        foreign = {'c': {'path': 'src/recovered/RRand.c', 'line': 4, 'text': 'int far YellowDied;'}}
        counts, problems, after = self.run_on(foreign, write=True)
        self.assertEqual((counts['foreign'], problems), (1, []))
        self.assertEqual(after['c']['path'], 'src/recovered/RRand.c')

    def test_current_citation_is_left_alone(self):
        line = (ROOT / 'src/simulation/state/yellow_movement.c').read_text(encoding='utf-8').splitlines()
        n = next(i + 1 for i, v in enumerate(line) if v.strip() == 'int far YellowDied;')
        ok = {'c': {'path': 'src/simulation/state/yellow_movement.c', 'line': n, 'text': 'int far YellowDied;'}}
        counts, problems, _ = self.run_on(ok, write=False)
        self.assertEqual((counts['ok'], problems), (1, []))


if __name__ == '__main__':
    unittest.main()
