"""Semantic evidence registries stay consistent with the current canonical source.

Each verifier checks its own citations (path, line, anchor text) and coverage; a source
change that moves or renames a cited line must refresh the registry in the same change.
"""
import json
from functools import cache
import struct
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORACLE = ROOT / 'assets/SIMANT.EXE'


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
        result = run(ROOT / 'evidence/semantic/content/verify.py', '--negative-controls', '--original')
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])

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
        result = run(ROOT / 'evidence/semantic/world-model/verify.py')
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])

    def test_yard_model_registries(self):
        extra = ['--original'] if ORACLE.exists() else []
        result = run(ROOT / 'evidence/semantic/yard-model/verify.py', *extra)
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])

    def test_windows_differences(self):
        win16 = Path('D:/Prog/simantw_recon')
        extra = ['--win16', str(win16)] if (win16 / 'src/recovery.json').is_file() else []
        result = run(ROOT / 'evidence/semantic/windows/verify.py', *extra)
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
        result = run(ROOT / 'evidence/semantic/presentation/verify.py')
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])

    def test_mac_comparison(self):
        win16 = Path('D:/Prog/simantw_recon')
        extra = ['--win-root', str(win16)] if (win16 / 'src/recovery.json').is_file() else []
        result = run(ROOT / 'evidence/semantic/mac/verify.py', *extra)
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
        result = run(ROOT / 'evidence/semantic/adjacency/verify.py')
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-3000:])


if __name__ == '__main__':
    unittest.main()
