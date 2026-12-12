"""Replay qeen and QEEN, including the out-of-nest reads, on SIMANT.EXE."""
from itertools import product
from pathlib import Path
import runpy

events = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'events/verify.py'))
b, machine = events['b'], events['machine']
addr, w = b.symbol_address, b.words


def stores(**values):
    return [(addr(name), w(value)) for name, value in values.items()]


def keys(vm, side, writes=None):
    for i, key in enumerate('qeen' if side == 'B' else 'QEEN'):
        vm.run(b.Case('queen', [ord(key)], writes if not i and writes else [],
                      callbacks={'WinPrintf': b.Callback(0, lambda *_: 0),
                                 'DigTile'+side: b.Callback(2)}),
               preserve=i > 0 or writes is None, original_entry=b.symbol('CheatKeys'))


def grid(side):
    vm = machine('CheatKeys')
    reads, written = [], []
    # Bind to physical neighbours, independently of the export window generator.
    targets = ('MapR', 'ExitMapR', 'LifeR') if side == 'B' else ('ExitMapB', 'LifeA', 'AlistX')
    terrain, exits, life = map(addr, targets)
    assert [addr(n+side)+4096 for n in ('Map', 'ExitMap', 'Life')] == [terrain, exits, life]

    def watch(cpu, kind, a, size, value, user):
        if vm.active:
            assert size == 1
            if kind == b.uc.UC_MEM_READ:
                reads.append(a)
            else:
                written.append((a, value))

    for base in (terrain, exits, life):
        vm.cpu.hook_add(b.uc.UC_HOOK_MEM_READ | b.uc.UC_HOOK_MEM_WRITE, watch,
                        begin=base, end=base+127)

    for x, y, tile in product((62, 63), range(64), (0x18, 0x20, 0x2f)):
        # Open in-range terrain. Column 63 has a known exit potential.
        writes = stores(MeLocX=x, MeLocY=y, MePlane=1, simulation_lfsr_state=1)
        writes += [(addr('Map'+side)+60*64, bytes(4*64)),
                   (addr('ExitMap'+side)+63*64, bytes([51])*64),
                   (terrain, bytes([tile])*128), (exits, bytes([0xcd])*128),
                   (life, bytes([0xcd])*128)]
        reads.clear()
        written.clear()
        keys(vm, side, writes)
        assert [r['args'] for r in vm.raw_trace if r['name'] == 'DigTile'+side] == [
            [x+2, y], [x+1, y], [x, y]]
        expected, sources = [], []
        seed = 1
        for column in range(x+2, 63, -1):
            k = (column-64)*64+y
            sources.append(terrain+k)
            if tile == 0x20:
                seed *= 2
                expected.append((terrain+k, seed & 7))
                if side == 'B' and y > 53:
                    seed *= 2   # S(64) does not hit in this cohort
            if y < 2:
                sources.append(terrain+k)
                value = 255 if tile == 0x18 else 254
            else:
                value = 50 if column == 64 else 0
            expected.append((exits+k, value))
        head = 0x62 if side == 'B' else 0xe2
        expected.append((life+(x-62)*64+y, head))
        if x == 63:
            expected.append((life+y, head+8))
        assert sources == reads and expected == written, (side, x, y, tile, reads, written, expected)
        assert vm.word(addr('simulation_lfsr_state')) == seed
        assert vm.word(addr('ListIndex'+side)) == 2
        for field, values in dict(X=[x+2, x+1], Y=[y, y], T=[head, head+8], M=[9, 9], S=[0, 0]).items():
            assert vm.read(addr(side+'list'+field), 2) == bytes(values)
        assert vm.read(addr('Life'+side)+(x+1)*64+y, 1) == bytes([head+8])
        assert vm.word(addr('TilesDug'+side)) == (x-61 if tile == 0x20 else 0)

    for capacity in (499, 500):
        writes = stores(MeLocX=63, MeLocY=12, simulation_lfsr_state=1)
        writes += [(addr('ListIndex'+side), w(capacity)), (life, bytes(128))]
        keys(vm, side, writes)
        assert vm.word(addr('ListIndex'+side)) == 500
        assert vm.word(addr('BlkQueens' if side == 'B' else 'RedQueens')) == 1
        assert vm.read(life+12, 1) == bytes(1)
        assert vm.read(life+76, 1) == bytes([head if capacity == 499 else 0])


