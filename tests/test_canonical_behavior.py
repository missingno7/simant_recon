"""Current whole-TU selection and source-based controls, with no frozen drafts."""
import json
from pathlib import Path
import sys
import unittest

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'layout/functions.json').is_file())
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import behavior as b
import canonical
import csrc

# A function that is still only behaviour-reviewed (it has a canonical semantic registration).
TARGET = 'list_find_line_record'


class CurrentCandidateControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = ROOT / 'build/workers/canonical_behavior_tests'
        cls.pair = b.PreparedPair(TARGET, out=cls.out / 'positive')
        cls.mutant = b.PreparedPair(TARGET, out=cls.out / 'negative', mutation=(
            's++;\n        n++;',
            's++;\n        n += 2;'))

    def test_current_canonical_whole_tu_is_the_compiler_input(self):
        program = canonical.load()
        semantic = next(r for r in program['semantics'] if r['function'] == TARGET)
        module = next(r for r in program['modules'] if r['key'] == semantic['module'])
        self.assertEqual(self.pair.source, (ROOT / module['source']).resolve())
        self.assertEqual(self.pair.identity['source_sha256'], module['source_sha256'])
        self.assertEqual(self.pair.identity['compiled_source_sha256'], module['source_sha256'])
        self.assertEqual(self.pair.identity['definition_sha256'], semantic['definition_sha256'])
        self.assertNotIn('source_override', self.pair.identity)

    def test_arbitrary_candidate_source_argument_is_removed(self):
        with self.assertRaises(TypeError):
            b.PreparedPair(TARGET, source=self.pair.source)

    def test_mutation_preserves_the_rest_of_the_current_module(self):
        original = self.pair.source.read_bytes().decode('latin1')
        changed = (self.out / 'negative/mutant.c').read_bytes().decode('latin1')
        a = csrc.Source(original).function(TARGET)
        z = csrc.Source(changed).function(TARGET)
        self.assertEqual(original[:a.body.s], changed[:z.body.s])
        self.assertEqual(original[a.body.e:], changed[z.body.e:])
        self.assertNotEqual(original[a.body.s:a.body.e], changed[z.body.s:z.body.e])
        self.assertEqual(self.mutant.identity['source_sha256'], self.pair.identity['source_sha256'])
        self.assertNotEqual(self.mutant.identity['compiled_source_sha256'], self.pair.identity['compiled_source_sha256'])


if __name__ == '__main__':
    unittest.main()
