"""Original yard index ranges and source-registry accounting, gated with reconstruction."""
import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('yard_boundaries',ROOT/'evidence/semantic/yard-model/boundaries.py')
bounds=importlib.util.module_from_spec(spec);spec.loader.exec_module(bounds)


class BoundaryRegistry(unittest.TestCase):
    def test_existing_field_refs_and_source_pins(self):
        self.assertEqual(bounds.check_registry(),4)


@unittest.skipUnless((ROOT/'assets/SIMANT.EXE').is_file(),'requires original executable')
class OriginalBoundaries(unittest.TestCase):
    def test_animation_object_index_arrays(self):bounds.sprite_arrays()
    def test_grass_columns_and_bits(self):bounds.grass()
    def test_reachable_indoor_script_samples(self):
        self.assertEqual(bounds.scripts()['sample_cases'],133)
    def test_pillar_ring(self):bounds.creature_ring()
    def test_sow_headings(self):bounds.sow()
    def test_sprite_offset_view(self):
        self.assertEqual(bounds.sprite_offsets()['cases'],69)


if __name__=='__main__':unittest.main()
