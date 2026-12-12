"""Mode 3 and the first WaitedEnough in the hash-locked DOS main.

Unicorn does not push an interrupt frame for UC_HOOK_INTR. Model DOSBox-X's
INT 21h service save separately, with an explicit negative control. No capture
runner. --memory optionally checks an existing pre-Yard DOS foreground dump.
"""
import argparse
from itertools import product
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
events = runpy.run_path(str(HERE.parent / 'events/verify.py'))
b, machine = events['b'], events['machine']
addr, words = b.symbol_address, b.words
DS = b.match.DGROUP_SEG
D = DS * 16


def refresh(entry, width, display, pending, expired, flag):
    vm = machine(entry)
    # Pixel, window and formatting boundaries. Execute the cursor state,
    # message expiry, scene selection, population loops and dirty stores.
    stubs = ('clip_SetWin clip_Off InvertPatch win_DrawObjectNum win_DrawBitMap '
             'GRectFill ConvColor win_SetColorNum ui_draw_centered_clipped_text win_ObjFormatPrint')
    callbacks = {name: b.Callback(0, lambda *_: 0) for name in stubs.split()}
    callbacks.update(win_IsWinOpen=b.Callback(0, lambda *_: 1),
                     TickCount=b.Callback(0, lambda *_: (100, 0)),
                     win_GetObjRect=b.Callback(2, lambda m, a: m.write(a[1]*16+a[0], words(0, 0, 1, 1)), pop=4),
                     gr_BitMapSize=b.Callback(2, lambda m, a: m.write(a[1]*16+a[0], words(2, 2))))
    values = dict(YardMode=3, map_yard_redraw_pending=pending, ColonyUpdateFlag=flag,
                  gfx_screen_width_pixels=width, newMapForce=1, simulation_lfsr_state=19)
    writes = [(addr(k), words(v)) for k, v in values.items()]
    writes.extend([(addr('mapMessage'), words(1, 0)), (addr('gfx_display_mode'), bytes([display])),
                   (addr('map_message_deadline'), words(99 if expired else 100, 0)),
                   (addr('YMapPopB'), b'\x08'), (addr('YMapPopR'), b'\x04')])
    vm.run(b.Case(entry, writes=writes, callbacks=callbacks, return_kind='void'))
    # Check each run independently, including shared effects that would
    # cancel in a paired comparison. R is the CRT slot in execution-model/rng.json.
    for base, size in ((addr('simulation_lfsr_state'), 2), (D+0x7bbe, 4)):
        assert vm.written.isdisjoint(range(base, base+size))
    return vm


def paired():
    for (width, display), pending, expired, flag in product(((320, 0), (640, 0), (640, 1)), range(2), range(2), range(2)):
        full, message = [refresh(name, width, display, pending, expired, flag)
                         for name in ('UpdateYard', 'yard_refresh_message_area')]
        # Any difference from identical fixtures must be in the union of ALL
        # non-stack stores. Include anonymous memory and both generators.
        diff = {a for a in full.written | message.written if full.read(a, 1) != message.read(a, 1)}
        expected = {addr('newMapForce'), D+0x2a54, D+0x2a55}
        if flag:
            expected.add(addr('ColonyUpdateFlag'))
        if not pending:
            expected.add(D+0x2a52)
            if expired:
                expected.add(addr('mapMessage'))
        assert diff == expected, (width, display, pending, expired, flag, [hex(a) for a in diff ^ expected])
        assert full.word(addr('ColonyUpdateFlag')) == 0
        assert message.word(addr('ColonyUpdateFlag')) == flag
        assert full.word(addr('mapMessage')) == (not expired)
        assert message.word(addr('mapMessage')) == (not (pending and expired))
    print('PASS 24 mode-3 pairs: saved flag, ribbon, redraw and cursor differences only')


class Startup(b.Machine):
    """Run crt0 through the first Yard gate. Segment values are image-relative."""
    def _on_interrupt(self, cpu, number, user):
        op = self.reg('ax') >> 8
        assert number == 0x21
        if self.save_registers:
            # DOSBox-X 2026.08.31 src/dos/dos.cpp:1053-1065, after the
            # six-byte CPU frame. The 4400h call enters with SP = argv-4.
            start = self.reg('ss')*16 + self.reg('sp') - 6 - 18
            regs = 'ax bx cx dx si di bp ds es'.split()
            cpu.mem_write(start, words(*(self.reg(r) for r in regs)))
            if op == 0x44:
                self.handles.append((self.reg('ip'), self.reg('bx'), self.reg('cx'), start+2))
        self.set_reg('eflags', self.reg('eflags') & ~1)
        if op == 0x30:
            self.set_reg('ax', 5)
        elif op == 0x48:
            if self.reg('bx') == 0xff00:
                self.set_reg('bx', 0x2800)
                self.set_reg('eflags', self.reg('eflags') | 1)
                self.set_reg('ax', 8)
            else:
                self.set_reg('ax', 0x6800)
        elif op == 0x44:
            self.set_reg('dx', 0x80)
        else:
            assert op in (0x4a, 0x35, 0x25), hex(op)

    def _on_block(self, cpu, address, size, user):
        if address == addr('WaitedEnough'):
            cpu.emu_stop()
        elif address in self.stubs:
            result = address != addr('mem_init_ems_heap')
            if address == addr('win_IsWinOpen'):
                result = self.reg('ax') == 0x1900
            self.set_reg('ax', int(result))
            self._return_far()
        elif address in self.pair.vectors:
            v = self.pair.vectors[address]
            assert v.target_seg*16 + v.target_off in self.stubs
            self._jump(v.target_seg, v.target_off)


