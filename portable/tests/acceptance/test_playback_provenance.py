"""Archived playback inputs and DOS instruction bindings remain fail-closed."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from . import reference_provenance as provenance
from .audio_playback import validate_reference
from .capture_dos_steps import capture_addresses
from .state_schema import ROOT


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class ArchiveControls(unittest.TestCase):
    def fixture(self, root):
        current = root / 'current'; current.mkdir()
        image, address_map = b'executable fixture', b'address map fixture'
        (current / 'SOURCE.EXE').write_bytes(image)
        (current / 'SOURCE.MAP').write_bytes(address_map)
        report = dict(link=dict(candidate_executable=dict(path='current/SOURCE.EXE', sha256=digest(image)),
            vectors=dict(map=dict(path='current/SOURCE.MAP', sha256=digest(address_map)))))
        raw = json.dumps(report).encode()
        (current / 'build-report.json').write_bytes(raw)
        pin = dict(path='current/build-report.json', sha256=digest(raw))
        return pin, digest(image), root / 'build/reference/provenance' / pin['sha256']

    def test_parallel_recordings_archive_identical_inputs_and_survive_retirement(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); pin, image_sha, archive = self.fixture(root)
            with patch.object(provenance, 'ROOT', root):
                with ThreadPoolExecutor(max_workers=3) as pool:
                    receipts = list(pool.map(lambda _: provenance.archive_build(pin, image_sha), range(6)))
                self.assertEqual(len(receipts), 6)
                expected = {p.name: p.read_bytes() for p in (root / 'current').iterdir()}
                self.assertEqual({p.name: p.read_bytes() for p in archive.iterdir()}, expected)
                (root / 'current').rename(root / 'retired')
                executable, migrations = provenance.playback_image(pin, image_sha)
                self.assertEqual(executable, archive / 'SOURCE.EXE')
                self.assertEqual([r['kind'] for r in migrations], ['archived-build-input', 'archived-playback-image'])

    def test_changed_or_missing_inputs_and_wrong_executable_are_rejected_before_writing(self):
        for name in ('build-report.json', 'SOURCE.EXE', 'SOURCE.MAP'):
            for missing in (False, True):
                with self.subTest(name=name, missing=missing), tempfile.TemporaryDirectory() as folder:
                    root = Path(folder); pin, image_sha, archive = self.fixture(root)
                    path = root / 'current' / name
                    if missing:
                        path.unlink()
                    else:
                        path.write_bytes(path.read_bytes() + b'changed')
                    with patch.object(provenance, 'ROOT', root):
                        with self.assertRaises((ValueError, FileNotFoundError)):
                            provenance.archive_build(pin, image_sha)
                    self.assertFalse(archive.exists())
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); pin, _, archive = self.fixture(root)
            with patch.object(provenance, 'ROOT', root):
                with self.assertRaisesRegex(ValueError, 'different DOS executable'):
                    provenance.archive_build(pin, '0' * 64)
            self.assertFalse(archive.exists())

    def test_damaged_archive_is_rejected_without_overwriting(self):
        for name in ('build-report.json', 'SOURCE.EXE', 'SOURCE.MAP'):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                root = Path(folder); pin, image_sha, archive = self.fixture(root)
                with patch.object(provenance, 'ROOT', root):
                    provenance.archive_build(pin, image_sha)
                    path = archive / name; path.write_bytes(b'damaged')
                    before = {p.name: p.read_bytes() for p in archive.iterdir()}
                    with self.assertRaisesRegex(ValueError, 'Changed existing playback archive'):
                        provenance.archive_build(pin, image_sha)
                    self.assertEqual({p.name: p.read_bytes() for p in archive.iterdir()}, before)


class PlaybackBindingControls(unittest.TestCase):
    def test_retained_references_reject_wrong_bindings(self):
        for target in ('original', 'canonical'):
            directory = ROOT / 'build/reference/sound-on-identity-v1/experiment' / target
            if not (directory / 'manifest.json').is_file():
                self.skipTest('No retained playback references available')
            manifest = json.loads((directory / 'manifest.json').read_text())
            with self.subTest(target=target):
                receipts = validate_reference(directory, manifest)
                if target == 'canonical':
                    self.assertIn('map-names', [r['kind'] for r in receipts])
            # Validate_reference must rebind the actual instructions, not just
            # accept a report/image digest or reuse the recorded points.
            for name in ('snd_load_and_start_song', 'StopSong', 'snd_opl_set_note_level',
                         'snd_opl_clear_voice_pitch', 'snd_start_configured_effect',
                         'snd_start_sample_voice', 'snd_stop_sample_voice',
                         'snd_sample_channel_records', 'snd_volume_table_offset',
                         'midi_loaded_song_number', 'midi_playback_state',
                         'snd_timer_mix_two_channels', 'snd_sample_interrupts_enable'):
                def shifted(original, executable):
                    addresses = capture_addresses(original, executable)
                    addresses[name] += 1
                    return addresses
                with self.subTest(target=target, name=name):
                    with patch('portable.tests.acceptance.capture_dos_steps.capture_addresses', shifted):
                        with self.assertRaises(ValueError):
                            validate_reference(directory, manifest)
            def shortened(original, executable):
                addresses = capture_addresses(original, executable)
                addresses['negative_extent_anchor'] = addresses['snd_load_and_start_song'] + 1
                return addresses
            with self.subTest(target=target, mutation='procedure_extent'):
                with patch('portable.tests.acceptance.capture_dos_steps.capture_addresses', shortened):
                    with self.assertRaises(ValueError):
                        validate_reference(directory, manifest)


if __name__ == '__main__':
    unittest.main()
