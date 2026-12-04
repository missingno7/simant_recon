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


def main():
    fields=json.loads((HERE/'fields.json').read_text())
    states=json.loads((HERE/'state-machines.json').read_text())
    count=check_citations(fields)+check_citations(states)
    globals_=[r for r in fields['records'] if r['kind']=='global']
    owned=['ant_counts_timer','ant_locations','caste_counts','caste_histogram','list_counts','mode_counts',
           'player_colony','dead_ant_positions','swarm_buffers','yellow_movement','transfer_flag']
    named={r['name'] for r in globals_}
    for stem in owned:
        code=blank_comments((ROOT/f'src/simulation/state/{stem}.c').read_text())
        definitions=set(re.findall(r'(?m)^\w[\w \t*]*\bfar\s+(\w+)\s*(?:\[|;)',code))
        assert definitions <= named, 'owned storage omitted: '+str(definitions-named)
    actual=xrefs([r['name'] for r in globals_])
    saves=save_records()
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
    print('Scope: source anchors, direct lexical access coverage, SaveRec and reviewed-source hashes. '
          'Pointer aliases and unreviewed transition guards remain explicit debt.')


if __name__=='__main__':
    main()
