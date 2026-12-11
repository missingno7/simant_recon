"""Original-only Experimental selection and held-tool boundary contracts.

Window service responses are directed inputs, not an ordinary-play reach witness.
The value registry remains fields.json; no duplicate list of tool definitions.
"""
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('event_contracts', ROOT/'evidence/semantic/events/verify.py')
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)
b = ev.b
W = b.words


def store(name, value):
    return b.symbol_address(name), W(value)


def noops(names):
    return {name: b.Callback(0, lambda *_: 0) for name in names.split()}


def rectangle(vm, args):
    vm.write(args[-1]*16+args[-2], W(20, 20, 120, 120))
    return 0


def transition(entry, mode, choice, plane=1):
    vm = ev.machine(entry)
    fields = {'CurGameType': mode, 'CurExpTool': 3, 'MeMode': 0,
              'MapPlane': plane, 'MePlane': 2, 'MeLocX': 32, 'MeLocY': 24,
              'MeType': 0x10, 'MeDir': 2, 'MeBase': 9, 'MeEggCarried': 9,
              'MeDropAlarm': 1, 'ELayerMode': 3, 'MeColor': 1,
              'RebornX': 30, 'RebornY': 22}
    cb = noops('WinPrintf clip_Push clip_SetWin clip_Pop win_SetColorFromObjNum '
               'win_DrawBitMapAtObjNum SetEditWinTitle myBeginSound myBeginSong '
               'ClearMyLife SetMyHealth ResetYellowVars SetMyLife')
    cb['win_GetObjRect'] = b.Callback(2, rectangle, register_args=('ax',), pop=4)
    cb['win_GetObjSize'] = b.Callback(2, lambda vm,a: vm.write(a[-1]*16+a[-2],W(40,40)), register_args=('ax',), pop=4)
    cb['win_IsWinOpen'] = b.Callback(0, lambda *_: 0, register_args=('cx',))
    cb['win_DoProxMenu'] = b.Callback(4, lambda *_: choice)
    cb['DoExpMenu'] = b.Callback(2, lambda *_: choice)
    # Execute the real SetExpTool, InitSpider and InitYelloAnt bodies. Life/health
    # setters and ResetYellowVars are named output boundaries, not simulated here.
    out = vm.run(b.Case(f'{entry}/mode{mode}/choice{choice}/plane{plane}',
                        writes=[store(n,v) for n,v in fields.items()], callbacks=cb,
                        return_kind='void', observe_at_calls=False))
    calls = [r['name'] for r in out['raw_trace']]
    expected_mode = 3 if mode == 1 and choice >= 0 else 1 if mode == 3 and choice == 7 else mode
    expected_tool = choice if mode == 3 and choice != -1 else 3
    assert vm.word(b.symbol_address('CurGameType')) == expected_mode
    assert vm.word(b.symbol_address('CurExpTool')) == expected_tool
    if mode == 1 and choice >= 0:
        assert vm.word(b.symbol_address('MeMode')) == 2
        assert vm.word(b.symbol_address('SpidOn')) == 1
        assert vm.word(b.symbol_address('SpidX')) == 1024
        assert vm.word(b.symbol_address('SpidY')) == 512
        assert calls.count('ClearMyLife') == 1
        assert 'myBeginSound' in calls
    if mode == 3 and choice == 7:
        assert vm.word(b.symbol_address('MeMode')) == 0
        assert vm.word(b.symbol_address('MeBase')) == 0
        assert vm.word(b.symbol_address('MeEggCarried')) == 0xFD
        assert vm.word(b.symbol_address('MeDropAlarm')) == 0
        assert vm.word(b.symbol_address('ELayerMode')) == 0xFFFF
        assert calls.count('SetMyLife') == (2 if plane == 1 else 1)
        assert 'ResetYellowVars' in calls and 'myBeginSong' in calls
    return dict(entry=entry, mode=mode, choice=choice, plane=plane,
                result_game_type=expected_mode, result_tool=expected_tool, calls=calls)


def transitions():
    return [transition(entry, mode, choice, plane)
            for entry in ('EditToolsMenu', 'MapToolsMenu')
            for mode in (1, 2, 3)
            for choice in ((-1, 0) if mode != 3 else range(-1, 8))
            for plane in ((1, 2) if mode == 3 and choice == 7 else (1,))]


