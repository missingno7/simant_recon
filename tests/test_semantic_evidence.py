"""Semantic evidence registries stay consistent with the current canonical source.

Each verifier checks its own citations (path, line, anchor text) and coverage; a source
change that moves or renames a cited line must refresh the registry in the same change.
"""
from collections import Counter
import json
from functools import cache
import struct
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORACLE = ROOT / 'assets/SIMANT.EXE'
WIN16 = Path('D:/Prog/simantw_recon')


def windows_args(flag='--win-root'):
    return [flag, WIN16] if (WIN16 / 'src/recovery.json').is_file() else []


def run(*args):
    return subprocess.run([sys.executable, *map(str, args)], cwd=ROOT,
                          capture_output=True, text=True, timeout=600)


class SemanticEvidence(unittest.TestCase):
    def test_command_catalogue(self):
        if not ORACLE.exists():
            self.skipTest('command reachability requires the pinned DOS oracle')
        result = run(ROOT / 'evidence/semantic/commands/verify.py', '--negative-controls')
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])

    @unittest.skipUnless(ORACLE.exists(), 'requires the original executable')
    def test_command_and_yard_boundaries(self):
        for probe in ('presentation/yard_stamp.py', 'world-model/queen_edge.py', 'game-model/selectors.py'):
            with self.subTest(probe=probe):
                result = run(ROOT / 'evidence/semantic' / probe)
                self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])

    @unittest.skipUnless(ORACLE.exists(), 'requires shipped databases and DOS executable')
    def test_content_catalogue(self):
        result = run(ROOT / 'evidence/semantic/content/verify.py', '--negative-controls', '--original',
                     *windows_args('--win16'))
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])

    @unittest.skipUnless(ORACLE.exists(), 'requires shipped databases and DOS executable')
    def test_artwork_pixels(self):
        result = run(ROOT / 'evidence/semantic/content/render.py')
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])
        self.assertIn('0 differences', result.stdout)

    def test_game_model_registries(self):
        extra = ['--original'] if ORACLE.exists() else []
        result = run(ROOT / 'evidence/semantic/game-model/verify.py', '--negative-controls', *extra)
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])

    def test_execution_model_registries(self):
        extra = ['--oracle'] if ORACLE.exists() else []
        result = run(ROOT / 'evidence/semantic/execution-model/verify.py', *extra)
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])

    def test_ant_model_registries(self):
        extra = ['--original'] if ORACLE.exists() else []
        result = run(ROOT / 'evidence/semantic/ant-model/verify.py', *extra)
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])

    def test_world_model_registries(self):
        result = run(ROOT / 'evidence/semantic/world-model/verify.py', *windows_args())
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])

    def test_yard_model_registries(self):
        extra = ['--original'] if ORACLE.exists() else []
        result = run(ROOT / 'evidence/semantic/yard-model/verify.py', *extra)
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])

    def test_windows_differences(self):
        extra = ['--original'] if ORACLE.exists() else []
        result = run(ROOT / 'evidence/semantic/windows/verify.py', '--negative-controls',
                     *extra, *windows_args('--win16'))
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])

    def test_edition_guides_match_registries(self):
        def read(name):
            return json.loads((ROOT / 'evidence/semantic' / name).read_text(encoding='utf-8'))

        hub = ' '.join((ROOT / 'docs/dos-windows.md').read_text(encoding='utf-8').split())
        rules = read('windows/differences.json')
        for stamp in rules['provenance']['version_stamps'].values():
            self.assertIn(stamp['text'], hub)
            self.assertIn(stamp['file_offset'], hub)
        changes = [r for r in rules['records'] if r.get('classification') == 'DIFFERENT-RULE']
        self.assertIn(f'{len(changes)} local rule differences', hub)
        for row in changes:
            self.assertIn(f"`{row['id']}`", hub)

        mac = ' '.join((ROOT / 'docs/mac-comparison.md').read_text(encoding='utf-8').split())
        counts = Counter(r['verdict'] for r in read('mac/differences.json')['records'])
        self.assertIn(f"{sum(counts.values())} records comprise {counts['identical']} identical rules, "
                      f"{counts['different-algorithm']} algorithm differences and "
                      "three constant differences", mac)
        self.assertEqual(counts['different-constants'], 3)

        content = read('content/cross-edition.json')
        topics = content['help']['topics']
        mapped = sum(t['context'] is not None for t in topics)
        self.assertIn(f"{len(topics)} titled topics, {mapped} have numeric context", hub)
        self.assertIn(f"{len(content['tutorial']['lists'])} tutorial lists", hub)
        card, = (r for r in content['other_differences'] if (r['kind'], r['id']) == (10, 802))
        self.assertIn(f"Win16 payload ends at {card['win16']['bytes']} bytes", hub)
        self.assertIn(f"DOS payload is {card['dos']['bytes']} bytes", hub)

    def test_cross_version_timing(self):
        result = run(ROOT / 'evidence/semantic/scheduling/check_timing.py', *windows_args())
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])

    def test_boundary_comparisons(self):
        result = run(ROOT / 'evidence/semantic/unknowns/verify.py', '--cases-only', *windows_args())
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])

    @staticmethod
    @cache
    def ensure_graph():
        # Both verifiers join this graph to the current declarations. A graph
        # left by an earlier checkout can still name retired globals.
        built = run(ROOT / 'tools/semantic.py', '--jobs', '4')
        if built.returncode:
            raise AssertionError(built.stdout[-3000:] + built.stderr[-3000:])

    @unittest.skipUnless(ORACLE.exists(), "requires original DOS operand bindings")
    def test_portable_state(self):
        self.ensure_graph()
        result = run(ROOT / 'evidence/semantic/state/verify.py')
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])

    def test_presentation_effects(self):
        self.ensure_graph()
        result = run(ROOT / 'evidence/semantic/presentation/verify.py', *windows_args())
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])

    def test_mac_comparison(self):
        result = run(ROOT / 'evidence/semantic/mac/verify.py', *windows_args())
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])

    def test_mac_speed_table_matches_dos_delays(self):
        # The Mac verifier binds these big-endian A5 words to DATA/ZERO.
        # Check the shared offsets independently of either host's tick rate.
        root = ROOT / 'evidence/semantic'
        mac = json.loads((root / 'mac/differences.json').read_text(encoding='utf-8'))
        schedule = json.loads((root / 'execution-model/schedule.json').read_text(encoding='utf-8'))
        admission = next(r for r in mac['records'] if r['id'] == 'step-admission')
        table, = (g for site in admission['mac'] for g in site.get('globals', [])
                  if g['a5'] == -0x423e)
        speed = next(r for r in schedule['outer_loop'] if r['id'] == 'speeds')
        delays = {item['value']: item['mac_ticks'] for item in speed['entries']}
        self.assertEqual(struct.unpack('>h4h', bytes.fromhex(table['hex'])),
                         (1, *(delays[i] for i in range(4))))

    def test_adjacency_classification(self):
        result = run(ROOT / 'evidence/semantic/adjacency/verify.py', *windows_args())
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])


if __name__ == '__main__':
    unittest.main()
