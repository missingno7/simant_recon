"""Invented canonical modules; publication is confined to a temporary root."""
from contextlib import ExitStack, redirect_stdout
import io
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / 'build/workers/file-headers/tests'
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT))
import rename as r
import canonical
import lockfile
import modules
import promote
from omf import ObjectModule
REAL_VERIFY_MODULE = modules.verify_module


def row(old='old', new='fresh', kind='descriptive'):
    return {'old': old, 'new': new, 'kind': kind, 'why': 'invented DOS evidence'}


class TokenControls(unittest.TestCase):
    def test_review_rationale_follows_identifier_references_only(self):
        row = dict(reason='Reads old_id and old_id_count in the old view.')
        doc = dict(schema='simant-semantic-overrides-v1', functions={'f': row}, data={})
        raw, count = r.carry_classification_reviews(
            r.json_bytes(doc), {}, {'old_id': 'new_id', 'old': 'new'}, {})
        self.assertEqual(count, 0)
        self.assertEqual(json.loads(raw)['functions']['f']['reason'],
                         'Reads new_id and old_id_count in the old view.')

    def test_classification_reviews_require_exact_replay_on_the_pinned_source(self):
        before = b'int old_id = 1; /* old_id */\nchar *s = "old_id";\n'
        after = b'int fresh = 1; /* fresh */\nchar *s = "old_id";\n'
        asm = b'call _old_id\n'
        def review(path, source):
            return dict(reason='original review', review_source=dict(path=path, sha256=canonical.sha(source)))
        doc = dict(schema='simant-semantic-overrides-v1',
                   functions={'root:1234:0000': review('u.c', before), 'other': review('v.asm', asm)},
                   data={'old_id': review('u.c', before), 'unchanged': review('w.c', before)})
        def carry(c=after, a=b'call _fresh\n'):
            return r.carry_classification_reviews(r.json_bytes(doc), {'u.c': (before, c), 'v.asm': (asm, a)},
                                                  {'old_id': 'fresh'}, {'_old_id': '_fresh'})
        raw, count = carry()
        self.assertEqual(count, 3)
        updated = json.loads(raw)
        self.assertEqual(updated['data'], {'fresh': review('u.c', after),
                                           'unchanged': doc['data']['unchanged']})
        self.assertEqual(updated['functions']['root:1234:0000'], review('u.c', after))
        self.assertEqual(updated['functions']['other'], review('v.asm', b'call _fresh\n'))
        for bad in (after.replace(b'1', b'2'), after.replace(b'old_id', b'fresh'),
                    after.replace(b'/* fresh */', b'/* unrelated */'), after + b'int extra;'):
            with self.assertRaisesRegex(r.RenameError, 'manual review: u.c, v.asm'):
                carry(bad, b'jmp _fresh\n')
        doc['data']['old_id']['review_source']['sha256'] = '0' * 64
        with self.assertRaisesRegex(r.RenameError, 'manual review: u.c'):
            carry()

    def test_representation_metadata_requires_existing_exact_address_binding(self):
        registry = {'data': {'old': {'seg': 0x1000, 'off': 6},
                             'owner': {'seg': 0x1000, 'off': 0}}}
        view = {'alias': '_old', 'target': '_owner', 'offset': 6, 'kind': 'data',
                'view': {'kind': 'signed rectangle field'}}
        program = {'aliases': [view]}
        self.assertEqual(r.representation_alias_binding(program, registry, 'old'), view)
        for change in ({'offset': 4}, {'target': '_missing'}, {'view': {}},
                       {'kind': 'code'}, {'offset': -1}):
            bad = {'aliases': [{**view, **change}]}
            self.assertIsNone(r.representation_alias_binding(bad, registry, 'old'))
        registry['data']['old']['off'] = 8
        self.assertIsNone(r.representation_alias_binding(program, registry, 'old'))

    def test_headers_replace_only_leading_comments_and_preserve_line_endings(self):
        text = ' /* old evidence */\r\n/* more */\r\n\r\n#include "x.h"\r\n/* function */\r\nint x;\r\n'
        end, old = r.leading_comments(text)
        self.assertEqual(old, 'old evidence\nmore')
        header = 'New summary.\nRetained evidence: old evidence; more.'
        result = r.replace_header(text, header)
        self.assertTrue(result.endswith(text[end:]))
        self.assertIn('/* function */', result)
        self.assertEqual(result.count('/*'), 2)
        self.assertNotIn('\n', result.replace('\r\n', ''))
        self.assertEqual(r.replace_header(result, header), result)

    def test_masm_header_consumes_semicolon_and_comment_blocks_only(self):
        text = '; old\nCOMMENT !\nretained fact\n!\n\n_TEXT SEGMENT\n; procedure fact\n'
        end, old = r.leading_comments(text, 'asm')
        self.assertEqual(old, 'old\nretained fact')
        result = r.replace_header(text, 'Summary.\nretained fact', 'asm')
        self.assertEqual(result, '; Summary.\n; retained fact\n\n' + text[end:])

    def test_header_delimiter_injection_and_unterminated_comments_are_refused(self):
        for value in ('', 'bad */ int x;', '/* nested', 'bad\x00', 'non-ascii: \u00e9'):
            with self.assertRaises(r.RenameError):
                r.replace_header('int x;', value)
        for text, lang in [('/* broken', 'c'), ('COMMENT ! broken', 'asm')]:
            with self.assertRaises(r.RenameError):
                r.replace_header(text, 'Summary.', lang)

    def test_c_tokens_literals_comments_and_preprocessor(self):
        text = ('int old, old_suffix; char *s = "old \\"old";\n'
                "int ch = 'o'; /* old prose, `old`, old(), function old */\n"
                '#define ALIAS old\n#include <old.h>\n#include "old.h"\n'
                'int f(void) { _asm { mov ax,old ; old prose\n } return old; }\n')
        new = r.replace_tokens(text, {'old': 'fresh'})
        self.assertIn('int fresh, old_suffix;', new)
        self.assertIn('/* old prose, `fresh`, fresh(), function fresh */', new)
        self.assertIn('#define ALIAS fresh', new)
        self.assertIn('#include <old.h>', new)
        self.assertIn('#include "old.h"', new)
        self.assertIn('mov ax,fresh ; old prose', new)
        self.assertIn('return fresh;', new)
        self.assertEqual(new.count('"old'), text.count('"old'))

    def test_asm_decorations_quoted_data_and_comment_blocks(self):
        text = ('PUBLIC _old\n_old PROC FAR\n call @old\n mov ax,old\n'
                " db 'old', 'isn''t old', \"old\" ; `old`, ordinary old\n"
                'COMMENT !\nold is prose\n!\n_old ENDP\n')
        new = r.replace_tokens(text, r.spellings({'old': 'fresh'}, {}), 'asm')
        self.assertIn('PUBLIC _fresh\n_fresh PROC', new)
        self.assertIn('call @fresh', new)
        self.assertIn("db 'old', 'isn''t old', \"old\" ; `fresh`, ordinary old", new)
        self.assertIn('old is prose', new)

    def test_pascal_and_address_comment(self):
        mapping = r.spellings({'f_0001_0000': 'ReadIt'}, {'code': {'f_0001_0000': {'convention': 'pascal'}}})
        self.assertEqual(mapping['F_0001_0000'], 'READIT')
        self.assertEqual(r.replace_tokens('/* f_0001_0000 */', mapping), '/* ReadIt */')

    def test_metadata_schema_fields_and_evidence_paths_are_not_symbols(self):
        data = {'name': 'name', 'status': 'status', 'receipt': 'evidence/name/status.json',
                'kind': 'code',
                'claims': {'name': {'name': 'name', 'status': 'status'}}}
        actual = r.renamed(data, {'name': 'fresh_name', 'status': 'fresh_status', 'code': 'fresh_code'})
        self.assertEqual(actual, {'name': 'fresh_name', 'status': 'status', 'kind': 'code',
            'receipt': 'evidence/name/status.json',
            'claims': {'fresh_name': {'name': 'fresh_name', 'status': 'status'}}})

    def test_identifier_shaped_comment_references_preserve_ordinary_prose(self):
        text = '/* ReadMap uses RRand and word_count, and retains the value. */'
        self.assertEqual(r.replace_tokens(text, {'ReadMap': 'RenderMap', 'RRand': 'Random',
            'word_count': 'count', 'value': 'total'}),
            '/* RenderMap uses Random and count, and retains the value. */')


