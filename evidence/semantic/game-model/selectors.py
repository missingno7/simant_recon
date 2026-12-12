"""Execute the two selector fall-throughs and their nominal controls."""
from pathlib import Path
import runpy

events = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'events/verify.py'))
b, machine = events['b'], events['machine']
addr, w = b.symbol_address, b.words


def trace_local(vm, function, ip):
    """At the unchecked load, identify the last instruction to supply BP-2."""
    writes, suppliers = {}, []
    cs = b.symbol(function)['seg']

    def store(cpu, access, address, size, value, user):
        if vm.active:
            for byte in range(address, address+size):
                writes[byte] = (vm.reg('cs'), vm.reg('ip'))

    def load(cpu, address, size, user):
        if vm.reg('cs') == cs:
            slot = vm.reg('ss')*16 + vm.reg('bp') - 2
            assert writes[slot] == writes[slot+1]
            suppliers.append((*writes[slot], vm.word(slot)))

    vm.cpu.hook_add(b.uc.UC_HOOK_MEM_WRITE, store)
    vm.cpu.hook_add(b.uc.UC_HOOK_CODE, load, begin=cs*16+ip, end=cs*16+ip)
    return suppliers


def scent():
    import resource_domains
    _, records = resource_domains.decoder().parse_records('HCEGANT')
    flags = {}
    for window in (9, 13):
        payload = next(r['payload'] for r in records if r['kind'] == 0 and r['id'] == window)
        for obj in resource_domains.window_domain(payload)['objects']:
            flags[window*256+obj['index']] = obj['flags']
    choices = [n for n, value in flags.items() if n >> 8 == 13 and value & 0x10]
    assert choices == list(range(0xd02, 0xd07))
    for obj in choices:
        assert flags[obj] & 0x400
        assert select_scent(obj, flags) == obj - 0xd02
        # A non-sticky item loses proximity when the pointer leaves it.
        assert select_scent(obj, {**flags, obj: flags[obj] & ~0x400}) == 253
    vm = machine('GetSM')
    suppliers = trace_local(vm, 'GetSM', 0x1184)
    selected = addr('ExpSubStates')+5
    assert vm.read(selected, 1) == b'\0'
    fields = ['PherMapBN', 'PherMapBT', 'PherMapRN', 'PherMapRT', 'PherMapA']
    writes = [(addr(n)+63*32+31, bytes([201+i])) for i, n in enumerate(fields)]
    for poison in (0, 0xa5):
        for state in range(256):
            result = vm.run(b.Case('selector', [63, 31], writes+[(selected, bytes([state]))],
                                   registers={'stack_poison': poison}))
            assert result['return'] == (201+state if state < 5 else 0x3bbd), (state, result['return'])
            if state >= 5:
                assert suppliers.pop() == (0x3bbd, 0x10eb, 0x3bbd)
        assert vm.run(b.Case('outside', [64, 31], [(selected, b'\xff')]))['return'] == -1


def select_scent(choice, flags):
    # Feed the original translation and proximity dispatch one event per
    # win_GetEvent. Move to scent, choose an item, then leave its hotbox.
    vm = machine('DoExpMenu')
    events = iter([0xfb09, 0xfb0d, 0xfb0d])
    hits = iter([0x907, choice, 0])
    pending = iter([1, 0]*3)  # second translation is the prefetch
    held = iter([1, 1, 0])
    front = addr('clip_window_z_order')

    def object_address(m, args):
        m.set_word(0x81024, flags[m.reg('ax')])
        return (0, 0x8100)

    stubs = ('win_Close clip_Push clip_Pop clip_restrict_rect win_ObjInv win_LockWin '
             'win_UnlockWin snd_service_pending ButtonHeldInit ButtonHeldEnd kbd_poll_bios_key WinPrintf')
    cb = {n: b.Callback(0, lambda *_: 0) for n in stubs.split()}
    cb.update(win_Open=b.Callback(1, lambda m, a: m.set_word(front, a[0])),
              input_event_count=b.Callback(0, lambda *_: next(pending)),
              input_pop_event=b.Callback(2, lambda m, a: m.set_word(a[1]*16+a[0]+12, next(events))),
              hotbox_pointer_hit_id=b.Callback(0, lambda *_: next(hits)),
              win_ObjAddr=b.Callback(0, object_address),
              win_IsWinOpen=b.Callback(0, lambda *_: 1),
              win_IsWinInFront=b.Callback(0, lambda m, _: int(m.reg('ax') == m.word(front))),
              GetMousePos=b.Callback(2, lambda m, a: m.write(a[1]*16+a[0], w(20, 20))),
              win_GetObjRect=b.Callback(2, lambda m, a: m.write(a[1]*16+a[0], w(0, 0, 1, 1)), pop=4),
              win_GetObjSize=b.Callback(2, lambda m, a: m.write(a[1]*16+a[0], w(30, 20)), pop=4),
              ButtonHeld=b.Callback(0, lambda *_: next(held)))
    result = vm.run(b.Case('choose scent', [0, 0], [(addr('CurExpTool'), w(0))], callbacks=cb))
    assert result['return'] == 5
    assert next(hits, None) is None
    return vm.read(addr('ExpSubStates')+5, 1)[0]