def menu(proximity=None, clicked=None, current=0):
    vm = ev.machine('DoExpMenu')
    polls = []
    cb = noops('win_Open _win_SetProxItem ButtonHeldInit WinPrintf win_Close win_ObjInv ButtonHeldEnd')
    cb['win_IsWinOpen'] = b.Callback(0, lambda *_: 1)
    cb['win_IsWinInFront'] = b.Callback(0, lambda *_: 1)
    def poll(*_):
        polls.append(1)
        return int(len(polls) > 1)
    cb['kbd_poll_bios_key'] = b.Callback(0, poll)
    cb['kbd_read_key_code'] = b.Callback(0, lambda *_: 13)
    def event(vm, args):
        vm.write(args[1]*16+args[0], W(0,0,0,0,0,0,clicked if clicked is not None else 0xFB09,0))
        return 1
    cb['win_GetEvent'] = b.Callback(2, event, pop=4)
    cb['win_GetProxEvent'] = b.Callback(0, lambda *_: proximity)
    cb['ButtonHeld'] = b.Callback(0, lambda *_: 1)
    cb['win_GetObjRect'] = b.Callback(2, rectangle, register_args=('ax',), pop=4)
    cb['win_GetObjSize'] = b.Callback(2, lambda vm,a: vm.write(a[-1]*16+a[-2],W(40,40)), register_args=('ax',), pop=4)
    result = vm.run(b.Case('menu-domain', args=[100,100], callbacks=cb,
        writes=[store('CurExpTool',current), store('clip_window_z_order',0x0900)],
        observe_at_calls=False))
    expected = clicked-0x902 if clicked is not None else (proximity & 255)-2
    assert result['return'] == expected, (proximity,clicked,result['return'],expected)
    return expected


def menu_domains():
    # All shipped tool clicks. The byte sweep is deliberately synthetic: it
    # bounds the conversion, but does not assert that every prox value occurs.
    clicked = [menu(clicked=0x902+i) for i in range(8)]
    converted = [menu(proximity=i) for i in range(256)]
    assert clicked == list(range(8)) and converted == list(range(-2,254))
    # Even this wider unvalidated producer domain cannot address any gate byte.
    assert not set(converted).intersection(range(-30,-22))
    return dict(shipped_clicks=clicked, synthetic_proximity_byte_cases=256,
                synthetic_return_range=[min(converted),max(converted)],
                ordinary_invalid_tool_reachability='unresolved')


def gate_alias():
    results=[]
    for current in (-30, -23, -2, 0, 7, 253):
        vm=ev.machine('DoExpMenu')
        cb=noops('win_Open _win_SetProxItem ButtonHeldInit WinPrintf win_Close win_ObjInv ButtonHeldEnd')
        for n,v in [('win_IsWinOpen',1),('win_IsWinInFront',1),
                    ('kbd_poll_bios_key',0),('win_GetProxEvent',3),('ButtonHeld',0)]:
            cb[n]=b.Callback(0,lambda *_,value=v:value)
        def event(vm,a):
            vm.write(a[1]*16+a[0],W(0,0,0,0,0,0,0xFDFF,0))
            return 1
        cb['win_GetEvent']=b.Callback(2,event,pop=4)
        out=vm.run(b.Case('gate-index',args=[100,100],callbacks=cb,
            writes=[store('CurExpTool',current),store('clip_window_z_order',0x0900)],
            observe_at_calls=False))
        raw=vm.read(b.symbol_address('fd_3D57_0798'),8)
        expected=bytearray(8)
        assert raw==expected,(current,raw)
        assert out['return']==current
        results.append(dict(current=current,gate=raw.hex()))
    # Positive control: open the wall submenu through the real menu path, then
    # feed its low-byte event. This must execute the very store excluded above.
    vm=ev.machine('DoExpMenu');events=iter([0xFB09,0xFB0C]);held=iter([1,0])
    cb=noops('win_Open _win_SetProxItem ButtonHeldInit WinPrintf win_Close win_ObjInv ButtonHeldEnd')
    for n,v in [('win_IsWinOpen',1),('win_IsWinInFront',1),
                ('kbd_poll_bios_key',0),('win_GetProxEvent',3)]:
        cb[n]=b.Callback(0,lambda *_,value=v:value)
    def event(vm,a):
        vm.write(a[1]*16+a[0],W(0,0,0,0,0,0,next(events),0));return 1
    cb['win_GetEvent']=b.Callback(2,event,pop=4)
    cb['ButtonHeld']=b.Callback(0,lambda *_:next(held))
    cb['win_GetObjRect']=b.Callback(2,rectangle,register_args=('ax',),pop=4)
    cb['win_GetObjSize']=b.Callback(2,lambda vm,a:vm.write(a[-1]*16+a[-2],W(40,40)),register_args=('ax',),pop=4)
    vm.run(b.Case('valid-submenu-store',args=[100,100],callbacks=cb,
        writes=[store('CurExpTool',0),store('clip_window_z_order',0x0900)],observe_at_calls=False))
    assert vm.read(b.symbol_address('ExpSubStates')+1,1)==b'\1'
    assert vm.read(b.symbol_address('fd_3D57_0798'),8)==bytes(8)
    results.append(dict(current=1,submenu_store_executed=True,gate=bytes(8).hex()))
    return results


