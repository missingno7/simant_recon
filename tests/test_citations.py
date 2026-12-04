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

    def test_literal_replaced_by_named_constant_is_respelled_since_revision(self):
        # 8f719cd spelled the speed menu loop with literals; adace73 introduced game_ids.h names.
        old = {'c': {'path': 'src/ui/game_menu.c', 'line': 24, 'text': 'item = 0x43; item <= 0x46'}}
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'r.json'
            file.write_text(json.dumps(old), encoding='utf-8')
            counts, problems = citations.process(file, True, citations.Sources('8f719cd'), citations.renames())
            after = json.loads(file.read_text(encoding='utf-8'))
        self.assertEqual((counts['respelled'], problems), (1, []))
        self.assertIn('MENU_CMD_SLOW', after['c']['text'])
        # Without the revision the tool cannot know the spelling changed and reports it.
        counts, problems, _ = self.run_on(old, write=False)
        self.assertEqual(counts['missing'], 1)

    def test_hash_pinned_range_that_moved_is_found_by_its_hash(self):
        lines = (ROOT / 'src/simulation/state/yellow_movement.c').read_text(encoding='latin1').splitlines()
        n = next(i + 1 for i, v in enumerate(lines) if v.strip() == 'int far YellowDied;')
        pinned = citations.block_hash(lines[n - 1:n])
        stale = {'c': {'file': 'src/simulation/state/yellow_movement.c', 'first': n + 3, 'last': n + 3,
                       'sha256': pinned}}
        counts, problems, after = self.run_on(stale, write=True)
        self.assertEqual((counts['moved'], problems), (1, []))
        self.assertEqual((after['c']['first'], after['c']['last']), (n, n))


if __name__ == '__main__':
    unittest.main()
