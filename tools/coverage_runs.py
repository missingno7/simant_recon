"""Measured inputs for coverage.py; no expected output enters the game process."""
from __future__ import annotations

from collections import defaultdict
from contextlib import redirect_stdout, redirect_stderr
import gzip
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys

from coverage import ROOT, digest, read, write


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def function_item(kind, function, level, status, case_id, receipt, **extra):
    return dict(kind=kind, function=function, level=level, status=status,
                case_id=case_id, receipt=str(receipt.resolve().relative_to(ROOT)), **extra)


def measure_world(path):
    """Observe completed calls even if a later stale fixture aborts the suite.

    The wrapper calls the unmodified Machine.run and returns its result verbatim.
    No helper, random input, expected value or game instruction is substituted.
    """
    world = load_module('coverage_world_checks', ROOT / 'evidence/semantic/world-model/oracle_checks.py')
    ordinary = world.b.Machine.run
    cases = defaultdict(list)
    def observe(machine, case, *args, **kwargs):
        result = ordinary(machine, case, *args, **kwargs)
        cases[machine.pair.function['name']].append(case.label)
        return result
    argv = sys.argv
    text = io.StringIO()
    error = None
    try:
        world.b.Machine.run = observe
        sys.argv = ['oracle_checks.py', '--out', str(path)]
        with redirect_stdout(text), redirect_stderr(text):
            world.main()
    except Exception as failure:
        error = repr(failure)
    finally:
        world.b.Machine.run = ordinary
        sys.argv = argv
    path.with_suffix('.log').write_text(text.getvalue() + (error or ''))
    complete = read(path) if path.is_file() and error is None else {}
    receipt = {'result': 'INCOMPLETE' if error else 'PASS', 'error': error,
               'case_ids': dict(cases), 'case_counts': {f: len(v) for f, v in cases.items()},
               'original_receipt': complete,
               'scope': 'Completed original machine calls; assertions and remaining cases may be incomplete. No candidate equality claim.'}
    write(path, receipt)
    return receipt


