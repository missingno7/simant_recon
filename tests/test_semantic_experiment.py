"""Experimental semantics use the existing game-model registry and original code."""
import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('experiment_contracts',ROOT/'evidence/semantic/game-model/experiment.py')
experiment=importlib.util.module_from_spec(spec)
spec.loader.exec_module(experiment)


class ExperimentRegistry(unittest.TestCase):
    def test_existing_domain_and_closure_citations(self):
        self.assertEqual(experiment.check_contracts(),4)


@unittest.skipUnless((ROOT/'assets/SIMANT.EXE').is_file(),'requires original executable')
class OriginalExperiment(unittest.TestCase):
    def test_both_menu_transitions(self):
        self.assertEqual(len(experiment.transitions()),28)

    def test_menu_value_conversion(self):
        experiment.menu_domains()

    def test_gate_requires_external_invalid_state(self):
        experiment.gate_alias()

    def test_held_tool_phases(self):
        self.assertEqual(len(experiment.held_cases()),512)


if __name__=='__main__':
    unittest.main()