def follow_pair(side):
    """Trace both directions of the partner check and the load-time deposits."""
    vm = machine('CheatKeys')
    sim = b.symbol('DoAntSim'+side)
    if sim['unit'] != 'root':
        vector = b.match.vector_for(sim['unit'], sim['seg'], sim['off'])
        sim = dict(seg=b.exe.MANAGER_SEG, off=vector.offset)
    loader = machine('DoLoadInitializations')
    life = addr('LifeR' if side == 'B' else 'AlistX')
    head = 98 if side == 'B' else 226
    visits = []

    def watch(cpu, kind, a, size, value, user):
        if user.active:
            assert size == 1
            visits.append((a, None if kind == b.uc.UC_MEM_READ else value))

    for guest in (vm, loader):
        guest.cpu.hook_add(b.uc.UC_HOOK_MEM_READ | b.uc.UC_HOOK_MEM_WRITE, watch,
                           user_data=guest, begin=life-64, end=life+4223)
    for x, y in product((62, 63, 64), (0, 12, 63)):
        h = life + (x-62)*64 + y
        t = h-64
        keys(vm, side, stores(MeLocX=x, MeLocY=y, MeMode=2, Cycle=1,
                              simulation_lfsr_state=12345))
        assert vm.read(h, 1) == bytes([head]) and vm.read(t, 1) == bytes([head+8])
        # A stale head byte forces LostHead to consult the list. The tail
        # still survives and the head repairs its own byte later in this pass.
        for stale in (False, True):
            if stale:
                vm.write(h, b'\0')
            visits.clear()
            vm.run(b.Case('pair', callbacks={'FindIn'+side+'List': b.Callback(3)}),
                   preserve=True, original_entry=sim)
            assert visits == [(t, head+8), (h, None), (t, None), (h, head)], visits
            assert [r['args'] for r in vm.raw_trace] == ([[x+2, y, head]] if stale else [])
        # DoLoadInitializations clears all grids before the three descending
        # walks. AlistX is outside the cleared region. Suppress UI and census.
        visits.clear()
        cb = {n: b.Callback(0, lambda *_: 0) for n in
              ('OverlayTileSet', 'FullCount', 'SetDefaultWindows', 'CenterEdit', 'SetDefaultWindPrompt')}
        fields = ['ListIndex'+side, *(side+'list'+f for f in 'XYT')]
        writes = stores(MeMode=2) + [(addr(n), vm.read(addr(n), 2)) for n in fields]
        loader.run(b.Case('load', writes=writes, callbacks=cb))
        # The inclusive red walk writes even its unused zero slot at (0,0).
        deposits = [(t, head+8), (h, head)]
        if side == 'B':
            deposits.append((life, 0))
        assert visits[-len(deposits):] == deposits, visits
        for a in (h, t):
            assert loader.read(a, 1) == bytes([dict(deposits)[a]])

    # One free slot. An absent tail kills the head unless its byte already
    # matches, even when the matching byte belongs to an inactive AlistX slot.
    for match in (False, True):
        keys(vm, side, stores(MeLocX=63, MeLocY=12, simulation_lfsr_state=1) +
             [(addr('ListIndex'+side), w(499)), (life+12, bytes([head+8 if match else 0]))])
        visits.clear()
        vm.run(b.Case('head only'), preserve=True, original_entry=sim)
        assert visits == [(life+12, None), (life+76, head if match else 0)], visits
        assert vm.read(addr(side+'listT')+499, 1) == bytes([head if match else 0])
        assert vm.word(addr('BlkQueens' if side == 'B' else 'RedQueens')) == int(match)

    # S=8 makes the third draw hit the head's S(64) gate. Only a head at
    # 64 can reach column 63. West steps onto its own tail, then clears it.
    for x in (62, 63, 64, 127):
        writes = stores(MeLocX=x, MeLocY=12, Cycle=1, simulation_lfsr_state=8)
        writes += [(addr(n+side), w(v)) for n, v in
                   [('TileMassX', 63), ('TileMassY', 12), ('Health', 100)]]
        keys(vm, side, writes)
        visits.clear()
        vm.run(b.Case('move', callbacks={'QueenMove'+side: b.Callback(3)}),
               preserve=True, original_entry=sim)
        assert vm.raw_trace == [dict(name='QueenMove'+side, args=[x+2, 12, head])]
        h = life + (x-62)*64 + 12
        t = h-64
        if x == 62:
            assert [(a, v) for a, v in visits if v is not None] == [
                (t, head+8), (t, head+4), (h, 0), (t, 0), (h, head+12)]
            assert vm.read(addr(side+'listX'), 2) == bytes([63, 64])
            assert vm.read(addr(side+'listT'), 2) == bytes([head+4, head+12])
        else:
            assert visits == [(t, head+8), (h, None), (t, None), (h, head)]
            assert vm.read(addr(side+'listX'), 2) == bytes([x+2, x+1])

    # Same gate at zero health. The head clears its byte before the
    # notice, without checking the tail that already ran this pass.
    keys(vm, side, stores(MeLocX=64, MeLocY=12, Cycle=1, simulation_lfsr_state=8) +
         [(addr('Health'+side), w(0))])
    visits.clear()
    vm.run(b.Case('starve', callbacks={'PictStrnDialog': b.Callback(3, lambda *_: 0)}),
           preserve=True, original_entry=sim)
    assert visits == [(life+76, head+8), (life+140, None), (life+140, 0)]
    assert vm.read(addr(side+'listT'), 2) == bytes([0, head+8])
    assert [r['name'] for r in vm.raw_trace] == ['PictStrnDialog']


