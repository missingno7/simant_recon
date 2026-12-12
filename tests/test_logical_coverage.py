"""Evidence controls for original logical-v2 observations."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_semantic_coverage import behavioural, unit


class LogicalCoverageControls(unittest.TestCase):
    def test_logical_handoff_requires_current_recipe_probes_and_three_lanes(self):
        from oracle.logical_hits import INPUTS
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def put(path, data):
                p = root / path
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(json.dumps(data))
                return behavioural.digest(p)

            pins = {p: put(p, {}) for p in INPUTS}
            profile = put('evidence/semantic/scheduling/profile-v2.json', {})
            put('layout/oracle.lock.json', {'inputs': {'SIMANT.EXE': {'sha256': 'original'}}})
            folder = root / behavioural.LOGICAL
            hits = folder / 'case/logical-hits.log'
            hits.parent.mkdir(parents=True)
            hits.write_text('0 fn:Rule\n')
            recipe = behavioural.RECIPES + '/case.json'
            pin = dict(steps=1, command_stream_sha256=put(recipe, {'steps': 1}),
                       snapshots_sha256='state', logical_trace_sha256='trace',
                       schedule_sha256='clock', invariants_sha256='checks',
                       original_hits_sha256=behavioural.digest(hits))
            put(behavioural.EXPECTED, {'case': pin})
            lanes = {key: dict(target='original' if key == 'repeat' else key,
                               snapshots_sha256='state', logical_trace_sha256='trace')
                     for key in ('original', 'repeat', 'canonical')}
            summary = dict(original_sha256='original', profile='logical-v2', profile_sha256=profile,
                           input_hashes=pins, cases={'case': dict(pin, lanes=lanes)})

            def check(accepted):
                put(folder / 'results.json', summary)
                cases, gaps = behavioural.logical_measurements(root)
                self.assertEqual(len(cases), int(accepted))
                self.assertEqual(len(gaps), int(not accepted))

            check(True)
            repeat = lanes.pop('repeat')
            check(False)
            lanes['repeat'] = repeat
            lanes['canonical']['snapshots_sha256'] = 'different'
            check(False)
            lanes['canonical']['snapshots_sha256'] = 'state'
            hits.write_text('0 fn:Other\n')
            check(False)
            hits.write_text('0 fn:Rule\n')
            put(recipe, {'steps': 1, 'changed': True})
            check(False)
            put(recipe, {'steps': 1})
            check(True)
            put(INPUTS[0], {'changed': True})
            check(False)

    def test_logical_hits_are_specific_to_the_original_instruction(self):
        rng = dict(unit('random_draw'), original_site='S01:12345', citation_group_ambiguous=True)
        other = dict(rng, original_site='S02:12345')
        rows = [unit('function'), rng, other, unit(), unit('save_record')]
        evidence = {'logical': [dict(id='case', first_hits={'fn:Rule': 0, 'rng:S01:12345': 9},
                                     receipt='test')]}
        behavioural.apply_evidence(rows, evidence)
        self.assertEqual([r['status'] for r in rows], ['exact_scenario'] * 2 + ['not_executed'] * 3)
        self.assertEqual(rng['evidence'][0]['scope'], 'original_site')
        self.assertEqual(rng['evidence'][0]['first_after_step'], 9)
        self.assertEqual(rng['line_coverage']['executed_lines'], 0)

    def test_file_evidence_is_per_record_and_per_direction(self):
        rows = [dict(unit('save_record'), registry_record={'pointer': f'/records/{i}'})
                for i in range(3)]
        evidence = {'logical': [dict(id='case', first_hits={'fn:SaveGame': 2, 'save:1': 2, 'load:1': 8},
                                     receipt='test')]}
        behavioural.apply_evidence(rows, evidence)
        self.assertEqual([r['status'] for r in rows], ['not_executed', 'exact_scenario', 'not_executed'])
        self.assertEqual([e['scope'] for e in rows[1]['evidence']], ['save_record', 'load_record'])

    def test_directed_gap_report_has_one_group_per_missing_row(self):
        import scenario_gaps
        rows = [dict(unit('function'), id='a'), dict(unit('save_record'), id='b'),
                dict(unit(), id='c'), dict(unit(), id='d')]
        before = {}
        behavioural.apply_evidence(rows, {'logical': [dict(id='directed', first_hits={'fn:Rule': 0},
                                                          receipt='test')]}, before)
        before['d'] = rows[-1]['status'] = 'exact_scenario'
        report = scenario_gaps.report({'rows': rows}, before)
        self.assertCountEqual([row['id'] for group in report['groups'] for row in group['rows']], 'abc')
        self.assertCountEqual([row for group in report['groups'] for row in group['remaining']], 'bc')
        self.assertTrue(all(g['detail'] for g in report['groups']))
        self.assertEqual(report['counts']['all']['after_not_executed'], 2)
        area = report['by_subsystem'][behavioural.AREAS[0]]
        self.assertEqual(sum(r['after'] for r in area), 2)
        self.assertEqual([r['rank'] for r in area], list(range(1, len(area) + 1)))

if __name__ == '__main__':
    unittest.main()