class MetadataOnlyControls(unittest.TestCase):
    def setUp(self):
        scratch = ROOT / 'build/workers/facts-export/tests'
        scratch.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=scratch)
        self.root = Path(self.temp.name)
        self.stack = ExitStack()
        self.stack.enter_context(patch.object(r, 'ROOT', self.root))
        self.stack.enter_context(patch.multiple(lockfile, ROOT=self.root,
            LOCK=self.root / 'build/locks/canonical.lock'))
        (self.root / 'layout').mkdir(parents=True)
        (self.root / 'evidence/cross_version').mkdir(parents=True)
        self.registry_path = self.root / 'layout/symbols.json'
        self.registry = {
            'schema': 'simant-symbols-v1',
            'code': {
                'Fresh': {'unit': 'root', 'seg': 0x1000, 'off': 1, 'grounding': 'test'},
                'descriptive_fn': {'unit': 'root', 'seg': 0x1000, 'off': 2, 'grounding': 'test'},
            },
            'data': {
                'descriptive_data': {'seg': 0x2000, 'off': 3, 'grounding': 'test'},
                'recovered_data': {'seg': 0x2000, 'off': 4, 'grounding': 'test',
                                   'name_kind': 'descriptive',
                                   'name_kind_evidence': {'policy': 'AGENTS.md rule 7',
                                                          'result': 'prior unaudited classification'}},
                'high_data': {'seg': 0x2000, 'off': 5, 'grounding': 'test',
                              'name_kind': 'descriptive',
                              'name_kind_evidence': {'policy': 'AGENTS.md rule 7',
                                                     'result': 'prior unaudited classification'}},
            },
            'runtime': {},
        }
        self.registry_path.write_text(json.dumps(self.registry, indent=1) + '\n', encoding='utf-8')
        self.decisions_path = self.root / 'evidence/cross_version/decisions.json'
        self.decisions_path.write_text(json.dumps({'pairs': {
            'root:1000:0001': {'confidence': 'CONFIRMED', 'win16': '_Fresh',
                               'evidence': ['independent anchor A', 'independent anchor B']},
            'root:2000:0004': {'confidence': 'CONFIRMED', 'win16': '_recovered_data',
                               'evidence': ['global anchor A', 'global anchor B']},
            'root:2000:0005': {'confidence': 'HIGH', 'win16': '_high_data',
                               'evidence': ['global high anchor A', 'global high anchor B']},
        }}), encoding='utf-8')

    def tearDown(self):
        self.stack.close()
        self.temp.cleanup()

    def rows(self):
        return [
            {'section': 'code', 'name': 'Fresh', 'kind': 'recovered',
             'evidence': {'registry': 'evidence/cross_version/decisions.json',
                          'address': 'root:1000:0001', 'confidence': 'CONFIRMED'}},
            {'section': 'code', 'name': 'descriptive_fn', 'kind': 'descriptive',
             'evidence': {'registry': 'evidence/cross_version/decisions.json',
                          'address': 'root:1000:0002',
                          'result': 'no matching anchored recovered name record'}},
            {'section': 'data', 'name': 'descriptive_data', 'kind': 'descriptive',
             'evidence': {'policy': 'AGENTS.md rule 7',
                          'registry': 'evidence/cross_version/decisions.json',
                          'result': 'no qualifying recovered-name evidence is recorded'}},
            {'section': 'data', 'name': 'recovered_data', 'kind': 'recovered',
             'evidence': {'registry': 'evidence/cross_version/decisions.json',
                          'address': 'root:2000:0004', 'confidence': 'CONFIRMED',
                          'anchor_count': 2}},
            {'section': 'data', 'name': 'high_data', 'kind': 'recovered',
             'evidence': {'registry': 'evidence/cross_version/decisions.json',
                          'address': 'root:2000:0005', 'confidence': 'HIGH',
                          'anchor_count': 2}},
        ]

    def test_metadata_only_verify_and_publish_touch_symbols_registry_only(self):
        batch_path = self.root / 'name-kinds.json'
        batch_path.write_text(json.dumps(self.rows()), encoding='utf-8')
        before = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(r.main(['--metadata-only', str(batch_path), '--verify-only']), 0)
        self.assertIn('VERIFIED:', output.getvalue())
        after_verify = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        self.assertEqual(before, after_verify)

        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(r.main(['--metadata-only', str(batch_path)]), 0)
        self.assertIn('layout/symbols.json only', output.getvalue())
        after = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        self.assertEqual({p for p in before if before[p] != after.get(p)}, {Path('layout/symbols.json')})
        updated = json.loads(self.registry_path.read_text(encoding='utf-8'))
        self.assertEqual(updated['code']['Fresh']['name_kind'], 'recovered')
        self.assertEqual(updated['code']['descriptive_fn']['name_kind'], 'descriptive')
        self.assertEqual(updated['data']['descriptive_data']['name_kind'], 'descriptive')
        self.assertEqual(updated['data']['recovered_data']['name_kind'], 'recovered')
        self.assertEqual(updated['data']['high_data']['name_kind'], 'recovered')

    def test_metadata_only_rejects_recovered_name_without_matching_decision(self):
        rows = self.rows()
        rows[1]['kind'] = 'recovered'
        rows[1]['evidence'] = {'registry': 'evidence/cross_version/decisions.json',
                               'address': 'root:1000:0002', 'confidence': 'CONFIRMED'}
        with self.assertRaisesRegex(r.RenameError, 'matching anchored decision or DOS string'):
            r.apply_name_kinds(rows, verify_only=True)

    def test_metadata_only_accepts_high_name_with_two_recorded_anchors(self):
        decisions = json.loads(self.decisions_path.read_text(encoding='utf-8'))
        decisions['pairs']['root:1000:0002'] = {
            'confidence': 'HIGH', 'win16': '_descriptive_fn',
            'evidence': ['independent caller anchor', 'independent body anchor']}
        self.decisions_path.write_text(json.dumps(decisions), encoding='utf-8')
        rows = self.rows()
        rows[1]['kind'] = 'recovered'
        rows[1]['evidence'] = {'registry': 'evidence/cross_version/decisions.json',
                               'address': 'root:1000:0002', 'confidence': 'HIGH',
                               'anchor_count': 2}
        self.assertEqual(r.apply_name_kinds(rows, verify_only=True), 0)

    def test_metadata_only_requires_evidence_for_descriptive_globals(self):
        rows = self.rows()
        rows[2]['evidence'] = {'policy': 'AGENTS.md rule 7',
                               'registry': 'evidence/cross_version/decisions.json'}
        with self.assertRaisesRegex(r.RenameError, 'descriptive global evidence'):
            r.apply_name_kinds(rows, verify_only=True)

    def test_metadata_only_downgrades_a_one_anchor_high_function_to_descriptive(self):
        self.registry['code']['descriptive_fn'].update(
            name_kind='recovered',
            name_kind_evidence={'registry': 'evidence/cross_version/decisions.json',
                                'address': 'root:1000:0002', 'confidence': 'HIGH',
                                'anchor_count': 1})
        self.registry_path.write_text(json.dumps(self.registry, indent=1) + '\n', encoding='utf-8')
        decisions = json.loads(self.decisions_path.read_text(encoding='utf-8'))
        decisions['pairs']['root:1000:0002'] = {
            'confidence': 'HIGH', 'win16': '_descriptive_fn', 'evidence': ['single anchor']}
        self.decisions_path.write_text(json.dumps(decisions), encoding='utf-8')
        rows = self.rows()
        rows[1]['evidence']['result'] = 'decision contains fewer than two independent anchors'
        self.assertEqual(r.apply_name_kinds(rows, verify_only=False), 0)
        updated = json.loads(self.registry_path.read_text(encoding='utf-8'))
        self.assertEqual(updated['code']['descriptive_fn']['name_kind'], 'descriptive')


