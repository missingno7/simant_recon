"""Negative controls for derived execution claims and registry completeness."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import coverage as behavioural


def unit(kind='transition'):
    return {'id': 'control', 'kind': kind,
            'registry_record': {'path': 'registry.json', 'pointer': '/transitions/0'},
            'source_citations': [{'path': 'src/rule.c', 'line': 7, 'last': 7,
                                  'function': 'Rule', 'basis': 'registry_line', 'direct': True}],
            'functions': ['Rule'], 'gameplay_areas': [behavioural.AREAS[0]],
            'evidence': [], 'status': 'not_executed'}


class ExecutionControls(unittest.TestCase):
    def test_removing_cited_line_revokes_exact_scenario_status(self):
        evidence = {'scenarios': [{'id': 'scenario', 'exact': True, 'functions': ['Rule'],
                                  'executed_lines': {'src/rule.c': [7]},
                                  'executable_lines': {'src/rule.c': [7]}}]}
        row = behavioural.apply_evidence([unit()], evidence)[0]
        self.assertEqual(row['status'], 'exact_scenario')
        evidence['scenarios'][0]['executed_lines']['src/rule.c'] = []
        row = behavioural.apply_evidence([unit()], evidence)[0]
        self.assertEqual(row['status'], 'not_executed')
        self.assertEqual(row['line_coverage']['unexecuted_lines'], 1)
        self.assertEqual(row['evidence'][0]['scope'], 'enclosing_function')

    def test_failed_comparison_is_execution_only(self):
        measurement = {'scenarios': [{'id': 'different', 'exact': False, 'functions': [],
                                     'executed_lines': {'src/rule.c': [7]}}]}
        self.assertEqual(behavioural.apply_evidence([unit()], measurement)[0]['status'],
                         'executed_unverified')

    def test_function_case_does_not_cover_transition_or_save_record(self):
        measurement = {'function_evidence': [{'function': 'Rule', 'kind': 'conditional',
                         'status': 'conditional', 'level': 4, 'case_id': 'case-1'}]}
        for kind in ('transition', 'save_record', 'random_draw'):
            self.assertEqual(behavioural.apply_evidence([unit(kind)], measurement)[0]['status'], 'not_executed')
        self.assertEqual(behavioural.apply_evidence([unit('function')], measurement)[0]['status'], 'conditional')

    def test_inherited_citation_is_context_only(self):
        row = unit()
        row['source_citations'][0]['direct'] = False
        measurement = {'scenarios': [{'id': 's', 'exact': True, 'functions': ['Rule'],
                                     'executed_lines': {'src/rule.c': [7]}}]}
        self.assertEqual(behavioural.apply_evidence([row], measurement)[0]['status'], 'not_executed')

    def test_ambiguous_rng_group_does_not_prove_original_instruction_executed(self):
        row = unit('random_draw')
        row['citation_group_ambiguous'] = True
        evidence = {'scenarios': [{'id': 's', 'exact': True, 'executed_lines': {'src/rule.c': [7]}}]}
        self.assertEqual(behavioural.apply_evidence([row], evidence)[0]['status'], 'not_executed')


class RegistryControls(unittest.TestCase):
    def test_citationless_record_is_retained_and_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def put(path, data):
                p = root / path
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(json.dumps(data))
            for path in behavioural.MODELS:
                put(path, {'machines': []})
            put(behavioural.MODELS[0], {'machines': [{'transitions': [{'from': 'a', 'to': 'b'}]}]})
            put(behavioural.RNG, {'consumers': [], 'original_edges': []})
            put(behavioural.SCHEDULE, {})
            put(behavioural.PROFILE, {s: {} for s in ('speeds', 'entry', 'pass_order', 'views', 'commands', 'time_inputs', 'rng')})
            put(behavioural.OPERATIONS, {'operations': []})
            p = root / 'src/ui/save_load.c'
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('')
            rows, gaps = behavioural.registry_rows([], [], root)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['source_citations'], [])
            self.assertIn('record_without_source_citation', {g['reason'] for g in gaps})

    def test_every_registered_original_rng_instruction_has_one_row(self):
        rows, _ = behavioural.registry_rows([], [], ROOT)
        rng = json.loads((ROOT / behavioural.RNG).read_text())
        expected = [site for edge in rng['original_edges'] for site in edge['sites']]
        observed = [r['original_site'] for r in rows if r['kind'] == 'random_draw']
        self.assertEqual(len(expected), 430)
        self.assertCountEqual(observed, expected)
        self.assertEqual(len({r['id'] for r in rows}), len(rows))

    def test_topic_validates_against_export_schema_and_rejects_bad_status(self):
        from jsonschema import Draft202012Validator
        schema = json.loads((ROOT / 'evidence/semantic/export-schema.json').read_text())
        topic_schema = {'$ref': '#/$defs/coverage', '$defs': schema['$defs']}
        rows = behavioural.apply_evidence([unit()], {})
        document = {'schema': 'simant-semantic-export-coverage-v1', 'generator': 'tools/coverage.py',
                    'scope': 'control', 'status_order': list(behavioural.STATUSES), 'rows': rows,
                    'summary': behavioural.summary(rows), 'gaps': [],
                    'original_basic_blocks': {'status': 'not_available', 'path': behavioural.VECTOR_PATH},
                    'measurement_input_hashes': {}}
        validator = Draft202012Validator(topic_schema)
        self.assertEqual(list(validator.iter_errors(document)), [])
        document['rows'][0]['status'] = 'claimed_from_static_call_graph'
        self.assertTrue(list(validator.iter_errors(document)))

    def test_unique_unchanged_mapping_excludes_repeated_or_changed_lines(self):
        sys.path.insert(0, str(ROOT / 'portable'))
        from canonical_native_abi.integer_frontend import coverage_unchanged_lines as unchanged_lines
        canonical = 'if (gate)\n  DoRule();\n  repeat();\n  repeat();\nint x;\n'
        lowered = 'prefix\nif (gate)\n  DoRule();\n  repeat();\n  repeat();\nint16_t x;\n'
        self.assertEqual(unchanged_lines(canonical, lowered), {2: 1, 3: 2})

    def test_stale_measurement_inputs_revoke_execution_claims(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            p = root / 'build/current/semantic/coverage/measurements.json'
            p.parent.mkdir(parents=True)
            source = root / 'src/rule.c'
            source.parent.mkdir(parents=True)
            source.write_text('old rule')
            p.write_text(json.dumps({'input_hashes': behavioural.pins(root),
                                     'scenarios': [{'id': 'old', 'exact': True}]}))
            accepted, gaps = behavioural.load_measurements(p, root)
            self.assertEqual(gaps, [])
            source.write_text('changed rule')
            accepted, gaps = behavioural.load_measurements(p, root)
            self.assertEqual(accepted, {})
            self.assertEqual(gaps[0]['reason'], 'stale_measurements')


if __name__ == '__main__':
    unittest.main()