def startup(env, tail=b'', save=True):
    # Keep both real __setenvp malloc calls. Successful main services below
    # the allocated frame are boundaries. Do not initialize the slot.
    m = Startup(machine('main').pair)
    stubs = ('mem_init_ems_heap _open _close _signal res_install_cache_hook bios_probe_reset_disks '
             'IBMInitStuff db_SetDataBase snd_init_driver_once LoadMonoPats ShowIntro CustomerIDDialog '
             'NewGame MacTickCount win_NoWindowsShouldBeLocked snd_service_pending DoAntSim win_IsWinOpen')
    m.stubs = {addr(name) for name in stubs.split()}
    m.handles, m.save_registers = [], save
    m.cpu.mem_write(0x90002, words(0xa000))
    m.cpu.mem_write(0x9002c, words(0x9200))
    m.cpu.mem_write(0x90080, bytes([len(tail)]) + tail + b'\r')
    m.cpu.mem_write(0x92000, env + b'\0\0\1\0C:\\SIMANT.EXE\0')
    m.cpu.mem_write(D+0x9500, b'\xa5'*4096)
    crt = b.symbol('__astart')
    mz = b.exe.load().mz
    for name, val in dict(ss=mz.ss, sp=mz.sp, ds=0x9000, es=0x9000, cs=crt['seg'], ip=crt['off']).items():
        m.set_reg(name, val)
    m.resume = True
    while m.resume:
        m.resume = False
        m.cpu.emu_start(m.reg('cs')*16 + m.reg('ip'), 0, count=200000)
    assert m.reg('cs')*16 + m.reg('ip') == addr('WaitedEnough')
    slot = m.reg('bp') - 10
    assert slot == m.word(D+0x775f) - 26
    assert m.read(D+m.reg('sp')+4, 6) == words(slot, DS, 72)
    if save:
        assert [h[1] for h in m.handles] == [4, 3, 2, 1, 0]
        ip, bx, cx, start = m.handles[-1]
        assert ip == 0x1bf and start == D+slot and m.read(start, 4) == words(bx, cx)
    return slot, int.from_bytes(m.read(D+slot, 4), 'little')


def wait(stamp, tick, due):
    vm = machine('WaitedEnough')
    ticks = iter([tick, tick+1, tick+2])
    cb = {'TickCount': b.Callback(0, lambda *_: (next(ticks), 0))}
    result = vm.run(b.Case('wait', [0, 0x8100, 72], [(0x81000, stamp.to_bytes(4, 'little'))],
                           callbacks=cb))
    assert result['return'] == due
    expected = tick + len(vm.raw_trace) - 1 if due else stamp
    assert int.from_bytes(vm.read(0x81000, 4), 'little') == expected


def check(memory=None):
    paired()
    env = b'PATH=Z:\\\0BLASTER=A220 I7 D1 H5 P330 T6'
    slot, stamp = startup(env)
    assert (slot, stamp) == (0xa4b8, 0x7fe20000)
    assert startup(env, b' /sN')[1] == stamp
    assert startup(b'PATH=Z:\\\0X=1')[1] == 0x7ffc0000
    assert startup(env, save=False)[1] == (DS << 16 | 0x3584)
    wait(stamp, 1, True)
    wait(100, 170, False)
    wait(100, 171, True)
    print(f'PASS crt0, __cinit, main and WaitedEnough: DS:{slot:04X} = {stamp:08X}, controls differ')
    if memory:
        raw = memory.read_bytes()
        pc = addr('__astart')
        base = raw.index(b.exe.load().image[pc:pc+13]) - pc
        d = D + base
        psp = int.from_bytes(raw[d+0x7740:d+0x7742], 'little') * 16
        block = int.from_bytes(raw[psp+44:psp+46], 'little') * 16
        environment = raw[block:raw.index(b'\0\0', block)]
        tail = raw[psp+129:psp+129+raw[psp+128]]
        slot, stamp = startup(environment, tail)
        assert raw[d+0x775f:d+0x7763] == words(slot+26, d//16)
        assert raw[d+slot:d+slot+4] == stamp.to_bytes(4, 'little')
        print('PASS existing pre-Yard frame', memory)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--memory', type=Path)
    check(parser.parse_args().memory)

