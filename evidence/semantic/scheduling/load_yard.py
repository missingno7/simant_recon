"""Revisit original entries already consumed by startup in load-yard-over-map."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from oracle import capture, logical_suite, semantic


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--observer', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    capture.hidden_desktop.install()
    case = 'load-yard-over-map'
    expected = json.loads(logical_suite.EXPECTED.read_text())[case]
    symbols = json.loads((ROOT / 'layout/symbols.json').read_text())['code']
    # Each non-line probe is retired on its first match. Queue separate
    # labels at the same relocated entry for successive visits. Keep this
    # diagnostic tape separate from the suite's first-hit measurements.
    names = ('DoLoadInitializations FullCount CountAnts PictStrnDialog PictureDialog '
             'win_Close win_redraw_exposed_windows win_DrawMapWindow MapToYard '
             'SetYardMode win_Swap win_DrawYardWindow SetDefaultWindows YardToMap').split()
    sites = []
    for name in names:
        fn = symbols[name]
        for i in range(64):
            sites.append((fn['unit'], 16*fn['seg'] + fn['off'], f'visit:{name}:{i}'))
    record = semantic.record(args.out, semantic=logical_suite.CASES / (case + '.json'),
                             observer=args.observer, logical=True, sound_off=True, cited_sites=sites)
    for key in ('command_stream_sha256', 'snapshots_sha256', 'schedule_sha256',
                'logical_trace_sha256', 'invariants_sha256'):
        assert record[key] == expected[key], key
    visits = []
    for line in (args.out / 'guest/logical-hits.log').read_text().splitlines():
        if line.startswith('1 visit:'):
            _, name, index = line.split(':')
            assert int(index) < 63, 'visit budget exhausted for ' + name
            visits.append(name)
    start = visits.index('DoLoadInitializations')
    stop = visits.index('SetDefaultWindows', start)
    census = visits[start:stop]
    assert census == (
        'DoLoadInitializations FullCount CountAnts PictStrnDialog PictureDialog '
        'win_Close win_redraw_exposed_windows win_DrawMapWindow win_DrawMapWindow '
        'MapToYard SetYardMode win_Swap win_DrawYardWindow win_DrawYardWindow '
        'win_DrawYardWindow SetYardMode win_DrawYardWindow win_Swap win_DrawYardWindow '
        'win_DrawYardWindow PictStrnDialog PictureDialog win_Close win_redraw_exposed_windows '
        'win_DrawYardWindow win_DrawYardWindow').split(), census
    back = visits.index('YardToMap', stop)
    assert visits[back+1:back+3] == ['win_Swap', 'win_DrawMapWindow'], visits[stop:]
    print('PASS two swaps during census before default windows restore Map')


if __name__ == '__main__':
    main()
