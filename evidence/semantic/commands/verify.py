"""Check source-derived command evidence and the draft vocabulary.

python evidence/semantic/commands/verify.py [--negative-controls]

The graph is rebuilt from current source and the pinned original without compiling
objects. Routine-level write/RNG facts are an envelope, not path-sensitive command
effects. The verifier checks citations, complete function token pins, references,
coverage and schema consistency; it cannot establish the truth of prose by itself.
It writes no tracked files and does not change v1/v2 replay admission.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'tools'))
import csrc


def read(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def source_model():
    # Reuse the existing canonical function/alias census, including its limitations.
    spec = importlib.util.spec_from_file_location('command_source_refs',
                                                ROOT / 'evidence/semantic/yard-model/verify.py')
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    return helper


def token_sha(text):
    tokens = ' '.join(t.text for t in csrc.tokenize(text)
                      if t.kind not in ('ws', 'nl', 'cmt', 'pp'))
    return hashlib.sha256(tokens.encode()).hexdigest()


def constants():
    result = {}
    for path in sorted((ROOT / 'include').glob('*_ids.h')):
        for line, text in enumerate(path.read_text().splitlines(), 1):
            match = re.match(r'^#define\s+(\w+)\s+(.+)$', text)
            if match:
                require(match[1] not in result, 'duplicate constant ' + match[1])
                result[match[1]] = {'path': path.relative_to(ROOT).as_posix(),
                                    'line': line, 'anchor': text}
    return result


def required_constants(all_constants):
    return {name for name, row in all_constants.items()
            if row['path'] in {'include/game_ids.h', 'include/events_ids.h', 'include/windows_ids.h'}
            or re.match(r'(?:MENU_|.*TOOL_|OPTION_|CHOICE_|SAVE_PROMPT_|.*DIALOG_RESULT)', name)}


def graph_index(program):
    by_id = {f['id']: f for f in program['functions']}
    by_name = {f['name']: f for f in program['functions']}
    require(len(by_name) == len(by_id), 'ambiguous graph function names')
    calls = defaultdict(set)
    writes = defaultdict(list)
    for edge in program['edges']:
        if edge['kind'] in {'call', 'tail_call', 'callback'} and edge['target'] in by_id:
            calls[edge['source']].add(edge['target'])
        if edge['kind'] == 'write':
            writes[edge['source']].append(edge)
    return by_name, by_id, calls, writes


def reachable(roots, calls):
    todo = list(roots)
    seen = set()
    while todo:
        ident = todo.pop()
        if ident not in seen:
            seen.add(ident)
            todo.extend(calls[ident] - seen)
    return seen


def coverage(catalogue, program, all_constants=None):
    all_constants = constants() if all_constants is None else all_constants
    by_name, by_id, calls, _ = graph_index(program)
    roots = catalogue['input_roots']
    require(set(roots) == {'DoEvent', 'win_translate_pending_event'}, 'input root drift')
    require(catalogue['reachability_edge_kinds'] == ['call', 'tail_call', 'callback'],
            'input reachability omits callbacks or calls')
    reach = reachable([by_name[n]['id'] for n in roots], calls)
    needed_functions = {by_id[i]['name'] for i in reach
                        if by_id[i]['category'] == 'player_control'}
    names = set()
    functions = set()
    for row in catalogue['commands']:
        names.update(row['coverage']['constants'])
        functions.update(row['coverage']['functions'])
    for row in catalogue['not_a_command']:
        require(bool(row.get('reason', '').strip()), 'exclusion without a reason')
        require(bool(row.get('citations')), 'exclusion without evidence')
        names.update(row.get('constants', []))
        functions.update(row.get('functions', []))
    required = required_constants(all_constants)
    require(not required - names, 'uncovered input constants: ' + ', '.join(sorted(required - names)))
    require(not names - all_constants.keys(), 'unknown constant reference: ' + ', '.join(sorted(names - all_constants.keys())))
    require(not needed_functions - functions, 'uncovered reachable player_control: ' + ', '.join(sorted(needed_functions - functions)))
    require(not functions - by_name.keys(), 'unknown function coverage reference')
    return {'required_constants': len(required), 'reachable_player_control': len(needed_functions),
            'reachable_functions': len(reach)}


def menu_coverage(catalogue):
    """Derive menu items from shipped resources through the existing format reader."""
    import formats
    import resource_domains
    decoder = resource_domains.decoder()
    menu_domain = next(d for d in read('evidence/semantic/game-model/fields.json')['domains']
                       if d['id'] == 'menu-command')
    numeric_ids = {v['value']: v['name'] for v in menu_domain['values']}
    commands = {n for c in catalogue['commands'] for n in c['coverage']['constants']}
    actual_resources = set()
    count = separators = 0
    for stem in ('SHARED', 'HCEGANT'):
        _, records = decoder.parse_records(stem)
        for record in records:
            if record['kind'] != 6:
                continue
            actual_resources.add((stem, record['kind'], record['id']))
            contract = next((r for r in catalogue['menu_resources'] if
                             (r['database'], r['kind'], r['id']) == (stem, record['kind'], record['id'])), None)
            require(contract is not None, 'uncatalogued shipped menu resource')
            require(hashlib.sha256(record['payload']).hexdigest() == contract['payload_sha256'],
                    'shipped menu resource drift')
            for menu_index, items in enumerate(formats.menu(record['payload'])[1:]):
                for item_index, label in enumerate(items, 1):
                    if label.startswith(b'---'):
                        require(any(r.get('resource_rule') == 'Shipped MENU item strings beginning with ---'
                                    for r in catalogue['not_a_command']), 'unexplained menu separators')
                        separators += 1
                        continue
                    ident = menu_index * 16 + item_index
                    require(ident in numeric_ids and numeric_ids[ident] in commands,
                            f'uncovered shipped menu item {stem}:{record["id"]}:{ident:#x}')
                    count += 1
    require(actual_resources == {(r['database'], r['kind'], r['id']) for r in catalogue['menu_resources']},
            'stale menu resource contract')
    return count, separators


def vocabulary_schema(catalogue):
    """Projection only: semantic arguments, without gestures or admission timestamps."""
    variants = []
    for command in catalogue['commands']:
        properties = {'command': {'const': command['id']}}
        for name, row in command['parameters'].items():
            properties[name] = {**row['schema'], 'description':
                                'Source domain (' + row['bounds']['schema_coverage'] + ' schema): ' +
                                row['bounds']['received'] + ' Outside: ' + row['bounds']['outside']}
        variant = {'type': 'object', 'description': command['summary'],
                   'properties': properties, 'required': list(properties),
                   'additionalProperties': False}
        if command['parameter_constraints']:
            variant['allOf'] = command['parameter_constraints']
        variants.append(variant)
    return {
        '$schema': 'https://json-schema.org/draft/2020-12/schema',
        '$id': 'simant-commands-v3-draft',
        'title': 'SimAnt semantic command vocabulary v3 DRAFT',
        'description': 'Draft vocabulary projected from evidence/semantic/commands/catalogue.json. '
                       'No DOS gestures or scheduling/admission contract. Runtime preconditions, '
                       'context-dependent parameter limits and open questions remain in the catalogue. '
                       'This does not replace v1 or the v2 admission contract.',
        'type': 'object',
        'properties': {'schema': {'const': 'simant-commands-v3-draft'},
                       'commands': {'type': 'array', 'items': {'oneOf': variants}}},
        'required': ['schema', 'commands'], 'additionalProperties': False,
    }


def check_logic(pin, function):
    require(function['path'] == pin['path'] and function['line'] == pin['line'],
            'function moved: ' + pin['function'])
    require(token_sha(function['raw']) == pin['tokens_sha256'],
            'complete cited logic changed: ' + pin['function'])


def selected_case_ranges(function, selectors):
    raw = function['raw']
    matches = list(re.finditer(r'^\s*case\s+([^:]+):', raw, re.M))
    ranges = []
    for index, match in enumerate(matches):
        selector = match[1].strip()
        if selector not in selectors:
            continue
        start = raw.count('\n', 0, raw.index('case', match.start())) + function['line']
        end = (raw.count('\n', 0, raw.index('case', matches[index + 1].start())) + function['line'] - 1
               if index + 1 < len(matches) else function['line'] + raw.count('\n'))
        ranges.append({'start_line': start, 'end_line': end, 'selector': selector})
    require(len(ranges) == len(selectors), 'unresolved/duplicate source case selector')
    return ranges


def check_citation(citation):
    path = (ROOT / citation.get('path', citation.get('file', ''))).resolve()
    require(path.is_relative_to(ROOT), 'citation escapes repository')
    lines = path.read_text().splitlines()
    line = citation['line']
    require(isinstance(line, int) and 0 < line <= len(lines)
            and citation['anchor'] in lines[line - 1],
            'stale citation: ' + str(citation))


def check_parameter_domains(catalogue, source_functions):
    """Guard cited bounds and compare finite projections with their owning registry.

    This does not infer a C contract from arbitrary prose. Caller-produced sets,
    storage envelopes and unchecked inputs are explicitly different evidence kinds.
    A finite projection must enumerate the exact omitted registry values in a cited
    restriction; reusing the generic 'local planes' restriction cannot hide loss of
    the surface value.
    """
    domains = {d['id']: d for d in read(catalogue['domain_registry'])['domains']}
    count = 0
    for command in catalogue['commands']:
        for name, parameter in command['parameters'].items():
            label = command['id'] + '.' + name
            bounds = parameter.get('bounds', {})
            require(bounds.get('kind') in {'caller_bounded', 'caller_set', 'handler_checked',
                                          'semantic_projection', 'not_uniformly_bounded',
                                          'implicit_predicate'}, 'missing/unknown parameter bounds: ' + label)
            require(bounds.get('schema_coverage') in {'exact', 'overapproximation', 'contextual'},
                    'missing schema coverage: ' + label)
            require(bounds.get('received') and bounds.get('outside'),
                    'missing caller/outside contract: ' + label)
            require(bounds.get('citations'), 'parameter without bounding citation: ' + label)
            # At least one real caller/condition/body line, not merely a declaration.
            require(any(c.get('function') in source_functions and
                        c['line'] > source_functions[c['function']]['line']
                        for c in bounds['citations']), 'parameter lacks a bounding caller/body citation: ' + label)
            for citation in bounds['citations'] + parameter.get('restriction', {}).get('citations', []):
                check_citation(citation)
                line = (ROOT / citation['path']).read_text().splitlines()[citation['line'] - 1]
                require(line.strip() == citation['anchor'].strip(),
                        'bounding citation must retain the complete source line: ' + label)
            schema = parameter['schema']
            if bounds['kind'] == 'not_uniformly_bounded':
                require(not {'minimum', 'maximum', 'exclusiveMinimum', 'exclusiveMaximum', 'enum'} & schema.keys(),
                        'invented range on unbounded parameter: ' + label)
            if bounds['kind'] == 'implicit_predicate':
                require(bounds.get('predicate') and bounds['schema_coverage'] == 'overapproximation',
                        'implicit domain missing predicate/envelope limit: ' + label)
            if 'restriction' in parameter:
                restriction = parameter['restriction']
                require(restriction.get('rule') and restriction.get('citations'),
                        'uncited parameter restriction: ' + label)
            if 'domain_ref' in parameter:
                path, ident = parameter['domain_ref'].split('#')
                require(path == catalogue['domain_registry'] and ident in domains,
                        'unknown parameter domain: ' + label)
                domain = domains[ident]
                named = {v['name']: v['value'] for v in domain['values']}
                if 'enum' in schema:
                    if all(isinstance(value, str) for value in schema['enum']):
                        mapping = parameter.get('registry_mapping', {})
                        require(set(mapping) == set(schema['enum']),
                                'enum/registry projection mismatch: ' + label)
                        require(set(mapping.values()) <= named.keys(),
                                'projection names values outside its domain: ' + label)
                        values = {named[symbol] for symbol in mapping.values()}
                    else:
                        values = set(schema['enum'])
                else:
                    require(schema.get('type') == 'integer' and 'minimum' in schema and 'maximum' in schema,
                            'finite registry projection needs an enum or integer interval: ' + label)
                    require(schema['maximum'] - schema['minimum'] <= 1024, 'oversized finite projection')
                    values = set(range(schema['minimum'], schema['maximum'] + 1))
                require(values and values <= set(named.values()), 'values outside registry domain: ' + label)
                omitted = {symbol for symbol, value in named.items() if value not in values}
                if omitted:
                    restriction = parameter.get('restriction', {})
                    require(restriction.get('citations'), 'registry subset without cited restriction: ' + label)
                    require(set(restriction.get('excluded_registry_values', [])) == omitted,
                            'restriction exclusions do not match registry subset: ' + label)
            for context in parameter.get('context_domains', {}).values():
                path, ident = context['domain_ref'].split('#')
                require(path == catalogue['domain_registry'] and ident in domains,
                        'unknown contextual parameter domain: ' + label)
            count += 1
    return count


def check_parameter_resources(catalogue):
    import resource_domains
    decoder = resource_domains.decoder()
    _, records = decoder.parse_records('HCEGANT')
    windows = {r['id']: r for r in records if r['kind'] == 0}
    domains = {d['id']: d for d in read(catalogue['domain_registry'])['domains']}
    for command in catalogue['commands']:
        for parameter in command['parameters'].values():
            proofs = parameter['bounds'].get('resource_choices', [])
            choices = {}
            for proof in proofs:
                require(proof['database'] == 'HCEGANT' and proof['kind'] == 0, 'unknown bounding resource')
                window = windows[proof['id']]
                require(hashlib.sha256(window['payload']).hexdigest() == proof['payload_sha256'],
                        'parameter bounding resource changed')
                objects = resource_domains.window_domain(window['payload'])['objects']
                actual = [o['index'] for o in objects if o['index'] >= 2 and o['type'] == 1]
                require(actual == proof['choice_object_indices'], 'parameter choice objects drift')
                choices[proof['id']] = {i - 2 for i in actual}
            for context in parameter.get('context_domains', {}).values():
                domain = domains[context['domain_ref'].split('#')[1]]
                require(choices[context['resource_id']] == {v['value'] for v in domain['values']},
                        'submenu choices contradict parameter domain')
            if parameter.get('context_domains'):
                # The finite submenu domains can be checked against the actual draft
                # constraints, including the tool-dependent subset and null/no change.
                from jsonschema import Draft202012Validator
                validator = Draft202012Validator({
                    'type': 'object',
                    'properties': {key: p['schema'] for key, p in command['parameters'].items()},
                    'required': list(command['parameters']),
                    'allOf': command['parameter_constraints'],
                })
                for tool in command['parameters']['tool']['schema']['enum']:
                    context = parameter['context_domains'].get(tool)
                    permitted = choices[context['resource_id']] if context else set()
                    for value in [None, -1, 0, 1, 2, 3, 4, 5]:
                        require(validator.is_valid({'tool': tool, 'subtype': value}) ==
                                (value is None or value in permitted),
                                'draft subtype constraints contradict shipped submenu: ' + tool)


def check_registry(catalogue, program, helper=None, schema=None):
    helper = helper or source_model()
    source_functions = {f['name']: f for f in helper.FUNCTIONS}
    parameter_count = check_parameter_domains(catalogue, source_functions)
    check_parameter_resources(catalogue)
    all_constants = constants()
    stats = coverage(catalogue, program, all_constants)
    stats['shipped_menu_items'], stats['menu_separators'] = menu_coverage(catalogue)
    require(catalogue['schema'] == 'simant-command-catalogue-v1', 'catalogue schema')
    ids = [row['id'] for row in catalogue['commands']]
    require(len(ids) == len(set(ids)) and all(re.fullmatch(r'[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*', i)
                                           for i in ids), 'duplicate/invalid stable command id')
    pins = {p['function']: p for p in catalogue['logic_pins']}
    require(len(pins) == len(catalogue['logic_pins']), 'duplicate logic pin')
    for name, pin in pins.items():
        check_logic(pin, source_functions[name])
    for pin in catalogue['header_pins']:
        require(hashlib.sha256((ROOT / pin['path']).read_bytes()).hexdigest() == pin['sha256'],
                'cited header changed: ' + pin['path'])
    for citation in helper.walk_citations(catalogue):
        check_citation(citation)
        if citation.get('function'):
            require(citation['function'] in pins, 'unprotected cited logic: ' + citation['function'])
            fn = source_functions[citation['function']]
            require(fn['path'] == citation['path']
                    and fn['line'] <= citation['line'] < fn['line'] + fn['raw'].count('\n') + 1,
                    'citation outside claimed function')
    by_name, _, _, writes = graph_index(program)
    v1 = read('oracle/schema/commands-v1.json')
    v1_names = {r['properties']['command']['const']
                for r in v1['properties']['commands']['items']['oneOf']}
    all_handlers = {h['function'] for row in catalogue['commands'] for h in row['handlers']}
    for name in all_handlers:
        for edge in writes[by_name[name]['id']]:
            source_write_citations(edge, by_name[name], program)
    for site in read('evidence/semantic/execution-model/rng.json')['consumers']:
        if site['caller'] in all_handlers:
            check_citation(site['citation'])
    for row in catalogue['commands']:
        require(row['summary'] and row['availability']['rule'] and row['effects']['rule'],
                'missing command contract: ' + row['id'])
        require(row['timing']['admission'] in {'immediate', 'modal', 'deferred', 'next_step'},
                'unknown timing: ' + row['id'])
        handlers = {h['function'] for h in row['handlers']}
        require(handlers and handlers <= pins.keys(), 'unprotected handler')
        require(handlers == set(row['coverage']['functions']), 'handler/coverage mismatch')
        for handler in row['handlers']:
            require(handler['function_id'] == by_name[handler['function']]['id'], 'handler identity drift')
            fn = source_functions[handler['function']]
            require(handler['site_scope'] in {'whole_routine', 'selected_cases'}, 'unknown source-site scope')
            expected_ranges = ([{'start_line': fn['line'], 'end_line': fn['line'] + fn['raw'].count('\n')}]
                               if handler['site_scope'] == 'whole_routine' else
                               selected_case_ranges(fn, [r['selector'] for r in handler['source_ranges']]))
            require(handler['source_ranges'] == expected_ranges, 'incomplete source case/routine extent')
            for extent in handler['source_ranges']:
                require(fn['line'] <= extent['start_line'] <= extent['end_line']
                        <= fn['line'] + fn['raw'].count('\n'), 'source range escapes function')
                if 'selector' in extent:
                    anchor = (ROOT / fn['path']).read_text().splitlines()[extent['start_line'] - 1]
                    require('case ' + extent['selector'] + ':' in anchor, 'source case range drift')
        require('subsystem_effects' not in row, 'duplicate effects contract: ' + row['id'])
        require(row['feedback'].get('status') in {'established', 'none', 'unknown'},
                'missing feedback evidence status: ' + row['id'])
        require('The cited handler updates the relevant selection/window' not in row['feedback']['description'],
                'generic feedback boilerplate: ' + row['id'])
        if row['feedback']['status'] == 'unknown':
            require(row['unknowns'], 'unknown feedback needs an explicit open question')
        for field in ('availability', 'effects', 'timing', 'feedback'):
            require(row[field]['citations'], 'uncited contract ' + row['id'] + '.' + field)
        query = row['effects']['graph_query']
        require(query['kind'] == 'write' and set(query['functions']) == handlers, 'write query drift')
        require(row['random_draws']['registry'] == 'evidence/semantic/execution-model/rng.json'
                and set(row['random_draws']['functions']) == handlers, 'RNG query drift')
        for effect in row['effects']['checked_writes']:
            require(effect['function'] in handlers, 'write outside cited routines')
            edges = writes[by_name[effect['function']]['id']]
            require(any(e['target'] == effect['global'] for e in edges),
                    'write has no graph edge: ' + row['id'] + ':' + effect['global'])
            require(re.search(r'\b' + re.escape(effect['global']) + r'\b', effect['citation']['anchor']),
                    'write citation omits target')
        require(set(row['feedback']['ids']) <= all_constants.keys(), 'unknown feedback ID')
        require(set(row['commands_v1']) <= v1_names, 'unknown v1 command name')
        require(row['exercise']['status'] in {'none_identified', 'original_replay', 'original_probe'},
                'unknown exercise status')
        if row['exercise']['status'] != 'none_identified':
            require(row['exercise']['evidence'], 'exercise without receipt')
            scenario = row['exercise']['scenario']
            require(hashlib.sha256((ROOT / scenario['path']).read_bytes()).hexdigest()
                    == scenario['sha256'], 'replay scenario no longer matches receipt: ' + row['id'])
        for item in row['exercise']['evidence']:
            document = read(item['path'])
            for part in item['pointer'].strip('/').split('/'):
                document = document[int(part)] if isinstance(document, list) else document[part]
            require(document == item['value'], 'exercise receipt drift: ' + row['id'])
    require((schema if schema is not None else read('oracle/schema/commands-v3-draft.json'))
            == vocabulary_schema(catalogue), 'draft vocabulary is not the catalogue projection')
    stats.update(commands=len(ids), cited_parameters=parameter_count, complete_function_pins=len(pins))
    return stats


def in_ranges(line, handler):
    return any(r['start_line'] <= line <= r['end_line'] for r in handler['source_ranges'])


def source_write_citations(edge, function, program):
    """Check graph source locators against the named C object or one of its aliases.

    DOS-only operands and SaveRec indirection remain graph evidence, not a fabricated
    source assignment. The execution-model and storage registries explain those views.
    """
    path = ROOT / function['source']
    lines = path.read_text().splitlines()
    target = edge['target']
    names = {target.removeprefix(function['source'] + '::')}
    names.update(a for a, primary in program['data_aliases'].items() if primary == target)
    pattern = re.compile(r'\b(?:' + '|'.join(map(re.escape, names)) + r')\b')
    citations = []
    for line in edge['evidence'].get('source', []):
        require(0 < line <= len(lines) and pattern.search(lines[line - 1]),
                'write edge no longer names source object: ' + function['name'] + ':' + edge['target'])
        citations.append({'path': function['source'], 'line': line, 'anchor': lines[line - 1].strip()})
    return citations


def export_topic(program, catalogue=None):
    catalogue = catalogue or read('evidence/semantic/commands/catalogue.json')
    # Export validation is fail-closed and uses the graph just built by tools/export.py.
    stats = check_registry(catalogue, program)
    by_name, _, _, writes = graph_index(program)
    rng = read('evidence/semantic/execution-model/rng.json')
    import semantic
    consumers = defaultdict(list)
    for index, row in enumerate(rng['consumers']):
        callee = by_name.get(row['callee'], {})
        streams = callee.get('rng', {}).get('streams', {})
        primitive = (semantic.rng_draw.fullmatch(row['callee']) or
                     semantic.rng_draw.fullmatch('_' + row['callee']))
        if primitive:
            # Use the graph's own primitive split for runtime publics that have no
            # separate function record (e.g. rand inside a pinned library member).
            stream_names = ['S'] if row['callee'].startswith('S') else ['R']
        else:
            stream_names = [{'lfsr': 'S', 'crt': 'R'}[name] for name in streams]
        consumers[row['caller']].append({'registry_index': index, **row,
                                         'streams': stream_names,
                                         'site_kind': 'draw_or_draw_wrapper' if primitive else 'delegating_or_state_access'})
    routines = []
    by_routine = {}
    for name in sorted({h['function'] for c in catalogue['commands'] for h in c['handlers']}):
        fn = by_name[name]
        for site in consumers[name]:
            check_citation(site['citation'])
        routine = {'name': name, 'function_id': fn['id'],
                   'writes': writes[fn['id']],
                   'write_source_citations': [
                       {'global': e['target'], 'citations': source_write_citations(e, fn, program)}
                       for e in writes[fn['id']]],
                   'rng_sites': consumers[name],
                   'transitive_rng_witness': fn.get('rng'),
                   'callback_rng_witness': fn.get('callback_rng')}
        routines.append(routine)
        by_routine[name] = routine
    command_rows = deepcopy(catalogue['commands'])
    for command in command_rows:
        projected = []
        for handler in command['handlers']:
            routine = by_routine[handler['function']]
            source_writes, unlocated = [], []
            for edge in routine['writes']:
                sites = [line for line in edge['evidence'].get('source', []) if in_ranges(line, handler)]
                if sites:
                    source_writes.append({'global': edge['target'], 'source_lines': sites})
                elif not edge['evidence'].get('source'):
                    unlocated.append(edge)
            projected.append({'function': handler['function'], 'site_scope': handler['site_scope'],
                              'source_writes': source_writes,
                              'rng_site_indices': [site['registry_index'] for site in routine['rng_sites']
                                                   if in_ranges(site['citation']['line'], handler)],
                              'unattributed_non_source_writes': unlocated})
        command['source_site_projection'] = projected
    return {'schema': 'simant-semantic-export-commands-v1',
            'catalogue': 'evidence/semantic/commands/catalogue.json',
            'draft_vocabulary': 'oracle/schema/commands-v3-draft.json',
            'scope': catalogue['scope'], 'coverage': stats,
            'admission_defaults': catalogue['admission_defaults'],
            'commands': command_rows, 'not_a_command': catalogue['not_a_command'],
            'routine_evidence': routines, 'unknowns': catalogue['unknowns'],
            'evidence_scope': 'Routine write edges and RNG sites are shared-handler envelopes. '
                              'Consult each command contract for guards; no path-sensitive completeness '
                              'or executed draw counts are implied. Sites retain the canonical RNG registry indices.'}


def negative_controls(catalogue, program, helper):
    def rejected(call, label):
        try:
            call()
        except (ValueError, KeyError):
            return
        raise ValueError('negative control accepted: ' + label)
    source_functions = {f['name']: f for f in helper.FUNCTIONS}
    changed = deepcopy(catalogue)
    plane = next(c for c in changed['commands'] if c['id'] == 'player.exchange')['parameters']['plane']
    plane.pop('bounds')
    rejected(lambda: check_parameter_domains(changed, source_functions), 'parameter without bounds')
    changed = deepcopy(catalogue)
    plane = next(c for c in changed['commands'] if c['id'] == 'player.exchange')['parameters']['plane']
    plane['bounds']['citations'] = []
    rejected(lambda: check_parameter_domains(changed, source_functions), 'parameter without bounding citation')
    changed = deepcopy(catalogue)
    plane = next(c for c in changed['commands'] if c['id'] == 'player.exchange')['parameters']['plane']
    plane['schema']['enum'].remove('surface')
    plane['registry_mapping'].pop('surface')
    # The existing restriction excludes Yard only; it cannot justify dropping surface.
    rejected(lambda: check_parameter_domains(changed, source_functions), 'unexplained narrowed plane domain')
    plane.pop('restriction')
    rejected(lambda: check_parameter_domains(changed, source_functions), 'registry subset without restriction')
    changed = deepcopy(catalogue)
    next(c for c in changed['commands'] if c['id'] == 'view.scroll')['parameters']['dx']['schema']['maximum'] = 2
    rejected(lambda: check_parameter_domains(changed, source_functions), 'invented bound on unchecked input')
    changed = deepcopy(catalogue)
    next(c for c in changed['commands'] if c['id'] == 'experiment.select_tool')['parameters']['subtype']['schema']['maximum'] = 1
    rejected(lambda: check_parameter_resources(changed), 'missing scent subtype from draft')
    changed = deepcopy(catalogue)
    for row in changed['commands']:
        row['coverage']['constants'] = [n for n in row['coverage']['constants'] if n != 'MENU_CMD_NEW']
    rejected(lambda: coverage(changed, program), 'uncovered menu id')
    changed_constants = constants()
    changed_constants['MENU_CMD_FUTURE'] = {'path': 'include/events_ids.h'}
    rejected(lambda: coverage(catalogue, program, changed_constants), 'new menu id')
    changed = deepcopy(catalogue)
    for row in changed['commands']:
        row['coverage']['functions'] = [n for n in row['coverage']['functions'] if n != 'MysteryButton']
    rejected(lambda: coverage(changed, program), 'uncovered reachable function')
    citation = deepcopy(catalogue['commands'][0]['handlers'][0]['citation'])
    citation['line'] += 1
    rejected(lambda: check_citation(citation), 'stale citation')
    pin = next(p for p in catalogue['logic_pins'] if p['function'] == 'SetPause')
    function = deepcopy(next(f for f in helper.FUNCTIONS if f['name'] == 'SetPause'))
    function['raw'] = function['raw'].replace('GamePaused = value;', 'GamePaused = 0;')
    rejected(lambda: check_logic(pin, function), 'changed complete logic')
    changed = deepcopy(catalogue)
    effect = next(c for c in changed['commands'] if c['id'] == 'simulation.speed')['effects']['checked_writes'][0]
    effect['global'] = 'MeHealth'
    rejected(lambda: check_registry(changed, program, helper), 'wrong write edge')
    changed = deepcopy(catalogue)
    handler = next(c for c in changed['commands'] if c['id'] == 'cheat.black_eggs')['handlers'][0]
    handler['source_ranges'][0]['end_line'] -= 1
    rejected(lambda: check_registry(changed, program, helper), 'trimmed source case')
    schema = vocabulary_schema(catalogue)
    schema['properties']['commands']['items']['oneOf'].pop()
    rejected(lambda: check_registry(catalogue, program, helper, schema), 'missing vocabulary command')
    functions, _, _, writes = graph_index(program)
    history = functions['ToggleHistButton']
    edge = next(e for e in writes[history['id']] if e['target'].endswith('::shownGraphs'))
    source_write_citations(edge, history, program)
    rejected(lambda: source_write_citations(dict(edge, target='other.c::shownGraphs'), history, program),
             'static write in a different translation unit')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--negative-controls', action='store_true')
    args = parser.parse_args()
    import semantic
    program, _ = semantic.build(verify_fixups=False, file_objects=True)
    catalogue = read('evidence/semantic/commands/catalogue.json')
    helper = source_model()
    stats = check_registry(catalogue, program, helper)
    print('PASS:', '; '.join(f'{key}={value}' for key, value in stats.items()))
    if args.negative_controls:
        negative_controls(catalogue, program, helper)
        print('PASS: rejected missing bounds/citations, unexplained registry subsets, invented input limits, '
              'missing/new constants, missing function, stale citation, changed logic, wrong write, trimmed case and missing vocabulary')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, StopIteration, csrc.ParseError) as error:
        print('FAIL:', error, file=sys.stderr)
        raise SystemExit(1)
