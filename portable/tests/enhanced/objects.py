"""Compare the native window catalog with shipped records and canonical load state."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

TEXT_OFFSET = {5: 42, 9: 42, 12: 42, 16: 46, 17: 46, 18: 46}
FIELDS = {
    'M': 'windows colours groups',
    'C': 'index bytes',
    'D': 'profile window x y width height',
    'W': 'id flags width height count purge',
    'O': ('code type flags x y width height picture group color payload_size selected_picture selected_color '
          'left top right bottom x_base y_base r_base b_base x_operand y_operand r_operand b_operand '
          'x_mode y_mode r_mode b_mode text payload'),
}
SOURCE_FIELDS = {
    **FIELDS, 'M': 'display_mode windows colours groups',
    'W': 'id flags count left top right bottom x_base y_base r_base b_base',
    'O': ('code type flags group color selected_color record_size left top right bottom '
          'x_base y_base r_base b_base text'),
    'L': 'on_demand_id',
}


def hex_bytes(value):
    return 'x' + value.hex() if value is not None else '-'


def row(tag, *values):
    return (tag, *map(str, values))


def word(data, at):
    return struct.unpack_from('<H', data, at)[0]


def words(data, at, signed=True):
    return struct.unpack_from('<4h' if signed else '<4H', data, at)


def decode(assets):
    """Read the DAT/NDX envelope and interpret the window records independently."""
    spec = importlib.util.spec_from_file_location(
        'shipped', ROOT / 'evidence/canonical/audio-track-owner/shipped_domain.py')
    shipped = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(shipped)
    ndx = (assets / 'HCEGANT.NDX').read_bytes()
    dat = (assets / 'HCEGANT.DAT').read_bytes()
    records = {}
    for offset, ident, kind, flags in struct.iter_unpack('<IHBB', ndx[20:20 + word(ndx, 0) * 8]):
        if not (kind == 0 or kind == 9 and ident <= 8):
            continue
        start = 14 + offset
        length = word(dat, start + 6)
        p = dat[start + 10:start + 10 + length]
        assert len(p) == length and (kind, ident) not in records
        if flags & 1 and p:
            p = b'\xff\xff' + p if flags & 4 else shipped.lzss(p[2:], word(p, 0))
        records[kind, ident] = p

    counts = struct.unpack_from('<HHH', records[0, 0x80])
    colours = list(struct.iter_unpack('6s', records[0, 0x81]))
    purge = records[0, 0x83]
    placements = {}
    for mode in range(9):
        if (9, mode) in records:
            placements[mode] = dict(
                (index << 8, extent) for index, extent in enumerate(
                    struct.iter_unpack('<4h', records[9, mode])) if extent[0] != -32768)
    windows = {}
    for (kind, ident), data in sorted(records.items()):
        if kind != 0 or ident >= 45:
            continue
        count = word(data, 12)
        at = 44 + count * 4
        origin = words(data, at)
        objects = []
        for index in range(count):
            stride = word(data, at + 34)
            p = data[at:at + stride]
            assert len(p) == stride >= 40
            left, top, right, bottom = words(p, 0)
            group, obj_type, flags, color, selected_color = struct.unpack_from('<BB2xHBB', p, 32)
            text = None
            if obj_type in TEXT_OFFSET:
                begin = TEXT_OFFSET[obj_type]
                text = p[begin:p.index(0, begin)]
            picture = struct.unpack_from('<h', p, 40 if obj_type == 6 else 42)[0] if obj_type in (6, 13) else -1
            selected = struct.unpack_from('<h', p, 40)[0] if obj_type == 13 else -1
            objects.append(dict(
                code=ident << 8 | index, type=obj_type, flags=flags,
                rect=(left - origin[0], top - origin[1], right - left, bottom - top),
                picture=picture, group=group, color=color, selected_color=selected_color,
                selected_picture=selected, stored_bounds=(left, top, right, bottom),
                layout=words(p, 8), operand=words(p, 16, signed=False), mode=words(p, 24),
                text=text, payload=p[40:]))
            at += stride
        assert at == len(data), (ident, at, len(data))
        windows[ident << 8] = dict(
            flags=word(data, 28), count=count, purge=purge[ident] if ident < len(purge) else -1,
            objects=objects)
    return counts, [c[0] for c in colours], placements, windows


def native_rows(decoded):
    counts, colours, placements, windows = decoded
    yield row('M', *counts)
    for index, colour in enumerate(colours):
        yield row('C', index, hex_bytes(colour))
    for mode, entries in placements.items():
        for win, extent in entries.items():
            yield row('D', mode, win, *extent)
    for win, data in windows.items():
        yield row('W', win, data['flags'], *data['objects'][0]['rect'][2:], data['count'], data['purge'])
        for obj in data['objects']:
            yield row('O', obj['code'], obj['type'], obj['flags'], *obj['rect'],
                      obj['picture'], obj['group'], obj['color'], len(obj['payload']),
                      obj['selected_picture'], obj['selected_color'], *obj['stored_bounds'],
                      *obj['layout'], *obj['operand'], *obj['mode'],
                      hex_bytes(obj['text']), hex_bytes(obj['payload']))


def source_rows(decoded, profile):
    counts, colours, placements, windows = decoded
    yield row('M', profile, *counts)
    for index, colour in enumerate(colours):
        yield row('C', index, hex_bytes(colour))
    for win, data in windows.items():
        origin = data['objects'][0]
        layout = placements.get(profile, {}).get(win, origin['layout'])
        yield row('W', win, data['flags'], data['count'], *origin['stored_bounds'], *layout)
        for obj in data['objects']:
            yield row('O', obj['code'], obj['type'], obj['flags'], obj['group'], obj['color'],
                      obj['selected_color'], 40 + len(obj['payload']), *obj['stored_bounds'],
                      *(layout if obj is origin else obj['layout']), hex_bytes(obj['text']))
        if data['purge']:
            yield row('L', win)


def compare(path, expected, fields):
    actual = [tuple(line.split()) for line in path.read_text().splitlines()]
    expected = list(expected)
    assert len(actual) == len(expected), (path, len(actual), len(expected))
    for index, (got, want) in enumerate(zip(actual, expected), 1):
        if got == want:
            continue
        if len(got) == len(want) and got[0] == want[0]:
            differences = [(field, a, b) for field, a, b in zip(fields[want[0]].split(), got[1:], want[1:])
                           if a != b]
            raise AssertionError(f'{path}:{index} ({want[:2]}), field/actual/expected: {differences}')
        raise AssertionError(f'{path}:{index}: {got} != {want}')


def run(command, log, **kwargs):
    with log.open('w') as stream:
        process = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, timeout=120, **kwargs)
    if process.returncode:
        raise RuntimeError(f'{log} (exit {process.returncode})\n' + log.read_text(errors='replace')[-6000:])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    from portable.tests.enhanced.common import check_build, sha

    build, out = args.build.resolve(), args.out.resolve()
    report = check_build(build)
    out.mkdir(parents=True, exist_ok=False)
    command = report['application_link']['command'][:]
    probe = Path(__file__).with_name('objects_probe.c')
    obj = out / 'objects-probe.o'
    run([command[0], '-std=c11', '-O2', '-g', '-Wall', '-Wextra', '-Werror', '-I' + str(ROOT),
         '-c', str(probe), '-o', str(obj)], out / 'compile.log')
    exe = out / 'simant-objects.exe'
    command[command.index('-o') + 1] = str(exe)
    command[1:1] = [str(obj), '-Wl,--wrap=win_LoadAllWindows', '-Wl,--wrap=win_UnlockWin']
    run(command, out / 'link.log', cwd=build)
    for name in ('SDL3.dll', 'simant-build-id.txt'):
        shutil.copyfile(build / name, out / name)
    shutil.copytree(build / 'runtime-bios-fonts', out / 'runtime-bios-fonts')
    assets = out / 'runtime-assets'
    shutil.copytree(build / 'runtime-assets', assets)
    decoded = decode(assets)
    profiles = {'vga': (8, '/dV'), 'ega': (0, '/dE')}
    for name, (mode, switch) in profiles.items():
        lane = out / name
        lane.mkdir()
        native, runtime = lane / 'native.txt', lane / 'source.txt'
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(('SIMANT_ENHANCED', 'SIMANT_OBJECTS'))}
        env.update(SIMANT_OBJECTS_NATIVE=str(native), SIMANT_OBJECTS_RUNTIME=str(runtime))
        switches = [switch]
        if name == 'vga':
            switches.append('--windows')  # Exercise the normal enhanced-mode asset entry point.
        else:
            env['SIMANT_ENHANCED_CONTRACTS'] = '1'  # Exercise the EGA source loader headless.
        run([str(exe), '--headless', '--deterministic', '--seed', '0', '--assets', str(assets),
             '--diagnostics-dir=' + str(lane / 'diagnostics'), *switches], lane / 'run.log', cwd=lane, env=env)
        compare(native, native_rows(decoded), FIELDS)
        compare(runtime, source_rows(decoded, mode), SOURCE_FIELDS)
    counts, colours, placements, windows = decoded
    result = dict(passed=True, windows=len(windows), objects=sum(w['count'] for w in windows.values()),
                  preloaded=sum(w['purge'] == 0 for w in windows.values()),
                  on_demand=sum(w['purge'] != 0 for w in windows.values()),
                  colours=len(colours), groups=counts[2], display_modes=[mode for mode, _ in profiles.values()],
                  offset_profiles=sorted(placements), probe_sha256=sha(probe), executable_sha256=sha(exe))
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
