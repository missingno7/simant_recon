"""Read-only projection of an immutable recording onto current DOS extents.

Keep the recorded column order, including aliases. Extra current extents are
observed after those columns and have no historical comparison verdict.
"""
import copy
import hashlib
import json
import struct
from collections import defaultdict


def identity(items):
    stable = [{k: v for k, v in i.items() if k not in ('slices', 'canonical_address')}
              for i in items]
    return hashlib.sha256(json.dumps(stable, sort_keys=True).encode()).hexdigest()


def extent(item):
    return item['original_address'], item['bytes'], item['sentinel']


def bind(current, reference):
    if identity(reference['items']) != reference['identity']:
        raise ValueError('Invalid reference policy identity')
    by_extent = defaultdict(list)
    for index, item in enumerate(current['items']):
        by_extent[extent(item)].append((index, item))
    items, mapping, used, changes = [], [], set(), []
    for index, stored in enumerate(reference['items']):
        choices = by_extent.get(extent(stored), [])
        if not choices:
            raise ValueError('Unmigratable reference extent: ' + stored['name'])
        # Equal DOS extents must also resolve to identical native bytes and
        # policy. Never select one of conflicting representations arbitrarily.
        if len({json.dumps({k: i[k] for k in ('slices', 'canonical_address', 'category', 'verdict')},
                           sort_keys=True) for _, i in choices}) != 1:
            raise ValueError('Ambiguous current extent: ' + stored['name'])
        chosen_index, live = next(((n, i) for n, i in choices if i['name'] == stored['name']), choices[0])
        used.update(n for n, _ in choices)
        item = dict(copy.deepcopy(live), name=stored['name'])
        items.append(item)
        mapping.append(dict(recorded_index=index, recorded_name=stored['name'],
                            current_index=chosen_index, current_name=live['name'],
                            original_address=stored['original_address'], bytes=stored['bytes'],
                            sentinel=stored['sentinel'], recorded_category=stored['category'],
                            current_category=live['category'], recorded_verdict=stored['verdict'],
                            current_verdict=live['verdict']))
        if (stored['category'], stored['verdict']) != (live['category'], live['verdict']):
            changes.append(dict(name=stored['name'], recorded=stored['category'], current=live['category'],
                                recorded_verdict=stored['verdict'], current_verdict=live['verdict']))
    extra = [dict(copy.deepcopy(i), verdict=False) for n, i in enumerate(current['items']) if n not in used]
    groups = defaultdict(list)
    for n, item in enumerate(reference['items']):
        groups[extent(item)].append(n)
    duplicates = [indices for indices in groups.values() if len(indices) > 1]
    current['migration'] = dict(contract='dos-extent-projection-v1',
        recorded_identity=reference['identity'], current_identity=current['identity'],
        recorded_columns=len(items), current_views=len(current['items']), mapping=mapping,
        duplicate_columns=duplicates,
        newly_observed=[dict(name=i['name'], original_address=i['original_address'], bytes=i['bytes'],
                             sentinel=i['sentinel'], category=i['category'], historical_verdict='UNOBSERVED') for i in extra])
    current['items'] = items + extra
    current['identity'] = reference['identity']
    current['policy_changes'] = changes
    return current


def verify_duplicates(directory, reference, migration, expected_entries=None):
    """Check every retained hash row and every available full byte checkpoint."""
    groups = migration['duplicate_columns']
    count = len(reference['items']); row = struct.Struct('<' + 'I' * count)
    streams = {}
    for suffix in ('', '.keyboard-context-v1', '.ideal-state-v2'):
        path = directory / ('capture/observer.txt.hash' + suffix)
        entries = 0
        with path.open('rb') as source:
            while raw := source.read(row.size):
                if len(raw) != row.size:
                    raise ValueError('Truncated reference hash stream')
                values = row.unpack(raw)
                for indices in groups:
                    if len({values[n] for n in indices}) != 1:
                        raise ValueError('Nonidentical duplicate observations: ' + str((path, entries + 1, indices)))
                entries += 1
        streams[path.name] = entries
    if len(set(streams.values())) != 1 or not next(iter(streams.values())):
        raise ValueError('Incomplete duplicate observation coverage')
    if expected_entries is not None and set(streams.values()) != {expected_entries}:
        raise ValueError('Duplicate observations do not cover the recorded entry count')
    offsets = [0]
    for item in reference['items']:
        offsets.append(offsets[-1] + item['bytes'])
    frames = []
    for path in sorted((directory / 'capture').glob('observer.txt.frame.*')):
        raw = path.read_bytes()
        if len(raw) != offsets[-1]:
            raise ValueError('Truncated duplicate checkpoint')
        for indices in groups:
            if len({raw[offsets[n]:offsets[n+1]] for n in indices}) != 1:
                raise ValueError('Nonidentical duplicate checkpoint bytes: ' + str((path, indices)))
        frames.append(path.name)
    return dict(status='IDENTICAL', groups=len(groups), streams=streams, byte_checkpoints=frames,
                scope='Every retained raw and qualified fingerprint; complete bytes at every retained state checkpoint.')
