"""Derive behavioural coverage; registry membership is never execution evidence.

python tools/coverage.py
python tools/coverage.py --measure-cases
python tools/coverage.py --run-scenarios --build build/workers/NAME/portable

The optional runs are headless. Exact-scenario means executed cited lines in a
run whose complete semantic snapshot stream equals the recorded original digest.
It does not prove both sides of a branch, or every transition described in prose.
Logical-v2 adds repeated original DOS entries, RNG calls and file transfers from the verified
handoff. Function-entry evidence is retained separately from cited lines.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / 'build/current/semantic/coverage'
STATUSES = ('exact_scenario', 'exact_function', 'conditional', 'statistical',
            'executed_unverified', 'not_executed', 'excluded')
AREAS = (
    'ant castes/tasks/modes/movement',
    'queen, eggs, reproduction, colony initialisation',
    'food, feeding, starvation', 'pheromones and direction selection', 'combat',
    'nest construction and digging', 'terrain, Life grids and plane transitions',
    'spider, antlions, bird, cat and other creatures', 'rain and flooding',
    'strategic yard, colony expansion, swarms',
    'game modes (Quick, Full, Experimental, Tutorial)', 'player tools and commands',
    'victory, defeat, scoring', 'save, load and continuation',
    'pause, speed, clocks and pending events',
)
SIMULATION_CATEGORIES = {
    'core_simulation', 'ant_ai', 'world_generation', 'colony_management',
    'strategic_yard', 'game_orchestration', 'player_control', 'persistence',
    'statistics_scoring', 'presentation_with_sim_effects', 'tutorial_help',
}
MODELS = [f'evidence/semantic/{name}/state-machines.json'
          for name in ('ant-model', 'world-model', 'yard-model', 'game-model')]
RNG = 'evidence/semantic/execution-model/rng.json'
SCHEDULE = 'evidence/semantic/execution-model/schedule.json'
PROFILE = 'evidence/semantic/scheduling/profile.json'
OPERATIONS = 'evidence/semantic/logical-ops/operations.json'
VECTOR_PATH = 'build/current/handoff/vectors/coverage.json'
LOGICAL = 'build/current/handoff/scenarios-v2'
EXPECTED = 'evidence/semantic/scheduling/logical-results.json'
RECIPES = 'oracle/scenarios/logical-v2'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    from lockfile import atomic_write_text
    atomic_write_text(path, json.dumps(value, indent=2) + '\n')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def input_paths(root=ROOT):
    paths = {*MODELS, RNG, SCHEDULE, PROFILE, OPERATIONS, 'tools/coverage.py', 'tools/coverage_runs.py',
             'evidence/semantic/scheduling/cases-results.json',
             'evidence/semantic/verification/conditional-v1.json',
             'oracle/conditional.py', 'evidence/semantic/world-model/oracle_checks.py',
             'tools/canonical_behavior.py', 'evidence/semantic/logical-ops/cases.py',
             'tools/behavior.py', 'tools/behavior_ledger.py', 'oracle/README.md',
             'evidence/semantic/logical-ops/verify.py', 'evidence/semantic/logical-ops/model.py',
             'evidence/semantic/logical-ops/animations.py', 'src/program.json'}
    paths.update(p.relative_to(root).as_posix() for p in (root / 'src').rglob('*')
                 if p.suffix in ('.c', '.asm'))
    paths.update(p.relative_to(root).as_posix() for p in (root / 'include').glob('*.h'))
    paths.update(p.relative_to(root).as_posix() for p in (root / 'tools/behavior_suites').glob('*.py'))
    return sorted(paths)


def pins(root=ROOT):
    # Projection edits do not change the executions. Runner edits do.
    return {p: digest(root / p) for p in input_paths(root)
            if p != 'tools/coverage.py' and (root / p).is_file()}


def logical_inputs(root=ROOT):
    """Separate from gcov pins. A new DOS capture cannot invalidate an SDL run."""
    from oracle.logical_hits import INPUTS
    paths = [EXPECTED, 'evidence/semantic/scheduling/profile-v2.json', 'layout/oracle.lock.json',
             *INPUTS, f'{LOGICAL}/results.json']
    for path in sorted((root / RECIPES).glob('*.json')):
        paths.extend([path.relative_to(root).as_posix(), f'{LOGICAL}/{path.stem}/logical-hits.log',
                      f'{LOGICAL}/{path.stem}/receipt.json'])
    return [p for p in paths if (root / p).is_file()]


def logical_measurements(root=ROOT):
    """Admit only repeated DOS observations bound to the tracked three-lane results."""
    from oracle.logical_hits import INPUTS
    directory = root / LOGICAL
    expected = read(root / EXPECTED) if (root / EXPECTED).is_file() else {}
    if not (directory / 'results.json').is_file():
        return [], [dict(id=LOGICAL, reason='logical_suite_not_measured',
                         detail='Run python -m oracle.logical_suite for the original first-hit logs.')]
    report = read(directory / 'results.json')
    original = read(root / 'layout/oracle.lock.json')['inputs']['SIMANT.EXE']['sha256']
    current = (report.get('profile') == 'logical-v2' and report.get('original_sha256') == original and
               report.get('input_hashes') == {p: digest(root / p) for p in INPUTS} and
               report.get('profile_sha256') == digest(root / 'evidence/semantic/scheduling/profile-v2.json'))
    cases, gaps = [], []
    for path in sorted((root / RECIPES).glob('*.json')):
        name = path.stem
        case = report['cases'].get(name, {})
        pin = expected.get(name, {})
        hits = directory / name / 'logical-hits.log'
        receipt = hits.with_name('receipt.json')
        tapes = read(receipt) if receipt.is_file() else {}
        lines = tapes.get('line_hits')
        extra = tapes.get('extra_line_hits', '')
        lanes = case.get('lanes', {})
        recipe = read(path)
        if not (current and pin and case.get('steps') == recipe['steps'] and
                isinstance(lines, str) and lines and
                hashlib.sha256(lines.encode('ascii')).hexdigest() == pin.get('line_hits_sha256') and
                isinstance(extra, str) and extra.isascii() and
                (hashlib.sha256(extra.encode('ascii')).hexdigest() == pin['extra_line_hits_sha256']
                 if 'extra_line_hits_sha256' in pin else not extra) and
                digest(path) == pin['command_stream_sha256'] and hits.is_file() and
                digest(hits) == pin['original_hits_sha256'] and
                all(case.get(k) == v for k, v in pin.items() if k != 'logical_trace_sha256') and
                set(lanes) == {'original', 'repeat', 'canonical'} and
                all(lane.get('target') == ('canonical' if key == 'canonical' else 'original') and
                    all(lane.get(k) == pin[k] for k in ('logical_trace_sha256', 'snapshots_sha256'))
                    for key, lane in lanes.items())):
            gaps.append(dict(id=name, reason='logical_suite_stale_or_incomplete',
                             detail='Recipe, profile, three-lane digests or first-hit receipt differ.'))
            continue
        # MenuQuit runs at the head after the last sampled pass, before exit(0).
        terminal = recipe.get('commands') and recipe['commands'][-1]['command'] == 'quit'
        limit = case['steps'] + int(bool(terminal))
        first = {}
        for line in hits.read_text().splitlines():
            step, label = line.split()
            if label in first or not 0 <= int(step) < limit or not label.startswith(('fn:', 'rng:', 'save:', 'load:')):
                raise ValueError(f'Invalid logical hit in {hits}: {line}')
            first[label] = int(step)
        transfers = [(label, step) for label, step in first.items() if label.startswith(('save:', 'load:'))]
        if transfers or any(c['command'] in ('save', 'load') for c in recipe.get('commands', [])):
            from oracle.snapshot import records
            expected_transfers = [(f"{c['command']}:{i}", c['after_step'])
                                  for c in recipe['commands'] if c['command'] in ('save', 'load')
                                  for i in range(len(records()))]
            if transfers != expected_transfers:
                raise ValueError(f'Incomplete or out-of-order SaveRec transfer in {hits}')
        statements = defaultdict(list)
        for line in lines.splitlines() + extra.splitlines():
            step, label = line.split()
            match = re.fullmatch(r'line:(src/[\w/]+\.c):(\d+):(root|S\d+):[0-9A-F]+(?::extra)?', label)
            if not match or label in first or not 0 <= int(step) < limit:
                raise ValueError(f'Invalid logical line hit in {receipt}: {line}')
            first[label] = int(step)
            statements[match[1], int(match[2])].append(label)
        cases.append(dict(id=name, first_hits=first, receipt=hits.relative_to(root).as_posix(),
                          statements=statements, line_receipt=receipt.relative_to(root).as_posix()))
    return cases, gaps


def gameplay_areas(functions):
    """Module/category rules only. No per-function or per-registry-row inventory."""
    result = set()
    for fn in functions:
        module = Path(fn.get('source', {}).get('path') or '').stem
        category = fn.get('category')
        rules = (
            ({'ant_lists', 'surface_ants', 'black_nest', 'red_nest', 'red_initiator'}, 0),
            ({'surface_ants', 'black_nest', 'red_nest', 'strategy', 'world_generation'}, 1),
            ({'surface_ants', 'food_water_counts', 'black_nest', 'red_nest'}, 2),
            ({'pheromones', 'random', 'strategy'}, 3),
            ({'surface_ants', 'black_nest', 'red_nest', 'yellow_ant'}, 4),
            ({'digging', 'black_nest', 'red_nest'}, 5),
            ({'life_tiles', 'map_patches', 'world_generation'}, 6),
            ({'spider', 'yard_creatures'}, 7),
            ({'yard', 'food_water_counts'}, 8),
            ({'yard', 'strategy'}, 9),
            ({'game_session', 'tutorial', 'scenario_dialogs', 'application_windows'}, 10),
            ({'yellow_ant', 'yellow_commands', 'editor_menus', 'experiment_tools', 'experiment_menu'}, 11),
            ({'history_window', 'scenario_dialogs'}, 12),
            ({'save_load'}, 13),
            ({'main', 'view_dialog_helpers', 'game_events', 'game_menu', 'input_timer'}, 14),
        )
        for modules, index in rules:
            if module in modules:
                result.add(AREAS[index])
        fallback = {'ant_ai': 0, 'colony_management': 1, 'world_generation': 6,
                    'strategic_yard': 9, 'game_orchestration': 10, 'tutorial_help': 10,
                    'player_control': 11, 'statistics_scoring': 12, 'persistence': 13}
        if category in fallback:
            result.add(AREAS[fallback[category]])
    return sorted(result)


def citations(value):
    """Read existing citation shapes, without assigning a source line to prose."""
    found = []
    def visit(item):
        if isinstance(item, dict):
            path = item.get('path', item.get('file'))
            if isinstance(path, str) and path.startswith(('src/', 'include/')):
                first = item.get('line', item.get('first'))
                found.append({'path': path, 'line': first if isinstance(first, int) else None,
                              'last': item.get('last', first) if isinstance(first, int) else None,
                              'function': item.get('function'),
                              'basis': 'registry_line' if isinstance(first, int) else 'registry_function',
                              **({'anchor': item.get('anchor', item.get('text'))}
                                 if isinstance(item.get('anchor', item.get('text')), str) else {}),
                              **({'statement_probe': True} if item.get('statement_probe') else {}),
                              **({'sha256': item['sha256']} if item.get('sha256') else {})})
            for child in item.values():
                if isinstance(child, (dict, list)):
                    visit(child)
        elif isinstance(item, list):
            for child in item:
                visit(child)
    visit(value)
    return list({json.dumps(c, sort_keys=True): c for c in found}.values())


def function_ranges(functions, root):
    import csrc
    sources, ranges = {}, {}
    for fn in functions:
        source = fn.get('source', {})
        path, line = source.get('path'), source.get('line')
        if not path or not line:
            continue
        last = line
        if path.endswith('.c'):
            try:
                if path not in sources:
                    text = (root / path).read_text(encoding='latin1')
                    sources[path] = (text, csrc.Source(text))
                text, parsed = sources[path]
                body = parsed.function(fn['name']).body
                last = text.count('\n', 0, body.e) + 1
            except (KeyError, ValueError, csrc.ParseError):
                pass
        ranges[fn['name']] = (path, line, last)
    return ranges



def local_branch_to(code, target):
    """Check all byte positions, including any overlapping instructions, in this MSC frame."""
    for i, op in enumerate(code):
        if op in (0xe8, 0xe9):
            width = 2
        elif op == 0xeb or 0x70 <= op <= 0x7f or 0xe0 <= op <= 0xe3:
            width = 1
        else:
            continue
        end = i + 1 + width
        if end <= len(code) and (end + int.from_bytes(code[i+1:end], 'little', signed=True)) % 65536 == target:
            return True
    return False


def reviewed_entries(functions, root):
    """Recheck the reviewed far C entries, never infer dead code from missing hits.

    Scope is ordinary game control flow. MSC large-model calls and static far
    callbacks require relocated addresses. Scan even resident data and RTLink
    vectors. The exact C bodies have no external labels or computed entries.
    The review excludes corruption, arbitrary saves and direct test harnesses.
    """
    reviewed = [fn for fn in functions if fn.get('scenario_exclusion') == 'unreferenced_far_entry']
    if not reviewed:
        return {}
    from tools import exe
    image = exe.Executable(root / 'assets/SIMANT.EXE')
    targets = set()
    for unit in image.units():
        for site in image.reloc_sites(unit):
            pair = image.read(unit, site - 2, 4)
            targets.add(16 * int.from_bytes(pair[2:], 'little') + int.from_bytes(pair[:2], 'little'))
    referenced = {ref['function_id'] for fn in functions for ref in fn['address_references']}
    mentions = Counter()
    for path in (root / 'src').rglob('*'):
        if path.suffix in ('.c', '.asm'):
            mentions.update(re.findall(r'\b[A-Za-z_]\w*', path.read_text(encoding='latin1')))
    modules = read(root / 'layout/manifest.json')['modules']
    exclusions = {}
    for fn in reviewed:
        name, ident = fn['name'], fn['id']
        unit, segment, offset = ident.split(':')
        module = modules[unit + ':' + segment]
        base, off = int(segment, 16) * 16, int(offset, 16)
        claim, = [c for c in module['claims'] if c['name'] == name and c['off'] == off]
        pc = base + off
        code = image.read(unit, base, max(c['off'] + c['size'] for c in module['claims']))
        # SGIRand begins after the previous frame's RETF and a single alignment byte.
        previous = image.read(unit, pc - 2, 2)
        if (fn['source_proof'] != 'exact' or module['lang'] != 'c' or
                'far' not in fn['signature']['declaration']['source_line'].split() or
                fn['callers'] or ident in referenced or mentions[name] != 1 or mentions['_' + name] or
                not (previous.endswith(b'\xcb') or previous == b'\xcb\0') or local_branch_to(code, off) or
                any(t in targets for t in range(pc, pc + claim['size'])) or
                any(v.unit == unit and v.target_seg * 16 + v.target_off == pc for v in image.vectors)):
            raise ValueError(f'Recheck excluded DOS entry {ident} {name}')
        exclusions[name] = (ident, f'{name} at {ident} requires a far entry transfer. '
                            'No caller, address reference, relocated pointer, overlay vector or local branch '
                            'supplies it. The preceding far return blocks fall-through during ordinary play.')
    return exclusions


def registry_rows(functions, save_records, root=ROOT):
    """Return every derivable unit, including citationless records and their gaps."""
    rows, gaps = [], []
    by_name = {f['name']: f for f in functions}
    ranges = function_ranges(functions, root)
    source_lines = {}
    exclusions = reviewed_entries(functions, root)

    def add(kind, path, pointer, record, inherited=None, names=()):
        direct = citations(record)
        refs = direct or citations(inherited)
        for ref in refs:
            ref['direct'] = bool(direct)
            source_path = root / ref['path']
            if ref['path'] not in source_lines:
                source_lines[ref['path']] = source_path.read_text(encoding='latin1').splitlines() if source_path.is_file() else []
            lines = source_lines[ref['path']]
            first, last = ref['line'], ref['last']
            state = 'function_only' if first is None else 'current'
            if not lines:
                state = 'missing_source'
            elif first is not None:
                if not 1 <= first <= last <= len(lines):
                    state = 'line_out_of_bounds'
                else:
                    anchor = ref.get('anchor')
                    if anchor and anchor not in '\n'.join(lines[first - 1:first - 1 + len(anchor.splitlines())]):
                        state = 'anchor_changed'
                    if ref.get('sha256') and hashlib.sha256('\n'.join(lines[first-1:last]).encode('latin1')).hexdigest() != ref['sha256']:
                        state = 'range_changed'
            ref['source_status'] = state
            if state not in ('current', 'function_only'):
                ref['direct'] = False
        linked = {name for name in names if name in by_name}
        for ref in refs:
            if ref['function'] in by_name:
                linked.add(ref['function'])
            if ref['line'] is not None:
                linked.update(name for name, (file, first, last) in ranges.items()
                              if file == ref['path'] and first <= ref['line'] <= last)
        ident = f'{kind}:{path}#{pointer}'
        areas = gameplay_areas([by_name[name] for name in sorted(linked)])
        rows.append({'id': ident, 'kind': kind,
                     'registry_record': {'path': path, 'pointer': pointer},
                     'source_citations': refs, 'functions': sorted(linked),
                     'gameplay_areas': areas, 'evidence': [], 'status': 'not_executed'})
        for ref in refs:
            if ref['source_status'] not in ('current', 'function_only'):
                gaps.append({'id': ident, 'reason': 'citation_not_current',
                             'detail': f"{ref['path']}:{ref['line']}: {ref['source_status']}; excluded from line claims."})
        if not direct:
            gaps.append({'id': ident, 'reason': 'record_without_source_citation',
                         'detail': 'Parent citations are context only.' if refs else 'No source citation can be derived.'})
        if any(c['line'] is None for c in refs):
            gaps.append({'id': ident, 'reason': 'function_citation_without_line',
                         'detail': 'Function identity does not identify a transition line.'})
        if not areas:
            gaps.append({'id': ident, 'reason': 'gameplay_area_unresolved',
                         'detail': 'No module/category rule applies to the cited functions.'})
        if len(linked) == 1 and linked <= exclusions.keys():
            name, = linked
            entry, reason = exclusions[name]
            if kind == 'function' or record.get('excluded_entry') == entry:
                rows[-1]['exclusion_reason'] = reason
        return rows[-1]

    for path in MODELS:
        doc = read(root / path)
        for i, machine in enumerate(doc.get('machines', [])):
            if not machine.get('transitions'):
                gaps.append({'id': f'{path}#/machines/{i}', 'reason': 'machine_without_transition_records',
                             'detail': 'No transition rows can be derived from this machine record.'})
            for j, transition in enumerate(machine.get('transitions', [])):
                add('transition', path, f'/machines/{i}/transitions/{j}', transition, machine.get('citations'))
        # These are finer, instruction-anchored state changes already in the ant registry.
        graph = doc.get('global_graph', {})
        unrooted = {r['function']: r['dos_entry'] for r in graph.get('writer_reachability', {}).get('unrooted', [])}
        for j, transition in enumerate(graph.get('transitions', [])):
            entry = unrooted.get(transition['site']['function'])
            add('transition', path, f'/global_graph/transitions/{j}', dict(transition, excluded_entry=entry))
    rng = read(root / RNG)
    consumers = defaultdict(list)
    for consumer in rng['consumers']:
        consumers[(consumer['caller'], consumer['callee'])].append(consumer)
    for i, edge in enumerate(rng['original_edges']):
        group = consumers[(edge['caller'], edge['callee'])]
        for j, site in enumerate(edge['sites']):
            row = add('random_draw', RNG, f'/original_edges/{i}/sites/{j}', edge, group,
                      [edge['caller']])
            # Citation groups are not a proven source-expression -> instruction bijection.
            row['original_site'] = site
            row['citation_group_ambiguous'] = len(edge['sites']) != 1 or len(group) != 1
            if not row['citation_group_ambiguous']:
                for ref in row['source_citations']:
                    ref['direct'] = ref['source_status'] == 'current'
            if group:
                gaps[:] = [g for g in gaps if not (g['id'] == row['id'] and g['reason'] == 'record_without_source_citation')]
            if row['citation_group_ambiguous']:
                gaps.append({'id': row['id'], 'reason': 'rng_instruction_source_bijection_unproven',
                             'detail': 'Shared caller/callee citation group; no ordinal pairing invented.'})
    schedule = read(root / SCHEDULE)
    for section, records in schedule.items():
        if section == 'uncertainties':
            continue
        for i, rule in enumerate(records):
            add('schedule', SCHEDULE, f'/{section}/{i}', rule)
    profile = read(root / PROFILE)
    for section in ('speeds', 'entry', 'pass_order', 'views', 'commands', 'time_inputs', 'rng'):
        records = profile[section]
        for key, rule in enumerate(records) if isinstance(records, list) else records.items():
            add('schedule', PROFILE, f'/{section}/{key}', rule)
    for i, operation in enumerate(read(root / OPERATIONS)['operations']):
        row = add('logical_operation', OPERATIONS, f'/operations/{i}', operation,
                  names=operation.get('entries', []))
        row['operation_id'] = operation['id']
    # SaveRec is a canonical registry. Locate each active entry from the same
    # parser used by the export, rather than inventing a line from its index.
    save_path = 'src/ui/save_load.c'
    save_lines = (root / save_path).read_text(encoding='latin1').splitlines()
    import re
    table = False
    entries = []
    for line, text in enumerate(save_lines, 1):
        if re.search(r'\bSaveRec\b.*\[.*\].*=', text):
            table = True
        if table and re.match(r'\s*\{\s*\d+\s*,', text):
            entries.append(line)
        if table and re.match(r'\s*};', text):
            break
    for i, record in enumerate(save_records):
        citation = {'path': save_path, 'line': entries[i]} if i < len(entries) else {}
        add('save_record', 'save-records.json', f'/records/{i}', citation,
            names=['SaveGame', 'LoadGame'])
    for i, fn in enumerate(functions):
        if fn['category'] not in SIMULATION_CATEGORIES:
            continue
        path, first, last = ranges.get(fn['name'], (None, None, None))
        row = add('function', 'functions.json', f'/functions/{i}',
                  {'path': path, 'line': first, 'last': last, 'function': fn['name']}, names=[fn['name']])
        row['function_id'] = fn['id']
    return rows, gaps


def apply_evidence(rows, measurements, before_logical=None):
    """Pure join, used by controls. Container execution cannot cover a transition."""
    scenarios = measurements.get('scenarios', [])
    functions = measurements.get('function_evidence', [])
    executable, executed = defaultdict(set), defaultdict(set)
    for scenario in scenarios:
        for path, lines in scenario.get('executable_lines', {}).items():
            executable[path].update(lines)
        for path, lines in scenario.get('executed_lines', {}).items():
            executed[path].update(lines)
    for row in rows:
        evidence, statuses = [], []
        cited = set()
        for ref in row['source_citations']:
            if ref['line'] is not None and ref['direct']:
                cited.update((ref['path'], line) for line in range(ref['line'], ref['last'] + 1))
        measured = {(path, line) for path, line in cited if line in executable[path]}
        missing = {(path, line) for path, line in measured if line not in executed[path]}
        unknown = cited - measured
        for scenario in scenarios:
            hits = sorted((path, line) for path, line in cited
                          if line in scenario.get('executed_lines', {}).get(path, []))
            fn_hits = sorted(set(row['functions']) & set(scenario.get('functions', [])))
            if hits or fn_hits:
                direct = bool(hits) and row['kind'] not in ('save_record', 'random_draw')
                if row['kind'] == 'random_draw':
                    direct = bool(hits) and not row.get('citation_group_ambiguous')
                if row['kind'] == 'function':
                    direct = bool(fn_hits or hits)
                status = 'exact_scenario' if scenario.get('exact') else 'executed_unverified'
                evidence.append({'kind': 'gcov', 'level': 3 if scenario.get('exact') else None,
                                 'case_id': scenario['id'], 'scope': ('function' if direct and not hits else
                                                                  'cited_lines' if direct else 'enclosing_function'),
                                 'executed_lines': [{'path': p, 'line': n} for p, n in hits],
                                 'functions': fn_hits, 'receipt': scenario.get('receipt')})
                if direct:
                    statuses.append(status)
        for item in functions:
            if item['function'] not in row['functions']:
                continue
            direct = row['kind'] == 'function' or (
                row['kind'] == 'logical_operation' and row.get('operation_id') == item.get('operation_id'))
            evidence.append({**item, 'scope': 'function' if direct else 'enclosing_function'})
            if direct:
                statuses.append(item['status'])
        if before_logical is not None:
            before_logical[row['id']] = min(statuses, key=STATUSES.index) if statuses else 'not_executed'
        if row['kind'] == 'function':
            labels = [('fn:' + row['functions'][0], 'function')]
        elif row['kind'] == 'random_draw':
            labels = [('rng:' + row.get('original_site', ''), 'original_site')]
        elif row['kind'] == 'save_record':
            ordinal = row['registry_record']['pointer'].rsplit('/', 1)[-1]
            labels = [(f'{operation}:{ordinal}', operation + '_record') for operation in ('save', 'load')]
        else:
            labels = []
        for label, scope in labels:
            for case in measurements.get('logical', []):
                if label in case['first_hits']:
                    evidence.append(dict(kind='logical_v2_dos', level=3, case_id=case['id'], scope=scope,
                                         first_after_step=case['first_hits'][label], receipt=case['receipt']))
                    statuses.append('exact_scenario')
        if row['kind'] in ('transition', 'schedule'):
            for case in measurements.get('logical', []):
                matches = [(case['first_hits'][label], label, path, number) for path, number in cited
                           for label in case.get('statements', {}).get((path, number), ())]
                if matches:
                    step, label, path, number = min(matches)
                    evidence.append(dict(kind='logical_v2_dos', level=3, case_id=case['id'], scope='cited_lines',
                                         first_after_step=step, receipt=case['line_receipt'], label=label,
                                         executed_lines=[dict(path=path, line=number)]))
                    statuses.append('exact_scenario')
        row['evidence'] = evidence
        row['status'] = min(statuses, key=STATUSES.index) if statuses else 'not_executed'
        if 'exclusion_reason' in row:
            if statuses:
                raise ValueError(f"Execution contradicts DOS exclusion for {row['id']}")
            row['status'] = 'excluded'
            if before_logical is not None:
                before_logical[row['id']] = 'excluded'
        row['line_coverage'] = {'cited_lines': len(cited), 'measured_lines': len(measured),
                                'executed_lines': len(measured - missing), 'unexecuted_lines': len(missing),
                                'unmeasured_lines': len(unknown)}
    return rows


def summary(rows):
    result = {}
    for area in AREAS:
        selected = [r for r in rows if area in r['gameplay_areas']]
        counts = Counter(r['status'] for r in selected)
        largest = sorted((r for r in selected if r['status'] != 'excluded' and r['kind'] in ('function', 'transition')
                          and (r['line_coverage']['unexecuted_lines'] or r['line_coverage']['unmeasured_lines'])),
                         key=lambda r: (-r['line_coverage']['unexecuted_lines'],
                                        -r['line_coverage']['unmeasured_lines'], r['id']))[:10]
        result[area] = {'total': len(selected), 'by_status': {s: counts[s] for s in STATUSES},
                        'largest_uncovered': [{k: r[k] for k in ('id', 'kind', 'functions', 'status', 'line_coverage')}
                                              for r in largest]}
    return {'rows_total': len(rows), 'by_status': {s: sum(r['status'] == s for r in rows) for s in STATUSES},
            'areas': result, 'area_counts_overlap': True,
            'rows_without_gameplay_area': sum(not row['gameplay_areas'] for row in rows),
            'ranking': 'Measured unexecuted lines first; unmeasured citation lines second. Unmeasured is not unexecuted.'}


def load_measurements(path=OUT / 'measurements.json', root=ROOT):
    if not path.is_file():
        return {}, [{'id': str(path.relative_to(root)), 'reason': 'measurements_not_available',
                     'detail': 'Run tools/coverage.py --measure-cases and/or --run-scenarios.'}]
    data = read(path)
    expected = pins(root)
    recorded = data.get('input_hashes', {})
    changed = [p for p in sorted(recorded.keys() | expected.keys()) if recorded.get(p) != expected.get(p)]
    if not data.get('input_hashes') or changed:
        return {}, [{'id': str(path.relative_to(root)), 'reason': 'stale_measurements',
                     'detail': 'Execution claims excluded; changed inputs: ' + ', '.join(changed)}]
    return data, data.get('gaps', [])


def build(functions, save_records, root=ROOT, measurements=None, before_logical=None):
    rows, gaps = registry_rows(functions, save_records, root)
    if measurements is None:
        measurements, execution_gaps = load_measurements(root / 'build/current/semantic/coverage/measurements.json', root)
        gaps.extend(execution_gaps)
        logical, logical_gaps = logical_measurements(root)
        gaps.extend(logical_gaps)
        measurements['logical'] = logical
    apply_evidence(rows, measurements, before_logical)
    recorded_scenarios = read(root / 'evidence/semantic/scheduling/cases-results.json')['cases']
    measured_scenarios = {row['id'] for row in measurements.get('scenarios', [])}
    for name in sorted(recorded_scenarios.keys() - measured_scenarios):
        gaps.append({'id': name, 'reason': 'scenario_not_measured',
                     'detail': 'Recorded scheduling scenario has no current gcov measurement.'})
    gaps.extend([
        {'id': 'branches', 'reason': 'branch_outcomes_not_measured',
         'detail': 'gcov cited-line execution cannot establish both guard outcomes or every transition described by a record.'},
        {'id': 'statistics', 'reason': 'statistical_metrics_have_no_function_execution_binding',
         'detail': 'Distribution reports describe snapshot metrics, without measured function or cited-line execution.'},
    ])
    missing = sum(row['kind'] == 'save_record' and row['status'] != 'exact_scenario' for row in rows)
    if missing:
        gaps.append({'id': 'save_records', 'reason': 'record_access_not_measured',
                     'detail': f'{missing} records lack a checked transfer. A declaration or function entry alone cannot prove access.'})
    vector = root / VECTOR_PATH
    vector_status = {'status': 'not_available', 'path': VECTOR_PATH}
    if vector.is_file():
        document = read(vector)
        records = document.get('functions', document.get('coverage', document.get('records', []))) if isinstance(document, dict) else document
        if isinstance(records, dict):
            records = [dict(value, function=key) for key, value in records.items() if isinstance(value, dict)]
        index = {r.get('function', r.get('name')): r for r in records if isinstance(r, dict)}
        joined = 0
        for row in rows:
            hits = [index[n] for n in row['functions'] if n in index]
            if hits:
                row['original_basic_blocks'] = hits
                joined += 1
        vector_status = {'status': 'available', 'path': VECTOR_PATH, 'sha256': digest(vector),
                         'joined_rows': joined, 'scope': 'Original basic blocks; no candidate equality inferred.'}
        if not index:
            gaps.append({'id': VECTOR_PATH, 'reason': 'unsupported_vector_coverage_shape',
                         'detail': 'Expected functions/coverage keyed by function name or rows with function/name.'})
    return {'schema': 'simant-semantic-export-coverage-v1', 'generator': 'tools/coverage.py',
            'scope': 'Executed cited lines (native gcov or original DOS statement PC), measured function entries, original RNG call PCs and checked SaveRec transfers. Line counts are native gcov only. Line execution does not prove every branch or described transition.',
            'status_order': list(STATUSES), 'rows': rows, 'summary': summary(rows), 'gaps': gaps,
            'original_basic_blocks': vector_status,
            'measurement_input_hashes': {**measurements.get('input_hashes', {}),
                                         **({p: digest(root / p) for p in logical_inputs(root)}
                                            if measurements.get('logical') else {})}}


def print_summary(document):
    print(f"Behavioural coverage: {len(document['rows'])} rows; {len(document['gaps'])} derivation/evidence gaps; "
          f"{document['summary']['rows_without_gameplay_area']} rows without a derived gameplay area")
    for area, value in document['summary']['areas'].items():
        print(f"{area}: {value['total']} " + ' '.join(f'{s}={n}' for s, n in value['by_status'].items()))
        for row in value['largest_uncovered'][:3]:
            lines = row['line_coverage']
            print(f"  {row['id']} unexecuted={lines['unexecuted_lines']} unmeasured={lines['unmeasured_lines']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--measure-cases', action='store_true')
    ap.add_argument('--run-scenarios', action='store_true')
    ap.add_argument('--build', type=Path, default=ROOT / 'build/current/portable')
    ap.add_argument('--cases', nargs='+', help='Scheduling case IDs (default: all except load-deadline)')
    ap.add_argument('--saved-game', type=Path, help='Exact pinned A.ANT for the load-deadline scheduling case')
    ap.add_argument('--behavior-report', type=Path, default=ROOT / 'build/current/behavior/report.json')
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    measurements, _ = load_measurements()
    if args.measure_cases or args.run_scenarios:
        initial_pins = pins()
        from coverage_runs import measure_cases, run_scenarios
        if args.measure_cases:
            measurements['function_evidence'], measurements['case_gaps'] = measure_cases(OUT, args.behavior_report)
        if args.run_scenarios:
            measurements['scenarios'], measurements['scenario_gaps'] = run_scenarios(
                args.build.resolve(), OUT, args.cases, args.saved_game.resolve() if args.saved_game else None)
        if initial_pins != pins():
            raise RuntimeError('Measurement inputs changed during execution; rerun before publishing coverage.')
        latest, _ = load_measurements()
        for key in (('scenarios', 'scenario_gaps') if not args.run_scenarios else ()):
            if key in latest:
                measurements[key] = latest[key]
        for key in (('function_evidence', 'case_gaps') if not args.measure_cases else ()):
            if key in latest:
                measurements[key] = latest[key]
        measurements['input_hashes'] = pins()
        measurements['gaps'] = measurements.get('case_gaps', []) + measurements.get('scenario_gaps', [])
        write(OUT / 'measurements.json', measurements)
    import export
    import semantic
    program, _ = semantic.build(verify_fixups=False)
    declarations = read(ROOT / 'evidence/semantic/declarations/inventory.json')
    functions = export.function_topic(program, declarations, export.symbols.load(), export.modules.load_manifest())
    from scenario_gaps import report, write_summary
    before = {}
    document = build(functions['functions'], export.save_records_topic(program)['records'], before_logical=before)
    plan = report(document, before, functions=functions['functions'])
    write(OUT / 'scenario-gaps.json', plan)
    write_summary(OUT / 'scenario-gaps.md', plan)
    print('Scenario coverage:', plan['counts']['all'])
    write(OUT / 'matrix.json', document)
    write(OUT / 'summary.json', document['summary'])
    print_summary(document)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
