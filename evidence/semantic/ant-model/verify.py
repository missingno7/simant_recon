"""Read-only anchor/coverage guard for the ant-model packet.

This verifies retained source claims, not DOS behavioural equivalence. Re-run
promote.py --verify-only on the supplied drafts for the historical byte proof.
No output is written except stdout. Uses only Python's standard library.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'tools'))
import csrc


def blank_comments(text):
    return re.sub(r'/\*.*?\*/|//[^\n]*',
                  lambda m: ''.join('\n' if c == '\n' else ' ' for c in m[0]), text, flags=re.S)


def functions(path):
    raw = path.read_text(encoding='utf-8')
    code = blank_comments(raw)
    pattern = r'(?m)^\w[\w \t*]*?\b(\w+)\s*\([^;{}]*\)\s*\{'
    for m in re.finditer(pattern, code):
        end = m.end()
        depth = 1
        # Braces in strings must not affect extent discovery.
        quoted = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'',
                        lambda q: ' ' * len(q[0]), code[m.end():])
        for ch in quoted:
            depth += (ch == '{') - (ch == '}')
            end += 1
            if depth == 0:
                break
        yield {'path': path.relative_to(ROOT).as_posix(), 'function': m[1],
               'start': m.start(), 'end': end, 'line': code[:m.start()].count('\n') + 1,
               'code': code[m.start():end], 'raw': raw[m.start():end]}


def aliases():
    result = {}
    for row in json.loads((ROOT/'src/program.json').read_text())['aliases']:
        if row['kind'] == 'data' and row['offset'] == 0:
            result[row['alias'].lstrip('_@')] = row['target'].lstrip('_@')
    return result


def xrefs(names):
    """Lexical access inventory including registered zero-offset aliases.

    write is a direct lvalue store; update is ++/--/compound assignment; address
    denotes a potential indirect access. A bare array pointer is also address.
    No claim to resolve arbitrary pointer aliasing is made here.
    """
    alt = aliases()
    targets = {n: n for n in names}
    targets.update({a: b for a, b in alt.items() if b in names})
    pat = re.compile(r'\b('+'|'.join(map(re.escape, sorted(targets, key=len, reverse=True)))+r')\b')
    out = {n: [] for n in names}
    for path in sorted((ROOT/'src').rglob('*.c')):
        for fun in functions(path):
            found = {}
            for hit in pat.finditer(fun['code']):
                name = targets[hit[0]]
                start = hit.start(); end = hit.end()
                code = fun['code']
                # Skip complete subscripts, including nested array expressions.
                while True:
                    while end < len(code) and code[end].isspace(): end += 1
                    if end >= len(code) or code[end] != '[': break
                    depth = 1; end += 1
                    while depth:
                        depth += (code[end] == '[') - (code[end] == ']'); end += 1
                before = code[:start].rstrip()
                tail = code[end:]
                if tail.startswith(('++', '--')) or before.endswith(('++','--')):
                    access = 'update'
                elif re.match(r'(?:<<|>>|[+*/%&|^-])=', tail):
                    access = 'update'
                elif re.match(r'=(?!=)', tail):
                    access = 'write'
                elif before.endswith('&') and not before.endswith('&&'):
                    access = 'address'
                elif end == hit.end() or code[hit.end():end].isspace():
                    # Most scalar rvalues are reads; pointers passed bare cannot
                    # be distinguished from scalars here. Flag all argument escapes.
                    access = 'read'
                    if re.fullmatch(r'[ABR]list[XYTMS]',name):
                        access = 'address'
                else:
                    access = 'read'
                line = fun['line'] + code[:start].count('\n')
                found.setdefault(name, {}).setdefault(access, set()).add(line)
            for name, acc in found.items():
                out[name].append({'path':fun['path'], 'function':fun['function'],
                                 'access':{k:sorted(v) for k,v in sorted(acc.items())}})
    return out


def anchor(path, text):
    lines = (ROOT/path).read_text().splitlines()
    matches = [i+1 for i,line in enumerate(lines) if text in line]
    if not matches:
        raise ValueError(f'missing anchor {path}: {text}')
    # Prefer the actual definition over a preceding forward declaration.
    fun=re.match(r'(?:void|int|long|unsigned long)\s+far\s+(\w+)\(',text)
    if fun:
        definitions=[f['line'] for f in functions(ROOT/path) if f['function']==fun[1]]
        matches=[n for n in matches if n in definitions] or matches
    return {'path':path, 'line':matches[0], 'text':text}


def save_records():
    path='src/ui/save_load.c'
    text=(ROOT/path).read_text()
    start=text.index('struct SaveRec far save_record_table[308] = {')
    result={}
    pattern=r'\{\s*(\d+),\s*(\d+),\s*\(void far \*\)&(\w+)\s*\}'
    # Record index is zero-based in the serialized stream including the header.
    for i, m in enumerate(re.finditer(pattern,text[start:])):
        result[m[3]]={'index':i, 'size':int(m[1]),'count':int(m[2]),
                      'bytes':int(m[1])*int(m[2]),'citation':anchor(path,m[0])}
    return result


def check_citations(obj):
    count=0
    if isinstance(obj,dict):
        if {'path','line','text'} <= obj.keys():
            path=ROOT/obj['path']
            assert path.is_file(), obj['path']
            lines=path.read_text().splitlines()
            assert obj['text'] in lines[obj['line']-1], obj
            count+=1
        for value in obj.values(): count+=check_citations(value)
    elif isinstance(obj,list):
        for value in obj: count+=check_citations(value)
    return count


def dispatch_values(code):
    """Resolve every case label, including the published literal ant constants."""
    header = ROOT / 'include/ant_ids.h'
    constants = dict(re.findall(r'^#define\s+(ANT_\w+)\s+(\S+)', header.read_text(), re.M))
    return [int(constants.get(value.strip(), value.strip()), 0)
            for value in re.findall(r'\bcase\s+([^:]+):', code)]


ANT_STORAGE = {f'{plane}list{field}' for plane in 'ABR' for field in 'MTS'}
ANT_STORAGE |= {'MeType', 'MeMode'}
MODE_STORAGE = {f'{plane}listM' for plane in 'ABR'} | {'MeMode'}
CASTE_STORAGE = {f'{plane}listT' for plane in 'ABR'} | {'MeType'}
LIST_COUNTS = {f'ListIndex{plane}' for plane in 'ABR'}


def unparen(node):
    while isinstance(node, csrc.Paren):
        node = node.x
    return node


def graph_sites(call_targets=()):
    """Scan parsed lvalues, pointer aliases, bulk copies and list-bound writes."""
    names = {name: {name} for name in ANT_STORAGE | LIST_COUNTS}
    names.update({alias: {name} for alias, name in aliases().items() if name in names})
    wanted = set(call_targets) | set(names)
    typedefs = set()
    for path in (ROOT / 'include').rglob('*.h'):
        typedefs.update(csrc.Source(path.read_text(encoding='latin1')).typedefs)
    for path in sorted((ROOT / 'src').rglob('*.c')):
        raw = path.read_text(encoding='latin1')
        if not wanted.intersection(re.findall(r'\b\w+\b', raw)):
            continue
        src = csrc.Source(raw)
        src.typedefs.update(typedefs)
        definitions = list(functions(path))
        # Aggregate initializers are transitions from the loaded image, before
        # any simulation or command runs.
        for match in re.finditer(r'(?m)^\w[^;\n]*?\b(\w+)\s*(?:\[[^\]\n]+\])?\s*=(?!=)\s*[^;]+;', blank_comments(raw)):
            if match[1] not in names or any(d['start'] <= match.start() < d['end'] for d in definitions):
                continue
            yield {'path': path.relative_to(ROOT).as_posix(), 'function': None,
                   'line': raw.count('\n', 0, match.start()) + 1, 'column': 1,
                   'kind': 'initializer', 'targets': sorted(names[match[1]]),
                   'expression': ' '.join(t.text for t in csrc.Source(match[0]).sig)}, None, None, raw
        for definition in definitions:
            if not wanted.intersection(re.findall(r'\b\w+\b', definition['code'])):
                continue
            fun = src.function(definition['function'])
            nodes = list(csrc.walk(fun.body))
            refs = dict(names)

            def storage(node):
                node = unparen(node)
                if isinstance(node, csrc.Id):
                    return refs.get(node.name, set())
                if isinstance(node, csrc.Index):
                    return storage(node.a)
                if isinstance(node, csrc.Unary) and node.op in ('*', '&'):
                    return storage(node.x)
                if isinstance(node, csrc.Cast):
                    return storage(node.x)
                if isinstance(node, csrc.Bin) and node.op in ('+', '-'):
                    return storage(node.l)
                if isinstance(node, csrc.Cond):
                    return storage(node.a) | storage(node.b)
                return set()

            def points_into_ant_state(node):
                node = unparen(node)
                if isinstance(node, csrc.Id):
                    if node.name in {'MeType', 'MeMode'} | LIST_COUNTS:
                        return set()
                    return storage(node)
                if isinstance(node, csrc.Unary) and node.op == '&':
                    return storage(node.x)
                if isinstance(node, csrc.Cast):
                    return points_into_ant_state(node.x)
                if isinstance(node, csrc.Bin) and node.op in ('+', '-'):
                    return points_into_ant_state(node.l) | points_into_ant_state(node.r)
                if isinstance(node, csrc.Cond):
                    return points_into_ant_state(node.a) | points_into_ant_state(node.b)
                return set()

            pointers = {name for type_text, name in fun.params if '*' in type_text}
            declarations = [decl for node in nodes if isinstance(node, csrc.Decl)
                            for decl in node.decls if decl.is_pointer]
            pointers.update(decl.name for decl in declarations)
            bindings = [(decl.name, decl.init) for decl in declarations if decl.init]
            bindings.extend((node.l.name, node.r) for node in nodes
                            if isinstance(node, csrc.Assign) and node.op == '='
                            and isinstance(node.l, csrc.Id) and node.l.name in pointers)
            changed = True
            while changed:
                changed = False
                for name, value in bindings:
                    targets = points_into_ant_state(value)
                    if targets - refs.get(name, set()):
                        refs[name] = refs.get(name, set()) | targets
                        changed = True

            def site(node, kind, targets):
                line = raw.count('\n', 0, node.s) + 1
                return {'path': definition['path'], 'function': fun.name, 'line': line,
                        'column': node.s - raw.rfind('\n', 0, node.s),
                        'kind': kind, 'targets': sorted(targets),
                        'expression': ' '.join(t.text for t in csrc.Source(raw[node.s:node.e]).sig)}

            for node in nodes:
                if isinstance(node, csrc.Assign):
                    lhs = unparen(node.l)
                elif isinstance(node, (csrc.Unary, csrc.Post)) and node.op in ('++', '--'):
                    lhs = unparen(node.x)
                else:
                    lhs = None
                targets = storage(lhs)
                if targets and (not isinstance(lhs, csrc.Id) or lhs.name not in pointers):
                    yield site(node, 'store', targets), fun, node, raw
                if isinstance(node, csrc.Call) and isinstance(node.f, csrc.Id):
                    callee = node.f.name
                    if callee == 'BlockMove' and len(node.args) == 3:
                        targets = storage(node.args[1])
                        if targets:
                            yield site(node, 'bulk_copy', targets), fun, node, raw
                    else:
                        for arg in node.args:
                            assert not points_into_ant_state(arg), (
                                'unreviewed ant state pointer escape', definition['path'], fun.name,
                                raw[arg.s:arg.e])
                    if callee in call_targets:
                        yield site(node, 'call', {callee}), fun, node, raw
                if isinstance(node, csrc.Asm):
                    assert not wanted.intersection(re.findall(r'\b\w+\b', raw[node.s:node.e])), (
                        'ant state referenced by inline assembly', definition['path'], fun.name)


def check_global_graph(graph, modes, castes):
    def key(site):
        return (site['path'], site['function'], site['line'], site['column'], site['kind'],
                tuple(site['targets']), site['expression'])

    assert {row['mode'] for row in graph['modes']} == modes
    assert {row['caste'] for row in graph['castes']} == castes
    actual, calls = set(), set()
    mode_actual, caste_actual = set(), set()
    writer_functions = set()
    initializer_sites = 0
    bodies = {}
    for site, function, _, raw in graph_sites(graph['transfer_helpers']):
        census = calls if site['kind'] == 'call' else actual
        census.add(key(site))
        if site['kind'] != 'call':
            if site['function']:
                writer_functions.add(site['function'])
            else:
                initializer_sites += 1
            targets = set(site['targets'])
            if targets & MODE_STORAGE:
                mode_actual.add(key(site))
            if targets & CASTE_STORAGE:
                caste_actual.add(key(site))
        if function and function.name not in bodies:
            bodies[function.name] = graph_body_hash(function, raw)
    assert bodies == graph['reviewed_body_tokens'], 'ant control flow or operands changed'
    registered = [key(row['site']) for row in graph['transitions']]
    assert len(registered) == len(set(registered)), 'duplicate ant transitions'
    assert actual == set(registered), (
        'ant transition coverage drift', sorted(actual - set(registered)),
        sorted(set(registered) - actual))
    registered_modes = {key(row['site']) for row in graph['transitions']
                        if set(row['site']['targets']) & MODE_STORAGE}
    registered_castes = {key(row['site']) for row in graph['transitions']
                         if set(row['site']['targets']) & CASTE_STORAGE}
    assert mode_actual == registered_modes, (
        'mode assignment coverage drift', sorted(mode_actual - registered_modes),
        sorted(registered_modes - mode_actual))
    assert caste_actual == registered_castes, (
        'caste/packed-type assignment coverage drift', sorted(caste_actual - registered_castes),
        sorted(registered_castes - caste_actual))
    unrooted = sorted(writer_functions - set(graph['entry_paths']))
    recorded_unrooted = sorted(row['function'] for row in graph['writer_reachability']['unrooted'])
    assert unrooted == recorded_unrooted, ('unrooted writer census drift', unrooted, recorded_unrooted)
    records = save_records()
    expected = {name: records[name]['index'] for name in sorted(ANT_STORAGE | LIST_COUNTS)
                if name in records}
    assert graph['load_transition']['save_records'] == expected, 'ant load coverage drift'
    assert calls == {key(row['site']) for row in graph['transfer_calls']}, 'ant transfer call drift'
    return len(actual), len(calls), len(mode_actual), len(caste_actual), len(unrooted)


_MACROS = None


def spelled_value(text):
    """A token's value independent of spelling: include/*_ids.h constants expanded and
    integer literals normalized, so naming a literal does not count as a logic change."""
    global _MACROS
    if _MACROS is None:
        _MACROS = {}
        for header in sorted((ROOT / 'include').glob('*_ids.h')):
            _MACROS.update(re.findall(r'^#define\s+(\w+)\s+([^/\s]+)', header.read_text(), re.M))
    for _ in range(4):
        text = _MACROS.get(text, text)
    value = text[1:-1] if text.startswith('(') and text.endswith(')') else text
    sign = ''
    if value.startswith('-'):
        sign, value = '- ', value[1:]          # tokenizes like the literal spelling '-' '1'
    try:
        return sign + str(int(value.rstrip('uUlL'), 0))
    except ValueError:
        return text


def graph_body_hash(function, raw):
    tokens = csrc.Source(raw[function.s:function.e]).sig
    return hashlib.sha256(' '.join(spelled_value(t.text) for t in tokens).encode()).hexdigest()


def check_target_bytes():
    """Source guards and their finite domains. No simulation or trajectory assumptions."""
    def body(file, name):
        return next(f['code'] for f in functions(ROOT / 'src' / file) if f['function'] == name)

    admission = body('ui/yellow_commands.c', 'processEdit')
    move = body('simulation/yellow_ant.c', 'DoAntMoveY')
    get = body('simulation/life_tiles.c', 'GetAntIndex')
    markers = body('simulation/life_tiles.c', 'IsYellowAnt')
    assert 'if (value != 0xff && value != 0xfe) return 0;' in markers
    assert '(life & 0x7f) >= 8 && !IsYellowAnt(life)' in admission
    assert '((MeTargLife ^ tattr) & 0xf0) != 0' in move
    # Check that GetAntIndex does not reject zero T or filter slots by mode.
    assert re.findall(r'if\s*\(([^()]*)\)', get) == [
        'list <= 1', 'index < 0 || index >= ListIndexA', 'list == 2',
        'index < 0 || index >= ListIndexB', 'index < 0 || index >= ListIndexR']
    assert re.findall(r'\*attribute = (\w+)\[index\];', get) == ['AlistT', 'BlistT', 'RlistT']
    eligible = [t for t in range(256) if t & 0x7f >= 8 and t not in (0xff, 0xfe)]
    accepted = {old: {new for new in range(256) if (old ^ new) & 0xf0 == 0}
                for old in eligible}
    assert len(accepted) == 238 and all(len(row) == 16 for row in accepted.values())
    assert [old for old, row in accepted.items() if 0 in row] == list(range(8, 16))
    assert accepted[0x88] == set(range(0x80, 0x90))
    assert accepted[0x10] == set(range(0x10, 0x20))

    def ordered(code, *sites):
        pos = 0
        for site in sites:
            pos = code.index(site, pos) + len(site)

    find = body('simulation/life_tiles.c', 'FindAntIndex')
    ordered(find, 'i = count - 1; i >= 0; i--', 'lifeArr[i] == matchLife',
            'columnArr[i] == matchColumn', 'attrArr[i] == attribute', 'break;', 'return i;')
    ordered(admission, 'MeTargIndex = FindAntIndex(MapPlane, x, y, life)) < 0', 'return;',
            'MeCmd = ((MeColor ^ life) & 0x80) ? 3 : 4;', 'MeTargLife = life;', 'MeMoveMe = 1;')
    ordered(move, 'MeMoveMe == 0', 'MeCmd >= 3', 'GetAntIndex(MeTargLifePlane, MeTargIndex',
            '((MeTargLife ^ tattr) & 0xf0) != 0', 'result = -2;', 'goto done;',
            'MePlane == MeTargLifePlane', 'dx <= 1', 'dy <= 1', 'goto moved;',
            'MeTargLifeX = tx;', 'MeTargLifeY = ty;', 'if (result == -2)',
            'YellowFight(MeTargLifePlane, MeTargIndex);', 'MeCmd == 4',
            'd = GetDir(tx, ty, MeLocX, MeLocY) - 1;',
            'd >= 0 && (tattr & 0x70) != 0x60',
            'tattr = (tattr & ANT_TYPE_WITHOUT_DIRECTION_MASK) | d;',
            'SetAntIndex(MePlane, MeTargIndex, tx, ty, tattr, tstate, tdir);',
            'SetLife(MePlane, tx, ty, tattr);', '}', 'EatMyFood(1);')
    fight = body('simulation/yellow_ant.c', 'YellowFight')
    ordered(fight, 'pl[index] = 0;', 'MeCmd == 3', 'MePlane == MeTargLifePlane',
            'MeTargIndex == index', 'ResetYellowVars(')
    assert not re.search(r'\bMeTargLife\b', fight)

    spider = body('simulation/spider.c', 'MoveSpider')
    assert 'ListIndexA' not in spider
    ordered(spider, 'case SPIDER_STATE_PURSUE:', 'Starg >= 0',
            'if ((AlistT[Starg] ^ StargLife) & SPIDER_PREY_IDENTITY_MASK)',
            'Starg = SPIDER_TARGET_NONE;', 'MePlane > 1', 'd > 64 && MeMode != 1',
            'd < 2', 'goto eat;', 'case SPIDER_STATE_FEED:', 'eat:',
            'Starg != SPIDER_TARGET_NONE', 'Starg >= 0',
            'if (!(((unsigned char)StargLife ^ AlistT[Starg]) & SPIDER_PREY_IDENTITY_MASK))',
            'LifeA[AlistX[Starg]][AlistY[Starg]] = 0;', 'AlistT[Starg] = 0;',
            'YellowDeath(1);', 'Starg = SPIDER_TARGET_NONE;', 'EatCnt =')
    mask = int(spelled_value('SPIDER_PREY_IDENTITY_MASK'))
    assert mask == 0xf0
    assert [t for t in range(1, 256) if not t & mask] == list(range(1, 16))

    # Stable pack of [hole, selected, successor]. Without the successor
    # the excluded copy at 1 remains readable to the spider only.
    pack = body('simulation/ant_lists.c', 'CompactListA')
    ordered(pack, 'if (AlistT[i])', 'j = shift + i;', 'AlistT[j] = AlistT[i];',
            'shift--;', 'ListIndexA += shift;')
    assert pack.count('AlistT[') == 3
    for successor in range(256):
        slots = [0, 0x12, successor]
        live = list(filter(bool, slots))
        slots[:len(live)] = live
        assert slots[0] == 0x12
        player = 1 < len(live) and slots[1] in accepted[0x12]
        prey = not ((slots[1] ^ 0x12) & mask)
        assert player == (0x10 <= successor <= 0x1f)
        assert prey == (player or successor == 0)

    # Adjacent carrier from references.feed. Verify both clearing paths
    # leave the source slot in bounds with coordinates and scratch intact.
    exchange = body('simulation/life_tiles.c', 'DoLifeExchange')
    listed = exchange[exchange.index('index = FindAntIndex'):]
    assert 'ResetYellowVars' not in listed
    ordered(listed, 'egg = MeEggCarried;', 'newLife = (u << 3) | MeDir | (life & 0x80);',
            't = (MeType == 0x60) ? 9 : 0;', 'SetAntIndex(plane, index, 0, 0, 0, 0, 0);',
            'AddAntToList(MePlane, MeLocX, MeLocY, newLife, t, egg)')
    nest = body('simulation/black_nest.c', 'DoNestAntB')
    ordered(nest, 'SRand256() == 0 && t != 9 && SRand32() > HealthB',
            'BlistT[Tindex] = 0;', 'LifeB[x][y] = 0;', 'return;', 'case ANT_MODE_RANDOM:',
            'DoRandB(x, y, attr, caste);')
    ordered(body('simulation/black_nest.c', 'DoRandB'), 'CheckNestFightB(x, y, attr)',
            'TryMoveDirB(x, y, attr & ANT_DIRECTION_MASK)')
    ordered(body('simulation/black_nest.c', 'TryMoveDirB'), 'if (dy < 1)', 'return GetOutB(x);')
    exit_b = body('simulation/black_nest.c', 'GetOutB')
    ordered(exit_b, 'MapB[x][0] == 0x18', 'BlistT[Tindex] = 0;', 'ExitHole(',
            'LifeB[x][1] = 0;', 'return 1;', 'BlistT[Tindex] = raw;')
    for code in (nest[:nest.index('switch (t)')], exit_b[:exit_b.index('return 1;')]):
        assert not re.search(r'ListIndexB|Blist[XYMS]\[Tindex\]\s*=(?!=)', code)
    # The two starvation draws are correlated. Enumerate the attainable
    # second rolls given a first zero, including the nonzero seed witness.
    rng = (ROOT / 'src/simulation/random.c').read_text()
    ordered(rng, '#define SRAND_MASK', 'shl ax, 1', 'jnc label', 'xor ax, 1bf5h',
            'and ax, mask', 'SRAND_MASK(SRand32, d32, 1fh)', 'SRAND_MASK(SRand256, d256, 0ffh)')

    def step(s):
        return ((s << 1) & 0xffff) ^ (0x1bf5 if s & 0x8000 else 0)

    assert {step(s) & 31 for s in range(0, 65536, 256)} == {0, 21}
    assert step(0x4000) == 0x8000 and step(0x8000) == 0x1bf5
    facing = int(spelled_value('ANT_TYPE_WITHOUT_DIRECTION_MASK'))
    assert facing == 0xf8
    ordered(body('simulation/food_water_counts.c', 'GetDir'), 'if (dx > 0)',
            'if (dy == 0)', 'return 3;')
    # East-facing rewrite distinguishes an absent carrier, a substituted
    # egg and a still-loaded worker. Only the last retains bit 3.
    assert [(t & facing) | (3 - 1) for t in (0, 7, 8) if t in accepted[8]] == [2, 2, 10]
    ordered(body('simulation/surface_ants.c', 'DoAntSim'), 'DoSmells();', 'DoAntLions();',
            'MoveSpider();', 'DoAntSimA();', 'DoAntSimB();', 'DoAntSimR();',
            'DoAntSimY();', 'TallyModePop();', 'DoAntMoveY();')


def check_producers(states):
    """Prove the bounded M image from the reviewed stores, arguments and DOS tables.

    Copies do not enlarge the image. SaveRec and out-of-bounds aliases are
    separate inputs. No assumptions about independent RNG draws are needed.
    """
    graph = states['global_graph']
    machine = next(m for m in states['machines'] if m['name'] == 'raw-mode-dispatch')
    contract = machine['producer_contract']
    tables = graph['selection_tables']
    selection = contract['mode_selection']
    sim = ROOT / 'src/simulation'

    def array(name, file='tables'):
        source = blank_comments((sim / (file + '.c')).read_text())
        data = re.search(r'\b' + name + r'(?:\[\d+\])+\s*=\s*\{([^}]+)\}', source)
        return [int(v, 0) for v in data[1].split(',') if v.strip()]

    strategy = {f['function']: f['code'] for f in functions(sim / 'strategy.c')}
    for name in ('GstrB', 'GstrR'):
        rows = re.findall(r'return\s+(\w+);', strategy[name])
        assert {int(spelled_value(row)) for row in rows} == set(range(6))
    for colony in 'BR':
        returns = re.findall(r'return\s+([^;]+);', strategy['GetNewMode' + colony])
        assert returns == [f'ModeTabWB[StrategicMode{colony}][SRand8()]',
                           f'ModeTabSB[StrategicMode{colony}][SRand8()]',
                           'CasteModeTabB[caste]'] + (
                               ['ModeMe', 'CasteModeTabB[caste]'] if colony == 'B' else [])
    assert 'for (i = 0; i < 3; i++)' in strategy['SetModeProd'].split('best = 0;')[1]
    manual = array('ModeTabB')
    words = [lo + 256 * hi for lo, hi in zip(manual[::2], manual[1::2])]
    assert words[:3] == selection['manual_black'] == tables['ModeTabB_int_view_first_three']
    assert words[4] == 12 and 12 not in words[:3]
    selected = set(words[:3])
    for key, name in [('worker', 'ModeTabWB'), ('soldier', 'ModeTabSB')]:
        values = array(name)
        assert len(values) == 48 and values == sum(tables[name], [])
        assert sorted(set(values)) == selection[key]
        selected.update(values)
    fixed = array('CasteModeTabB')
    fight = array('nestFightMode', 'red_nest')
    assert fixed == tables['CasteModeTabB'] and fight == tables['nestFightMode_R_resident_winner']
    selected.update(fixed + fight)
    assert array('CasteTabB') == [x for c in tables['CasteTabB_int_view'] for x in (c, 0)]
    assert set(array('CasteTabC')) == set(tables['CasteTabB_int_view']) == {2, 4, 6, 8}
    carry = array('IsCarryCaste')
    assert carry[1::2] == [0] * 16
    assert [i for i, flag in enumerate(carry[::2]) if flag] == [1, 3, 5, 7, 9]
    assert array('UnCarryCaste') == tables['UnCarryCaste']

    literals = {plane: set() for plane in 'ABR'}
    for row in graph['transitions']:
        site = row['site']
        if not (set(site['targets']) & (MODE_STORAGE - {'MeMode'})):
            continue
        if site['kind'] in ('initializer', 'bulk_copy'):
            continue
        name = site['function']
        plane = site['targets'][0][0]
        rhs = site['expression'].split(' = ')[1].replace(' ', '')
        value = spelled_value(rhs)
        if value.isdigit():
            literals[plane].add(int(value))
        elif rhs.startswith(('GetNewMode(', 'GetNewModeB(', 'GetNewModeR(', 'nestFightMode[')):
            continue
        elif rhs == 'mode':
            assert name in ('ExitHole', 'AddAntToAList', 'AddAntToBList', 'AddAntToRList',
                            'ForceModeA', 'ForceModeB')
        else:
            assert (name, rhs) in [('CompactList' + plane, plane + 'listM[i]'),
                                   ('SetAntIndex', '(unsignedchar)state'), ('ClrArrays', 'v')], site
    assert {k: sorted(v) for k, v in literals.items()} == contract['literal_mode_stores']
    # All append/set helpers take M as the penultimate argument. Check
    # nonliteral arguments as well, including the forwarded wrapper argument.
    forwarded = {'AddAntToList': 'a', 'DoLifeExchange': 't', 'DoAntMoveY': 'tstate',
                 'AddBlackAnts': 'kind', 'AddRedAnts': 'kind', 'GoInNest': 'AlistM[index]',
                 'GetOutB': 'BlistM[Tindex]', 'GetOutR': 'RlistM[Tindex]',
                 'LeaveNestB': 'BlistM[Tindex]'}
    supplied = set()
    for row in graph['transfer_calls']:
        site = row['site']
        if site['targets'][0] in ('AddAntToList', 'AddAntToAList', 'AddAntToBList',
                                  'AddAntToRList', 'SetAntIndex', 'ExitHole'):
            if site['targets'][0].startswith('AddAntTo'):
                assert row['output'], site
            mode = site['expression'].replace(' ', '').rsplit(',', 2)[1]
            if mode.isdigit():
                supplied.add(int(mode))
            else:
                assert forwarded[site['function']] == mode, site
    assert supplied == {0, 2, 3, 7, 8, 9}
    # Reviewed t = 0/9 and kind = 2/4, covered by the body hashes above.
    origins = selected.union(supplied, {0, 9, 2, 4}, *literals.values())
    assert sorted(origins) == contract['ordinary_modes']
    assert set(range(20)) - origins == {12, 18} and max(origins) < 20

    # Finite byte transforms, conditional on the guarded paths in the contract.
    def caste(t):
        return (t & 0x78) >> 3

    flood = contract['flood']
    assert flood['mode'] == int(spelled_value('ANT_MODE_DROWN')) == 17
    assert [c for c in range(16) if int(spelled_value('ANT_CASTE_EGG')) < c
            < int(spelled_value('ANT_CASTE_QUEEN_HEAD'))] == flood['castes']
    assert [t for t in range(256) if t and caste(t) in flood['castes']] == (
        list(range(8, 96)) + list(range(136, 224)))
    ranges = contract['carrier']['moves_from_120_inclusive']
    assert set(ranges) == {'10', '11', '15'}
    combat = array('combatLevel', 'surface_ants')
    for key, (first, last) in ranges.items():
        c = int(key)
        assert [n for n in range(121) if caste(120 - n) == c] == list(range(first, last + 1))
        assert fixed[c] == fight[c] == combat[c] == 0
    assert caste(0xfd) == 15 and (0xfd & 0x80)
    assert {caste(t) for t in range(8, 0x68)} & {10, 11, 15} == {10, 11}
    # Check that the exchange's misleadingly named 'direction' output is S,
    # and that a valid list slot alone cannot satisfy the Life lookup.
    life = {f['function']: f['code'] for f in functions(sim / 'life_tiles.c')}
    assert re.findall(r'\*direction = (\w+)\[index\];', life['GetAntIndex']) == [
        'AlistS', 'BlistS', 'RlistS']
    assert life['DoLifeExchange'].count('MeEggCarried = direction;') == 2
    assert 'life = GetLife(plane, x, y);' in life['DoLifeExchange']
    assert 'AddAntToList(plane, nx, ny, MeEggCarried, 8, 0)' in life['DropMyEgg']
    # LifeR, then X and Y, each including the extra slot. Check both
    # special-command witnesses for slot zero independently of replay.
    maps = blank_comments((sim / 'maps_lists.c').read_text())
    layout = re.findall(r'unsigned char far (\w+)((?:\[\d+\])+)', maps)
    start = layout.index(('LifeR', '[64][64]'))
    assert layout[start + 1:start + 5] == [('Alist' + f, '[1001]') for f in 'XYMT']
    assert 64 * 95 + 18 == 64 * 64 + 2 * 1001
    assert contract['special']['surface_modes'] == [0xe0 + 2, 0xe8 + 2]


def main():
    fields=json.loads((HERE/'fields.json').read_text())
    states=json.loads((HERE/'state-machines.json').read_text())
    count=check_citations(fields)+check_citations(states)
    check_target_bytes()
    globals_=[r for r in fields['records'] if r['kind']=='global']
    owned=['ant_counts_timer','ant_locations','caste_counts','caste_histogram','list_counts','mode_counts',
           'player_colony','dead_ant_positions','swarm_buffers','yellow_movement','transfer_flag']
    named={r['name'] for r in globals_}
    for stem in owned:
        code=blank_comments((ROOT/f'src/simulation/state/{stem}.c').read_text())
        definitions=set(re.findall(r'(?m)^\w[\w \t*]*\bfar\s+(\w+)\s*(?:\[|;)',code))
        assert definitions <= named, 'owned storage omitted: '+str(definitions-named)
    actual=xrefs({r['name'] for r in globals_} | {'Starg', 'StargLife', 'RedInitOn'})
    saves=save_records()
    assert 'Tindex' not in saves
    for name in ('Starg', 'StargLife'):
        assert saves[name]['bytes'] == 2
        assert {u['function'] for u in actual[name] if 'read' in u['access']} == {'MoveSpider'}
    assert {u['function'] for u in actual['RedInitOn']} == {'MakeRedInitiator'}
    for row in globals_:
        assert row['references']==actual[row['name']], 'reference coverage drift: '+row['name']
        assert row['save_record']==saves.get(row['name']), 'SaveRec drift: '+row['name']
        expected_views=[a for a in json.loads((ROOT/'src/program.json').read_text())['aliases']
                        if a['kind']=='data' and a['offset'] and a['alias'].lstrip('_@')==row['name']]
        assert row['interior_views']==expected_views, 'interior storage view drift: '+row['name']
    # Review pins mark the sources as they were when the facts were reviewed. A later
    # source change (rename, move, comment) is reported, not failed: citations, coverage,
    # SaveRec and dispatch checks above and below catch semantic drift
    # (tools/citations.py re-points moved citations).
    changed=[a['path'] for a in fields['source_pins']
             if not (ROOT/a['path']).is_file()
             or hashlib.sha256((ROOT/a['path']).read_bytes()).hexdigest()!=a['sha256']]
    if changed:
        print(f'NOTE: {len(changed)} reviewed sources changed since review: '+', '.join(changed))
    # Every current dispatch case must have its own enum record, including
    # numeric values deliberately left unnamed.
    modes={r['value'] for r in fields['records'] if r.get('domain')=='ant_mode'}
    castes={r['value'] for r in fields['records'] if r.get('domain')=='ant_caste'}
    writes, calls, mode_writes, caste_writes, unrooted = check_global_graph(
        states['global_graph'], modes, castes)
    check_producers(states)
    for file, function in [('surface_ants','DoAntSimA'),('black_nest','DoNestAntB'),('red_nest','DoNestAntR')]:
        fun=next(f for f in functions(ROOT/f'src/simulation/{file}.c') if f['function']==function)
        for value in dispatch_values(fun['code']):
            assert value in modes, (function,value)
    if '--original' in sys.argv:
        lock=json.loads((ROOT/'layout/oracle.lock.json').read_text())['inputs']['SIMANT.EXE']
        assert fields['oracle_sha256']==lock['sha256']
        assert hashlib.sha256((ROOT/'assets/SIMANT.EXE').read_bytes()).hexdigest()==lock['sha256']
        for observation in fields['original_observations']:
            run=subprocess.run([sys.executable,'tools/context.py',observation['function']],
                               cwd=ROOT,check=True,capture_output=True,text=True)
            lines={' '.join(line.split()) for line in run.stdout.splitlines()}
            assert all(line in lines for line in observation['instructions']), observation['function']
        print(f'PASS: {len(fields["original_observations"])} regenerated original-instruction checks against locked SIMANT.EXE.')
    print(f'PASS: {len(fields["records"])} records, {len(globals_)} globals, {count} citation anchors; '
          f'{len(states["machines"])} state machines. No tracked files written.')
    print(f'PASS: {writes} ant state write sites ({mode_writes} mode, {caste_writes} packed-caste sites), '
          f'{calls} transfer call sites, {unrooted} source writers without a static entry path, '
          'and ant SaveRec coverage.')


if __name__=='__main__':
    main()
