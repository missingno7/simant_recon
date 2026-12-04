"""Dump and cross-check the native object's catalog without launching the game."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from portable.tests.enhanced.objects import FIELDS, compare, decode, native_rows


def cross_check(inventory_root, windows):
    inventory = json.loads((inventory_root / 'resource-inventory.json').read_text(encoding='utf-8'))
    records = {record['id'] << 8: record['objects']['objects'] for record in inventory['dos']
               if record.get('kind') == 0 and record['id'] < 45}
    assert records.keys() == windows.keys()
    checked = {}
    for win, rows in records.items():
        objects = windows[win]['objects']
        assert len(rows) == len(objects)
        for saved, live in zip(rows, objects):
            assert (win | saved['index']) == live['code']
            assert saved['size'] == len(live['payload']) + 40
            assert saved['type'] == live['type'] and saved['flags'] == live['flags']
            assert tuple(saved['rect_initial']) == live['stored_bounds']
            assert tuple(saved['layout_xywh']) == live['layout']
            assert saved.get('inline_text') == text(live)
            checked[live['code']] = live['type'], live['flags']
    ledger = json.loads((inventory_root / 'control-ledger.json').read_text(encoding='utf-8'))
    assert len(ledger) == len(checked)
    assert checked == {int(row['id'], 16): (row['type'], int(row['flags'], 16)) for row in ledger}
    return len(checked)


def text(obj):
    return obj['text'].decode('cp437') if obj['text'] is not None else None


def panels(windows):
    for caption, code in [('Game', 0x0000), ('Map', 0x0100), ('Yard', 0x1900)]:
        yield f'### {caption} · `0x{code:04X}`'
        yield ''
        yield '| Code | Type | Rect (x, y, w, h) | Picture | Text or format | Group |'
        yield '|---|---:|---|---:|---|---:|'
        for obj in windows[code]['objects']:
            label = text(obj)
            label = f'`{label}`' if label is not None else '—'
            picture = obj['picture'] if obj['picture'] != -1 else '—'
            rect = '(' + ', '.join(map(str, obj['rect'])) + ')'
            yield f"| `0x{obj['code']:04X}` | {obj['type']} | {rect} | {picture} | {label} | {obj['group']} |"
        yield ''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets', type=Path, required=True)
    parser.add_argument('--native', type=Path, required=True)
    parser.add_argument('--inventory', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    decoded = decode(args.assets)
    compare(args.native, native_rows(decoded), FIELDS)
    counts, colours, offsets, windows = decoded
    cross = cross_check(args.inventory, windows) if args.inventory else None
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / 'python.txt').write_text(''.join(' '.join(r) + '\n' for r in native_rows(decoded)))
    (args.out / 'panels.md').write_text('\n'.join(panels(windows)), encoding='utf-8')
    for window in windows.values():
        for obj in window['objects']:
            obj['text'] = text(obj)
            obj['payload'] = obj['payload'].hex()
    (args.out / 'objects.json').write_text(json.dumps(
        dict(counts=counts, colours=[colour.hex() for colour in colours], offsets=offsets, windows=windows),
        indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, windows=len(windows), objects=sum(w['count'] for w in windows.values()),
                          cross_checked_against_prior_inventory=cross)))


if __name__ == '__main__':
    main()
