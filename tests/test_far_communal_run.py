"""Only explicitly recovered far-data names contribute to the checksum diagnostic.

The legacy calculation also counted symbols with no recorded name kind. This
snapshot tracks the explicitly recovered subset as new evidence changes it.
"""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'research'))
import communal_runs as c


class FarCommunalRun(unittest.TestCase):
    def test_checksum_diagnostic_uses_only_recovered_names(self):
        rows = c.objects()
        named = [name for _, name, ok in rows if ok]
        # A further 35 names in this range now have explicit Win16 evidence.
        # The run count pins this inventory, without proving the linker order.
        self.assertEqual(len(named), 300)
        self.assertEqual(c.run_count(named), 64)

    def test_every_unnamed_object_has_a_bucket_constraint(self):
        for row in c.buckets(c.objects()):
            if row['bucket'] is None:
                lo, hi = row['bucket_range']
                self.assertLessEqual(lo, hi)
                self.assertLessEqual(hi - lo, 1, row)


if __name__ == '__main__':
    unittest.main()
