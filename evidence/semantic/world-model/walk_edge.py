"""Check the cross-plane self test and its callers in the original DOS image."""
from itertools import product

from queen_edge import addr, b, machine, stores, w


def walk(plane):
    vm = machine('processEdit')
    start = addr('LifeR' if plane == 2 else 'AlistX')
    assert start == addr('Life' + 'ABR'[plane-1]) + 4096
    visits = []

    def watch(cpu, kind, a, size, value, user):
        if vm.active:
            assert kind == b.uc.UC_MEM_READ and size == 1
            visits.append(a)

    vm.cpu.hook_add(b.uc.UC_HOOK_MEM_READ | b.uc.UC_HOOK_MEM_WRITE, watch,
                    begin=start, end=start+4095)

    def target(x, y):
        if plane == 2:
            return addr('LifeR') + 64*(x-64) + y
        block, slot = divmod(64*(x-64) + y, 1001)
        return addr('Alist' + 'XYMTS'[block]) + slot

    # Distinguish the address from the result. A constant false result on
    # empty bytes alone would not demonstrate the effective address.
    for x, y in product(range(64, 128), range(64)):
        a = target(x, y)
        visits.clear()
        marker = (0, 253, 254, 255)[y % 4]
        writes = stores(MePlane=plane, MeMode=0) + [(a, bytes([marker]))]
        result = vm.run(b.Case('self', [plane, x, y], writes),
                        original_entry=b.symbol('IsItYellow'))
        assert visits == [a] and result['return'] == int(marker >= 254), (plane, x, y, visits)

    # Supply a classified click and service boundaries. Run the actual
    # IsItYellow, GetLife and SetGoalsY. Include both sides of each seam.
    for k, marker, held in product((0, 160, 1000, 1001, 2001, 2002, 3002, 3003, 4003, 4004, 4095),
                                   (0, 253, 254, 255), (False, True)):
        x, y = 64 + k//64, k % 64
        visits.clear()
        cb = {n: b.Callback(0, lambda *_: 0) for n in
              ('WinPrintf', 'win_IsWinInFront', 'AntMenu', 'CenterAnt', 'MagnifyMenu')}
        cb.update(myButton=b.Callback(0, lambda *_: int(held)), GetLife=b.Callback(3),
                  SetGoalsY=b.Callback(3))
        writes = stores(CurGameType=1, CurGameTool=-1, MeMode=0, MapPlane=1, MePlane=plane,
                        MeMoveMe=0, MeCmd=4, tileWidth=16, tileHeight=16)
        writes += [(addr('MapPnt'), w(0, 0)), (addr('editTileRect'), w(0, 0)),
                   (0x81000, w(0, 0, 0, 0, x*16, y*16, 4, 0)), (target(x, y), bytes([marker]))]
        vm.run(b.Case('click', [0, 0x8100], writes, callbacks=cb))
        assert visits == [target(x, y)]
        calls = [r['name'] for r in vm.raw_trace if r['name'] not in
                 ('WinPrintf', 'win_IsWinInFront', 'myButton')]
        if held:
            assert calls == ['AntMenu' if marker >= 254 else 'MagnifyMenu']
        elif marker >= 254:
            assert calls == ['GetLife', 'CenterAnt']
        else:
            assert calls == ['SetGoalsY']
            assert [vm.word(addr(n)) for n in ('MeGoalPlane', 'MeGoalX', 'MeGoalY')] == [1, x, y]
        moving = not held and marker < 254
        assert vm.word(addr('MeMoveMe')) == int(moving)
        assert vm.word(addr('MeCmd')) == (0 if moving else 4)


if __name__ == '__main__':
    for nest in (2, 3):
        walk(nest)
    print('PASS 8192 cross-plane byte reads and 176 Edit dispatch controls')
