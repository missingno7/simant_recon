"""Trace original surface turns. With --observer and --out also check the DOS
encounters hidden by the list projection and the unsaved descriptor bytes."""
import argparse
import json
from pathlib import Path
import runpy
import sys

edge = runpy.run_path(str(Path(__file__).with_name('queen_edge.py')))
b, machine, stores = (edge[k] for k in ('b', 'machine', 'stores'))
addr = b.symbol_address


def black_edge():
    vm = machine('CheatKeys')
    for x, expected in [(125, 3), (126, 98), (127, 106)]:
        writes = stores(MeLocX=x, MeLocY=1, ListIndexA=2, simulation_lfsr_state=1)
        writes += [(addr('Alist'+k)+1, bytes([v])) for k, v in zip('XYMT', (3, 26, 2, 17))]
        edge['keys'](vm, 'B', writes)
        assert vm.read(addr('AlistX')+1, 1) == bytes([expected])
        assert vm.read(addr('AlistT')+1, 1) == bytes([17])


def late_append():
    """Recreate the reported slot 96 after QEEN but before the red pass."""
    vm = machine('CheatKeys')
    red = b.symbol('DoAntSimR')
    if red['unit'] != 'root':
        vector = b.match.vector_for(red['unit'], red['seg'], red['off'])
        red = dict(seg=b.exe.MANAGER_SEG, off=vector.offset)
    edge['keys'](vm, 'R', stores(MeLocX=64, MeLocY=32, ListIndexA=96, HealthB=100,
                                HealthR=100, Cycle=1, Barrier=80, simulation_lfsr_state=12345))
    for entry, args, expected in [
            (b.symbol('AddAntToAList'), [3, 26, 17, 2, 0], (3, 26, 2, 17)),
            (red, [], (234, 26, 2, 17)),
            (b.symbol('DoAntSimA'), [], (235, 26, 2, 18)),
            (red, [], (234, 26, 2, 18))]:
        vm.run(b.Case('late append', args), preserve=True, original_entry=entry)
        assert tuple(vm.read(addr('Alist'+k)+96, 1)[0] for k in 'XYMT') == expected
        assert vm.read(addr('LifeA')+3*64+26, 1) == bytes([17])
    assert vm.read(addr('LifeR')+43*64+26, 1) == bytes([18])


