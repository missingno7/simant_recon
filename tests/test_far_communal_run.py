"""Only explicitly recovered far-data names contribute to the checksum diagnostic.

The legacy 64-run result also counted symbols with no recorded name kind. That absence is not
evidence that a spelling came from the original, so the exact 64-run result is no longer an
acceptance condition.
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
        self.assertEqual(len(named), 265)
        self.assertEqual(c.run_count(named), 63)

    def test_every_unnamed_object_has_a_bucket_constraint(self):
        for row in c.buckets(c.objects()):
            if row['bucket'] is None:
                lo, hi = row['bucket_range']
                self.assertLessEqual(lo, hi)
                self.assertLessEqual(hi - lo, 1, row)


if __name__ == '__main__':
    unittest.main()