class TransactionControls(unittest.TestCase):
    def setUp(self):
        HERE.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=HERE)
        self.root = Path(self.temp.name)
        self.stack = ExitStack()
        self.stack.enter_context(patch.object(r, 'ROOT', self.root))
        self.stack.enter_context(patch.multiple(canonical, ROOT=self.root, PROGRAM=self.root / 'src/program.json'))
        self.stack.enter_context(patch.multiple(lockfile, ROOT=self.root, LOCK=self.root / 'build/locks/canonical.lock'))
        self.stack.enter_context(patch.object(r.modules, 'link_after_reasons', return_value=[]))
        self.stack.enter_context(patch.object(r.modules, 'placement_overlap_reasons', return_value=[]))
        self.key = 'root:0001'
        self.source = 'src/root/m0001.c'
        self.text = 'extern int value;\nint old(void) { return value; }\nint peer(void) { return old(); }\n'
        self.module = {'unit': 'root', 'seg': 1, 'source': self.source,
                       'source_sha256': canonical.sha(self.text.encode()), 'lang': 'c',
                       'profile': 'msc600ax', 'flags': ['/AL', '/Os', '/Zi'],
                       'placements': {'_DATA': {'seg': 2, 'off': 0, 'size': 2}},
                       'extent': {'start': 16, 'end': 22},
                       'claims': [{'name': 'old', 'unit': 'root', 'seg': 1, 'off': 0, 'size': 3,
                                   'steered': 'old requires original declaration order'},
                                  {'name': 'peer', 'unit': 'root', 'seg': 1, 'off': 3, 'size': 3}]}
        self.program = {'schema': 'simant-canonical-program-v1', 'modules': [
            {'key': self.key, **{f: self.module[f] for f in
                ('source', 'source_sha256', 'lang', 'profile', 'flags', 'unit')}}],
            'aliases': [{'alias': '_view', 'target': '_old'}], 'semantics': []}
        self.man = {'modules': {self.key: self.module}}
        self.syms = {'code': {'old': {'unit': 'root', 'seg': 1, 'off': 0},
                              'peer': {'unit': 'root', 'seg': 1, 'off': 3}},
                     'data': {'value': {'seg': 2, 'off': 0}}, 'runtime': {'_malloc': {'seg': 3, 'off': 0}}}
        self.write(self.source, self.text)
        self.persist()
        self.verifier = self.stack.enter_context(patch.object(r.modules, 'verify_module', side_effect=self.verify))
        self.fail_when = lambda text: False

    def tearDown(self):
        self.stack.close()
        self.temp.cleanup()

    def write(self, rel, content):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())

    def persist(self):
        self.write('layout/manifest.json', json.dumps(self.man))
        self.write('layout/symbols.json', json.dumps(self.syms))
        self.write('src/program.json', json.dumps(self.program))

    def read(self, rel):
        return json.loads((self.root / rel).read_bytes())

    def snapshot(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for folder in ('src', 'layout', 'evidence')
                for p in (self.root / folder).rglob('*') if p.is_file()}

    def verify(self, text, module, claims, **kwargs):
        failed = self.fail_when(text)
        name = claims[0]['name']
        self.assertIn('_' + name, r.match.symbols())
        self.assertIn(name, r.symbols.load()['code'])
        result = {'compile_ok': True, 'exact': not failed, 'claims': {
            c['name']: {'exact': not (failed and c['name'] == name),
                        'reasons': ['bytes differ'] if failed and c['name'] == name else [],
                        'reloc_order': 'EXACT'} for c in claims},
            'data': {'_DATA': {'exact': True, 'reasons': [], 'align': 'word', 'size': 2}},
            'extent': {'exact': not failed, 'reasons': ['length differs'] if failed else [],
                       'reloc_order': 'GROUPED'},
            'scaffold': [], 'object_sha256': canonical.sha(text.encode()), 'contribution_sha256': 'live'}
        collect = kwargs.get('collect', {})
        collect['code'] = [{'name': name, 'bytes': b'\x90\xcb' if not failed else b'\x91\xcb'}]
        collect['object'] = b'invented'
        return result

    def run_batch(self, rows=None, **kwargs):
        output = io.StringIO()
        with redirect_stdout(output):
            code = r.run(rows or [row()], **kwargs)
        return code, output.getvalue()

    def header_row(self):
        return {'module': self.key, 'header': 'Header summary.\nNames and folders are inferred.\nWindows: SIMONE.',
                'summary': 'Header summary.', 'windows_group': 'SIMONE',
                'kind': 'descriptive', 'why': 'invented reviewed source evidence',
                'evidence': [{'path': 'invented/source-evidence.json', 'fact': 'test fixture'}]}

    def test_header_updates_annotations_pins_and_journal_with_fresh_proof(self):
        operations = [self.header_row()]
        code, output = self.run_batch(operations)
        self.assertEqual(code, 0, output)
        raw = (self.root / self.source).read_bytes()
        self.assertTrue(raw.startswith(b'/*\n * Header summary.'))
        self.assertTrue(raw.endswith(self.text.encode()))
        for record in (self.read('src/program.json')['modules'][0],
                       self.read('layout/manifest.json')['modules'][self.key]):
            self.assertEqual(record['summary'], operations[0]['summary'])
            self.assertEqual(record['windows_group'], 'SIMONE')
            self.assertEqual(record['file_header']['text'], operations[0]['header'])
            self.assertEqual(record['file_header']['evidence'], operations[0]['evidence'])
            self.assertEqual(record['source_sha256'], canonical.sha(raw))
        self.assertEqual(self.read('layout/symbols.json'), self.syms)
        journal = self.read('evidence/promotions.jsonl')
        self.assertEqual(journal['module'], 'ANNOTATE')
        self.assertEqual(self.verifier.call_count, 2)
        self.assertNotIn('#line', raw.decode())

    def test_header_verify_only_stages_complete_ledger_without_publication(self):
        before = self.snapshot()
        code, output = self.run_batch([self.header_row()], verify_only=True)
        self.assertEqual(code, 0, output)
        self.assertEqual(before, self.snapshot())
        report_path = next((self.root / 'build/scratch').glob('rename-*/result.json'))
        report = json.loads(report_path.read_bytes())
        self.assertFalse(report['published'])
        self.assertEqual(report['modules_reproven'], [self.key])
        staged = report_path.parent / 'proposed/layout/manifest.json'
        self.assertEqual(json.loads(staged.read_bytes())['modules'][self.key]['summary'], 'Header summary.')

    def test_header_refuses_live_contribution_change_even_if_claims_are_exact(self):
        original = self.verify
        def changed(text, *args, **kwargs):
            result = original(text, *args, **kwargs)
            if 'Header summary' in text:
                result['contribution_sha256'] = 'changed ordered fixups'
            return result
        self.verifier.side_effect = changed
        before = self.snapshot()
        code, output = self.run_batch([self.header_row()], verify_only=True)
        self.assertEqual(code, 1)
        self.assertIn('live compiler contributions', output)
        self.assertEqual(before, self.snapshot())

    def test_header_failure_keeps_peer_claims_and_all_canonical_files(self):
        self.fail_when = lambda text: 'Header summary' in text
        before = self.snapshot()
        code, output = self.run_batch([self.header_row()], verify_only=True)
        self.assertEqual(code, 1, output)
        self.assertIn('first differing bytes', output)
        self.assertEqual(before, self.snapshot())
        self.assertEqual([c['name'] for c in self.verifier.call_args_list[1].args[2]], ['old', 'peer'])

    def test_header_source_owned_storage_does_not_invent_historical_module(self):
        self.man['modules'] = {}
        self.program['modules'][0]['storage_contract'] = {'data_only': True}
        self.persist()
        session = r.Session(self.root / 'unused')
        rows = session.validate_rows([self.header_row()])
        mapping, changed, program, man, registry = session.prepare(rows)
        self.assertFalse(man['modules'])
        self.assertEqual(man['source_annotations'][self.key]['windows_group'], 'SIMONE')
        self.assertEqual(program['modules'][0]['summary'], 'Header summary.')
        self.assertEqual(program['modules'][0]['source_sha256'], canonical.sha(changed[self.key]))
        self.assertEqual(registry, self.syms)
        self.assertEqual(mapping, {})

    def test_header_publication_failure_rolls_back_sources_and_metadata(self):
        before = self.snapshot()
        original = r.os.replace
        def failing(source, target):
            if str(target).endswith('symbols.json'):
                raise OSError('header publication failure')
            return original(source, target)
        with patch.object(r.os, 'replace', side_effect=failing):
            with self.assertRaisesRegex(OSError, 'header publication failure'):
                self.run_batch([self.header_row()])
        self.assertEqual(before, self.snapshot())

    def test_header_batches_reject_duplicates_mixed_operations_and_false_name_kind(self):
        header = self.header_row()
        self.module['source_name_kind'] = 'descriptive'
        self.persist()
        for operations in ([header, header], [header, row()], [{**header, 'module': 'missing'}],
                           [{**header, 'kind': 'recovered'}], [{**header, 'windows_group': 'GUESS'}]):
            with self.assertRaises(r.RenameError):
                self.run_batch(operations, verify_only=True)

    def test_header_cli_and_scratch_parent(self):
        batch = self.root / 'headers.json'
        batch.write_text(json.dumps([self.header_row()]))
        with patch.object(r, 'run', return_value=0) as run:
            self.assertEqual(r.main(['--headers', str(batch), '--verify-only', '--scratch-parent',
                                     str(self.root / 'build/workers/file-headers')]), 0)
        self.assertEqual(run.call_args.args[0], [self.header_row()])
        self.assertTrue(run.call_args.kwargs['verify_only'])
        self.assertEqual(run.call_args.kwargs['scratch_parent'], self.root / 'build/workers/file-headers')

    def test_header_translates_only_opaque_lint_line_locations(self):
        original = self.verify
        bad = [False]
        def lint_location(text, *args, **kwargs):
            result = original(text, *args, **kwargs)
            line = 2 + text.count('\n') - self.text.count('\n')
            result['opaque_data'] = [{'line': line, 'bytes': 64, 'marked': False, 'what': 'table'}]
            if bad[0] and 'Header summary' in text:
                result['opaque_data'][0]['bytes'] = 65
            return result
        self.verifier.side_effect = lint_location
        before = self.snapshot()
        code, output = self.run_batch([self.header_row()], verify_only=True)
        self.assertEqual(code, 0, output)
        self.assertEqual(before, self.snapshot())
        bad[0] = True
        code, output = self.run_batch([self.header_row()], verify_only=True)
        self.assertEqual(code, 1, output)
        self.assertEqual(before, self.snapshot())

    def test_relative_scratch_parent_produces_absolute_dos_tool_mount(self):
        self.write('fake-tools/BIN/CL.EXE', b'invented compiler')
        profile = {'directory': str(self.root / 'fake-tools'),
                   'files': {'BIN/CL.EXE': canonical.sha(b'invented compiler')}}
        original = self.verify
        def tool_mount(*args, **kwargs):
            tree = r.compiler.pinned_tree(profile)
            self.assertTrue(tree.is_absolute())
            self.assertEqual((tree / 'BIN/CL.EXE').read_bytes(), b'invented compiler')
            return original(*args, **kwargs)
        self.verifier.side_effect = tool_mount
        previous = Path.cwd()
        try:
            r.os.chdir(self.root)
            code, output = self.run_batch([self.header_row()], verify_only=True,
                                         scratch_parent=Path('build/workers/file-headers'))
        finally:
            r.os.chdir(previous)
        self.assertEqual(code, 0, output)

    def test_header_refuses_disagreement_between_text_and_ledger(self):
        for extra in ({'summary': 'Absent summary.'}, {'windows_group': 'GR'}):
            with self.assertRaisesRegex(r.RenameError, 'recorded summary and Windows group'):
                self.run_batch([{**self.header_row(), **extra}], verify_only=True)

    def test_header_predecessor_pin_and_verify_only_concurrent_edit_are_protected(self):
        with self.assertRaisesRegex(r.RenameError, 'header predecessor source pin differs'):
            self.run_batch([{**self.header_row(), 'source_sha256': 'stale'}], verify_only=True)
        original = r.Session.stage_metadata
        def concurrent(session, rows, outcome):
            result = original(session, rows, outcome)
            self.write(self.source, self.text + '/* concurrent */')
            return result
        with patch.object(r.Session, 'stage_metadata', concurrent):
            with self.assertRaisesRegex(r.RenameError, 'canonical input changed during rename'):
                self.run_batch([self.header_row()], verify_only=True)
        self.assertTrue((self.root / self.source).read_text().endswith('/* concurrent */'))

    def test_header_preserves_existing_semantic_review_without_rewriting_it(self):
        semantic = {'function': 'peer', 'module': self.key, 'status': 'BEHAVIOR_EXACT_CONFIRMED',
                    'definition_sha256': canonical.definition_sha(self.text, 'peer'), 'receipt': 'evidence/peer.json'}
        self.program['semantics'] = [semantic]
        self.write(semantic['receipt'], json.dumps({
            'schema': 'simant-canonical-semantic-review-v1', **semantic,
            'audit': {'status': 'BEHAVIOR_EXACT_CONFIRMED', 'unexplained_semantic_differences': []},
            'root_review': {'reviewer': 'root', 'complete_cfg': True, 'complete_data_widths': True,
                            'complete_calls_effects': True, 'codegen_only_residue': True}}))
        self.persist()
        before = (self.root / semantic['receipt']).read_bytes()
        code, output = self.run_batch([self.header_row()])
        self.assertEqual(code, 0, output)
        self.assertEqual(self.read('src/program.json')['semantics'], [semantic])
        self.assertEqual((self.root / semantic['receipt']).read_bytes(), before)
        canonical.check_semantic_review(semantic, (self.root / self.source).read_text())

    def test_success_updates_all_ledgers_and_journal_once(self):
        code, output = self.run_batch([row(kind='recovered')])
        self.assertEqual(code, 0)
        self.assertIn('python portable/refresh_pins.py', output)
        self.assertIn('python tools/validate.py', output)
        symbols = self.read('layout/symbols.json')['code']
        self.assertNotIn('old', symbols)
        self.assertEqual(symbols['fresh']['history'], [{'was': 'old', 'why': 'invented DOS evidence'}])
        self.assertEqual(symbols['fresh']['name_kind'], 'recovered')
        program = self.read('src/program.json')
        module = self.read('layout/manifest.json')['modules'][self.key]
        raw = (self.root / self.source).read_bytes()
        self.assertEqual(module['source_sha256'], canonical.sha(raw))
        self.assertEqual(program['modules'][0]['source_sha256'], canonical.sha(raw))
        self.assertEqual(module['object_sha256'], canonical.sha(raw))
        self.assertEqual(module['claims'][0]['name'], 'fresh')
        self.assertEqual(module['claims'][0]['steered'], 'fresh requires original declaration order')
        self.assertEqual(program['aliases'][0]['target'], '_fresh')
        self.assertEqual(len((self.root / 'evidence/promotions.jsonl').read_text().splitlines()), 1)
        self.assertEqual(len(self.verifier.call_args_list), 2)
        self.assertEqual(self.verifier.call_args_list[1].args[1]['flags'], ['/AL', '/Os', '/Zi'])
        self.assertEqual(self.verifier.call_args_list[1].args[1]['extent'], self.module['extent'])

    def test_address_alias_retirement_rewrites_references_and_removes_alias_records(self):
        alias_name = 'f_0001_0003'
        self.text += (f'extern int peer(void);\nextern int {alias_name}(void);\n'
                      f'int alias_user(void) {{ return {alias_name}(); }}\n')
        self.module['source_sha256'] = canonical.sha(self.text.encode())
        self.program['modules'][0]['source_sha256'] = self.module['source_sha256']
        self.program['aliases'].append({'alias': '_' + alias_name, 'target': '_peer', 'offset': 0,
            'kind': 'code', 'view': {'kind': 'same_function_identifier'}})
        self.syms['code'][alias_name] = {'unit': 'root', 'seg': 1, 'off': 3, 'alias_of': 'peer'}
        self.write(self.source, self.text)
        self.write('include/aliases.h', f'extern int {alias_name}(void);\n')
        self.persist()

        code, output = self.run_batch([row(alias_name, 'peer')])

        self.assertEqual(code, 0, output)
        rewritten = (self.root / self.source).read_text()
        self.assertIn('return peer();', rewritten)
        self.assertNotIn(alias_name, rewritten)
        self.assertIn('extern int peer(void);', (self.root / 'include/aliases.h').read_text())
        self.assertNotIn(alias_name, self.read('layout/symbols.json')['code'])
        self.assertFalse(any(alias['alias'] == '_' + alias_name
                             for alias in self.read('src/program.json')['aliases']))
        self.assertEqual(self.read('layout/symbols.json')['code']['peer']['off'], 3)

    def test_same_storage_owner_can_be_renamed_to_existing_named_alias(self):
        owner = 'g_1234'
        self.text += f'int {owner} = 7;\nint owner_user(void) {{ return {owner} + value; }}\n'
        self.module['source_sha256'] = canonical.sha(self.text.encode())
        self.program['modules'][0]['source_sha256'] = self.module['source_sha256']
        self.program['aliases'].append({'alias': '_value', 'target': '_' + owner, 'offset': 0,
            'kind': 'data', 'view': {'kind': 'same_storage_identifier'}})
        self.write(self.source, self.text)
        self.persist()

        code, output = self.run_batch([row(owner, 'value')])

        self.assertEqual(code, 0, output)
        rewritten = (self.root / self.source).read_text()
        self.assertIn('int value = 7;', rewritten)
        self.assertNotIn(owner, rewritten)
        self.assertTrue(any(alias['alias'] == '_view' for alias in self.read('src/program.json')['aliases']))
        self.assertFalse(any(alias['target'] == '_' + owner
                             for alias in self.read('src/program.json')['aliases']))

    def test_external_comment_rewrite_preserves_pinned_header_code(self):
        self.write('include/ids.h', '/* Evidence: FileSelect owns this resource. */\n'
                   'extern int FileSelect(void);\n')
        self.write('layout/toolchain.json', json.dumps({'profiles': {'test': {'include_files': {
            'repo:include/ids.h': '0' * 64}}}}))
        row_ = {'comments': 'include/ids.h', 'old': 'FileSelect', 'new': 'o09_35F5_03C6',
                'kind': 'descriptive', 'why': 'restore an identifier mention in a pinned comment'}

        code, output = self.run_batch([row_])

        self.assertEqual(code, 0, output)
        actual = (self.root / 'include/ids.h').read_text()
        self.assertIn('/* Evidence: o09_35F5_03C6 owns this resource. */', actual)
        self.assertIn('extern int FileSelect(void);', actual)
        pin = self.read('layout/toolchain.json')['profiles']['test']['include_files']['repo:include/ids.h']
        self.assertEqual(pin, canonical.sha(actual.encode()))
        self.assertEqual(self.verifier.call_count, 0)

    def test_collision_in_local_registry_runtime_and_keywords(self):
        for new in ('value', 'peer', 'malloc', 'int', 'x' * 32, 'bad-name'):
            before = self.snapshot()
            with self.assertRaises(r.RenameError):
                self.run_batch([row(new=new)])
            self.assertEqual(self.snapshot(), before)
        self.text += 'int local_name;\n'
        self.module['source_sha256'] = canonical.sha(self.text.encode())
        self.program['modules'][0]['source_sha256'] = self.module['source_sha256']
        self.write(self.source, self.text)
        self.persist()
        with self.assertRaisesRegex(r.RenameError, 'identifier collision'):
            self.run_batch([row(new='local_name')])

    def test_failed_rename_leaves_every_file_untouched(self):
        self.fail_when = lambda text: 'fresh' in text
        before = self.snapshot()
        original_symbols = r.match.symbols
        code, output = self.run_batch()
        self.assertEqual(code, 1)
        self.assertIn('REFUSED SET: old=fresh', output)
        self.assertIn('fresh: first differing bytes +0x0: before=90cb after=91cb', output)
        self.assertEqual(self.snapshot(), before)
        self.assertIs(r.match.symbols, original_symbols)

    def test_verify_only_writes_nothing_outside_own_scratch(self):
        before = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        code, _ = self.run_batch(verify_only=True)
        self.assertEqual(code, 0)
        for p in self.root.rglob('*'):
            if p.is_file() and not p.is_relative_to(self.root / 'build/scratch'):
                self.assertEqual(p.read_bytes(), before[p.relative_to(self.root)])
        self.assertEqual(self.snapshot(), {str(k).replace('\\', '/'): v for k, v in before.items()})
        self.assertFalse((self.root / 'build/locks').exists())

    def test_keep_going_reverifies_surviving_batch(self):
        self.fail_when = lambda text: 'fresh' in text
        code, _ = self.run_batch([row(), row('peer', 'renamed_peer')], keep_going=True)
        self.assertEqual(code, 1)
        symbols = self.read('layout/symbols.json')['code']
        self.assertIn('old', symbols)
        self.assertIn('renamed_peer', symbols)
        self.assertNotIn('fresh', symbols)
        journal = json.loads((self.root / 'evidence/promotions.jsonl').read_bytes())
        self.assertEqual(journal['renames'], [row('peer', 'renamed_peer')])

    def test_interacting_pair_failure_is_not_lost(self):
        self.fail_when = lambda text: 'fresh' in text and 'renamed_peer' in text
        before = self.snapshot()
        code, output = self.run_batch([row(), row('peer', 'renamed_peer')])
        self.assertEqual(code, 1)
        self.assertIn('old=fresh, peer=renamed_peer', output)
        self.assertEqual(self.snapshot(), before)

    def test_keep_going_retains_a_proven_member_of_an_interacting_pair(self):
        self.fail_when = lambda text: 'fresh' in text and 'renamed_peer' in text
        code, _ = self.run_batch([row(), row('peer', 'renamed_peer')], keep_going=True)
        self.assertEqual(code, 1)
        symbols = self.read('layout/symbols.json')['code']
        self.assertIn('fresh', symbols)
        self.assertIn('peer', symbols)
        self.assertNotIn('renamed_peer', symbols)

    def test_semantic_pin_changes_when_callee_or_function_is_renamed(self):
        semantic = {'function': 'peer', 'module': self.key, 'status': 'BEHAVIOR_EXACT_CONFIRMED',
                    'definition_sha256': canonical.definition_sha(self.text, 'peer'), 'receipt': 'evidence/peer.json'}
        self.program['semantics'] = [semantic]
        self.write(semantic['receipt'], json.dumps({
            'schema': 'simant-canonical-semantic-review-v1', **semantic,
            'audit': {'status': 'BEHAVIOR_EXACT_CONFIRMED', 'unexplained_semantic_differences': []},
            'root_review': {'reviewer': 'root', 'complete_cfg': True, 'complete_data_widths': True,
                            'complete_calls_effects': True, 'codegen_only_residue': True}}))
        self.persist()
        code, _ = self.run_batch([row(), row('peer', 'renamed_peer')])
        self.assertEqual(code, 0)
        current = self.read('src/program.json')['semantics'][0]
        receipt = self.read('evidence/peer.json')
        self.assertEqual(current['function'], 'renamed_peer')
        self.assertNotEqual(current['definition_sha256'], semantic['definition_sha256'])
        self.assertEqual(current['definition_sha256'], receipt['definition_sha256'])
        self.assertTrue(receipt['renamed'])
        canonical.check_semantic_review(current, (self.root / self.source).read_text())

    def test_concurrent_edit_is_preserved_before_any_write(self):
        before = self.snapshot()
        original = r.Session.stage_metadata
        def edited(session, rows, outcome):
            changes = original(session, rows, outcome)
            self.write(self.source, self.text + '/* concurrent */')
            return changes
        with patch.object(r.Session, 'stage_metadata', edited):
            with self.assertRaisesRegex(r.RenameError, 'changed during rename'):
                self.run_batch()
        after = self.snapshot()
        self.assertEqual(after.pop(self.source), (self.text + '/* concurrent */').encode())
        before.pop(self.source)
        self.assertEqual(after, before)

    def test_file_replace_failure_rolls_back_every_ledger(self):
        before = self.snapshot()
        original = r.os.replace
        count = 0
        def failing(source, target):
            nonlocal count
            count += 1
            if count == 3:
                raise OSError('invented I/O failure')
            return original(source, target)
        with patch.object(r.os, 'replace', side_effect=failing):
            with self.assertRaisesRegex(OSError, 'invented'):
                self.run_batch()
        self.assertEqual(self.snapshot(), before)

    def test_reviewed_context_rewrites_receipt_only_after_full_comparison(self):
        admission = {'receipt': 'evidence/admission.json', 'current_byte_exact': False}
        self.module['canonical_admission'] = admission
        # A reviewed extent failure is allowed only if already in the receipt.
        original = self.verify
        def reviewed(*args, **kwargs):
            result = original(*args, **kwargs)
            result['exact'] = False
            result['extent'] = {'exact': False, 'reasons': ['reviewed historical residue']}
            return result
        self.verifier.side_effect = reviewed
        with r.binding(self.syms):
            result = reviewed(self.text, self.module, self.module['claims'], collect={})
        self.write(admission['receipt'], json.dumps({'historical_comparisons': {self.key: {
            'contribution_sha256': 'live', 'comparison': canonical.observed(result)}}}))
        self.persist()
        obj = ObjectModule({}, [], [], [])
        obj.linker_fixups = []
        with patch.object(r.OmfReader, 'read', return_value=obj):
            code, output = self.run_batch()
        self.assertEqual(code, 0)
        self.assertIn('REVIEWED CONTEXT PRESERVED', output)
        receipt = self.read(admission['receipt'])
        self.assertIn('fresh', receipt['historical_comparisons'][self.key]['comparison']['claims'])
        self.assertFalse(receipt['historical_comparisons'][self.key]['comparison']['exact'])
        self.assertIn('renamed', receipt)

    def test_storage_contract_names_and_aliases_are_checked(self):
        from dos import build
        key, source = 'source-owned:invented', 'src/state/invented.c'
        text = 'int value;\n'
        contract = {'communals': [{'name': '_value', 'kind': 'near', 'length': 2}], 'publics': [],
                    'fixups': [], 'code_bytes': 0, 'live_initialized_bytes': 0}
        self.program['modules'].append({'key': key, 'source': source, 'lang': 'c', 'profile': 'msc600ax',
                                       'flags': ['/AL'], 'source_sha256': canonical.sha(text.encode()),
                                       'storage_contract': contract})
        self.program['aliases'].append({'alias': '_view2', 'target': '_value'})
        self.write(source, text)
        self.persist()
        obj = ObjectModule({}, [], [], [])
        obj.linker_fixups = []
        obj.communals = [{'name': '_fresh_value', 'kind': 'near', 'length': 2}]
        compiled = r.compiler.Result(True, b'invented', '', self.root, [])
        def parse(raw):
            return obj
        def compile_storage(text, *args):
            obj.communals[0]['name'] = '_fresh_value' if 'fresh_value' in text else '_value'
            return compiled
        # Baseline and candidate gates see their own recorded contract names.
        with patch.object(r.compiler, 'compile_c', side_effect=compile_storage), \
                patch.object(r.OmfReader, 'read', side_effect=parse), \
                patch.object(build, 'verify_storage', wraps=build.verify_storage) as storage_gate:
            code, _ = self.run_batch([row('value', 'fresh_value')])
        self.assertEqual(code, 0)
        current = self.read('src/program.json')
        storage = next(m for m in current['modules'] if m['key'] == key)
        self.assertEqual(storage['storage_contract']['communals'][0]['name'], '_fresh_value')
        self.assertEqual(current['aliases'][1]['target'], '_fresh_value')
        self.assertEqual(storage_gate.call_count, 2)

    def test_private_data_extent_and_relocation_failures_are_all_protected(self):
        original = self.verify
        for axis in ('data', 'extent', 'relocations', 'compile'):
            def fail(text, *args, **kwargs):
                result = original(text, *args, **kwargs)
                if 'fresh' not in text:
                    return result
                result['exact'] = False
                if axis == 'data':
                    result['data']['_DATA'].update(exact=False, reasons=['private data bytes differ'])
                elif axis == 'extent':
                    result['extent'].update(exact=False, reasons=['extent is not completely tiled'])
                elif axis == 'relocations':
                    result['extent'].update(exact=False, reasons=['relocation order differs'])
                else:
                    result.update(compile_ok=False, log='invented compilation failure')
                return result
            self.verifier.side_effect = fail
            before = self.snapshot()
            code, output = self.run_batch()
            self.assertEqual(code, 1, axis)
            self.assertEqual(before, self.snapshot(), axis)
            self.assertIn('REFUSED SET', output)

    def test_repeated_receipt_read_cannot_repin_a_concurrent_edit(self):
        self.write('evidence/receipt.json', '{}')
        session = r.Session(self.root / 'unused')
        session.receipt('evidence/receipt.json')
        self.write('evidence/receipt.json', '{"changed": true}')
        with self.assertRaisesRegex(r.RenameError, 'changed during rename'):
            session.receipt('evidence/receipt.json')

    def test_contract_reference_names_are_forwarded_to_verifier(self):
        item = self.program['modules'][0]
        item['owned_code_references'] = {'owners': [{'anchor_public': '_old'}]}
        item['data_frame_references'] = {'sites': [{'public': '_old'}]}
        self.persist()
        self.run_batch(verify_only=True)
        kwargs = self.verifier.call_args_list[1].kwargs
        self.assertEqual(kwargs['code_references']['owners'][0]['anchor_public'], '_fresh')
        self.assertEqual(kwargs['data_frame_references']['sites'][0]['public'], '_fresh')

    def test_source_pin_or_stale_semantic_receipt_refuses(self):
        before = self.snapshot()
        self.write(self.source, self.text + '/* stale */')
        with self.assertRaisesRegex(r.RenameError, 'source pin differs'):
            self.run_batch()
        self.write(self.source, before[self.source])
        self.program['semantics'] = [{'function': 'peer', 'module': self.key, 'status': 'BEHAVIOR_EXACT_CONFIRMED',
                                     'definition_sha256': 'stale', 'receipt': 'evidence/bad.json'}]
        self.write('evidence/bad.json', '{}')
        self.persist()
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, 'definition/review differs'):
            self.run_batch()
        self.assertEqual(self.snapshot(), before)

    def revise_source(self, text):
        self.text = text
        self.module['source_sha256'] = canonical.sha(text.encode())
        self.program['modules'][0]['source_sha256'] = self.module['source_sha256']
        self.write(self.source, text)
        self.persist()

    def external_fixture(self, succeeds=True):
        self.write('tools/behavior.py', 'TARGET = "old"\nOTHER = "old_suffix"\n')
        self.write('tools/behavior_suites/current.py', 'TARGET = "old"\n')
        self.write('tools/behavior_suites/archive/retired.py', 'TARGET = "old"\n')
        assertion = 'assertIn' if succeeds else 'assertNotIn'
        self.write('tests/test_external_ref.py', 'import unittest\nfrom pathlib import Path\n'
            'class References(unittest.TestCase):\n'
            '    def test_selected(self):\n'
            f'        self.{assertion}("old", (Path(__file__).resolve().parents[1]/"{self.source}").read_text())\n'
            '    def test_unrelated(self):\n'
            '        raise AssertionError("unrelated test must not run")\n')

    def test_external_references_and_only_affected_method_are_transactional(self):
        self.external_fixture()
        code, output = self.run_batch()
        self.assertEqual(code, 0, output)
        self.assertIn('TARGET = "fresh"', (self.root / 'tools/behavior.py').read_text())
        self.assertIn('"old_suffix"', (self.root / 'tools/behavior.py').read_text())
        self.assertEqual((self.root / 'tools/behavior_suites/archive/retired.py').read_text(), 'TARGET = "old"\n')
        self.assertIn('reference: tests/test_external_ref.py', output)
        report = json.loads(next((self.root / 'build/scratch').glob('rename-*/result.json')).read_text())
        self.assertEqual(report['unit_tests']['selected'], ['test_external_ref.References.test_selected'])
        self.assertTrue(report['unit_tests']['passed'])

    def test_pascal_binding_fixture_keeps_registry_and_omf_spellings_together(self):
        self.syms['code']['old']['convention'] = 'pascal'
        self.persist()
        self.write('tests/test_binding.py',
                   'REGISTRY = {"_old": {"convention": "pascal"}}\n'
                   'OMF = "OLD"\nC = "old"\nFASTCALL = "@old"\n'
                   'UNRELATED = "old_suffix"\n'
                   'class Binding:\n    def test_normalize(self):\n        pass\n')
        with tempfile.TemporaryDirectory(dir=self.root) as scratch:
            session = r.Session(Path(scratch))
            changes, selected, _ = session.external_changes([row()], {'old': 'fresh'})
        text = changes['tests/test_binding.py'].decode()
        self.assertIn('"_fresh":', text)
        self.assertIn('OMF = "FRESH"', text)
        self.assertIn('C = "fresh"', text)
        self.assertIn('FASTCALL = "@fresh"', text)
        self.assertIn('UNRELATED = "old_suffix"', text)
        self.assertEqual(selected, ['test_binding'])

    def test_failed_affected_unit_test_refuses_sources_and_external_files(self):
        self.external_fixture(succeeds=False)
        before = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        code, output = self.run_batch()
        self.assertEqual(code, 1)
        self.assertIn('affected unit tests failed', output)
        for path, raw in before.items():
            self.assertEqual((self.root / path).read_bytes(), raw)

    def test_existing_code_alias_converges_to_primary_with_fresh_proof(self):
        self.syms['code']['fresh'] = dict(self.syms['code']['old'],
                                         history=[{'was': 'earlier', 'why': 'prior proof'}],
                                         name_kind='recovered')
        self.syms['code']['old']['alias_of'] = 'fresh'
        self.persist()
        code, output = self.run_batch()
        self.assertEqual(code, 0, output)
        self.assertIn('int fresh(void)', (self.root / self.source).read_text())
        self.assertEqual(self.read('layout/manifest.json')['modules'][self.key]['claims'][0]['name'], 'fresh')
        registry = self.read('layout/symbols.json')['code']
        self.assertEqual(registry['old']['alias_of'], 'fresh')
        self.assertEqual(registry['fresh']['name_kind'], 'recovered')
        self.assertEqual(registry['fresh']['history'][0]['was'], 'earlier')
        self.assertEqual(self.verifier.call_count, 2)

    def test_duplicate_primary_convergence_preserves_existing_source_uses(self):
        self.syms['code']['fresh'] = dict(self.syms['code']['old'])
        self.revise_source(self.text + 'int caller(void) { return fresh(); }\n')
        code, output = self.run_batch()
        self.assertEqual(code, 0, output)
        self.assertEqual(self.read('layout/symbols.json')['code']['old']['alias_of'], 'fresh')
        self.assertIn('return fresh();', (self.root / self.source).read_text())

    def test_convergence_refuses_different_address_abi_data_and_chains(self):
        registry = {'code': {'old': {'unit': 'root', 'seg': 1, 'off': 0},
                             'fresh': {'unit': 'root', 'seg': 1, 'off': 0}}, 'data': {}}
        self.assertTrue(r.code_name_convergence(registry, 'old', 'fresh'))
        for field, value in [('unit', 'S01'), ('seg', 2), ('off', 1), ('convention', 'pascal'),
                             ('alias_of', 'other')]:
            bad = copy.deepcopy(registry)
            bad['code']['fresh'][field] = value
            self.assertFalse(r.code_name_convergence(bad, 'old', 'fresh'))
        bad = copy.deepcopy(registry)
        bad['code']['old']['alias_of'] = 'other'
        self.assertFalse(r.code_name_convergence(bad, 'old', 'fresh'))
        bad = {'code': {}, 'data': registry['code']}
        self.assertFalse(r.code_name_convergence(bad, 'old', 'fresh'))

    def test_convergence_still_refuses_a_compiler_regression(self):
        self.syms['code']['fresh'] = dict(self.syms['code']['old'])
        self.persist()
        self.fail_when = lambda text: 'int fresh(' in text
        before = self.snapshot()
        code, output = self.run_batch()
        self.assertEqual(code, 1, output)
        self.assertEqual(before, self.snapshot())

    def test_underscore_twins_keep_both_c_and_object_names_distinct(self):
        self.syms['code']['_fresh'] = {'unit': 'root', 'seg': 1, 'off': 8}
        self.syms['code']['_old'] = {'unit': 'root', 'seg': 1, 'off': 12}
        self.module['claims'].append({'name': '_old', 'unit': 'root', 'seg': 1, 'off': 12, 'size': 3})
        self.revise_source(self.text + 'int _fresh(void) { return 1; }\nint _old(void) { return 2; }\n')
        self.write('tools/behavior.py', 'TARGET = "_old"\n')
        code, output = self.run_batch()
        self.assertEqual(code, 0, output)
        text = (self.root / self.source).read_text()
        self.assertIn('int fresh(', text)
        self.assertIn('int _fresh(', text)
        self.assertIn('int _old(', text)
        self.assertEqual((self.root / 'tools/behavior.py').read_text(), 'TARGET = "_old"\n')
        names = [c['name'] for c in self.read('layout/manifest.json')['modules'][self.key]['claims']]
        self.assertIn('_old', names)
        self.assertNotIn('old', self.read('layout/symbols.json')['code'])

    def test_double_underscore_object_does_not_collide_with_runtime_single_underscore(self):
        code, output = self.run_batch([row(new='_malloc')])
        self.assertEqual(code, 0, output)

    def test_masm_register_name_is_refused_only_when_emitted_as_asm_token(self):
        code, output = self.run_batch([row(new='Dx')], verify_only=True)
        self.assertEqual(code, 0, output)
        self.revise_source(self.text.replace('return value;', '_asm { mov ax,old } return value;'))
        with self.assertRaisesRegex(r.RenameError, 'MASM-reserved'):
            self.run_batch([row(new='Dx')])

    def test_address_registration_without_source_identifier_adds_no_storage(self):
        registration = {'address': '0002:0010', 'new': 'TableEntry', 'kind': 'recovered', 'why': 'reviewed address evidence'}
        raw = (self.root / self.source).read_bytes()
        code, output = self.run_batch([registration])
        self.assertEqual(code, 0, output)
        self.assertEqual((self.root / self.source).read_bytes(), raw)
        record = self.read('layout/symbols.json')['data']['TableEntry']
        self.assertEqual((record['seg'], record['off']), (2, 16))
        self.assertEqual(record['name_kind'], 'recovered')
        self.assertNotIn('size', record)
        self.assertEqual(self.verifier.call_count, 0)

    def test_address_registration_renames_an_existing_unregistered_global(self):
        self.revise_source(self.text + 'int g_0040 = 3;\n')
        code, output = self.run_batch([{'address': '55B3:0040', 'new': 'CountLimit',
                                       'kind': 'descriptive', 'why': 'original operand and declaration'}])
        self.assertEqual(code, 0, output)
        self.assertIn('int CountLimit = 3;', (self.root / self.source).read_text())
        self.assertNotIn('g_0040', self.read('layout/symbols.json')['data'])
        self.assertEqual(self.verifier.call_count, 2)

    def test_interior_registration_requires_explicit_field_and_keeps_owner(self):
        self.syms['data']['value']['size'] = 8
        self.persist()
        field = {'address': '0002:0002', 'new': 'Member', 'kind': 'descriptive', 'why': 'reviewed member', 'size': 2}
        before = self.snapshot()
        with self.assertRaisesRegex(r.RenameError, 'field_of is required'):
            self.run_batch([field])
        self.assertEqual(before, self.snapshot())
        field['field_of'] = 'value'
        code, output = self.run_batch([field])
        self.assertEqual(code, 0, output)
        symbols = self.read('layout/symbols.json')['data']
        self.assertIn('value', symbols)
        self.assertEqual(symbols['Member']['field_of'], 'value')
        self.assertEqual(symbols['Member']['alias_of'], 'value')
        self.assertEqual(symbols['Member']['alias_offset'], 2)
        self.assertEqual(self.read('src/program.json')['aliases'][-1]['offset'], 2)

    def test_unregistered_address_cannot_split_an_object_with_unknown_extent(self):
        self.syms['data']['opaque_object'] = {'seg': 2, 'off': 8, 'grounding': 'original operand'}
        self.persist()
        with self.assertRaisesRegex(r.RenameError, 'extent is unknown'):
            self.run_batch([{'address': '0002:000A', 'new': 'InteriorMaybe', 'kind': 'descriptive', 'why': 'address only'}])

    def test_field_registration_does_not_split_far_bss_storage_accounting(self):
        import farbss
        self.syms['data'].update(Parent={'seg': 0x50F6, 'off': 0, 'size': 4}, Next={'seg': 0x50F6, 'off': 4})
        self.persist()
        code, output = self.run_batch([{'address': '50F6:0002', 'new': 'HighWord', 'field_of': 'Parent',
                                       'kind': 'descriptive', 'why': 'high word of existing owner'}])
        self.assertEqual(code, 0, output)
        registry = self.read('layout/symbols.json')
        class ZeroOracle:
            def read(self, unit, start, size):
                return bytes(size)
        with r.binding(registry), patch.object(farbss.exemod, 'load', return_value=ZeroOracle()), \
                patch.object(farbss, 'save_table_sizes', return_value={}):
            report = farbss.account(comdefs={'Parent': [(4, 'invented')]})
        self.assertEqual(report['variables'], 2)
        self.assertEqual(report['rows'][0]['size'], 4)
        self.assertEqual(report['failures'], [])

    def test_moves_update_all_layer_references_but_preserve_port_and_file_bytes(self):
        self.write('layout/repository.json', json.dumps({'source': self.source}))
        self.write('evidence/path.json', json.dumps({'source': self.source, 'source_sha256': self.module['source_sha256']}))
        self.write('docs/path.md', f'[{self.source}]({self.source}:12)\n')
        self.write('tools/path.py', f'SOURCE = "{self.source}"\n')
        self.write('portable/semantic-spans.json', json.dumps({'source': self.source}))
        self.write('evidence/native-pin.json', json.dumps({'schema': 'canonical-native-pin-v1', 'source': self.source}))
        words_pin = 'evidence/canonical/native-word-intermediates/contracts.json'
        self.write(words_pin, json.dumps({'schema': 'simant-instruction-word-intermediates-v1', 'source': self.source}))
        old_receipt = (self.root / 'evidence/path.json').read_bytes()
        self.write('evidence/index.json', json.dumps({'path': 'evidence/path.json', 'sha256': canonical.sha(old_receipt)}))
        self.write('tests/test_moved_ref.py', 'import unittest\nfrom pathlib import Path\n'
            'class References(unittest.TestCase):\n    def test_path(self):\n'
            f'        self.assertTrue((Path(__file__).resolve().parents[1]/"{self.source}").is_file())\n')
        new = 'src/simulation/readable.c'
        raw = (self.root / self.source).read_bytes()
        code, output = self.run_batch([{'module': self.key, 'path': new, 'kind': 'descriptive', 'why': 'inferred grouping'}])
        self.assertEqual(code, 0, output)
        self.assertFalse((self.root / self.source).exists())
        self.assertEqual((self.root / new).read_bytes(), raw)
        record = self.read('layout/manifest.json')['modules'][self.key]
        self.assertEqual(record['source_name_kind'], 'descriptive')
        self.assertEqual(record['source_path_history'][0]['was'], self.source)
        for rel in ('layout/repository.json', 'evidence/path.json'):
            self.assertEqual(self.read(rel)['source'], new)
        self.assertEqual(self.read('portable/semantic-spans.json')['source'], self.source)
        self.assertEqual(self.read('evidence/native-pin.json')['source'], self.source)
        self.assertEqual(self.read(words_pin)['source'], self.source)
        self.assertEqual(self.read('evidence/index.json')['sha256'], canonical.sha((self.root / 'evidence/path.json').read_bytes()))
        self.assertIn('port reference (unchanged): portable/semantic-spans.json', output)
        self.assertEqual(self.read('src/program.json')['modules'][0]['source'], new)
        self.assertEqual(modules.module_source('root', 1, None, 'c', man=self.read('layout/manifest.json')), new)
        with patch.object(promote, 'ROOT', self.root), patch.object(modules, 'MANIFEST', self.root / 'layout/manifest.json'):
            self.assertEqual(promote.module_path('root', 1, None, 'c'), self.root / new)

    def test_failed_move_rolls_back_destinations_deletions_and_ledgers(self):
        before = self.snapshot()
        original = r.os.replace
        def failing(source, target):
            if str(target).endswith('symbols.json'):
                raise OSError('move publication failure')
            return original(source, target)
        with patch.object(r.os, 'replace', side_effect=failing):
            with self.assertRaisesRegex(OSError, 'publication failure'):
                self.run_batch([{'module': self.key, 'path': 'src/readable.c', 'kind': 'descriptive', 'why': 'inferred'}])
        self.assertEqual(before, self.snapshot())

    def test_move_rejects_escape_extension_and_existing_destinations(self):
        for path in ('../escape.c', 'src/../../escape.c', 'src/name.asm', self.source, 'src/program.json'):
            with self.assertRaises(r.RenameError):
                self.run_batch([{'module': self.key, 'path': path, 'kind': 'descriptive', 'why': 'test'}])

    def test_promotion_after_a_move_retains_recorded_path_and_name_evidence(self):
        destination = 'src/simulation/readable.c'
        self.run_batch([{'module': self.key, 'path': destination, 'kind': 'descriptive', 'why': 'inferred unit'}])
        candidate = self.root / 'draft.c'
        candidate.write_text(self.text + '/* revised comment */\n')
        with patch.multiple(promote, ROOT=self.root, JOURNAL=self.root / 'evidence/promotions.jsonl'), \
                patch.object(modules, 'MANIFEST', self.root / 'layout/manifest.json'), \
                patch.object(promote.exemod, 'load', return_value=object()), \
                patch.object(sys, 'argv', ['promote.py', str(candidate), '--module', self.key]), r.binding(self.syms), redirect_stdout(io.StringIO()):
            self.assertEqual(promote.main(), 0)
        record = self.read('layout/manifest.json')['modules'][self.key]
        self.assertEqual(record['source'], destination)
        self.assertEqual(record['source_name_kind'], 'descriptive')
        self.assertEqual(record['source_path_history'][0]['why'], 'inferred unit')
        self.assertFalse((self.root / self.source).exists())

    def test_later_promotion_preserves_header_annotations_in_both_ledgers(self):
        code, output = self.run_batch([self.header_row()])
        self.assertEqual(code, 0, output)
        annotations = {field: self.read('layout/manifest.json')['modules'][self.key][field]
                       for field in ('windows_group', 'summary', 'file_header')}
        # Some module records use name_kind in addition to source_name_kind.
        # Preserve either spelling without inventing one for other records.
        annotations.update(name_kind='descriptive', source_name_kind='descriptive')
        man = self.read('layout/manifest.json')
        man['modules'][self.key].update(copy.deepcopy(annotations))
        program = self.read('src/program.json')
        program['modules'][0].update(copy.deepcopy(annotations))
        self.write('layout/manifest.json', json.dumps(man))
        self.write('src/program.json', json.dumps(program))
        prior_program = copy.deepcopy(program)
        candidate = self.root / 'draft.c'
        candidate.write_bytes((self.root / self.source).read_bytes() + b'/* later revision */\n')
        with patch.multiple(promote, ROOT=self.root, JOURNAL=self.root / 'evidence/promotions.jsonl'), \
                patch.object(modules, 'MANIFEST', self.root / 'layout/manifest.json'), \
                patch.object(promote.exemod, 'load', return_value=object()), \
                patch.object(sys, 'argv', ['promote.py', str(candidate), '--module', self.key]), \
                r.binding(self.syms), redirect_stdout(io.StringIO()):
            self.assertEqual(promote.main(), 0)
        for record in (self.read('layout/manifest.json')['modules'][self.key],
                       self.read('src/program.json')['modules'][0]):
            for field, value in annotations.items():
                self.assertEqual(record.get(field), value, field)
            self.assertEqual(record['source_sha256'], canonical.sha(candidate.read_bytes()))
        self.assertEqual(program, prior_program)

    def test_canonical_plan_preserves_omitted_annotations_before_unchanged_module_check(self):
        annotations = {'windows_group': 'SIMONE', 'summary': 'Invented module.',
                       'name_kind': 'descriptive', 'file_header': {'text': 'Invented header.'}}
        self.program['modules'][0].update(copy.deepcopy(annotations))
        self.persist()
        plan = {'program': copy.deepcopy(self.program), 'files': [],
                'prior_program_sha256': canonical.sha((self.root / 'src/program.json').read_bytes()),
                'prior_manifest_sha256': canonical.sha((self.root / 'layout/manifest.json').read_bytes())}
        for field in annotations:
            del plan['program']['modules'][0][field]
        path = self.root / 'plan.json'
        self.write('plan.json', json.dumps(plan))
        before = self.snapshot()
        def reviewed(program, *args):
            for field, value in annotations.items():
                self.assertEqual(program['modules'][0][field], value)
            raise RuntimeError('reached semantic review')
        with patch.object(modules, 'MANIFEST', self.root / 'layout/manifest.json'), \
                patch.object(canonical, 'check_semantic_publication', side_effect=reviewed):
            with self.assertRaisesRegex(RuntimeError, 'reached semantic review'):
                canonical.publish(path, True)
            plan['program']['modules'][0]['flags'] = ['/invented']
            self.write('plan.json', json.dumps(plan))
            with self.assertRaisesRegex(ValueError, 'omitted module differs'):
                canonical.publish(path, True)
        self.assertEqual(before, self.snapshot())

    def test_annotation_preservation_copies_evidence_without_inventing_or_overwriting_it(self):
        before = {'summary': 'Prior summary.', 'file_header': {'text': 'Prior header.'}}
        after = {'summary': 'Explicit revised summary.'}
        canonical.preserve_module_annotations(after, before)
        self.assertEqual(after, {'summary': 'Explicit revised summary.', 'file_header': {'text': 'Prior header.'}})
        after['file_header']['text'] = 'Revised nested evidence.'
        self.assertEqual(before['file_header']['text'], 'Prior header.')
        empty = {}
        canonical.preserve_module_annotations(empty, None)
        self.assertEqual(empty, {})

    def test_proof_compiler_basename_and_live_segments_ignore_source_path(self):
        cases = [('c', 'msc600ax', ['/AL', '/Os'],
                  'unsigned char far sample[2] = {1,2};\nint far sample_func(void) { return 3; }\n'),
                 ('asm', 'masm510', ['/Mx'],
                  "_TEXT SEGMENT WORD PUBLIC 'CODE'\nPUBLIC _sample_func\n_sample_func PROC FAR\n"
                  ' mov ax,3\n retf\n_sample_func ENDP\n_TEXT ENDS\nEND\n')]
        with patch.object(r.compiler, 'WORK', self.root / 'build/scratch/compiler-name-control'):
            for lang, profile, flags, text in cases:
                compiled = []
                for source in (f'src/root/m0001.{lang}', f'src/readable/renamed.{lang}'):
                    module = {'unit': 'root', 'seg': 1, 'profile': profile, 'flags': flags, 'lang': lang,
                              'source': source, 'placements': {}}
                    collect = {}
                    run = r.compiler.assemble if lang == 'asm' else r.compiler.compile_c
                    name = 'assemble' if lang == 'asm' else 'compile_c'
                    with patch.object(r.compiler, name, wraps=run) as compiler_call:
                        result = REAL_VERIFY_MODULE(text, module, [], collect=collect, man={'modules': {}})
                    self.assertTrue(result['compile_ok'], result.get('log'))
                    self.assertEqual(compiler_call.call_args.kwargs.get('basename', 'UNIT'), 'UNIT')
                    compiled.append(result['contribution_sha256'])
                self.assertEqual(compiled[0], compiled[1])

    def test_move_cli_accepts_multiple_pairs_after_one_option(self):
        with patch.object(r, 'run', return_value=0) as run:
            self.assertEqual(r.main(['--move', 'root:0001=src/a.c', 'S01:0002=src/b.c', '--why', 'inferred', '--verify-only']), 0)
        self.assertEqual([v['module'] for v in run.call_args.args[0]], ['root:0001', 'S01:0002'])
        self.assertTrue(run.call_args.kwargs['verify_only'])

    def test_field_parent_can_be_renamed_in_same_batch(self):
        self.syms['data']['value']['size'] = 8
        self.persist()
        operations = [row('value', 'NewValue'), {'address': '0002:0002', 'new': 'Member',
                      'field_of': 'value', 'kind': 'descriptive', 'why': 'member view'}]
        code, output = self.run_batch(operations)
        self.assertEqual(code, 0, output)
        self.assertEqual(self.read('layout/symbols.json')['data']['Member']['field_of'], 'NewValue')
        self.assertEqual(self.read('src/program.json')['aliases'][-1]['target'], '_NewValue')


if __name__ == '__main__':
    unittest.main()
