"""Check world-model citations, direct-use census, save membership and draft tokens.

Run from any directory. No tracked output is written. This is an evidence-integrity
check, not a byte-match or a whole-game behavioural-equivalence claim. The separate
promote --verify-only receipts are the historical compiler check.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
from itertools import combinations
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT))
import csrc
from evidence.semantic.unknowns.cases import check_registry


def uncomment(s):
    # Keep offsets and newlines, including comments inside a function.
    return re.sub(r'/\*.*?\*/|//[^\n]*',
                  lambda m: ''.join('\n' if c == '\n' else ' ' for c in m[0]), s,
                  flags=re.S)


def functions(s):
    """Canonical C definitions, including the single K&R byte argument here."""
    clean = uncomment(s)
    pattern = r'(?m)^(?!extern\b)[\w *]+\bfar\s+(\w+)\s*\([^;{}]*\)\s*(?:unsigned char \w+;\s*)?\{'
    result = []
    for m in re.finditer(pattern, clean):
        start = m.start()
        pos = m.end()
        depth = 1
        # Braces in quoted strings must not affect extent detection.
        token = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[{}]')
        for t in token.finditer(clean, pos):
            if t[0] == '{': depth += 1
            if t[0] == '}': depth -= 1
            if depth == 0:
                result.append((m[1], start, t.end(), m.end()))
                break
        else:
            raise AssertionError('unclosed function ' + m[1])
    return result


def census(names):
    """Direct C reads/stores and address escapes, with spelling aliases resolved.

    This deliberately does not pretend to infer transitive pointer effects. Those
    are recorded in indirect_effects. Declarations and save metadata are excluded.
    """
    aliases = {n: n for n in names}
    program = json.loads((ROOT / 'src/program.json').read_text())
    for a in program['aliases']:
        target = a['target'].lstrip('_@')
        if target in names and a['offset'] == 0:
            aliases[a['alias'].lstrip('_@')] = target
    rx = re.compile(r'\b(' + '|'.join(map(re.escape, sorted(aliases))) + r')\b')
    uses = {n: [] for n in names}
    for path in sorted((ROOT / 'src').rglob('*.c')):
        s = path.read_text(encoding='latin1')
        clean = uncomment(s)
        for fn, start, end, body in functions(s):
            for m in rx.finditer(clean, body, end):
                at = m.end()
                while True:
                    while at < end and clean[at].isspace(): at += 1
                    if clean[at:at+1] != '[': break
                    depth = 1
                    at += 1
                    while depth:
                        if clean[at] == '[': depth += 1
                        if clean[at] == ']': depth -= 1
                        at += 1
                tail = clean[at:at+4]
                before = clean[max(body, m.start()-4):m.start()].rstrip()
                if before.endswith('&') and not before.endswith('&&'): role = 'address_escape'
                elif tail.startswith(('++', '--', '+=', '-=', '|=', '&=', '^=', '>>=', '<<=')) or before.endswith(('++', '--')): role = 'read_write'
                elif re.match(r'=(?!=)', tail): role = 'write'
                else: role = 'read'
                uses[aliases[m[1]]].append({
                    'path': path.relative_to(ROOT).as_posix(), 'function': fn,
                    'line': s.count('\n', 0, m.start()) + 1,
                    'spelling': m[1], 'role': role,
                    'anchor': s.splitlines()[s.count('\n', 0, m.start())].strip()})
    return uses


def saves():
    s = (ROOT / 'src/ui/save_load.c').read_text()
    s = s[s.index('struct SaveRec far save_record_table[308] = {'):]
    result = {}
    offset = 0
    for i, m in enumerate(re.finditer(r'\{\s*(\d+),\s*(\d+),\s*\(void far \*\)([^}]+)\}', s)):
        size, count = int(m[1]), int(m[2])
        target = m[3].strip().removeprefix('&')
        result[target] = {'index_zero_based': i, 'element_bytes': size,
                        'count': count, 'bytes': size * count,
                        'file_offset': offset}
        offset += size * count
    assert len(result) == 307, len(result)
    return result


def check_citation(c):
    p = ROOT / c['path']
    assert p.is_file(), c
    s = p.read_text(encoding='latin1')
    if 'function' in c:
        found = [s[a:b] for n,a,b,_ in functions(s) if n == c['function']]
        assert len(found) == 1, c
        s = found[0]
    for anchor in c.get('anchors', []):
        assert anchor in s, ('missing anchor', c, anchor)
    if 'sha256' in c:
        assert hashlib.sha256(p.read_bytes()).hexdigest() == c['sha256'], c
    if 'normalized_tokens_sha256' in c:
        assert normalized_sha(s) == c['normalized_tokens_sha256'], ('cited logic changed', c)


def normalized_sha(s):
    """Allow comments, hex/decimal spellings and our literal-only macro names.

    No C expression is folded or masked. A changed operator/branch/literal/type
    fails, even when the cited symbol and a few anchor strings still exist.
    """
    constants = {}
    for family in ('ant','world','yard','game','events'):
        header = ROOT / ('include/'+family+'_ids.h')
        if header.exists():
            constants.update(re.findall(r'^#define\s+(\w+)\s+(-?(?:0[xX][0-9a-fA-F]+|\d+))\s*$',
                                        header.read_text(), re.M))
    tokens = []
    for t in csrc.tokenize(s):
        if t.kind in ('ws','nl','cmt'): continue
        expanded = csrc.tokenize(constants[t.text]) if t.kind == 'id' and t.text in constants else [t]
        for token in expanded:
            if token.kind in ('ws','nl','cmt'): continue
            value = token.text
            if token.kind == 'num':
                try: value = str(int(value,0))
                except ValueError: pass
            tokens.append(value)
    return hashlib.sha256(' '.join(tokens).encode('utf-8')).hexdigest()


def house_dispatch():
    """Extract selector-to-ordered-effects from the original canonical switch."""
    source = (ROOT / 'src/simulation/map_patches.c').read_text(encoding='latin1')
    fn = csrc.Source(source).function('MakeHousePatch')
    switches = [n for n in csrc.walk(fn.body) if isinstance(n,csrc.Switch)]
    assert len(switches)==1
    cases = {}
    labels, effects = [], []
    for node in switches[0].body.items:
        if isinstance(node,csrc.Case):
            assert not labels, 'unexpected fallthrough needs explicit review'
            while isinstance(node,csrc.Case):
                labels.append(None if node.x is None else int(source[node.x.s:node.x.e],0))
                node = node.stmt
        if isinstance(node,csrc.ExprStmt): effects.append(source[node.s:node.e])
        elif isinstance(node,csrc.Jump) and node.kind=='break':
            for label in labels: cases[label] = list(effects)
            labels, effects = [], []
        else: raise AssertionError('unreviewed house switch statement ' + type(node).__name__)
    assert not labels
    return {str(i):cases.get(i,cases[None]) for i in range(38)}


def check_edge_cases():
    """Replay the direct calls and the independent queen command route."""
    import runpy
    events = runpy.run_path(str(HERE.parent / 'events/verify.py'))
    b, machine = events['b'], events['machine']
    addr, w = b.symbol_address, b.words
    s = addr('simulation_lfsr_state')
    for side, keys in [('B', 'qeen'), ('R', 'QEEN')]:
        terrain = addr('Map' + side)
        smooth = 'SmoothEdges' + side
        writes = [(terrain, (bytes([28]) + bytes([46])*63)*64), (s, w(1)),
                  (addr('MeLocX'), w(19)), (addr('MeLocY'), w(0))]
        for name in ('DigTileThem' + side, 'CheatKeys'):
            vm = machine(name)
            callbacks = {smooth: b.Callback(2), 'WinPrintf': b.Callback(0, lambda *_: 0),
                         'SRand8': b.Callback(0), 'SRand1': b.Callback(1)}
            if name == 'CheatKeys':
                for i, key in enumerate(keys):
                    vm.run(b.Case(keys, args=[ord(key)], writes=[] if i else writes,
                                  callbacks=callbacks), preserve=i > 0)
                assert vm.word(s) == 1
            else:
                vm.run(b.Case(name, args=[21, 0], writes=writes, callbacks=callbacks))
                assert vm.word(s) == 4
                assert [r['args'] for r in vm.raw_trace if r['name'].startswith('SRand')] == [[31], []]
            assert any(r['name'] == smooth and r['args'] == [21, 65535] for r in vm.raw_trace)
            assert vm.read(terrain + 20*64 + 63, 1) == bytes([42])
    vm = machine('FillMapLegs')
    assert addr('YMapSeeds') + 384 == addr('MapA')
    vm.run(b.Case('short table', args=[0, 3, 0, 2, 2],
                  writes=[(s, w(1)), (addr('YMapSeeds') + 382, w(0x1234))]))
    assert vm.word(addr('YMapSeeds') + 382) == 0xC034
    assert vm.word(s) == 4096
    print('PASS: original nest negative rows and short furniture control')

    # The uppercase command stamps the red Life grid at surface coordinates.
    # Select slot zero with either head or tail, then dispatch the actual list.
    for player_x, mode in [(93, 226), (94, 234)]:
        for side, life in [('B', 16), ('R', 144)]:
            target = addr('Tem' + side + 'ModePop') + mode*2
            if mode == 226:
                assert target == (addr('SowY')+4 if side == 'B' else addr('hScrollMax'))
            elif side == 'R':
                assert target == addr('SwarmXB')
            else:
                assert target == addr('SpidX')+2 and target+4 == addr('Tindex')
            assert addr('LifeR')+95*64+18 == addr('AlistM')
            writes = [(addr('MeLocX'), w(player_x)), (addr('MeLocY'), w(18)),
                      (addr('MePlane'), w(1)), (addr('ListIndexA'), w(1)),
                      (addr('AlistT'), bytes([life])), (addr('AlistM'), bytes([2])),
                      (addr('AlistX'), bytes([5])), (addr('AlistY'), bytes([5])),
                      (addr('LifeA') + 5*64+5, bytes([life])), (s, w(1))]
            vm = machine('CheatKeys')
            for i, key in enumerate('QEEN'):
                vm.run(b.Case('queen', args=[ord(key)], writes=[] if i else writes,
                              callbacks={'WinPrintf': b.Callback(0, lambda *_: 0)}),
                       preserve=i > 0)
            assert vm.read(addr('AlistM'), 1) == bytes([mode])
            assert vm.word(s) == 1 and vm.word(target) == 0
            fn = b.functions.get('DoAntSimA')
            v = b.match.vector_for(fn['unit'], fn['seg'], fn['off'])
            entry = {'seg': b.exe.MANAGER_SEG, 'off': v.offset} if v else fn
            vm.run(b.Case('surface', callbacks={'SRand256': b.Callback(0)}),
                   preserve=True, original_entry=entry)
            assert vm.raw_trace == [{'name': 'SRand256', 'args': []}]
            assert vm.word(target) == 1 and vm.word(s) == 2
            assert vm.read(addr('AlistM'), 1) == bytes([mode])
    print('PASS: QEEN writes both high surface modes, both colony counters')


def check_sow_search(scope, windows_root):
    """Finite search over generator phases and footprints, without running a game."""
    spec = scope['sow_search']
    row = next(r for r in scope['cases'] if r['id'] == 'InitSow.nonzero')
    # Check the premise of the bound in each available source tree.
    for root, field in [(ROOT, 'dos_sources'), (windows_root, 'windows_sources')]:
        if root is None:
            continue
        bodies = {}
        for ref in row[field]:
            text = (root/ref['path']).read_text(encoding='latin1')
            name = ref['function']
            body = re.search(r'\b' + name + r'\([^;{}]*\)\s*\{(.*?)^}', uncomment(text), re.M | re.S)
            assert body, ref
            bodies[name] = body[1]
        assert re.search(r'shl ax, 1\s+jnc \w+\s+xor ax, 1bf5h', bodies['SRand1'])
        assert re.search(r'i = 2;\s+while \(i\) \{\s+x = SRand1\(128\);\s+y = SRand1\(64\);'
                         r'\s+if \(MapA\[x\]\[y\] < 16\)', bodies['InitSow'])
        assert re.search(r'MapA\[row\]\[col\] = SRand16\(\);\s+AddRocks\(\);'
                         r'\s+InitAntLions\(SRand4\(\) \+ 1\);\s+InitPillar\(\);', bodies['MakeYardPatch'])
        rocks = bodies['AddRocks']
        assert 'n = SRand1(3) + 2;' in rocks and 'i < n;' in rocks and 'i < n * 2;' in rocks
        for width in (3, 5):
            name = f'AddRock{width}'
            assert rocks.count(f'{name}(SRand1({127-width:#x}), SRand1({63-width:#x}),') == 6
            assert f'i < {width};' in bodies[name] and f'j < {width};' in bodies[name]
        assert 'lx = x + Dx8[i]' in bodies['AddAntLion'] and 'ly = y + Dy8[i]' in bodies['AddAntLion']

    def step(v):
        return ((v << 1) & 0xffff) ^ (0x1bf5 if v & 0x8000 else 0)

    cycles, seen = [], set()
    for start in range(65536):
        if start in seen:
            continue
        cycle, v = [], start
        while v not in seen:
            cycle.append(v)
            seen.add(v)
            v = step(v)
        assert v == start and len(cycle) % 2 == 1  # failures advance two phases
        cycles.append(cycle)
    cycles.sort(key=len)
    assert list(map(len, cycles)) == spec['cycles']
    candidates = [{(v % 128, step(v) % 64) for v in cycle} for cycle in cycles]
    assert list(map(len, candidates)) == spec['candidate_counts']
    zero, short, long_a, long_b = candidates
    assert zero == {(0, 0)} and long_a == long_b

    # Each candidate contributes once to every covering square's top-left corner.
    # Including corners outside the map can only overestimate possible blockage.
    def max_cover(width):
        counts = Counter((x-i, y-j) for x, y in long_a
                         for i in range(width) for j in range(width))
        return max(counts.values())

    assert max_cover(5) == spec['long_max_rock5'] and max_cover(3) == spec['long_max_rock3']
    blocked = 24 * max_cover(5) + 48 * max_cover(3) + 4 * 9 + 1
    assert blocked == spec['long_blocked_upper_bound'] < len(long_a)
    assert cycles[1] == spec['short_cycle']
    spacing = min(max(abs(x-i), abs(y-j)) for (x,y),(i,j) in combinations(short, 2))
    assert spacing == spec['short_min_spacing'] >= 3 and 4 + 1 < len(short)
    for v in cycles[1]:
        for a,b in [(v,step(v)), (step(v),v)]:
            for width in (3, 5):
                left, top = a % (127-width), b % (63-width)
                assert not any(0 <= x-left < width and 0 <= y-top < width for x,y in short)
    print('PASS: all 65536 generator states, nonzero generated-yard sow placement bound')


def check_layout(targets):
    """Compare the actual target addresses, independently of any execution history."""
    dos = json.loads((ROOT/'layout/symbols.json').read_text(encoding='utf-8'))['data']

    def address(name):
        return 16*dos[name]['seg'] + dos[name]['off']

    assert address('PherMapRT') + 2624 == address('save_record_table')
    assert address('LifeR') + 95*64 + 18 == address('AlistM')
    assert address('LifeR') + 66*64 + 32 == address('AlistX') + 160
    assert address('ExitMapR') + 4096 == address('LifeA')
    assert address('LifeA') + 8192 == address('LifeB')
    assert address('MapA') - 1 == address('YMapSeeds') + 383
    assert address('TemBModePop') + 2*226 == address('SowY') + 4
    assert address('TemBModePop') + 2*234 == address('SpidX') + 2
    assert address('TemRModePop') + 2*226 == address('hScrollMax')
    assert address('TemRModePop') + 2*234 == address('SwarmXB')
    if targets is None:
        return

    def alias(base, offset, other, displacement=0):
        a, b = targets['_'+base], targets['_'+other]
        assert a['segment'] == b['segment'] and 0 <= displacement < b['size'], (base, other)
        assert a['offset'] + offset == b['offset'] + displacement, (base, other)

    for base, other in [('MapB','MapR'), ('MapR','LifeA'), ('ExitMapB','ExitMapR'),
                        ('ExitMapR','AlistX'), ('LifeA','LifeB'), ('LifeB','LifeR'),
                        ('LifeR','CTab'), ('PherMapRT','HoleMapB'), ('DMPat','MapA'),
                        ('UnCarryCaste','YMapPopB'), ('CasteTabC','CasteTabB')]:
        alias(base, targets['_'+base]['size'], other)
    alias('LifeR', 66*64 + 32, 'HTab', 16)
    alias('ExitMapR', 65*64 + 12, 'AlistX', 76)
    alias('PherMapRT', 2624, 'GAME_FILE', 232)
    for mode in (226, 234):
        alias('TemBModePop', mode*2, 'RxTab', 72 + 2*(mode-226))
        alias('TemRModePop', mode*2, 'H_RFood', 50 + 2*(mode-226))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--win-root', type=Path, help='Also check sources in this simantw_recon checkout')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--original', action='store_true', help='Also replay the original DOS edge probes')
    mode.add_argument('--cases-only', action='store_true', help='Only check static edition comparisons')
    args = parser.parse_args()
    machines = json.loads((HERE / 'state-machines.json').read_text())
    scope = machines['cross_edition']
    targets = check_registry(scope, 48, 18, args.win_root)
    check_sow_search(scope, args.win_root)
    check_layout(targets)
    if args.cases_only:
        return
    if args.original:
        check_edge_cases()
    fields = json.loads((HERE / 'fields.json').read_text())
    assert len({r['id'] for r in fields['records']}) == len(fields['records'])
    globals_ = [r for r in fields['records'] if r['kind'] == 'global']
    current = census({r['id'] for r in globals_})
    save = saves()
    citations = 0
    for rec in fields['records'] + machines['machines']:
        assert rec['citations'], rec['id']
        for c in rec['citations']:
            check_citation(c)
            citations += 1
    for r in globals_:
        assert r['direct_accesses'] == current[r['id']], ('use census changed', r['id'])
        assert r['save_record'] == save.get(r['id']), ('save changed', r['id'])
        check_citation(r['save_citation'])
        definition = r['canonical_definition']
        check_citation({'path': definition['path'], 'anchors': [definition['declaration']]})
        for key in ('meaning', 'units', 'valid_range', 'sentinels', 'dimensions',
                    'index_order', 'initialization', 'lifetime', 'unknowns'):
            assert key in r, (r['id'], key)
    dispatch = house_dispatch()
    recorded = next(m for m in machines['machines'] if m['id']=='patch-selection')['house_dispatch']
    for key in dispatch:
        actual = [normalized_sha(x) for x in dispatch[key]]
        expected = [normalized_sha(x+';') for x in recorded[key]]
        assert actual==expected, ('house case changed',key)
        enum = next(r for r in fields['records'] if r['id']=='house-patch-selector-'+key)
        assert enum['effects_in_order']==recorded[key]
    # Verify the durable constants against their recorded numeric values.
    proposal = ROOT / 'include/world_ids.h'
    if not proposal.exists():
        proposal = ROOT / 'build/workers/world-model/world_ids.h'
    if proposal.exists():
        defs = dict(re.findall(r'^#define\s+(WORLD_\w+)\s+([^\n]+)', proposal.read_text(), re.M))
        for r in fields['records']:
            if 'macro' in r:
                assert int(defs[r['macro']], 0) == r['value'], r['id']
    print(f'PASS: {len(fields["records"])} records, {len(globals_)} globals, '
          f'{len(machines["machines"])} transition contracts, {citations} citations; '
          f'{sum(map(len,current.values()))} direct uses and 307 SaveRec entries checked')
    print('Scope: anchor/save/use integrity; indirect effects and remaining unknowns are explicit.')


if __name__ == '__main__':
    main()
