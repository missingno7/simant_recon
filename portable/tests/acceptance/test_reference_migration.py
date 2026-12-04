"""Extent migration must retain every recorded column and reject lost evidence."""
import copy
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
from .reference_migration import bind, identity, verify_duplicates
from .reference_provenance import validate_rule
from .reference_provenance import source_continuity, ROOT
from . import reference_provenance


def item(name, address=100, width=2, sentinel=False):
    return dict(name=name, original_address=address, bytes=width, sentinel=sentinel,
                category='game_state', verdict=True, canonical_address=200, slices=[[300, width]])


def state(items):
    return dict(items=items, identity=identity(items))


class ReferenceMigration(unittest.TestCase):
    def test_retains_order_aliases_and_observes_new_extent_without_expectation(self):
        old = state([item('retired'), item('alias'), item('last', 102)])
        live = state([item('last', 102), item('new', 104), item('renamed')])
        result = bind(live, old)
        self.assertEqual([i['name'] for i in result['items']], ['retired', 'alias', 'last', 'new'])
        self.assertEqual(result['migration']['duplicate_columns'], [[0, 1]])
        self.assertEqual(result['items'][0]['slices'], result['items'][1]['slices'])
        self.assertFalse(result['items'][-1]['verdict'])
        self.assertEqual(result['migration']['newly_observed'][0]['historical_verdict'], 'UNOBSERVED')
        self.assertEqual(result['policy_changes'], [])

    def test_address_width_sentinel_identity_and_conflicting_native_storage_rejected(self):
        old = state([item('old')])
        for field, value in [('original_address', 101), ('bytes', 4), ('sentinel', True)]:
            live = state([item('new')]); live['items'][0][field] = value
            with self.assertRaises(ValueError):
                bind(live, old)
        bad = copy.deepcopy(old); bad['identity'] = '0' * 64
        with self.assertRaises(ValueError):
            bind(state([item('new')]), bad)
        a, b = item('one'), item('two'); b['slices'] = [[302, 2]]
        with self.assertRaises(ValueError):
            bind(state([a, b]), old)

    def test_classification_change_is_explicit(self):
        old = state([item('old')]); live = state([dict(item('new'), category='audio', verdict=False)])
        result = bind(live, old)
        self.assertEqual(result['policy_changes'][0]['recorded'], 'game_state')
        self.assertEqual(result['policy_changes'][0]['current'], 'audio')
        self.assertFalse(result['items'][0]['verdict'])

    def test_every_hash_stream_and_raw_checkpoint_duplicate_is_checked(self):
        old = state([item('old'), item('alias')]); result = bind(state([item('new')]), old)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); (root/'capture').mkdir()
            paths = [root/('capture/observer.txt.hash'+suffix) for suffix in
                     ('', '.keyboard-context-v1', '.ideal-state-v2')]
            for path in paths:
                path.write_bytes(struct.pack('<IIII', 7, 7, 9, 9))
            frame = root/'capture/observer.txt.frame.1'; frame.write_bytes(b'abab')
            self.assertEqual(verify_duplicates(root, old, result['migration'])['status'], 'IDENTICAL')
            with self.assertRaises(ValueError):
                verify_duplicates(root, old, result['migration'], expected_entries=3)
            for path in paths:
                path.write_bytes(struct.pack('<IIII', 7, 7, 9, 10))
                with self.assertRaises(ValueError):
                    verify_duplicates(root, old, result['migration'])
                path.write_bytes(struct.pack('<IIII', 7, 7, 9, 9))
            frame.write_bytes(b'abac')
            with self.assertRaises(ValueError):
                verify_duplicates(root, old, result['migration'])

    def test_receipt_migration_never_relaxes_observer_rule(self):
        receipt = dict(contract='anim-id-pattern-v1', sources={'file.c': 'old'}, header_sha256='header', views={})
        self.assertEqual(validate_rule('animation_identity_rule', receipt, receipt), [])
        for key, value in [('contract', 'different'), ('header_sha256', 'changed'), ('views', {'extra': 1})]:
            changed = dict(receipt, **{key: value})
            with self.assertRaises(ValueError):
                validate_rule('animation_identity_rule', receipt, changed)
        with self.assertRaises(ValueError):
            validate_rule('event_context_rule', receipt, dict(receipt, sources={}))

    def test_source_proof_rejects_changed_code_without_writing_canonical_source(self):
        relative = 'src/graphics/anim.c'; source = ROOT/relative
        old = '2d2796d13ee698322063a13bffffa4d29a5215a5f719ddca182eeaad2d530354'
        original_read = Path.read_bytes; data = original_read(source)
        positive = source_continuity(relative, old, hashlib.sha256(data).hexdigest())
        self.assertEqual(len(positive['declaration_changes']), 1)
        changed = data + b'\nvoid migration_negative(void) {}\n'
        def read(path):
            return changed if path == source else original_read(path)
        with patch.object(Path, 'read_bytes', read):
            with self.assertRaisesRegex(ValueError, 'Observer source content changed'):
                source_continuity(relative, old, hashlib.sha256(changed).hexdigest())

    def test_archived_image_uses_old_report_image_and_map_pins(self):
        digest = lambda b: hashlib.sha256(b).hexdigest()
        executable, address_map = b'recorded executable fixture', b'recorded address map fixture'
        report = dict(link=dict(candidate_executable=dict(path='current/SOURCE.EXE', sha256=digest(executable)),
                                vectors=dict(map=dict(path='current/SOURCE.MAP', sha256=digest(address_map)))))
        raw = json.dumps(report).encode(); pin = dict(path='current/build-report.json', sha256=digest(raw))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); archive = root/'build/reference/provenance'/digest(raw); archive.mkdir(parents=True)
            (archive/'build-report.json').write_bytes(raw)
            (archive/'SOURCE.EXE').write_bytes(executable); (archive/'SOURCE.MAP').write_bytes(address_map)
            with patch.object(reference_provenance, 'ROOT', root):
                path, receipts = reference_provenance.playback_image(pin, digest(executable))
                self.assertEqual(path, archive/'SOURCE.EXE')
                self.assertEqual(len(receipts), 2)
                for name in ('SOURCE.EXE', 'SOURCE.MAP', 'build-report.json'):
                    path = archive/name; previous = path.read_bytes(); path.write_bytes(previous+b'changed')
                    with self.assertRaises(ValueError):
                        reference_provenance.playback_image(pin, digest(executable))
                    path.write_bytes(previous)


if __name__ == '__main__':
    unittest.main()
