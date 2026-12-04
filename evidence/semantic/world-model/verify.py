"""Check world-model citations, direct-use census, save membership and draft tokens.

Run from any directory. No tracked output is written. This is an evidence-integrity
check, not a byte-match or a whole-game behavioural-equivalence claim. The separate
promote --verify-only receipts are the historical compiler check.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'tools'))
import csrc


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


def main():
    fields = json.loads((HERE / 'fields.json').read_text())
    machines = json.loads((HERE / 'state-machines.json').read_text())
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
