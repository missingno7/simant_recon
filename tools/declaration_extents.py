"""Measure nontrivial canonical C definition extents with the pinned compiler.

This derived registry describes today's source objects, not historical allocation
boundaries. It measures definitions only: an extern view cannot enlarge an owner.
Run after tools/declarations.py, then use --write to refresh the registry.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import compiler
import export
from omf import OmfReader

OUTPUT = ROOT / 'evidence/semantic/declarations/extents.json'


def build(jobs=4):
    inventory = export.read_json(ROOT / 'evidence/semantic/declarations/inventory.json')
    program = export.read_json(ROOT / 'src/program.json')
    symbols = export.read_json(ROOT / 'layout/symbols.json')['data']
    modules = {m['source']: m for m in program['modules'] if m['lang'] == 'c'}
    definitions = {}
    for row in inventory['declarations']:
        if (row['kind'] == 'object' and row['role'] == 'definition' and row['scope'] == 'file'
                and row['name'] in symbols and row['path'] in modules
                and export.scalar_size(row['type']) is None):
            definitions.setdefault(row['name'], []).append(row)
    groups = {}
    for name, rows in sorted(definitions.items()):
        if len(rows) == 1:
            groups.setdefault(rows[0]['path'], []).append(rows[0])

    def measure(pair):
        path, rows = pair
        module = modules[path]
        raw = (ROOT / path).read_bytes()
        pin = hashlib.sha256(raw).hexdigest()
        if pin != inventory['files'][path] or pin != module['source_sha256']:
            raise ValueError('stale canonical declaration source: ' + path)
        source = raw.decode('latin1') + '\n' + '\n'.join(
            f'unsigned near __extent_probe_{i} = sizeof({r["name"]});'
            for i, r in enumerate(rows)) + '\n'
        result = compiler.compile_c(source, module['profile'], module['flags'])
        if not result.ok:
            raise ValueError(path + ': sizeof probe failed: ' + result.log)
        obj = OmfReader(communals=True).read(result.obj)
        publics = {p['name']: p for p in obj.publics}
        records = []
        for i, row in enumerate(rows):
            public = publics[f'___extent_probe_{i}']
            size, = struct.unpack_from('<H', obj.segments[public['segment']], public['offset'])
            if size <= 0:
                raise ValueError('nonpositive sizeof: ' + row['name'])
            records.append({'name': row['name'], 'path': path, 'line': row['line'],
                            'source_sha256': pin, 'module': module['key'],
                            'profile': module['profile'], 'flags': module['flags'],
                            'bytes': size, 'expression': 'sizeof(' + row['name'] + ')'})
        return records

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        records = [row for group in pool.map(measure, sorted(groups.items())) for row in group]
    return {'schema': 'simant-canonical-definition-extents-v1',
            'generator': 'tools/declaration_extents.py',
            'scope': 'Pinned MSC sizeof over unique current canonical C definitions; source objects and pointer sizes in the DOS ABI, not proof of historical allocation boundaries or complete semantics. No extern-only view, next-symbol gap or candidate-derived expected bytes is used.',
            'records': sorted(records, key=lambda row: row['name'])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    result = build()
    if args.write:
        OUTPUT.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n')
    elif OUTPUT.is_file() and result != export.read_json(OUTPUT):
        raise SystemExit('definition extents differ; regenerate with --write')
    print(f'Measured {len(result["records"])} canonical definition extents')


if __name__ == '__main__':
    main()