def held(tool, plane, moved, front, valid=True, start=63):
    vm = ev.machine('processExp')
    pressed = iter([1, 1, 0])
    redraws, tools = [], []
    cb = noops('DoTool ReDrawMapEdit')
    cb['myButton'] = b.Callback(0, lambda *_: next(pressed))
    cb['IsValidLocation'] = b.Callback(3, lambda *_: int(valid))
    cb['win_IsWinInFront'] = b.Callback(0, lambda *_: int(front))
    def mouse(vm, args):
        vm.write(args[1]*16+args[0], W(41 if moved else 40,20))
    cb['GetMousePos'] = b.Callback(2, mouse)
    cb['DoTool'] = b.Callback(2, lambda vm,a: tools.append(a[:]))
    cb['ReDrawMapEdit'] = b.Callback(1, lambda vm,a: redraws.append(a[0]))
    values = {'MapPlane':plane, 'CurExpTool':tool, 'main_cycle_phase':start,
              'mapXsize':1,'mapYsize':1,'tileWidth':1,'tileHeight':1,
              'experiment_repeat_phase':0}
    writes=[store(n,v) for n,v in values.items()]
    writes += [(b.symbol_address(n),W(0,0)) for n in ('MapPnt','editTileRect','map_viewport_rect')]
    vm.run(b.Case('held-tool', args=[8 if plane>1 and front else 40,20,0],
        writes=writes, callbacks=cb, return_kind='void', observe_at_calls=False))
    assert vm.word(b.symbol_address('main_cycle_phase')) == ((start+2)&65535 if plane else start)
    assert redraws == ([0,1,2] if plane else [])
    count = 0 if not plane or not valid else 1 + int(moved) + (2 if tool >= 5 else 0)
    assert len(tools) == count, (tool,plane,moved,front,len(tools),count)
    return dict(tool=tool,plane=plane,moved=moved,front=front,valid=valid,
                tool_calls=len(tools),redraws=redraws)


def held_cases():
    return [held(tool,plane,moved,front,valid,start)
            for tool in range(8) for plane in range(4)
            for moved in (False,True) for front in (False,True)
            for valid in (False,True) for start in (63,65535)]


def main():
    check_contracts()
    result = dict(transitions=transitions(), menu=menu_domains(), gate=gate_alias(), held=held_cases())
    out=ROOT/'build/current/semantic/experiment'
    out.mkdir(parents=True,exist_ok=True)
    (out/'verification.json').write_text(json.dumps(result,indent=2)+'\n')
    print('PASS:',len(result['transitions']),'mode/tool transitions; 264 menu domain cases;',len(result['held']),'held-tool cases')


def check_contracts():
    import hashlib
    doc=json.loads((ROOT/'evidence/semantic/game-model/fields.json').read_text())
    rows=doc['experiment_closure']
    assert {r['id'] for r in rows}=={'selection-writes','held-tool-phase','invalid-selection-reach','ant-action-gate'}
    for row in rows:
        assert row['category'] in {'essential_behavior','presentation','unresolved','irrelevant'}
        assert row['checks']
        if row['category']=='unresolved':assert row['missing_evidence']
        for ref in row['sources']:
            lines=(ROOT/ref['path']).read_text(encoding='utf-8').splitlines()
            a,z=ref['lines']
            assert 0<a<=z<=len(lines)
            assert hashlib.sha256('\n'.join(lines[a-1:z]).encode()).hexdigest()==ref['sha256']
    # Derive the nominal values from the authoritative domain, not another list.
    domain=next(r for r in doc['domains'] if r['id']=='experiment-tool')
    assert sorted(v['value'] for v in domain['values'])==list(range(8))
    return len(rows)


if __name__ == '__main__':
    main()