def crossing():
    # Seed 16 makes the first two draws 32 and 64 (S(64)==0).
    for y in (53, 54, 63):
        vm = machine('CheatKeys')
        writes = stores(MeLocX=62, MeLocY=y, simulation_lfsr_state=16)
        writes += [(addr('MapR')+y, b'\x20'), (addr('ExitMapB')+y, b'\x20'),
                   (addr('LifeA')+y, b'\xaa'), (addr('ExitMapR')+63*64+y, b'\x09')]
        keys(vm, 'B', writes)
        assert vm.read(addr('MapR')+y, 1) == bytes([20 if y > 53 else 0])
        assert vm.read(addr('ExitMapB')+y, 1) == bytes([20 if y > 53 else 32])
        assert vm.read(addr('LifeA')+y, 1) == bytes([8 if y > 53 else 170])
        assert vm.word(addr('TilesDugR')) == int(y > 53)
        assert vm.word(addr('simulation_lfsr_state')) == (128 if y > 53 else 32)


def placement():
    # Exchange with a listed worker or nearby spider. Also enter Experimental
    # through the real menu transition. No MeLocX write at the cheat boundary.
    for plane, x, mode in product((1, 2, 3), (62, 63), (0, 1, 2)):
        if mode == 1 and plane != 1:
            continue
        vm = machine('input_dispatch_game_key')
        side = 'ABR'[plane-1]
        writes = stores(MePlane=1, MeLocX=20, MeLocY=20, MeMode=0, MeType=16,
                        MapPlane=plane, GamePaused=1, CurGameType=1, simulation_lfsr_state=1)
        writes += [(addr('LifeA')+20*64+20, b'\xff'), (addr('Map'+side)+x*64+12, b'\0')]
        writes += [(0x81000, w(0, 0, 0, 0, 0, 0, 7, 0))]
        if mode == 1:
            writes += stores(SpidX=x*16+8, SpidY=12*16+8, SpidOn=1)
        else:
            vm.run(b.Case('worker', [x, 12, 16, 2, 0], writes), original_entry=b.symbol('AddAntTo'+side+'List'))
            writes = []
        callbacks = {name: b.Callback(0, lambda *_: 0) for name in ('ZapEuMapAt', 'SetMyHealth')}
        result = vm.run(b.Case('exchange', [plane, x, 12], writes, callbacks=callbacks),
                        original_entry=b.symbol('DoLifeExchange'), preserve=not writes)
        assert result['return'] == 1
        if mode == 2:
            services = ('clip_SetWin', 'clip_Off', 'win_DoProxMenu', 'SetEditWinTitle', 'myBeginSound')
            cb = {n: b.Callback(0, lambda *_: 0) for n in services}
            cb['win_GetObjRect'] = b.Callback(2, lambda m, a: m.write(a[1]*16+a[0], w(0, 0, 1, 1)), pop=4)
            vm.run(b.Case('Experimental', [0, 0x8100], callbacks=cb),
                   original_entry=b.symbol('ProcEditEvent'), preserve=True)
            assert vm.word(addr('CurGameType')) == 3
            assert vm.read(addr('Life'+side)+x*64+12, 1) == b'\0'
        assert vm.word(addr('MeMode')) == mode
        assert [vm.word(addr(n)) for n in ('MePlane', 'MeLocX', 'MeLocY')] == [plane, x, 12]
        for key in 'QEEN':
            callbacks = {'WinPrintf': b.Callback(0, lambda *_: 0),
                         'kbd_scan_state': b.Callback(0, lambda *_: 0),
                         'kbd_read_key_code': b.Callback(0, lambda *_: ord(key))}
            vm.run(b.Case('key', callbacks=callbacks), preserve=True)
        assert vm.read(addr('AlistX')+(x-62)*64+12, 1) == b'\xe2'


if __name__ == '__main__':
    for color in 'BR':
        grid(color)
        follow_pair(color)
    crossing()
    placement()
    print('PASS 768 edge traces, queen simulation and reload, list-capacity controls, '
          'black connections, 14 player-state paths')

