"""Declaration census: declarator binding, physical coordinates and full coverage."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import declarations as D
import declaration_conflicts as C
from pycparser import c_parser


class DeclarationParser(unittest.TestCase):
    def parse(self, text):
        tree = c_parser.CParser(lexer=D.MSCLexer).parse(D.skeleton(text), filename='test.c')
        census = D.Census()
        return [(getattr(n, 'decl', n).name, census.type(getattr(n, 'decl', n).type)) for n in tree.ext]

    def test_distance_storage_dimensions_and_function_pointer_binding(self):
        rows = dict(self.parse('extern unsigned char far x[8][9];\n'
                              'extern void (far * near hook)(int, char far *);\n'
                              'extern void far * far * far handle;'))
        self.assertEqual(rows['x']['dimension'], '8')
        self.assertEqual(rows['x']['of']['dimension'], '9')
        self.assertEqual(rows['x']['of']['of']['qualifiers'], ['far'])
        self.assertEqual(rows['hook']['kind'], 'pointer')
        self.assertEqual(rows['hook']['qualifiers'], ['function_far', 'near'])
        self.assertEqual(rows['hook']['to']['kind'], 'function')
        self.assertEqual(rows['handle']['qualifiers'], ['far'])
        self.assertEqual(rows['handle']['to']['qualifiers'], ['far'])
        self.assertEqual(rows['handle']['to']['to']['qualifiers'], ['far'])

    def test_multideclarator_not_confused_by_initializer_or_asm(self):
        rows = dict(self.parse('int a[2] = {1,2}, *b = 0;\n'
                              'void far f(void) { _asm { mov ax, 1 } }\n'))
        self.assertEqual(set(rows), {'a', 'b', 'f'})
        self.assertEqual(rows['a']['kind'], 'array')
        self.assertEqual(rows['b']['kind'], 'pointer')

    def test_line_markers_survive_body_and_initializer_blanking(self):
        text = '# 10 "x.c"\nvoid f(void) {\n# 40 "x.c"\nint x; }\nint z;\n'
        tree = c_parser.CParser(lexer=D.MSCLexer).parse(D.skeleton(text))
        self.assertEqual(tree.ext[-1].coord.line, 41)

    def test_replay_rejects_stale_proof_and_canonical_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'src').mkdir()
            source=root/'src/test.c'
            source.write_bytes(b'extern int value;\n')
            inventory={'files':{'src/test.c':D.hashlib.sha256(source.read_bytes()).hexdigest()}}
            inv=root/'inventory.json';inv.write_text(json.dumps(inventory))
            target=b'extern unsigned value;\n'
            conflict={'inventory':'inventory.json','inventory_sha256':D.hashlib.sha256(inv.read_bytes()).hexdigest(),
                'drafts':[{'source':'src/test.c','sha256':D.hashlib.sha256(target).hexdigest(),
                    'edits':[{'start':7,'end':10,'old':'int','new':'unsigned'}]}]}
            cp=root/'conflicts.json';cp.write_text(json.dumps(conflict))
            with self.assertRaisesRegex(ValueError,'below this workspace build'):
                D.replay(cp,root/'src',root)
            self.assertEqual(D.replay(cp,root/'build/replay',root),1)
            self.assertEqual(source.read_bytes(),b'extern int value;\n')
            self.assertEqual((root/'build/replay/src/test.c').read_bytes(),target)
            source.write_bytes(b'extern long value;\n')
            with self.assertRaisesRegex(ValueError,'source pin is stale'):
                D.replay(cp,root/'build/replay',root)

    def test_classifier_preserves_sign_shape_and_abi_conflicts(self):
        def scalar(name): return {'kind':'scalar','name':name}
        signed, unsigned = scalar('signed int'), scalar('unsigned int')
        self.assertFalse(C.compatible(signed,unsigned))
        a={'kind':'array','dimension':'8','qualifiers':[],'of':signed}
        self.assertTrue(C.compatible(a,dict(a,dimension=None)))
        self.assertFalse(C.compatible(a,dict(a,dimension='9')))
        old={'kind':'function','returns':signed,'parameters':None}
        self.assertTrue(C.compatible(old,dict(old,parameters=[signed])))
        self.assertFalse(C.compatible(old,dict(old,parameters=[scalar('signed char')])))

    def test_classifier_rejects_unproven_or_stale_target_types(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'build') as tmp:
            folder=Path(tmp)
            inv=folder/'inventory.json'; target=folder/'target.json'
            minimal={'declarations':[],'records':[],'files':{},'disagreements':[],'record_groups':[]}
            inv.write_text(json.dumps(minimal)); target.write_text(json.dumps(minimal))
            with self.assertRaisesRegex(ValueError,'inventory proof is stale'):
                C.classify(inv,folder/'conflicts.json',target)
            proof=folder/'proof.json'
            proof.write_text(json.dumps({'inventory_sha256':D.hashlib.sha256(inv.read_bytes()).hexdigest(),
                                         'target_inventory_sha256':'invalid'}))
            with self.assertRaisesRegex(ValueError,'target proof is stale'):
                C.classify(inv,folder/'conflicts.json',target,proof)

    def test_snapshot_covers_all_files_and_locations(self):
        data = json.loads((ROOT / 'evidence/semantic/declarations/inventory.json').read_text())
        expected = {p.relative_to(ROOT).as_posix() for base, suffix in [('src','*.c'),('src','*.asm'),('include','*.h')]
                    for p in (ROOT / base).rglob(suffix)}
        self.assertEqual(set(data['files']), expected)
        self.assertEqual(data['errors'], [])
        bindings=data['registered_symbols']
        definitions={r['name'] for r in data['declarations'] if r['kind']=='function' and r['role']=='definition'}
        definitions.update(r['c_name'] for r in data['assembler'] if r['role']=='definition' and (r['public'] or r['type'].get('directive')=='proc'))
        self.assertTrue(all(r['name'] in definitions for r in bindings if r['namespace']=='code' and not r['alias_of']))
        self.assertEqual(len(data['declarations']), len({r['id'] for r in data['declarations']}))
        for path, digest in data['files'].items():
            self.assertEqual(D.hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), digest, path)
        for row in data['declarations']:
            self.assertIn(row['path'], expected)
            line = (ROOT / row['path']).read_text(encoding='latin1').splitlines()[row['line'] - 1]
            self.assertEqual(line.strip(), row['source_line'])
            # A macro-generated declaration is anchored at its invocation.
            if row['name'] not in line:
                self.fail(f"declaration name absent at physical location: {row['path']}:{row['line']} {row['name']}")

    def test_conflict_classification_has_complete_physical_coverage(self):
        inv_path=ROOT/'evidence/semantic/declarations/inventory.json'
        inv=json.loads(inv_path.read_text())
        report=json.loads(inv_path.with_name('conflicts.json').read_text())
        self.assertEqual(report['inventory_sha256'],D.hashlib.sha256(inv_path.read_bytes()).hexdigest())
        actual={r['symbol']:r for r in report['conflicts']}
        self.assertEqual(len(actual),len(report['conflicts']))
        self.assertEqual(set(actual),{r['symbol'] for r in inv['disagreements']})
        for group in inv['disagreements']:
            expected={d for v in group['variants'] for d in v['declarations']}
            assessments=actual[group['symbol']]['assessments']
            self.assertEqual(expected,{a['declaration'] for a in assessments})
            self.assertEqual(len(expected),len(assessments))
            for a in assessments:
                self.assertIn(a['classification'],{'a','b','c','compatible'})
                if a['classification']=='a':
                    self.assertIn(a['proof_kind'],{'documented deliberate serialization address view','isolated whole-module byte/fixup regression'})
                    if a['proof_kind'].startswith('isolated'):
                        self.assertTrue(a['failure'])
                        self.assertTrue(a['probe_edits'])
                if a['classification']=='b':
                    self.assertTrue(a['draft'])
                    self.assertTrue(a['verify_log'])

    def test_pinned_period_model_distinguishes_distance_from_placement(self):
        import compiler
        from omf import OmfReader
        from pathlib import Path
        profile=compiler.toolchain()['profiles']['msc600ax']
        if not Path(profile['directory']).is_dir():
            self.skipTest('requires pinned period compiler')
        cases=json.loads((ROOT/'evidence/semantic/declarations/abi-probe.json').read_text())['cases']
        for case in cases:
            compiled=compiler.compile_c(case['source'],case['profile'],case['flags'])
            self.assertTrue(compiled.ok,compiled.log)
            obj=OmfReader(communals=True).read(compiled.obj)
            if case['name']=='tentative':
                self.assertEqual({r['name']:r['kind'] for r in obj.communals},{'_a':'far','_b':'far','_c':'near'})
            else:
                publics={r['name']:r['segment'] for r in obj.publics}
                self.assertEqual(publics['_a'],'_DATA')
                self.assertEqual(publics['_c'],'_DATA')
                self.assertNotEqual(publics['_b'],'_DATA')


if __name__ == '__main__':
    unittest.main()
