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

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--original',action='store_true');ap.add_argument('--negative-controls',action='store_true');a=ap.parse_args()
    fields=json.loads((HERE/'fields.json').read_text());machines=json.loads((HERE/'state-machines.json').read_text())
    n,c,f=check_registry(fields,machines)
    print('PASS:',n,'domains;',c,'existing/new literal IDs;',f,'complete source functions;',len(machines['machines']),'transition contracts')
    if a.original:print('PASS:',check_original(fields),'hash-locked original extents and26 prompt resource indices')
    if a.negative_controls:negative_controls(fields);print('PASS: rejected changed mode boundaries and comparison operator')
    return 0
if __name__=='__main__':
    try:raise SystemExit(main())
    except (ValueError,KeyError,StopIteration,AssertionError) as e:print('FAIL:',e,file=sys.stderr);raise SystemExit(1)
