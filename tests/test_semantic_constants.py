"""Literal names preserve the coverage of the semantic registry guards."""
import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]

def verifier(family):
    spec=importlib.util.spec_from_file_location('semantic_'+family,
        ROOT/'evidence/semantic'/f'{family}-model/verify.py')
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

class SemanticConstants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ant,cls.world,cls.yard=[verifier(f) for f in ('ant','world','yard')]

    def test_ant_dispatch_keeps_named_and_unnamed_cases(self):
        self.assertEqual(self.ant.dispatch_values('case ANT_MODE_FORAGE: case 18: case ANT_MODE_RED_INITIATOR:'),[2,18,19])
        with self.assertRaises(ValueError):
            self.ant.dispatch_values('case UNKNOWN_ANT_MODE:')

    def test_named_yard_bounds_stay_in_definition_coverage(self):
        for name in ('LionListM','LionListS','LionListT','LionListX','LionListY'):
            row=next(d for d in self.yard.DEFS if d['name']==name)
            self.assertEqual(row['dimensions'],[10])
        self.assertEqual(next(d for d in self.yard.DEFS if d['name']=='PillarMap')['dimensions'],[6])
        with self.assertRaises(ValueError):
            self.yard.dimensions('[UNKNOWN_CAPACITY]')

    def test_world_hash_expands_each_family_but_rejects_changed_code(self):
        code='x & ANT_CASTE_MASK; y < WORLD_SURFACE_WIDTH; z = SPIDER_TARGET_NONE;'
        literal='x & 0x78; y < 128; z = -2;'
        self.assertEqual(self.world.normalized_sha(code),self.world.normalized_sha(literal))
        self.assertNotEqual(self.world.normalized_sha(code),self.world.normalized_sha(literal.replace('128','127')))
        self.assertNotEqual(self.world.normalized_sha(code),self.world.normalized_sha(literal.replace('&','|')))

if __name__=='__main__':unittest.main()
