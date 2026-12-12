"""Guard UI value contracts, complete cited logic and direct-use locators.

python evidence/semantic/game-model/verify.py [--original] [--negative-controls]
This is a static evidence guard, not a new game implementation or replay oracle.
Whole-module byte/fixup/relocation equality remains tools/promote.py/validate.py.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'tools'))
import csrc

def literal_constants(families=None):
    paths=[ROOT/f'include/{f}_ids.h' for f in families] if families else sorted((ROOT/'include').glob('*_ids.h'))
    result={}
    for path in paths:
        for n,v in re.findall(r'^#define\s+(\w+)\s+(-?(?:0[xX][\da-fA-F]+|\d+))\s*$',path.read_text(),re.M):
            if n in result:raise ValueError('duplicate macro '+n)
            result[n]=int(v,0)
    return result

def normalized_sha(text):
    """Expand literal macros only; no expression folding or operator masking."""
    constants=literal_constants();tokens=[]
    for t in csrc.tokenize(text):
        if t.kind in ('ws','nl','cmt','pp'):continue
        v=str(constants[t.text]) if t.kind=='id' and t.text in constants else t.text
        expanded=csrc.tokenize(v)
        for token in expanded:
            v=token.text
            if token.kind=='num':
                try:v=str(int(v,0))
                except ValueError:pass
            tokens.append(v)
    return hashlib.sha256(' '.join(tokens).encode()).hexdigest()

def require(ok,message):
    if not ok:raise ValueError(message)

def yard_module():
    spec=importlib.util.spec_from_file_location('game_yard_refs',ROOT/'evidence/semantic/yard-model/verify.py')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def check_logic(pin,text):
    require(normalized_sha(text)==pin['normalized_tokens_sha256'],'cited complete logic changed: '+pin['function'])

def check_registry(fields,machines,yard=None):
    yard=yard or yard_module();constants=literal_constants();ours=literal_constants(['game'])
    rows=fields['domains'];byid={r['id']:r for r in rows}
    require(len(byid)==len(rows),'duplicate domain')
    require(set(byid)=={'game-tool','map-plane','map-mode','edit-mode','yard-command','speed','pause','option-index','game-type-sentinel','experiment-tool','experiment-wall','experiment-dig','experiment-ant','experiment-food','experiment-kill','experiment-scent','experiment-history','edit-scent','balloon-style','save-prompt-result','save-prompt-context','file-result','file-selector-mode','save-policy','choice-set','choice-result','menu-result','yellow-command','ribbon-mode','theme-selection','prompt-index','animation-prompt','game-type','yard-mode','menu-command','song-resource'},'domain coverage drift')
    values={v['name']:v['value'] for r in rows for v in r['values']}
    require(set(ours)<=set(values),'header macro missing from registry')
    for n,v in values.items():require(constants[n]==v,'constant value drift: '+n)
    require(len(byid['prompt-index']['values'])==26,'prompt index coverage')
    require(sorted(v['value'] for v in byid['experiment-tool']['values'])==list(range(8)),'tool coverage')
    require(sorted(v['value'] for v in byid['map-mode']['values'])==list(range(9)),'map mode coverage')
    functions={f['name']:f for f in yard.FUNCTIONS}
    pins={p['function']:p for p in fields['logic_pins']}
    for p in pins.values():
        f=functions[p['function']];require(f['path']==p['path'],'function moved: '+p['function']);check_logic(p,f['raw'])
    for r in rows:
        require(r['producers'] and r['consumers'],'missing domain entry points: '+r['id'])
        require(all(p['function'] in pins for p in r['producers']+r['consumers']),'unprotected domain entry point: '+r['id'])
    for r in fields['direct_accesses']:
        actual=yard.refs(r['symbol'])
        require(actual==r['accesses'],'direct access census drift: '+r['symbol'])
        require(all(a['function'] in pins for a in actual),'unprotected direct access logic: '+r['symbol'])
    for r in fields['storage_views']:
        d=next(d for d in yard.DEFS if d['name']==r['symbol'])
        require(normalized_sha(d['declaration'])==r['normalized_tokens_sha256'],'storage view changed: '+r['symbol'])
    for c in yard.walk_citations([fields,machines]):yard.check_citation(c)
    expected={'tool-and-pause','map-plane-and-overlay','yard-view','game-speed','option-words','game-type','experiment-menu','edit-scent','save-discard-cancel','load-game','save-game','balloon-queue','theme-round-robin','dialog-poll'}
    require({m['id'] for m in machines['machines']}==expected,'state-machine coverage drift')
    for m in machines['machines']:
        require(m['transitions'],'empty transition contract: '+m['id'])
        for t in m['transitions']:
            require(t['citations'] and t['effects'] and t['trigger'],'unlocated transition')
            require(all(c['function'] in pins for c in t['citations']),'transition references unpinned logic')
    return len(rows),len(values),len(pins)

def check_original(fields):
    # exe.load verifies immutable executable identities before reading any unit.
    import exe,functions
    oracle=exe.load()
    for pin in fields['logic_pins']:
        if 'original_sha256' not in pin:continue
        fn=functions.get(pin['function']);base,data=oracle.unit_bytes(fn['unit'])
        a=fn['seg']*16+fn['off']-base;raw=data[a:a+fn['size']]
        require(hashlib.sha256(raw).hexdigest()==pin['original_sha256'],'original extent drift: '+pin['function'])
    import resource_domains
    resource=fields['prompt_resource'];dec=resource_domains.decoder()
    payload=next(r['payload'] for r in dec.parse_records(resource['stem'])[1] if (r['kind'],r['id'])==(resource['kind'],resource['id']))
    require(payload[1]==resource['count']==26,'prompt resource count drift')
    require(hashlib.sha256(payload).hexdigest()==resource['payload_sha256'],'prompt resource bytes drift')
    return sum('original_sha256' in p for p in fields['logic_pins'])

def negative_controls(fields):
    pin=next(p for p in fields['logic_pins'] if p['function']=='SetMapModeAnt')
    yard=yard_module();text=next(f['raw'] for f in yard.FUNCTIONS if f['name']==pin['function'])
    # A renamed boundary is accepted, a changed constant/operator/branch is not.
    require('MAP_MODE_ALARM_SCENT' in text,'missing named boundary for mutation')
    for replacement in ['7','9']:
        try:check_logic(pin,text.replace('MAP_MODE_ALARM_SCENT',replacement))
        except ValueError:pass
        else:raise ValueError('changed mode boundary accepted')
    changed=text.replace('mode >= MAP_MODE_BLACK_NEST_SCENT','mode > MAP_MODE_BLACK_NEST_SCENT')
    require(changed!=text,'operator mutation was vacuous')
    try:check_logic(pin,changed)
    except ValueError:return
    raise ValueError('changed comparison accepted')

def check_experimental_death():
    """Use one machine across menu, command, raider and movement overlays."""
    import itertools
    import runpy
    import unicorn
    events = runpy.run_path(str(HERE.parent / 'events/verify.py'))
    b, machine = events['b'], events['machine']
    a, w = b.symbol_address, b.words
    s = a('simulation_lfsr_state')
    r = b.match.DGROUP_SEG * 16 + 0x7bbe
    ticks = itertools.count(0, 10)
    ui = ('WinPrintf SetSimCursor SetDefaultWindPrompt GotoMyAnt DoEditAndMapUpdateDraw '
          'UpdateEverything myBeginSong myBeginSound PictStrnDialog ZapEuMapAt '
          'DoEditUpdateDraw InvalEuMap SetEditWinTitle win_DoProxMenu win_IsWinOpen '
          'clip_Push clip_SetWin clip_Pop win_DrawBitMapAtObjNum myButton ReDrawMapEdit Feedback InvalQueenStorageDisp')
    callbacks = {name: b.Callback(0, lambda *_: 0) for name in ui.split()}
    callbacks.update({
        'MacTickCount': b.Callback(0, lambda *_: (next(ticks), 0)),
        'win_GetObjRect': b.Callback(0, lambda *_: 0, pop=4),
        'DoExpMenu': b.Callback(0, lambda *_: 7),
        'SetMyLife': b.Callback(6), 'YellowDeath': b.Callback(1),
        'GetWinner': b.Callback(2), 'SRand2': b.Callback(0), 'SRand8': b.Callback(0),
        'SRand1': b.Callback(1), 'RRand': b.Callback(1),
    })
    callbacks.update({f'SRand{1<<i}': b.Callback(0) for i in range(1, 9)})
    callbacks['DoAntMoveY'] = b.Callback(0)
    startup = machine('SeedRRand')
    startup.run(b.Case('seed', callbacks={'TickCount': b.Callback(0, lambda *_: (101, 0))}))
    vm = machine('RandYard')
    vm.run(b.Case('experimental', writes=[(a('CurGameType'), w(3)), (a('TERRAINset'), w(0)),
                  (r, startup.read(r, 4))], callbacks={k: b.Callback(0, lambda *_: 0)
                                                       for k in ('initControls', 'InvalEuMap')}))
    vm.write(a('editTileRect'), w(0, 0, 320, 240))
    vm.write(a('ExpSubStates')+3, bytes([1]))  # red worker
    vm.write(a('ExpSubStates')+6, bytes([1]))  # single tile
    vm.write(a('OptionStates'), w(0, 0, 0, 0))
    # At BP-4 observe the return IP pushed by the compiler's far stack check.
    # Record every later write to those bytes up to the consumer.
    slot = []
    changes = []
    death = b.symbol('YellowDeath')['seg']
    def on_write(cpu, access, addr, size, value, data):
        if vm.reg('ip') == 0x0d27 and vm.reg('cs') == death:
            slot[:] = [vm.reg('ss')*16 + vm.reg('bp') - 4]
        if slot and addr < slot[0]+2 and addr+size > slot[0]:
            changes.append((vm.reg('ip'), value))
    vm.cpu.hook_add(unicorn.UC_HOOK_MEM_WRITE, on_write,
                    begin=b.match.DGROUP_SEG*16+0x9500, end=b.match.DGROUP_SEG*16+0xa400)
    def advance(name, args=()):
        fn = b.functions.get(name)
        vector = b.match.vector_for(fn['unit'], fn['seg'], fn['off'])
        entry = {'seg': b.exe.MANAGER_SEG, 'off': vector.offset} if vector else fn
        vm.run(b.Case(name, args=list(args), callbacks=callbacks, observe_at_calls=False),
               preserve=True, original_entry=entry)
        return [(t['name'], t['args']) for t in vm.raw_trace]
    def fields(*names):
        return tuple(vm.word(a(n)) for n in names)

    def edit(plane, x, y, tool=None):
        # Supply the selected view and click, including the Edit double-click bit.
        ox = min(max(x-10, 0), (128 if plane == 1 else 64)-20)
        oy = min(max(y-8, 0), 49)
        vm.write(a('MapPlane'), w(plane))
        vm.write(a('MapPnt'), w(ox, oy))
        vm.write(0x81000, w(0, 0, 0, 0x2000, 16*(x-ox), 16*(y-oy), 1, 0))
        if tool is not None:
            vm.write(a('CurExpTool'), w(tool))
        return advance('processEdit', [0, 0x8100])

    assert fields('RebornX', 'RebornY', 'ListIndexA', 'ListIndexB') == (32, 12, 2, 2)
    for side, plane in [('A', 1), ('B', 2)]:
        for index in range(2):
            x, y = [vm.read(a(side+'list'+axis) + index, 1)[0] for axis in 'XY']
            edit(plane, x, y, 6)
        assert vm.read(a(side+'listT'), 2) == bytes(2)
    placement = edit(2, 33, 12, 3)
    assert ('SRand1', [8]) in placement and vm.word(s) == 45129
    advance('EditToolsMenu')
    assert fields('CurGameType', 'MeMode', 'MeType') == (1, 0, 16)
    edit(2, 33, 12)
    advance('EditToolsMenu')
    assert fields('CurGameType', 'MeMode', 'MeCmd', 'MeMoveMe') == (3, 2, 3, 1)
    trace = advance('DoAntSim')
    assert ('GetWinner', [16, 145]) in trace and ('YellowDeath', [0]) in trace
    draws = [(n, v) for n, v in trace if n.startswith(('SRand', 'RRand'))]
    before_move = [('RRand', [32]), ('SRand8', []), ('SRand1', [8]), ('SRand1', [8]),
                   ('SRand1', [150]), ('SRand1', [30])] + [('SRand4', [])]*6 + [
                   ('SRand1', [4]), ('SRand1', [128]), ('SRand32', []),
                   ('SRand256', []), ('SRand256', []), ('SRand1', [3]), ('SRand1', [8]),
                   ('SRand256', []), ('SRand256', []), ('SRand64', [])]
    assert draws[:len(before_move)] == before_move
    combat = trace[trace.index(('DoAntMoveY', [])):]
    combat_draws = [(n, v) for n, v in combat if n.startswith(('SRand', 'RRand'))]
    assert draws == before_move + combat_draws
    assert combat_draws == (
        [('RRand', [10])] + [('SRand2', []), ('SRand8', [])]*6 + [('SRand1', [5])])
    assert changes == [(0xd27, 0xd2c)], changes
    assert ('SetMyLife', [2, 32, 12, 40, 2, 42]) in trace
    assert fields('CurGameType', 'MeMode', 'MeType', 'MeHealth') == (3, 0, 40, 100)
    assert vm.read(a('LifeB') + 32*64+12, 1) == bytes([42])
    assert vm.word(s) == 20694 and vm.read(r, 4) == w(0x93cf, 0xc763)
    print('PASS: pending attack across Experimental switch, stack check supplies type 40')


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--original',action='store_true');ap.add_argument('--negative-controls',action='store_true');a=ap.parse_args()
    fields=json.loads((HERE/'fields.json').read_text());machines=json.loads((HERE/'state-machines.json').read_text())
    n,c,f=check_registry(fields,machines)
    print('PASS:',n,'domains;',c,'existing/new literal IDs;',f,'complete source functions;',len(machines['machines']),'transition contracts')
    if a.original:
        print('PASS:',check_original(fields),'hash-locked original extents and26 prompt resource indices')
        check_experimental_death()
        import declaration_cases
        declaration_cases.exercise(declaration_cases.lists)
        print('PASS: D02611 fresh and running load at capacity')
    if a.negative_controls:negative_controls(fields);print('PASS: rejected changed mode boundaries and comparison operator')
    return 0
if __name__=='__main__':
    try:raise SystemExit(main())
    except (ValueError,KeyError,StopIteration,AssertionError) as e:print('FAIL:',e,file=sys.stderr);raise SystemExit(1)
