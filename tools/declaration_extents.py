"""Measure nontrivial canonical definitions and explicit assembly access views.

This derived registry describes today's source objects and explicitly bounded
assembly/runtime views. An extern array or next-symbol gap cannot enlarge an owner.
Run after tools/declarations.py, then use --write to refresh the registry.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import compiler
import export
from omf import OmfReader

OUTPUT = ROOT / 'evidence/semantic/declarations/extents.json'


def assembly_views(program):
    """Measure reviewed, symbolic DOS views, never nearest-public gaps.

    The sampled-channel alias ends inside the final record: its C Slot stride
    is 20, but four complete Slot objects would overrun the owner by two bytes.
    The planar pattern view also overlaps the separately named mono table.
    Neither access view establishes an independent historical allocation.
    """
    sys.path.insert(0, str(ROOT))
    from portable.canonical_native_abi import asm_data
    modules = {m['source']: m for m in program['modules']}
    records = []

    def source(path):
        module = modules[path]
        facts = asm_data.data_facts(ROOT / path)
        if facts['sha256'] != module['source_sha256']:
            raise ValueError('stale canonical assembly source: ' + path)
        return module, facts

    def emit(module, facts, segment, name, size, expression, element, verdict, **extra):
        data = facts['segments'][segment]
        label = data['labels'][name]
        start, end = label['offset'], label['offset'] + size
        covered = set()
        lines = []
        for directive in data['directives']:
            lo, hi = directive['offset'], directive['offset'] + directive['width'] * len(directive['values'])
            if lo < end and start < hi:
                covered.update(range(max(lo, start), min(hi, end)))
                lines.append(directive['line'])
        if len(covered) != size:
            raise ValueError('assembly view is not completely emitted: ' + name)
        records.append(dict(name=name[1:], path=facts['source'], line=label['line'],
                            source_sha256=facts['sha256'], module=module['key'],
                            profile=module['profile'], flags=module['flags'], bytes=size,
                            expression=expression, kind='assembly_view',
                            extent_verdict=verdict, element_type=element,
                            segment=segment, offset=start, emission_lines=sorted(set(lines)),
                            historical_allocation_claim=False, **extra))

    module, facts = source('src/graphics/glyph_blit.asm')
    data = facts['segments']['_DATA']
    label = data['labels']['_glyph_edge_masks']
    directive = [d for d in data['directives'] if d['offset'] == label['offset']]
    if len(directive) != 1 or directive[0]['width'] != 1 or len(directive[0]['values']) != 8:
        raise ValueError('glyph mask declaration changed')
    emit(module, facts, '_DATA', '_glyph_edge_masks', 8, 'eight emitted DB masks',
         'unsigned byte[8]', 'exact_emitted_table')

    module, facts = source('src/sound/sample_timer.asm')
    text = (ROOT / facts['source']).read_text(encoding='latin1')
    def constant(name):
        match = re.search(r'^' + name + r'\s+equ\s+([^;\n]+)', text, re.M | re.I)
        if not match:
            raise ValueError('missing channel constant: ' + name)
        return asm_data.expression(match[1], {})
    count, stride = constant('CHANNELS'), constant('CHAN_SIZE')
    data = facts['segments']['_DATA']
    base = data['labels']['_snd_sample_channel_records']['offset']
    channels = [d for d in data['directives'] if base <= d['offset'] < base + count * stride]
    if (count != 4 or stride != 20 or len(channels) != count or
            any(d['offset'] != base + i * stride or d['width'] != 1 or
                len(d['values']) != stride or d['source_expression'] != 'CHAN_SIZE dup (0)'
                for i, d in enumerate(channels))):
        raise ValueError('four sampled-channel declarations changed')
    emit(module, facts, '_DATA', '_snd_sample_channel_records', count * stride,
         'CHANNELS * CHAN_SIZE; four contiguous CHAN_SIZE DB declarations',
         'SndChan[4], 20-byte stride', 'exact_emitted_table', count=count, stride_bytes=stride)
    alias = data['equ_views']['_snd_sample_voice_status_views']
    if alias['expression'] != 'g_6B4C+2' or data['labels']['g_6B4C']['offset'] != base:
        raise ValueError('sample status alias changed')
    # Resolve this explicit source EQU, not the next registered address.
    data['labels']['_snd_sample_voice_status_views'] = dict(offset=base + 2, line=alias['line'])
    emit(module, facts, '_DATA', '_snd_sample_voice_status_views', count * stride - 2,
         'CHANNELS * CHAN_SIZE - 2; source EQU g_6B4C+2',
         'interior Slot view, 20-byte stride; only busy(+0) and snd(+14) used',
         'overlapping_view', owner='snd_sample_channel_records', owner_offset_bytes=2,
         count=count, stride_bytes=stride)
    curve = data['labels']['_snd_opl_volume_curve']['offset']
    end = data['labels']['vol_tab']['offset']
    if end - curve != 255:
        raise ValueError('OPL curve emission changed')
    emit(module, facts, '_DATA', '_snd_opl_volume_curve', end - curve,
         'vol_tab - snd_opl_volume_curve; emitted DB table', 'unsigned byte[255]',
         'exact_emitted_table', consumer_limit='OPL C word view uses only its low byte at even offsets 0..254; not int[255].')

    module, facts = source('src/platform/video/bios_bitmap.asm')
    # Original planar_raster: (pattern & 15)*16 + ((y*2)&7), then
    # (offset+2)&0xF7 on every row. The largest read is byte 246.
    consumer = ROOT / 'src/platform/video/planar_raster.asm'
    consumer_text = consumer.read_text(encoding='latin1')
    if (not re.search(r'and dx, 0Fh\s+shl dx, 1\s+shl dx, 1\s+shl dx, 1\s+shl dx, 1', consumer_text)
            or consumer_text.count('and si, 0F7h') != 3
            or consumer_text.count('[si+_gfx_planar_fill_patterns]') != 3):
        raise ValueError('planar pattern access proof changed')
    emit(module, facts, '_DATA', '_gfx_planar_fill_patterns', 15 * 16 + 6 + 1,
         '(15 * 16) + 6 + 1; pattern nibble and even row residues',
         'byte access view: 16 patterns, stride 16, row offsets 0,2,4,6',
         'bounded_access_view',
         consumer_source='src/platform/video/planar_raster.asm',
         consumer_sha256=hashlib.sha256(consumer.read_bytes()).hexdigest(),
         overlap='gfx_mono_fill_patterns starts at byte 80 of this view; original allocation capacity is not inferred.')
    return records


def runtime_views():
    """Bound the three extern-only views to accepted historical library data.

    sys_nerr is the greatest admitted index (37), not the pointer count (38).
    Check every pointer relocation, rather than subtracting public addresses.
    _psp is deliberately only the word accessed by EMS, not a PSP allocation.
    """
    manifest = export.read_json(ROOT / 'layout/manifest.json')
    bindings = export.runtime_data_bindings(manifest, export.read_json(ROOT / 'layout/symbols.json'))
    runtime = manifest['runtime']
    reader = OmfReader(communals=True)
    library = runtime['libraries']['llibcr.lib']
    members = reader.split_library(Path(library['path']).read_bytes())
    accepted = {m['member']: m for m in runtime['members'] + runtime['data_members']}
    records = []
    for name in ('_ctype', '_psp', 'sys_errlist'):
        binding = bindings[name]
        member = accepted[binding['member']]
        obj = reader.read(members[member['module_index']][1])
        start, segment = binding['offset'], binding['segment']
        data = obj.segments[segment]
        extra = {}
        if name == '_ctype':
            if start != 0 or len(data) != 257 or obj.linker_fixups:
                raise ValueError('ctype contribution changed')
            size, element, verdict = len(data), 'unsigned byte[257]', 'exact_runtime_contribution'
            expression = 'complete accepted ctype.asm _DATA contribution; EOF byte plus 256 character classes'
        elif name == '_psp':
            size, element, verdict = 2, 'unsigned 16-bit PSP segment word', 'word_access_view'
            expression = 'EMS EXTRN __psp:word and word loads; not the pointed-to PSP'
            if start + size > len(data):
                raise ValueError('PSP segment word exceeds accepted data')
        else:
            public = {p['name']: p for p in obj.publics}
            maximum = int.from_bytes(data[public['_sys_nerr']['offset']:public['_sys_nerr']['offset'] + 2], 'little')
            fixups = [f for f in obj.linker_fixups if f['segment'] == segment]
            size = 4 * (maximum + 1)
            if (maximum != 37 or len(fixups) != maximum + 1 or
                    {f['offset'] for f in fixups} != set(range(start, start + size, 4)) or
                    any(f['width'] != 4 or f['loc'] != 'pointer32' for f in fixups) or start + size > len(data)):
                raise ValueError('sys_errlist pointer extent changed')
            element, verdict = 'far char pointer[38]', 'exact_runtime_pointer_table'
            expression = '4 * (sys_nerr + 1); one pointer32 relocation per admitted index 0..37'
            extra = dict(maximum_index=maximum, pointer_count=len(fixups),
                         consumer_source='src/window/alerts.c',
                         consumer_sha256=hashlib.sha256((ROOT / 'src/window/alerts.c').read_bytes()).hexdigest())
        records.append(dict(name=name, kind='runtime_view', bytes=size, expression=expression,
                            element_type=element, extent_verdict=verdict,
                            historical_allocation_claim=False, runtime_binding=binding,
                            library_sha256=library['sha256'], **extra))
    return records


def file_objects(module, rows):
    """Bind definitions absent from the external symbol registry within a placed TU.

    PUBDEF covers external linkage. MSC 6 CodeView kind 05 gives the private
    symbol's contribution-relative offset through its own OMF relocation.
    Never take offsets from the separate sizeof probe (it adds DATA).
    """
    path = module['source']
    raw = (ROOT / path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != module['source_sha256']:
        raise ValueError('stale module: ' + path)
    flags = module['flags']
    debug = flags if '/Zi' in flags else flags + ['/Zi']

    def compile_unit(options, suffix=''):
        result = compiler.compile_c(raw.decode('latin1') + suffix, module['profile'], options)
        if not result.ok:
            raise ValueError(path + ': ' + result.log)
        return OmfReader(communals=True).read(result.obj)

    obj = compile_unit(debug)
    original = obj if flags == debug else compile_unit(flags)
    locations = {p['name'].removeprefix('_'): (p['segment'], p['offset']) for p in original.publics}
    records = obj.segments['$$SYMBOLS']
    refs = {f['offset']: f for f in obj.linker_fixups if f['segment'] == '$$SYMBOLS'
            and f['target_kind'] == 'segment'}
    pos = 0
    while pos < len(records) and records[pos]:
        end = pos + 1 + records[pos]
        if records[pos+1] == 5 and pos+2 in refs:
            ref = refs[pos+2]
            name = bytes(records[pos+9:pos+9+records[pos+8]]).decode('latin1')
            off = struct.unpack_from('<H', records, pos+2)[0] + ref['displacement']
            if (any(row['name'] == name for row in rows) and
                    locations.setdefault(name, (ref['target'], off)) != (ref['target'], off)):
                raise ValueError(path + ': ambiguous data location ' + name)
        pos = end

    sizes = {r['name']: export.scalar_size(r['type']) for r in rows}
    missing = [n for n, size in sizes.items() if not size]
    if missing:
        probe = compile_unit(flags, '\n' + '\n'.join(
            f'unsigned near __extent_probe_{i} = sizeof({name});' for i, name in enumerate(missing)))
        publics = {p['name']: p for p in probe.publics}
        for i, name in enumerate(missing):
            p = publics[f'___extent_probe_{i}']
            sizes[name], = struct.unpack_from('<H', probe.segments[p['segment']], p['offset'])
    result = {}
    for row in rows:
        name = row['name']
        segment, offset = locations[name]
        size = sizes[name]
        placement = module['placements'][segment]
        for unit in (original, obj):
            definition = next(s for s in unit.segment_defs if s['name'] == segment)
            if (definition['length'] != placement['size'] or
                    unit.segments.get(segment) != original.segments.get(segment) or
                    not 0 <= offset < offset + size <= placement['size']):
                raise ValueError(path + ': inconsistent placement ' + name)
        result[row['symbol']] = dict(segment=segment, offset=offset, bytes=size)
    return dict(source_sha256=module['source_sha256'], objects=result)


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
    records += assembly_views(program)
    records += runtime_views()
    placed = export.read_json(ROOT / 'layout/manifest.json')['modules']
    private = {}
    for row in inventory['declarations']:
        if (row['kind'] == 'object' and row['role'] == 'definition' and row['scope'] == 'file'
                and row['name'] not in symbols):
            key = modules[row['path']]['key']
            if key in placed:
                private.setdefault(key, []).append(row)
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        bindings = dict(zip(sorted(private), pool.map(
            lambda key: file_objects(placed[key], private[key]), sorted(private))))
    return {'schema': 'simant-canonical-definition-extents-v1',
            'generator': 'tools/declaration_extents.py',
            'scope': 'Pinned MSC sizeof over unique current canonical C definitions, reviewed symbolic assembly emission/access views, and accepted pinned runtime-data views. Each non-C record states its extent verdict. No unknown historical allocation boundary, extern-only array size, next-symbol gap or candidate-derived expected bytes is inferred.',
            'records': sorted(records, key=lambda row: row['name']),
            'file_objects': bindings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    result = build()
    if args.write:
        OUTPUT.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n')
    elif OUTPUT.is_file() and result != export.read_json(OUTPUT):
        raise SystemExit('definition extents differ; regenerate with --write')
    count = sum(len(group['objects']) for group in result['file_objects'].values())
    print(f'Measured {len(result["records"])} canonical definition extents and placed {count} additional file objects')


if __name__ == '__main__':
    main()