def inspect(plane, game, life, poison):
    vm = machine('ProcMenu')
    suppliers = trace_local(vm, 'MagnifyMenu', 0x3b1)
    # Non-front Edit click at (2,3). Window/pixel and held-button services
    # are explicit boundaries. Run the real processEdit and MagnifyMenu.
    values = dict(CurGameType=game, CurGameTool=-1, CurExpTool=0, MePlane=1,
                  MapPlane=1, MeLocX=20, MeLocY=20, MeMode=0, tileWidth=16, tileHeight=16,
                  gfx_screen_width_pixels=640, gfx_screen_height_pixels=480)
    writes = [(addr(k), w(v)) for k, v in values.items()]
    writes += [(addr('MapPnt'), w(0, 0)), (addr('editTileRect'), w(0, 0)),
               (addr('Life'+'AABR'[plane])+2*64+3, bytes([life])),
               (0x81000, w(0, 0, 0, 0, 32, 48, 4, 0)), (addr('ModeStr'), w(0, 0x8200)),
               (0x82000, w(111, 0)), (0x82000+((0x35f5*4)&65535), w(222, 0)),
               (0x81020, w(0, 0, 0, 0, 0, 0, 0xfd24))]
    stubs = ('WinPrintf win_IsWinInFront win_Open font_SetFont ButtonHeldInit ButtonHeldEnd '
             'win_IsWinOpen win_Close clip_SetWin clip_Off ReDrawMapEdit '
             'win_MakeObjSelected win_MakeGroupUnselected InvalEuMap UpdateEdit CenterEdit '
             'SetMapTitle win_LockWin win_MakeObjInvisible win_UnlockWin win_YardClosed '
             'clip_Push clip_Pop DrawYard')
    callbacks = {n: b.Callback(0, lambda *_: 0) for n in stubs.split()}
    callbacks.update(myButton=b.Callback(0, lambda *_: int(game != 3)),
                     win_PrintfAtObj=b.Callback(3, lambda *_: 0),
                     win_GetObjSize=b.Callback(2, lambda m, a: m.write(a[1]*16+a[0], w(30, 20)), pop=4))
    regs = {'stack_poison': poison}
    callbacks['win_IsWinOpen'] = b.Callback(0, lambda m, _: int(m.reg('ax') == 0x1900))
    if plane == 0:
        vm.run(b.Case('Graphic', [32, 0x8100], writes, callbacks=callbacks, registers=regs))
        assert vm.word(addr('YardMode')) == 3
    else:
        vm.run(b.Case('select plane', [plane], writes, callbacks=callbacks, registers=regs),
               original_entry=b.symbol('SetMapPlane'))
    assert vm.word(addr('MapPlane')) == plane
    vm.run(b.Case('inspect', [0, 0x8100], callbacks=callbacks, registers=regs),
           preserve=True, original_entry=b.symbol('ProcEditEvent'))
    if plane == 0:
        assert suppliers == ([(0x35f5, 0x262, 0x35f5)] if game != 3 and life else [])
    return [r['args'][1] for r in vm.raw_trace if r['name'] == 'win_PrintfAtObj' and r['args'][0] == 0x1d03]


if __name__ == '__main__':
    scent()
    for fill in (0, 0xa5):
        for p in (1, 2, 3):
            assert inspect(p, 2, 16, fill) == [111]
        assert inspect(0, 3, 16, fill) == []
        assert inspect(0, 2, 0, fill) == []
        assert inspect(0, 2, 16, fill) == [222]
    print('PASS all scent bytes, ordinary Edit/Yard inspection and excluded controls')