def measure_cases(out, behavior_report):
    evidence, gaps = [], []
    conditional_path = out / 'conditional.json'
    command = [sys.executable, '-m', 'oracle.conditional', '--out', str(conditional_path)]
    run = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=600)
    (out / 'conditional.log').write_text(run.stdout + run.stderr)
    if conditional_path.is_file():
        report = read(conditional_path)
        for result in report['results']:
            case = result['case']
            evidence.append(function_item('conditional', case['decision'], 4,
                'conditional' if result['equal'] else 'executed_unverified', case['id'], conditional_path))
    if run.returncode:
        gaps.append(dict(id='conditional', reason='execution_failed', detail='See conditional.log'))
    # Logical-ops supplies a real executable case inventory, not merely a list
    # of entry-point names. Record only entries actually compared successfully.
    directory = ROOT / 'evidence/semantic/logical-ops'
    sys.path.insert(0, str(directory))
    verifier = load_module('coverage_logical_verify', directory / 'verify.py')
    logical_rows = []
    for case in verifier.cases.directed():
        label = f'{case.effect}/{case.label}'
        try:
            draws = verifier.compare(case)
            logical_rows.append(dict(id=label, function=case.entry, operation_id=case.effect,
                                     passed=True, rng_draws=draws))
        except Exception as error:
            logical_rows.append(dict(id=label, function=case.entry, operation_id=case.effect,
                                     passed=False, error=str(error)))
    logical_path = out / 'logical.json'
    write(logical_path, dict(cases=logical_rows))
    grouped = defaultdict(list)
    for case in logical_rows:
        if case['passed']:
            grouped[(case['function'], case['operation_id'])].append(case['id'])
        else:
            gaps.append(dict(id=case['id'], reason='logical_case_failed', detail=case['error']))
    for (function, operation), ids in grouped.items():
        evidence.append(function_item('logical_operation', function, 2, 'exact_function',
            operation, logical_path, operation_id=operation, case_ids=ids,
            limits='Bounded logical state/RNG and declared service boundaries; no backend integration claim.'))
    world_path = out / 'world.json'
    report = measure_world(world_path)
    for function, count in report['case_counts'].items():
        evidence.append(function_item('world_model_original_checks', function, 6, 'executed_unverified',
            function, world_path, cases=count, case_ids_pointer=f'/case_ids/{function}',
            limits=report['scope'], boundaries=report['original_receipt'].get('boundaries', {})))
    if report['error']:
        gaps.append(dict(id='world_model', reason='world_checks_incomplete', detail=report['error']))
    if behavior_report.is_file():
        report = read(behavior_report)
        stale = report.get('program_sha256') != digest(ROOT / 'src/program.json') or any(
            not (ROOT / p).is_file() or digest(ROOT / p) != h for p, h in report.get('live_tools', {}).items())
        if stale:
            gaps.append(dict(id='canonical_behavior', reason='stale_behavior_report',
                             detail='Program/harness pins differ; run tools/canonical_behavior.py against current source.'))
        else:
            for function, value in report.get('targets', {}).items():
                ledger = value.get('ledger', {})
                if not value.get('cases'):
                    gaps.append(dict(id=function, reason='behavior_target_not_executed', detail=str(value.get('failures', []))))
                    continue
                if not value.get('pass'):
                    gaps.append(dict(id=function, reason='behavior_target_failed', detail=str(value.get('failures', []))))
                evidence.append(function_item('canonical_behavior', function, 2,
                    'exact_function' if value.get('pass') else 'executed_unverified', function, behavior_report,
                    cases=value.get('cases', 0), ledger=ledger,
                    actual_helpers=value.get('actual_helpers', {}), modeled_boundaries=value.get('modeled_boundaries', {})))
    else:
        gaps.append(dict(id='canonical_behavior', reason='behavior_report_not_available',
                         detail='Run tools/canonical_behavior.py; --behavior-report selects its receipt.'))
    print(f'Measured conditional/logical/world evidence: {len(evidence)} function records, {len(gaps)} gaps', flush=True)
    return evidence, gaps


def collect_gcov(build, output):
    """Use GCC's structured output, retaining zero counts as well as executed lines."""
    report = read(build / 'report.json')
    gcov = Path(report['application_link']['command'][0]).with_name('gcov.exe')
    output.mkdir(parents=True, exist_ok=True)
    executed, executable, functions = defaultdict(set), defaultdict(set), set()
    errors = []
    objects = [Path(row['object']) for row in report['canonical_TUs'] if row.get('object')
               and Path(row['object']).with_suffix('.gcno').is_file()]
    for start in range(0, len(objects), 16):
        batch = objects[start:start + 16]
        run = subprocess.run([str(gcov), '--json-format', *(str(obj.with_suffix('.gcno')) for obj in batch)],
                             cwd=output, text=True, capture_output=True, timeout=60)
        if run.returncode:
            errors.append(dict(objects=[str(obj) for obj in batch], error=run.stderr))
            continue
        for archive in output.glob('*.gcov.json.gz'):
            with gzip.open(archive, 'rt', encoding='utf-8') as stream:
                document = json.load(stream)
            for source in document.get('files', []):
                path = Path(source['file'])
                try:
                    relative = path.resolve().relative_to(ROOT).as_posix()
                except ValueError:
                    continue
                for fn in source.get('functions', []):
                    if fn.get('execution_count', 0) > 0:
                        functions.add(fn.get('demangled_name', fn['name']))
                if not relative.startswith('src/'):
                    continue
                for line in source.get('lines', []):
                    executable[relative].add(line['line_number'])
                    if line['count'] > 0:
                        executed[relative].add(line['line_number'])
            # Keep each raw archive once, in a distinct TU directory. Avoid
            # accidentally ingesting a previous object's archive a second time.
            destination = output / 'raw'
            destination.mkdir(exist_ok=True)
            archive.rename(destination / archive.name)
    return ({p: sorted(v) for p, v in executed.items()},
            {p: sorted(v) for p, v in executable.items()}, sorted(functions), errors)


