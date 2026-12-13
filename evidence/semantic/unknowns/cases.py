"""Check paired case citations. Windows source is optional and is never fetched."""
from functools import lru_cache
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[3]
REACH = {'ordinary', 'queen-keys', 'invalid', 'excluded', 'host', 'unproven'}
STATUS = {'same', 'different-layout', 'changed', 'absent'}


@lru_cache(maxsize=256)
def _source(path):
    source = path.read_text(encoding='latin1')
    return source.splitlines(), set(re.findall(r'\w+', source))


def check_case(row, windows_root=None):
    """Check shape and location, not the interpretation or runtime reachability.

    The line identifies the function or data definition unless an anchor specifies
    a particular statement. With no Windows checkout only DOS lines are checked.
    """
    key = row['id']
    reach = row['reachability']
    assert key and isinstance(reach, list) and reach and set(reach) <= REACH, key
    assert len(set(reach)) == len(reach) and row['windows_status'] in STATUS, key
    assert row['dos'] and row['windows'] and row['inferred_purpose'].startswith('INFERRED.'), key
    for field, root in [('dos_sources', ROOT), ('windows_sources', windows_root)]:
        assert row[field], (key, field)
        for ref in row[field]:
            path, line, symbol = ref['path'], ref['line'], ref['function']
            assert path.startswith('src/') and '..' not in Path(path).parts, (key, ref)
            assert symbol and isinstance(line, int) and line > 0, (key, ref)
            if root is None:
                continue
            lines, names = _source(Path(root) / path)
            assert line <= len(lines), (key, ref)
            actual = lines[line - 1]
            if 'anchor' in ref:
                assert ref['anchor'] and ref['anchor'] in actual, (key, ref, actual)
                assert symbol in names, (key, ref)
            else:
                assert re.search(r'(?<!\w)' + re.escape(symbol) + r'(?!\w)', actual), (key, ref, actual)


def check_registry(scope, count, edge_count, windows_root=None):
    """Resolve existing edge records by id and optionally check the admitted Win16 units."""
    assert scope['dos_revision'] == 'c7c0c211' and scope['windows_revision'] == 'd2bf055d'
    rows = scope['cases']
    assert len({r['id'] for r in rows}) == len(rows) == count
    targets = None
    if windows_root is not None:
        targets = json.loads((windows_root / 'src/recovery.json').read_text(encoding='utf-8'))['targets']
    local = {'save_record_table': 'SaveGame', 'updateStamp': 'UpdateWindows',
             'nodeNext0': 'SimKidInside', 'outChance': 'SimKidInside',
             'PatchX': 'GetNearbyPatches', 'PatchY': 'GetNearbyPatches'}
    edges = {}
    for row in rows:
        check_case(row, windows_root)
        if 'edge_registry' in row:
            path = ROOT / row['edge_registry']
            if path not in edges:
                edges[path] = [r['id'] for r in json.loads(path.read_text(encoding='utf-8'))['edge_cases']]
            assert edges[path].count(row['id']) == 1, (row['id'], path)
        if targets is not None:
            for ref in row['windows_sources']:
                name = local.get(ref['function'], ref['function'])
                assert any(targets.get(key, {}).get('source') == ref['path']
                           for key in (name, '_' + name)), (row['id'], ref)
    assert sum('edge_registry' in r for r in rows) == edge_count
    checked = 'DOS and Windows citations' if targets is not None else 'DOS citations only'
    print(f'PASS: {count} static comparisons, {edge_count} DOS edge references, {checked}')
    return targets
