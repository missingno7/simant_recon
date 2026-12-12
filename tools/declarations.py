"""Generate the physical declaration/type census; never rewrites canonical source.

Uses csrc's MSC tokenizer and pycparser (3.x) declarator grammar. Function bodies
and initializers are blanked, preserving coordinates; this is a declaration audit,
not an expression compiler. MSC far/near and calling conventions remain qualifiers
in the AST, rather than being silently erased. Includes resolve at their actual
position. Period-library declarations are outside the requested src/include scope.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import subprocess

import csrc
from pycparser import c_ast as A, c_generator, c_lexer, c_parser

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'evidence/semantic/declarations/inventory.json'
TRIVIA = {'ws', 'nl', 'cmt', 'pp'}
DIALECT = csrc.QUALIFIERS - {'const', 'volatile'}
GEN = c_generator.CGenerator()


class MSCLexer(c_lexer.CLexer):
    def token(self):
        tok = getattr(self, '_msc_pending', None)
        self._msc_pending = None
        if tok is None:
            tok = super().token()
        if (tok and tok.value in {'far', 'near', 'huge', '_far', '_near', '_huge'}
                and getattr(self, '_msc_previous', None) == 'LPAREN'):
            nxt = super().token()
            if nxt and nxt.type == 'TIMES':
                # This qualifier precedes a grouped pointer's star and denotes
                # the function distance, not the pointer cell's near/far storage.
                tok.type = 'CONST'
                tok.value = 'function_' + tok.value.lstrip('_')
                self._msc_pending = tok
                self._msc_previous = nxt.type
                return nxt
            self._msc_pending = nxt
        if tok and tok.value in {'_based', '__based'}:
            # MSC based pointer: `_based(segment)` qualifies the pointer that follows.
            # Keep it as one qualifier naming its base, like far/near.
            parts = []
            for _ in range(3):
                parts.append(super().token())
            if [p.type if p else None for p in parts] != ['LPAREN', 'ID', 'RPAREN']:
                raise ValueError(f'unsupported _based form at line {tok.lineno}')
            tok.type, tok.value = 'CONST', f'_based({parts[1].value})'
            self._msc_previous = tok.type
            return tok
        if tok and tok.value in DIALECT:
            tok.type = 'UNSIGNED' if tok.value == '_segment' else 'CONST'
        self._msc_previous = tok.type if tok else None
        return tok


def blank(s):
    return ''.join('\n' if c == '\n' else ' ' for c in s)


def skeleton(text):
    """Keep every top-level declaration, definition header and block extern.

    Brace depth excludes record/initializer braces. No regex guesses declarator
    names. csrc also verifies all ordinary function bodies can be parsed.
    """
    toks = csrc.tokenize(text)
    sig = [t for t in toks if t.kind not in TRIVIA]
    edits, i = [], 0
    while i < len(sig):
        t = sig[i]
        if t.text == '{':
            is_function = i > 0 and sig[i - 1].text == ')'
            if i > 0 and sig[i - 1].text == ';':
                # K&R definition: the parameter declaration list ends in ';'.
                prefix = text[:t.s]
                is_function = bool(re.search(r'\)\s*(?:[^{};]+;\s*)+$', prefix))
            j, depth = i + 1, 1
            while depth:
                if sig[j].text == '{':
                    depth += 1
                elif sig[j].text == '}':
                    depth -= 1
                j += 1
            if is_function:
                body = text[t.e:sig[j - 1].s]
                kept = list(blank(body))
                # Externs inside functions have external linkage too.
                k = i + 1
                while k < j - 1:
                    if sig[k].text == 'extern':
                        end = k
                        while sig[end].text != ';':
                            end += 1
                        a, b = sig[k].s - t.e, sig[end].e - t.e
                        kept[a:b] = body[a:b]
                        k = end
                    k += 1
                edits.append((t.e, sig[j - 1].s, ''.join(kept)))
            i = j
            continue
        if t.text == '=':
            j, depth = i + 1, 0
            while j < len(sig):
                v = sig[j].text
                if depth == 0 and v in {',', ';'}:
                    break
                if v in {'{', '(', '['}:
                    depth += 1
                elif v in {'}', ')', ']'}:
                    depth -= 1
                j += 1
            edits.append((t.s, sig[j].s, blank(text[t.s:sig[j].s])))
            i = j
            continue
        i += 1
    for t in toks:
        if t.kind == 'cmt':
            edits.append((t.s, t.e, blank(t.text)))
    for a, b, value in sorted(edits, reverse=True):
        value = list(value)
        for token in toks:
            if token.kind == 'pp' and a <= token.s and token.e <= b:
                value[token.s - a:token.e - a] = token.text
        value = ''.join(value)
        text = text[:a] + value + text[b:]
    return text


def expand(path, root=ROOT):
    """Use only GCC's preprocessor; MSC declarators are parsed by MSCLexer.

    No host headers or target ABI definitions enter the audit. Angle includes
    describe the period library, outside src/include, and are omitted explicitly.
    Macro expansion happens BEFORE body removal (including SRAND_MASK definitions).
    #line keeps the physical macro invocation as the declaration location.
    """
    rel = path.relative_to(root).as_posix()
    text = path.read_text(encoding='latin1')
    text = re.sub(r'^[ \t]*#[ \t]*include[ \t]*<[^>]+>[^\n]*', '', text, flags=re.M)
    run = subprocess.run(['gcc', '-E', '-nostdinc', '-undef', '-I', str(root / 'include'), '-x', 'c', '-'],
        input=f'#line 1 "{rel}"\n' + text, text=True, capture_output=True)
    if run.returncode:
        raise ValueError(run.stderr)
    output = run.stdout.replace((root / 'include').as_posix() + '/', 'include/')
    return skeleton(output)


def scalar(names):
    # C equivalent spelling, preserving plain char's distinct type.
    names = list(names)
    if set(names) <= {'signed', 'unsigned', 'char', 'short', 'int', 'long'}:
        sign = 'unsigned' if 'unsigned' in names else 'signed'
        base = 'char' if 'char' in names else 'long' if 'long' in names else 'short' if 'short' in names else 'int'
        if base == 'short':  # same width, but a distinct C type
            base = 'short int'
        return base if base == 'char' and len(names) == 1 else f'{sign} {base}'
    return ' '.join(names)


def qual(q):
    return sorted({re.sub(r'^_+', '', x) for x in q})


class Census:
    def __init__(self, root=ROOT):
        self.root = root
        self.rows = {}
        self.records = {}
        self.files = {}
        self.typedefs = {}
        self.tags = {}

    def location(self, coord):
        path = coord.file.replace('\\\\', '/').replace('\\', '/')
        if Path(path).is_absolute():
            path = Path(path).relative_to(self.root).as_posix()
        return {'path': path, 'line': coord.line, 'column': coord.column}

    def record(self, n):
        key = (n.__class__.__name__.lower(), n.name)
        if n.decls is None:
            return self.tags.get(key, f'{key[0]} {n.name}:incomplete')
        loc = self.location(n.coord)
        rid = f"{loc['path']}:{loc['line']}:{loc['column']}:{key[0]}"
        self.tags[key] = rid
        if rid not in self.records:
            self.records[rid] = {'id': rid, **loc, 'kind': key[0], 'tag': n.name, 'fields': []}
            self.records[rid]['fields'] = [dict(name=d.name, type=self.type(d.type),
                bits=GEN.visit(d.bitsize) if d.bitsize else None) for d in n.decls]
        return rid

    def type(self, n):
        if isinstance(n, A.TypeDecl):
            result = self.type(n.type)
            if n.quals:
                result = dict(result, qualifiers=qual(result.get('qualifiers', []) + n.quals))
            return result
        if isinstance(n, A.IdentifierType):
            if len(n.names) == 1 and n.names[0] in self.typedefs:
                return deepcopy(self.typedefs[n.names[0]])
            return {'kind': 'scalar', 'name': scalar(n.names)}
        if isinstance(n, A.PtrDecl):
            return {'kind': 'pointer', 'qualifiers': qual(n.quals), 'to': self.type(n.type)}
        if isinstance(n, A.ArrayDecl):
            expr = GEN.visit(n.dim) if n.dim else None
            if expr:
                try:
                    expr = str(int(expr, 0))
                except ValueError:
                    pass
            return {'kind': 'array', 'dimension': expr, 'of': self.type(n.type),
                    'qualifiers': qual(n.dim_quals)}
        if isinstance(n, A.FuncDecl):
            params = None if n.args is None else [({'kind': 'old_style_parameter', 'name': p.name} if isinstance(p, A.ID) else self.type(p.type)) if not isinstance(p, A.EllipsisParam)
                else {'kind': 'ellipsis'} for p in n.args.params]
            if params == [{'kind': 'scalar', 'name': 'void'}]:
                params = []
            return {'kind': 'function', 'returns': self.type(n.type), 'parameters': params}
        if isinstance(n, (A.Struct, A.Union)):
            return {'kind': n.__class__.__name__.lower(), 'record': self.record(n)}
        if isinstance(n, A.Enum):
            return {'kind': 'enum', 'tag': n.name,
                'values': [(v.name, GEN.visit(v.value) if v.value else None) for v in n.values.enumerators] if n.values else None}
        raise ValueError(f'unsupported type AST {type(n).__name__}')

    def add(self, n, tu, role='declaration', scope='file'):
        if n.name is None:
            self.type(n.type)
            return
        loc = self.location(n.coord)
        typ = self.type(n.type)
        if isinstance(n, A.Typedef):
            self.typedefs[n.name] = typ
            kind = 'typedef'
        else:
            kind = 'function' if typ['kind'] == 'function' else 'object'
        static = 'static' in n.storage
        symbol = f"{tu}::{n.name}" if static else n.name
        role = role if kind != 'object' or 'extern' in n.storage else 'definition'
        key = json.dumps([loc, scope, kind, n.name, typ], sort_keys=True)
        if key not in self.rows:
            original = (self.root / loc['path']).read_text(encoding='latin1').splitlines()
            self.rows[key] = dict(**loc, name=n.name, symbol=symbol, kind=kind, role=role,
                scope=scope, storage=n.storage, type=typ, translation_units=[],
                source_line=original[loc['line'] - 1].strip())
            if kind == 'function':
                self.rows[key]['parameter_names'] = None if n.type.args is None else [getattr(p, 'name', None) for p in n.type.args.params]
        self.rows[key]['translation_units'].append(tu)

    def parse(self, path):
        self.typedefs, self.tags = {}, {}
        tu = path.relative_to(self.root).as_posix()
        # These period-library names are used by headers but not defined in the
        # requested trees. Their sizes are not used to infer object extents here.
        prelude = 'typedef struct _iobuf FILE; typedef unsigned int size_t; typedef long time_t;\n'
        tree = c_parser.CParser(lexer=MSCLexer).parse(prelude + expand(path, self.root), filename='<period-types>')
        for n in tree.ext:
            if isinstance(n, A.Pragma):
                continue
            if not isinstance(n, (A.Decl, A.Typedef, A.FuncDef)):
                raise ValueError(f'unexpected top-level {type(n).__name__}')
            decl = n.decl if isinstance(n, A.FuncDef) else n
            if decl.coord.file == '<period-types>':
                self.typedefs[decl.name] = self.type(decl.type)
                continue
            self.add(decl, tu, 'definition' if isinstance(n, A.FuncDef) else 'declaration')
            if isinstance(n, A.FuncDef) and n.param_decls:
                row = next(r for r in self.rows.values() if r['path'] == decl.coord.file and
                    r['line'] == decl.coord.line and r['name'] == decl.name)
                row['old_style_parameter_declarations'] = [dict(name=p.name, type=self.type(p.type)) for p in n.param_decls]
            if isinstance(n, A.FuncDef):
                for d in n.body.block_items or []:
                    self.add(d, tu, scope=n.decl.name)

    def signature(self, typ, seen=()):
        result = deepcopy(typ)
        if result['kind'] in {'struct', 'union'}:
            rid = result.pop('record')
            if rid in seen:
                result['recursive'] = self.records[rid]['tag']
            elif rid in self.records:
                rec = self.records[rid]
                result['tag'] = rec['tag']
                result['fields'] = [dict(f, type=self.signature(f['type'], seen + (rid,))) for f in rec['fields']]
            else:
                result['incomplete'] = rid
        for k in ('to', 'of', 'returns'):
            if k in result:
                result[k] = self.signature(result[k], seen)
        if result.get('parameters') is not None:
            result['parameters'] = [self.signature(p, seen) for p in result['parameters']]
        return result

    def build(self):
        files = sorted(list((self.root / 'src').rglob('*.c')) + list((self.root / 'include').rglob('*.h')))
        errors = []
        for path in files:
            rel = path.relative_to(self.root).as_posix()
            self.files[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
            try:
                self.parse(path)
            except Exception as e:
                errors.append({'path': rel, 'error': str(e)})
        rows = sorted(self.rows.values(), key=lambda r: (r['path'], r['line'], r['column'], r['name']))
        for i, row in enumerate(rows):
            row['id'] = f'D{i:05d}'
            row['translation_units'] = sorted(set(row['translation_units']))
        groups = defaultdict(list)
        for row in rows:
            if row['kind'] != 'typedef':
                groups[row['symbol']].append(row)
        disagreements = []
        for symbol, decls in sorted(groups.items()):
            variants = defaultdict(list)
            for row in decls:
                variants[json.dumps(self.signature(row['type']), sort_keys=True)].append(row['id'])
            if len(variants) > 1:
                disagreements.append({'symbol': symbol, 'variants': [dict(type=json.loads(t), declarations=ids)
                    for t, ids in sorted(variants.items())]})
        assembler = []
        for path in sorted((self.root / 'src').rglob('*.asm')):
            rel = path.relative_to(self.root).as_posix()
            self.files[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
            public = set()
            lines = path.read_text(encoding='latin1').splitlines()
            for value in lines:
                m = re.match(r'\s*public\s+(.+)', value.split(';')[0], re.I)
                if m:
                    public.update(x.strip() for x in m[1].split(','))
            defined = set()
            for line, value in enumerate(lines, 1):
                code = value.split(';')[0].strip()
                ext = re.match(r'extrn\s+(.+)', code, re.I)
                if ext:
                    for name, typ in re.findall(r'([\w@$]+)\s*:\s*(\w+)', ext[1]):
                        assembler.append(dict(path=rel, line=line, name=name, c_name=name[1:] if name.startswith('_') else name,
                            role='declaration', public=True, type={'kind': 'masm', 'spelling': typ.lower()}, source_line=value.strip()))
                m = re.match(r'([\w@$]+)\s+(proc|label|db|dw|dd|dq|dt)\b\s*(.*)', code, re.I)
                if m:
                    name, kind, tail = m.groups()
                    defined.add(name)
                    assembler.append(dict(path=rel, line=line, name=name, c_name=name[1:] if name.startswith('_') else name,
                        role='definition', public=name in public, type={'kind': 'masm', 'directive': kind.lower(),
                        'spelling': tail.split()[0].lower() if kind.lower() in {'proc', 'label'} and tail else kind.lower()}, source_line=value.strip()))
                else:
                    equ = re.match(r'([\w@$]+)\s+equ\s+(.+)', code, re.I)
                    if equ and equ[1] in public:
                        defined.add(equ[1])
                        assembler.append(dict(path=rel, line=line, name=equ[1], c_name=equ[1][1:] if equ[1].startswith('_') else equ[1],
                            role='definition', public=True, type={'kind': 'masm', 'spelling': 'equ', 'expression': equ[2]}, source_line=value.strip()))
                    m = re.match(r'([\w@$]+):', code)
                    if m and m[1] in public:
                        defined.add(m[1])
                        assembler.append(dict(path=rel, line=line, name=m[1], c_name=m[1][1:] if m[1].startswith('_') else m[1],
                            role='definition', public=True, type={'kind': 'masm', 'spelling': 'label (no declared type)'}, source_line=value.strip()))
            for name in sorted(public - defined):
                errors.append({'path': rel, 'error': 'unparsed assembler public ' + name})
        record_names = defaultdict(list)
        for rec in self.records.values():
            if rec['tag']:
                record_names[rec['kind'] + ' ' + rec['tag']].append(rec['id'])
        for row in rows:
            if row['kind'] == 'typedef' and row['type']['kind'] in {'struct', 'union'}:
                record_names['typedef ' + row['name']].append(row['type']['record'])
        record_groups = []
        for name, ids in sorted(record_names.items()):
            ids = sorted(set(ids))
            if len(ids) > 1:
                record_groups.append({'name': name, 'records': ids,
                    'structural_variants': len({json.dumps(self.signature({'kind': self.records[i]['kind'], 'record': i}), sort_keys=True) for i in ids})})
        registry = json.loads((self.root / 'layout/symbols.json').read_text())
        program = json.loads((self.root / 'src/program.json').read_text())
        bindings = []
        defined = {r['name'] for r in rows if r['kind'] == 'function' and r['role'] == 'definition'}
        defined.update(r['c_name'] for r in assembler if r['role'] == 'definition' and (r['public'] or r['type'].get('directive') == 'proc'))
        for namespace in ('code', 'data'):
            for name, binding in sorted(registry[namespace].items()):
                declarations = [r['id'] for r in rows if r['name'] == name and '::' not in r['symbol']]
                bindings.append(dict(namespace=namespace, name=name, alias_of=binding.get('alias_of'),
                    address={k: binding[k] for k in ('unit', 'seg', 'off') if k in binding}, declarations=declarations,
                    assembler=[i for i,r in enumerate(assembler) if r['c_name'] == name]))
                if namespace == 'code' and not binding.get('alias_of') and name not in defined:
                    errors.append({'path': 'layout/symbols.json', 'error': 'primary code symbol lacks parsed definition: ' + name})
        return dict(schema='simant-declarations-v1', generator='tools/declarations.py',
            scope='Every physical C declaration/definition and record in src/**/*.c and include/**/*.h; MASM separately.',
            model='MSC /AL: int/short=16, long=32, plain char signed; pointer/function/external data distance defaults far. Unqualified initialized definitions can reside in DGROUP while tentative globals are far COMDEFs. Placement is not pointer distance; explicit qualifiers retained. See abi-probe.json.',
            external_type_prelude='FILE opaque _iobuf; size_t unsigned int; time_t long (period library; not inventoried definitions)',
            files=self.files, errors=errors, declarations=rows, records=list(self.records.values()),
            record_groups=record_groups, assembler=assembler, disagreements=disagreements,
            registered_symbols=bindings, aliases=program.get('aliases', []))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output', type=Path, default=OUT)
    ap.add_argument('--replay', type=Path, help='Recreate reviewed conflicts.json drafts below this build/ directory; never publish.')
    ap.add_argument('--conflicts', type=Path, default=OUT.with_name('conflicts.json'))
    ap.add_argument('--classify', action='store_true', help='Classify the generated inventory; never copy historical labels.')
    ap.add_argument('--verify-behaviour', action='store_true',
                    help='Verify retained declaration views against a fresh semantic export and run DOS cases.')
    ap.add_argument('--target-inventory', type=Path, help='Reparsed proposed source inventory (requires --proof).')
    ap.add_argument('--proof', type=Path, help='Pinned fresh whole-program and live-contribution proof for proposed types.')
    ap.add_argument('--regressions', type=Path, help='Fresh source-pinned isolated declaration regression controls.')
    a = ap.parse_args()
    if a.verify_behaviour:
        import declaration_behaviour
        return declaration_behaviour.main()
    if a.replay:
        replay(a.conflicts, a.replay)
        return 0
    if a.classify:
        from declaration_conflicts import classify
        classify(a.output, a.conflicts, a.target_inventory, a.proof, a.regressions)
        return 0
    result = Census().build()
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf8', newline='\n')
    print(f"{len(result['declarations'])} declarations; {len(result['records'])} records; "
          f"{len(result['disagreements'])} spelling/structural disagreements; {len(result['errors'])} errors")
    for error in result['errors']:
        print(error)
    return bool(result['errors'])


def replay(conflicts_path, destination, root=ROOT):
    """Materialize source-pinned edits, refusing canonical or stale targets."""
    destination=destination.resolve()
    if not destination.is_relative_to((root/'build').resolve()):
        raise ValueError('draft destination must stay below this workspace build/')
    conflicts=json.loads(conflicts_path.read_text())
    inventory_path=root/conflicts['inventory']
    if hashlib.sha256(inventory_path.read_bytes()).hexdigest()!=conflicts['inventory_sha256']:
        raise ValueError('conflict inventory pin is stale')
    inventory=json.loads(inventory_path.read_text())
    count=0
    for row in conflicts['drafts']:
        path=root/row['source']
        raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=inventory['files'][row['source']]:
            raise ValueError('canonical source pin is stale: '+row['source'])
        text=raw.decode('latin1').replace('\r\n','\n')
        edits=sorted(row['edits'],key=lambda x:x['start'],reverse=True)
        next_start=len(text)
        for edit in edits:
            if not (0<=edit['start']<=edit['end']<=next_start) or text[edit['start']:edit['end']]!=edit['old']:
                raise ValueError('stale or overlapping edit: '+row['source'])
            text=text[:edit['start']]+edit['new']+text[edit['end']:]
            next_start=edit['start']
        data=text.encode('latin1')
        if hashlib.sha256(data).hexdigest()!=row['sha256']:
            raise ValueError('replayed candidate pin differs: '+row['source'])
        target=(destination/row['source']).resolve()
        if not target.is_relative_to(destination):
            raise ValueError('draft escapes destination')
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(data)
        count+=1
    print(f'Recreated {count} source-pinned whole-module drafts; canonical source unchanged.')
    return count


if __name__ == '__main__':
    raise SystemExit(main())