def run_scenarios(build, out, selected, saved_game=None):
    report = read(build / 'report.json')
    if not report.get('passed') or not report.get('coverage', {}).get('enabled'):
        raise ValueError('Rebuild with portable/build.py --coverage before measuring scenarios')
    if any(digest(ROOT / p) != pin for p, pin in report['input_pins'].items()):
        raise ValueError('Coverage build inputs changed; rebuild before observing')
    here = ROOT / 'evidence/semantic/scheduling'
    sys.path.insert(0, str(here))
    verifier = load_module('coverage_scheduling_verify', here / 'verify.py')
    # cases.py uses the local verifier by its established import name.
    previous = sys.modules.get('verify')
    sys.modules['verify'] = verifier
    cases = load_module('coverage_scheduling_cases', here / 'cases.py')
    if previous is not None:
        sys.modules['verify'] = previous
    else:
        del sys.modules['verify']
    references = read(here / 'cases-results.json')['cases']
    chosen = selected or [name for name in cases.CASES if name != 'load-deadline' or saved_game is not None]
    results, gaps = [], []
    observer_dir = out / 'scenario-observer'
    if observer_dir.exists():
        from workspace import retire
        retire(observer_dir)
    observer_dir.mkdir(exist_ok=True)
    exe = verifier.build_observer(build, observer_dir)
    for name in chosen:
        if name == 'load-deadline' and saved_game is None:
            gaps.append(dict(id=name, reason='staged_save_not_available', detail='The exact pinned original A.ANT is required.'))
            continue
        recipe, options = cases.CASES[name]
        reference = references[name]
        if digest(recipe) != reference['recipe_sha256']:
            raise ValueError(f'Scheduling recipe changed: {name}')
        staged_save = saved_game if name == 'load-deadline' else None
        if staged_save is not None and digest(staged_save) != reference['save']['sha256']:
            raise ValueError('load-deadline save differs from the original case fixture')
        lane = out / 'scenarios' / name
        if lane.exists():
            from workspace import retire
            retire(lane)
        # Isolate lanes: stale counts must never leak into a later scenario.
        # Move only gcov runtime data inside this selected coverage build.
        for old in build.rglob('*.gcda'):
            destination = out / 'retired-gcda' / name / old.relative_to(build)
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                from workspace import retire
                retire(destination)
            old.rename(destination)
        print(f'Headless coverage scenario: {name}', flush=True)
        try:
            fields = cases.CASE_FIELDS.get(name, {})
            result = verifier.record(build, exe, verifier.bind(build, exe, fields), lane, recipe,
                                     extra_fields=fields, saved_game=staged_save, **options)
            expected = reference['snapshot_sha256']['dos']
            exact = result['snapshots_sha256'] == expected
            executed, executable, functions, errors = collect_gcov(build, lane / 'gcov')
            receipt = lane / 'coverage.json'
            item = dict(id=name, exact=exact, receipt=str(receipt.relative_to(ROOT)),
                        executed_lines=executed, executable_lines=executable, functions=functions,
                        reference={'path': 'evidence/semantic/scheduling/cases-results.json',
                                   'pointer': f'/cases/{name}', 'expected_snapshots_sha256': expected},
                        observed=result, build_report_sha256=digest(build / 'report.json'), gcov_errors=errors)
            if staged_save is not None:
                item['saved_game_sha256'] = digest(staged_save)
            write(receipt, item)
            results.append(item)
            print(f"{name}: exact_snapshots={exact}, {sum(map(len, executed.values()))} canonical lines", flush=True)
            if not exact:
                gaps.append(dict(id=name, reason='scenario_snapshot_digest_differs',
                                 detail='Line execution retained as unverified, never exact_scenario.'))
            if errors:
                gaps.append(dict(id=name, reason='gcov_collection_errors', detail=f'{len(errors)} translation units; see receipt.'))
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            gaps.append(dict(id=name, reason='scenario_failed', detail=str(error)))
            print(f'{name}: failed: {error}', flush=True)
    return results, gaps
