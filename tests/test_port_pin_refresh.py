"""Pin refresh follows reviewed inputs and rejects changed executable facts."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'portable'))
import refresh_pins as pins


class PortPinRefresh(unittest.TestCase):
    def word_fixture(self, directory, body):
        root = Path(directory)
        (root / 'include').mkdir()
        (root / 'include/test_ids.h').write_text('#define LIMIT 100\n')
        source = root / 'routine.c'
        source.write_text(body)
        contract = root / 'words.json'
        contract.write_text(json.dumps({'routines': [dict(
            id='word-f', function='f', source='routine.c', source_sha256='old-pin',
            sites=[dict(expression='old_name * 100', count=1)])]}, indent=2) + '\n')
        return root, source, contract

    def test_recorded_rename_and_constant_keep_review(self):
        with tempfile.TemporaryDirectory() as directory:
            root, source, contract = self.word_fixture(directory, 'int f(int value) {return value * LIMIT;}')
            before = 'int f(int old_name) {return old_name * 100;}'
            with patch.object(pins, 'ROOT', root), patch.object(pins, 'WORDS', contract), \
                 patch.object(pins, 'pinned_source', return_value=('reviewed-revision', before)), \
                 patch.object(pins, 'recorded_renames', return_value={'old_name': 'value'}):
                original = contract.read_bytes()
                changed, problems = pins.refresh_words(True)
                self.assertTrue(changed)
                self.assertEqual(problems, [])
                self.assertEqual(contract.read_bytes(), original)
                pins.refresh_words(False)
                routine = json.loads(contract.read_text())['routines'][0]
                self.assertEqual(routine['source_sha256'], hashlib.sha256(source.read_bytes()).hexdigest())
                self.assertEqual(routine['sites'][0]['expression'], 'value * 100')

    def test_changed_operator_fails_even_if_head_contains_it(self):
        with tempfile.TemporaryDirectory() as directory:
            root, _, contract = self.word_fixture(directory, 'int f(int value) {return value + 100;}')
            original = contract.read_bytes()
            # HEAD could already contain the new body. Only the pinned old body
            # is authoritative for carrying the instruction review forward.
            with patch.object(pins, 'ROOT', root), patch.object(pins, 'WORDS', contract), \
                 patch.object(pins, 'pinned_source', return_value=('old-review', 'int f(int value) {return value * 100;}')), \
                 patch.object(pins, 'recorded_renames', return_value={}):
                _, problems = pins.refresh_words(False)
                self.assertTrue(any('definition of f changed' in p for p in problems))
                self.assertEqual(contract.read_bytes(), original)

    def test_missing_pinned_input_cannot_be_refreshed(self):
        with tempfile.TemporaryDirectory() as directory:
            root, _, contract = self.word_fixture(directory, 'int f(void) {return 1;}')
            original = contract.read_bytes()
            with patch.object(pins, 'ROOT', root), patch.object(pins, 'WORDS', contract), \
                 patch.object(pins, 'pinned_source', side_effect=ValueError('pinned source unavailable')):
                _, problems = pins.refresh_words(False)
                self.assertTrue(problems)
                self.assertEqual(contract.read_bytes(), original)

    def test_definition_locator_excludes_externs_and_function_bodies(self):
        texts = {'new.c': 'int owner[2];', 'user.c': 'extern int owner[]; int f(void) {return owner[0];}'}
        self.assertEqual(dict(pins.owner_sources(texts, {'owner'})), {'owner': ['new.c']})


if __name__ == '__main__':
    unittest.main()
