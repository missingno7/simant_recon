"""Original execution controls for the remaining-unknowns investigation."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]


class OriginalUnknowns(unittest.TestCase):
    def test_residual_global_static_access_registry(self):
        if not (ROOT/'assets/SIMANT.EXE').is_file():
            self.skipTest('requires the pinned original to regenerate the fixup-verified graph')
        run=subprocess.run([sys.executable,'evidence/semantic/unknowns/verify.py','--static-only'],
                           cwd=ROOT,capture_output=True,text=True)
        self.assertEqual(run.returncode,0,run.stdout+run.stderr)
        result=json.loads((ROOT/'build/current/semantic/unknowns/static.json').read_text())
        self.assertEqual(result['result'],'PASS')
        self.assertEqual(len(result['objects']),12)
        self.assertEqual(result['gate']['nonzero_producer_count'],1)
        self.assertEqual(result['gate']['producer_audit']['indexed_write_candidates_in_3D57_frame'],29)
        self.assertEqual(result['gate']['producer_audit']['conditional_nonzero_producer_count'],1)
        self.assertEqual(result['gate']['conditional_nonzero_producers'][0]['function'],'DoExpMenu')
        self.assertEqual(result['conditional_indexed_reader_count'],7)
        self.assertEqual(result['modeLevels_address'],'50F6:049E')
        rows={row['symbol']:row for row in result['objects']}
        self.assertEqual(rows['HistGraphColors']['cross_version']['win16_conditional_indexed_readers'][0]['function'],
                         '_drawHistGraph')
        self.assertIn('bb06 reaches 21',
                      rows['modeButtonState']['cross_version']['win16_conditional_indexed_readers'][0]['condition'])

    def test_original_ems_reservation_and_cursor_retry_guards(self):
        if not (ROOT/'assets/SIMANT.EXE').is_file():
            self.skipTest('requires the pinned original')
        if not (ROOT/'build/deps/unicorn/unicorn').is_dir():
            self.skipTest('requires pinned Unicorn')
        run=subprocess.run([sys.executable,'evidence/semantic/unknowns/verify.py'],
                           cwd=ROOT,capture_output=True,text=True)
        self.assertEqual(run.returncode,0,run.stdout+run.stderr)
        result=json.loads((ROOT/'build/current/semantic/unknowns/bounded.json').read_text())
        self.assertEqual(len(result['ems']),175)
        self.assertEqual(len(result['cursor']),2048)
        # Both sides of the allocation threshold and the cursor guards run.
        self.assertEqual({row['return'] for row in result['ems']},{0,1})
        self.assertEqual({row['show_calls'] for row in result['cursor']},{0,1})


class CanonicalDefinitionExtents(unittest.TestCase):
    def test_pointer_value_width_is_independent_of_pointer_object_storage(self):
        sys.path.insert(0,str(ROOT/'tools'))
        import compiler, export
        from omf import OmfReader
        import struct
        if not Path(compiler.toolchain()['profiles']['msc600ax']['directory']).is_dir():
            self.skipTest('requires the pinned period compiler')
        source=('char far * near near_cell; char near * far far_cell; '
                'void (far * near fn_cell)(); '
                'unsigned near widths[3]={sizeof(near_cell),sizeof(far_cell),sizeof(fn_cell)};')
        result=compiler.compile_c(source,'msc600ax',['/AL','/Os','/Gs'])
        self.assertTrue(result.ok,result.log)
        obj=OmfReader(communals=True).read(result.obj)
        public=next(p for p in obj.publics if p['name']=='_widths')
        self.assertEqual(struct.unpack_from('<3H',obj.segments[public['segment']],public['offset']),(4,2,4))
        self.assertEqual(export.scalar_size({'kind':'pointer','qualifiers':['near'],
                         'to':{'kind':'scalar','name':'char','qualifiers':['far']}}),4)
        self.assertEqual(export.scalar_size({'kind':'pointer','qualifiers':['far'],
                         'to':{'kind':'scalar','name':'char','qualifiers':['near']}}),2)

    def test_pinned_compiler_reproduces_record_and_inferred_array_extents(self):
        sys.path.insert(0,str(ROOT/'tools'))
        import compiler
        import declaration_extents as E
        if not Path(compiler.toolchain()['profiles']['msc600ax']['directory']).is_dir():
            self.skipTest('requires the pinned period compiler')
        expected=json.loads(E.OUTPUT.read_text())
        self.assertEqual(E.build(),expected)
        rows={r['name']:r['bytes'] for r in expected['records']}
        # These distinguish DOS far pointers and record layout from host sizeof,
        # and a table's terminator from its 307 serialized records.
        self.assertEqual(rows['snd_lpt_instruments'],56*6)
        self.assertEqual(rows['save_record_table'],308*8)
        self.assertEqual(rows['input_event_ring_state'],18)
        self.assertEqual(rows['input_queue'],7*16)
