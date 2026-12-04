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

    def test_game_ids_keep_logic_and_cross_owner_indices_visible(self):
        game=verifier('game')
        self.assertEqual(game.normalized_sha('CurGameTool == GAME_TOOL_NORMAL; OptionStates[OPTION_MUSIC];'),
                         game.normalized_sha('CurGameTool == -1; OptionStates[1];'))
        self.assertNotEqual(game.normalized_sha('MapMode <= MAP_MODE_ALARM_SCENT;'),
                            game.normalized_sha('MapMode < MAP_MODE_ALARM_SCENT;'))
        self.assertEqual(self.world.normalized_sha('OptionStates[OPTION_SOUND_EFFECTS];'),
                         self.world.normalized_sha('OptionStates[2];'))

    def test_port_word_pin_refresh_accepts_literal_names_only(self):
        import importlib.util
        spec=importlib.util.spec_from_file_location('game_port_refresh',ROOT/'portable/refresh_pins.py')
        refresh=importlib.util.module_from_spec(spec);spec.loader.exec_module(refresh)
        import canonical
        before='int far f(void) { return CurGameType == 2; }'
        named='int far f(void) { return CurGameType == GAME_TYPE_FULL; }'
        changed=named.replace('==','!=')
        pin=lambda s:canonical.definition_sha(refresh.expand_literal_ids(s),'f')
        self.assertEqual(pin(before),pin(named))
        self.assertNotEqual(pin(before),pin(changed))

    def test_port_span_census_keeps_named_option_accesses(self):
        import hashlib,sys
        sys.path.insert(0,str(ROOT/'portable'))
        from canonical_native_abi import semantic_spans
        source='extern int far Options[];\nint f(void) { return Options[OPTION_MUSIC]; }\n'
        texts={'fixture.c':source,'src/ui/save_load.c':'struct SaveRec far save_record_table[308] = { {0,0,0} };'}
        layout={n:dict(address=a,bytes=2,source='fixture.c',source_sha256=hashlib.sha256(source.encode()).hexdigest())
                for n,a in [('Options',0),('Neighbor',2)]}
        span=dict(id='fixture',dos_address=0,bytes=4,members=[dict(owner='Options',offset=0,bytes=2),dict(owner='Neighbor',offset=2,bytes=2)],
                  consumers=semantic_spans.source_consumers(texts,{'Options','Neighbor'}))
        doc=dict(schema='simant-semantic-spans-v1',owner_layout=layout,spans=[span],aliases={})
        contract=semantic_spans.Contracts(ROOT,texts,doc)
        self.assertEqual([(r['owner'],r['index']) for r in contract.cross_accesses],[('Options',1)])

if __name__=='__main__':unittest.main()