def turns():
    vm = machine('DoAntSimA')
    visits = []

    def watch(cpu, kind, a, size, value, user):
        if vm.active:
            assert size == 1
            visits.append((a, None if kind == b.uc.UC_MEM_READ else value))

    for first, last in [('YMapSeeds', 'AlistX'), ('PherMapA', 'save_record_table')]:
        vm.cpu.hook_add(b.uc.UC_HOOK_MEM_READ | b.uc.UC_HOOK_MEM_WRITE, watch,
                        begin=addr(first), end=addr(last) - 1 + (2464 if first == 'PherMapA' else 0))

    def step(x, y, mode, t, s=0, extra=(), seed=12345):
        writes = stores(ListIndexA=1, HealthR=100, HealthB=100, simulation_lfsr_state=seed, Barrier=80)
        writes += [(addr('Alist'+k), bytes([v])) for k, v in zip('XYMTS', (x, y, mode, t, s))]
        visits.clear()
        vm.run(b.Case('surface', writes=writes + list(extra)))
        return tuple(vm.read(addr('Alist'+k), 1)[0] for k in 'XYMTS')

    def check(*expected):
        physical = [(addr(name)+offset, value[0] if value else None) for name, offset, *value in expected]
        assert visits == physical, (visits, physical)

    # Reported inputs, isolated at dispatch with otherwise empty grids.
    # Eight wrapped neighbours in compass order follow the unmasked current read.
    assert step(234, 26, 2, 17) == (234, 25, 2, 16, 0)
    check(('PherMapF', 1709), ('PherMapRN', 1709),
          *(('PherMapBT', k) for k in (1708, 1740, 1741, 1742, 1710, 1678, 1677, 1676)),
          ('MapR', 2713), ('LifeR', 2713), ('LifeR', 2713, 16), ('LifeR', 2714, 0),
          ('PherMapRN', 1708))
    assert step(226, 29, 4, 148) == (225, 30, 4, 149, 0)
    check(('PherMapRT', 1581), ('MapR', 2142), ('LifeR', 2142),
          ('LifeR', 2142, 149), ('LifeR', 2205, 0))
    assert step(22, 226, 2, 51) == (22, 227, 2, 52, 0)
    check(('PherMapA', 465), ('PherMapBT', 465),
          *(('PherMapBT', k) for k in (368, 400, 401, 402, 370, 338, 337, 336)),
          ('MapA', 1635), ('LifeA', 1635), ('LifeA', 1635, 52), ('LifeA', 1634, 0),
          ('PherMapBT', 465))
    assert step(226, 54, 6, 51) == (227, 55, 6, 51, 0)
    check(('PherMapF', 1595), ('MapR', 2295), ('LifeR', 2295),
          ('LifeR', 2295, 51), ('LifeR', 2230, 0))
    step(234, 11, 7, 179)
    assert visits[0] == (addr('PherMapBT')+1701, None)  # attack follows opposite nest
    for args, target, k in [
            ((226, 31, 4, 146), 'PherMapRT', 1582),
            ((226, 34, 1, 20), 'PherMapBT', 1585),
            ((234, 31, 4, 151), 'PherMapRT', 1710),
            ((234, 25, 2, 53), 'PherMapF', 1708),
            ((234, 47, 2, 183), 'PherMapF', 1719)]:
        step(*args)
        assert visits[0] == (addr(target)+k, None)
    step(234, 26, 2, 17, extra=[(addr('PherMapF')+1709, bytes([1]))])
    check(('PherMapF', 1709))
    step(234, 26, 2, 17, seed=16)  # rest before alarm
    check()
    step(238, 13, 2, 53)
    assert visits[:2] == [(addr(name)+1766, None) for name in ('PherMapF', 'PherMapRN')]
    view = [(addr('MapPnt'), b.words(31, 7)), *stores(MapPlane=3)]
    assert step(234, 17, 2, 21, 120, extra=view) == (233, 17, 2, 22, 119)
    assert visits[-3:] == [(addr('PherMapBT')+1672, None), (addr('PherMapBT')+1672, 119),
                           (addr('PherMapRN')+1672, None)]
    # Resolve the written cells with the original viewport selector.
    visits.clear()
    vm.run(b.Case('red view', [10, 10]), preserve=True, original_entry=b.symbol('DoCalcTile'))
    check(('MapR', 2641), ('LifeR', 2641))
    assert vm.word(addr('edit_current_life_tile')) == 0x200+22
    view = [(addr('MapPnt'), b.words(15, 25)), *stores(MapPlane=1, ELayerMode=-1)]
    step(22, 226, 2, 51, extra=view)
    visits.clear()
    vm.run(b.Case('surface view', [10, 10]), preserve=True, original_entry=b.symbol('DoCalcTile'))
    check(('MapA', 1635), ('LifeA', 1635))
    assert vm.word(addr('edit_current_life_tile')) == 0x100+52
    step(234, 26, 2, 17, extra=[(addr('MapR')+2713, bytes([73]))])
    assert (addr('MapR')+2713, 72) in visits
    visits.clear()
    vm.run(b.Case('alarm', [226, 54, 40]), original_entry=b.symbol('AlarmHere2'))
    check(('PherMapF', 1595), ('PherMapF', 1595, 40))

    # Barrier turn, and a successful crossing of 255 before the byte assignment.
    step(226, 29, 4, 148, extra=[(addr('MapR')+2142, bytes([90]))])
    assert visits[:2] == [(addr('PherMapRT')+1581, None), (addr('MapR')+2142, None)]
    assert len(visits) == 3 and visits[-1][0] == addr('LifeR')+2205 and visits[-1][1]
    assert step(255, 26, 4, 18)[:2] == (0, 27)
    assert vm.read(addr('AlistX')+27, 1) == bytes([19])
    assert (addr('ExitMapB')+27, None) in visits
    assert step(22, 255, 2, 51)[:2] == (22, 0)
    assert (addr('LifeA')+1664, 52) in visits
    step(246, 29, 4, 148)
    assert visits[0] == (addr('YMapSeeds')+13, None)

    # These are link fill, outside declared objects. Exercise the physical
    # reads directly, without claiming either position in an actual recipe.
    assert addr('PherMapRN')+2048 == addr('PherMapBT')+4096 == addr('PherMapRT')-1
    assert vm.read(addr('PherMapRT')-1, 1) == bytes(1)
    assert vm.read(addr('PherMapRT')+2610, 14) == bytes(14)
    step(128, 1, 4, 148)
    assert visits[0] == (addr('PherMapRT')-1, None)
    step(162, 36, 2, 145)
    assert visits[1] == (addr('PherMapRT')+2610, None)

    # SaveRec 141 (CurGameType), offset and relocated segment. This VM uses
    # image-relative words. Check every relocated word against the S27 map.
    table = addr('save_record_table')
    assert table == addr('PherMapRT')+2624
    assert vm.read(addr('dos_files_shortage_format'), 320).index(0) == 305
    assert {p-table for p in b.exe.load().reloc_sites('S27') if table <= p < table+2464} == {
        8*i+6 for i in range(307)}
    assert vm.word(table+1132) == b.symbol('CurGameType')['off']
    step(234, 28, 2, 145)
    assert visits[1] == (table+1134, None)
    step(234, 26, 2, 145)
    assert visits[1] == (table+1133, None)
    assert visits[-1] == (table+1132, (b.symbol('CurGameType')['off']-1) & 255)
    step(234, 26, 3, 155, 100)
    assert visits[-2:] == [(table+1133, None), (table+1133, 99)]


