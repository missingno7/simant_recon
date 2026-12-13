"""Pin refresh follows reviewed inputs and rejects changed executable facts."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from contextlib import ExitStack
import io
from contextlib import redirect_stdout

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'portable'))
import refresh_pins as pins


class PortPinRefresh(unittest.TestCase):
    def test_owner_rename_updates_its_canonical_extent_declaration(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'src').mkdir()
            (root/'layout').mkdir()
            (root/'src/program.json').write_text(json.dumps(dict(modules=[dict(source='src/a.c', lang='c')])))
            (root/'layout/symbols.json').write_text('{"data": {"fresh": {}}}')
            (root/'src/a.c').write_text('int fresh[2];')
            span = root/'spans.json'
            owner = dict(source='src/a.c', source_sha256='old', bytes=4,
                         extent_evidence='canonical declaration: int prior[2]')
            span.write_text(json.dumps(dict(owner_layout={'prior': owner}, aliases={}, spans=[]), indent=2))
            with patch.object(pins, 'ROOT', root), patch.object(pins, 'SPANS', span), \
                 patch.object(pins, 'pinned_source', return_value=('base', 'int prior[2];')), \
                 patch.object(pins, 'recorded_renames', return_value={'prior': 'fresh'}):
                changed, problems = pins.refresh_spans(False)
            self.assertTrue(changed)
            self.assertEqual(problems, [])
            fact = json.loads(span.read_text())['owner_layout']['fresh']
            self.assertEqual(fact['extent_evidence'], 'canonical declaration: int fresh[2]')
            self.assertEqual(fact['bytes'], 4)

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

    def contract_fixture(self, directory):
        root = Path(directory)
        source = root / 'routine.c'
        source.write_text('/* purpose */ int f(int value) {return value * 100;}\n')
        row = dict(source='routine.c', source_sha256='old-pin')
        contract = root / 'contract.json'
        return root, source, row, contract

    def test_all_new_build_contracts_are_checked_without_writing(self):
        for kind in ('evaluation', 'event', 'stamp', 'returns'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                root, source, row, contract = self.contract_fixture(directory)
                if kind == 'evaluation': document = dict(modules=[row], regions=[row])
                elif kind == 'event': document = dict(modules=[row])
                elif kind == 'stamp': document = row
                else:
                    row['canonical_source_sha256'] = row.pop('source_sha256')
                    document = dict(repairs=[row])
                contract.write_text(json.dumps(document, indent=2)+'\n')
                before = contract.read_bytes()
                with patch.object(pins, 'ROOT', root), \
                     patch.object(pins, kind.upper() if kind != 'evaluation' else 'EVALUATION', contract), \
                     patch.object(pins, 'pinned_source', return_value=('old-review', 'int f(int old) {return old * 100;}')), \
                     patch.object(pins, 'recorded_renames', return_value={'old': 'value'}), \
                     patch.object(pins, 'evidence_pin'):
                    changed, problems = getattr(pins, 'refresh_'+kind)(True)
                    self.assertTrue(changed)
                    self.assertEqual(problems, [])
                    self.assertEqual(before, contract.read_bytes())
                    source.write_text('int f(int value) {return value + 100;}')
                    changed, problems = getattr(pins, 'refresh_'+kind)(False)
                    self.assertTrue(problems)
                    self.assertEqual(before, contract.read_bytes())

    def test_whole_source_proof_keeps_callers_directives_and_literals(self):
        before = '#define K 2\nint f(){return g("old");}'
        for after in ('#define K 3\nint f(){return g("old");}',
                      '#define K 2\nint f(){return h("old");}',
                      '#define K 2\nint f(){return g("new");}'):
            with tempfile.TemporaryDirectory() as directory:
                root, source, row, _ = self.contract_fixture(directory)
                source.write_text(after)
                with patch.object(pins, 'ROOT', root), \
                     patch.object(pins, 'pinned_source', return_value=('old', before)), \
                     patch.object(pins, 'recorded_renames', return_value={}):
                    with self.assertRaisesRegex(ValueError, 'source tokens changed'):
                        pins.prove_sources([row])

    def test_changed_evidence_digest_is_never_silently_refreshed(self):
        with tempfile.TemporaryDirectory() as directory:
            root, _, _, contract = self.contract_fixture(directory)
            contract.write_text('{}')
            consumer = root/'consumer.py'
            consumer.write_text("CONTRACT_SHA256 = '" + '0'*64 + "'\n")
            with self.assertRaisesRegex(ValueError, 'evidence digest changed'):
                pins.evidence_pin(contract, consumer, 'CONTRACT_SHA256')

    def test_cli_check_reports_each_new_contract_as_stale(self):
        steps = ('spans', 'words', 'evaluation', 'event', 'stamp', 'returns', 'irq')
        for stale in steps[2:]:
            with self.subTest(stale=stale), ExitStack() as stack:
                for step in steps:
                    stack.enter_context(patch.object(pins, 'refresh_'+step,
                        return_value=([stale] if step == stale else [], [])))
                stack.enter_context(patch.object(pins, 'check_automatic_census', return_value=([], [])))
                stack.enter_context(patch.object(sys, 'argv', ['refresh_pins.py', '--check']))
                output = io.StringIO()
                with redirect_stdout(output): self.assertEqual(pins.main(), 1)
                self.assertIn('stale: '+stale, output.getvalue())

    def test_write_preserves_reviewed_json_newlines(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'contract.json'
            pins.write_like(path, {'pin': 'new'}, '{\r\n  "pin": "old"\r\n}\r\n')
            self.assertEqual(path.read_bytes(), b'{\r\n  "pin": "new"\r\n}\r\n')

    def test_asm_comments_and_registered_names_only(self):
        old = "old PROC FAR ; purpose\n mov ax,1\n db ';',0\nold ENDP\n"
        now = "; new purpose\nnew PROC FAR\n mov ax,1 ; unit\n db ';',0\nnew ENDP\n"
        self.assertEqual(pins.asm_tokens(old, {'old': 'new'}), pins.asm_tokens(now, {}))
        self.assertNotEqual(pins.asm_tokens(old, {'old': 'new'}), pins.asm_tokens(now.replace('ax,1', 'ax,2'), {}))

    def test_instruction_evidence_transports_only_registered_names(self):
        row = dict(asm='call FAR PTR _old', fixups=[dict(target='_old'), dict(target='@CONST')],
                   bytes='ff00', comment='old')
        updated = pins.rename_evidence(row, {'old': 'new'})
        self.assertEqual(updated['asm'], 'call FAR PTR _new')
        self.assertEqual(updated['fixups'], [dict(target='_new'), dict(target='@CONST')])
        self.assertEqual(updated['bytes'], row['bytes'])
        self.assertEqual(updated['comment'], row['comment'])

    def test_automatic_census_real_change_is_reported_without_repinning(self):
        with tempfile.TemporaryDirectory() as directory:
            root, source, row, contract = self.contract_fixture(directory)
            (root/'src').mkdir()
            (root/'src/program.json').write_text(json.dumps(dict(modules=[dict(source='routine.c',lang='c')])))
            contract.write_text(json.dumps(dict(units=[row])))
            before = contract.read_bytes()
            with patch.object(pins, 'ROOT', root), patch.object(pins, 'AUTOMATICS', contract), \
                 patch.object(pins, 'pinned_source', return_value=('old', 'int f(int value) {return value + 100;}')), \
                 patch.object(pins, 'recorded_renames', return_value={}):
                for check in (True, False):
                    _, problems = pins.check_automatic_census(check)
                    self.assertTrue(any('source tokens changed' in p for p in problems))
                    self.assertEqual(before, contract.read_bytes())


if __name__ == '__main__':
    unittest.main()
