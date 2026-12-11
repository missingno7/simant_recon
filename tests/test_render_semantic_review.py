"""Path review and directed differential checks for non-exact rendering functions."""
import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('render_review',ROOT/'evidence/semantic/game-model/render_review.py')
review=importlib.util.module_from_spec(spec);spec.loader.exec_module(review)


class RenderReviewRegistry(unittest.TestCase):
    def test_source_pins_and_explicit_remaining_classes(self):
        self.assertEqual(len(review.registry()),2)


@unittest.skipUnless((ROOT/'assets/SIMANT.EXE').is_file(),'requires original executable')
class OriginalCurrentSourceReview(unittest.TestCase):
    def test_calc_tile_all_reviewed_branch_classes(self):
        review.run('DoCalcTile',ROOT/'build/workers/recon-events/gate-render/DoCalcTile')

    def test_balloon_all_reviewed_branch_classes(self):
        review.run('DrawBalloons',ROOT/'build/workers/recon-events/gate-render/DrawBalloons')


if __name__=='__main__':unittest.main()