def encounters(observer, out):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from oracle import logical_suite, semantic

    def replay(case, **options):
        expected = json.loads(logical_suite.EXPECTED.read_text())[case]
        record = semantic.record(out / case, semantic=logical_suite.CASES / (case+'.json'),
                                 observer=observer, logical=True, sound_off=True, **options)
        for key in ('command_stream_sha256', 'snapshots_sha256', 'schedule_sha256',
                    'logical_trace_sha256', 'invariants_sha256'):
            assert record[key] == expected[key], key
        return out / case / 'guest'

    # Like load_yard.py, queue distinct visits at each original entry.
    sites = []
    for name in ('StartFightA', 'GetWinner', 'FindInAList', 'DeadAntHere', 'RemoveFromAList', 'DoFightA'):
        sites.extend((b.symbol(name)['unit'], addr(name), f'visit:{name}:{i}') for i in range(16))
    guest = replay('queen-live-tail', cited_sites=sites)
    calls = []
    for line in (guest / 'logical-hits.log').read_text().splitlines():
        if ' visit:' in line:
            step, name, index = line.split(':')
            assert int(index) < 15, 'visit budget exhausted'
            calls.append((int(step.split()[0]), name))
    assert (372, 'RemoveFromAList') in calls
    assert [name for step, name in calls if step == 620] == ['StartFightA', 'FindInAList']

    # SaveRec itself is outside the logical projection. Bind its loaded address
    # using the resident DoAntSim return CS and check the first two changes.
    guest = replay('queen-live-homing', full_every=1)
    def table(step):
        path = guest / f'semantic-full.{step}.bin'
        cs = json.loads(path.with_suffix('.json').read_text())['cs']
        base = 16 * (cs - b.symbol('DoAntSim')['seg'])
        with path.open('rb') as stream:
            stream.seek(base + addr('save_record_table'))
            data = stream.read(308*8)
        assert len(data) == 308*8
        return data

    original = table(1)
    assert all(table(i) == original for i in range(2, 513))
    for step, index in [(513, 1000), (514, 999)]:
        after = table(step)
        assert [i for i in range(len(after)) if original[i] != after[i]] == [index]
        assert after[index] == original[index] - 1
        print(f'step {step} save_record_table+{index} {original[index]} -> {after[index]}')
        original = after
    print('PASS original encounters and table mutations with unchanged logical digests')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--observer', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if bool(args.observer) != bool(args.out):
        parser.error('Supply both --observer and --out for the logical-v2 diagnostics')
    black_edge()
    late_append()
    turns()
    print('PASS original surface dispatch, scent and tile aliases, byte wrap and SaveRec controls')
    if args.observer:
        encounters(args.observer, args.out)
