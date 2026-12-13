"""Semantic registry checks and bounded original-only probes; no candidate game runs."""
import argparse, json, sys, re, subprocess
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))
from evidence.semantic.unknowns.cases import check_registry
OUT=ROOT/'build/current/semantic/unknowns'

def verify_cases(windows_root):
    registry = json.loads(Path(__file__).with_name('findings.json').read_text(encoding='utf-8'))
    targets = check_registry(registry['cross_edition'], 28, 7, windows_root)
    symbols = json.loads((ROOT/'layout/symbols.json').read_text(encoding='utf-8'))['data']
    # Offered graph numbers are a permutation. A supplied 11 crosses the
    # alternate pointer table at the same relative location in both editions.
    def series(n):
        return (n & 1) * 5 + (n >> 1)
    assert sorted(map(series, range(10))) == list(range(10))
    assert symbols['AltHistGraphs']['seg'] == symbols['HistGraphColors']['seg']
    assert symbols['AltHistGraphs']['off'] + series(11)*4 == symbols['HistGraphColors']['off']
    tables = [(ROOT/'src/ui/map_scrolling.c', 'g_1832')]
    if targets is not None:
        alt, colors = targets['_AltHistGraphs'], targets['_HistGraphColors']
        assert alt['segment'] == colors['segment'] == 8
        assert alt['offset'] + series(11)*4 == colors['offset'] == 0x86c2
        tables.append((windows_root/targets['_StepDirFuncArray']['source'], 'StepDirFuncArray'))
    for path, name in tables:
        table = path.read_text(encoding='latin1').split(name+'[8]', 1)[1].split('}', 1)[0]
        assert re.findall(r'goStep\w+', table) == [
            'goStepUp','goStepNE','goStepRight','goStepSE',
            'goStepDown','goStepSW','goStepLeft','goStepNW']

def verify_static():
    """Rebuild the semantic graph and check registered residual-global claims only."""
    run=subprocess.run([sys.executable,str(ROOT/'tools/semantic.py')],cwd=ROOT,
                       capture_output=True,text=True)
    if run.returncode:
        raise RuntimeError(run.stdout+'\n'+run.stderr)
    graph=json.loads((ROOT/'build/current/semantic/program.json').read_text(encoding='utf-8'))
    registry=json.loads((ROOT/'evidence/semantic/unknowns/findings.json').read_text(encoding='utf-8'))
    symbols=json.loads((ROOT/'layout/symbols.json').read_text(encoding='utf-8'))['data']
    overrides=json.loads((ROOT/'evidence/semantic/classification-overrides.json').read_text(encoding='utf-8'))['data']
    assert graph['verified_object_fixups']
    assert graph['oracle_sha256']==registry['oracle_sha256']
    record=next(r for r in registry['records'] if r['id']=='residual-global-access-census')
    functions_by_id={f['id']:f['name'] for f in graph['functions']}
    data_by_name={d['name']:d for d in graph['data']}
    aliases=graph['data_aliases']
    report={'oracle_sha256':graph['oracle_sha256'],'verified_object_fixups':True,
            'method':'Fresh static graph only; no original-machine execution.', 'objects':[]}
    for row in record['objects']:
        name=row['symbol']; expected=row['dos']; names={name}
        changed=True
        while changed:
            changed=False
            for alias,target in aliases.items():
                alias=alias.removeprefix('_'); target=target.removeprefix('_')
                if target in names and alias not in names:
                    names.add(alias); changed=True
        edges=[e for e in graph['edges'] if e['target'].removeprefix('_') in names]
        actual={kind:sorted({functions_by_id.get(e['source'],e['source']) for e in edges if e['kind']==kind})
                for kind in ('read','write')}
        assert actual['read']==sorted(expected['readers']),(name,'readers',actual,expected)
        assert actual['write']==sorted(expected['writers']),(name,'writers',actual,expected)
        data=data_by_name[name]
        actual_saves=sorted(data.get('save_records',[]),key=lambda x:(x['index'],x['offset'],x['bytes']))
        saves=[] if expected['save_record'] is None else [expected['save_record']]
        assert actual_saves==saves,(name,'SaveRec',actual_saves,saves)
        report['objects'].append({'symbol':name,'readers':actual['read'],'writers':actual['write'],
                                  'save_records':actual_saves,
                                  'conditional_indexed_readers':row.get('conditional_indexed_readers',[]),
                                  'indexed_check':row.get('indexed_check'),
                                  'cross_version':row.get('cross_version')})
    # Arithmetic indexed aliases are separate from feasible control-flow producers.
    gate=next(r for r in record['objects'] if r['symbol']=='fd_3D57_0798')['gate']
    source=(ROOT/'src/simulation/tables.c').read_text(encoding='utf-8')
    assert re.search(r'unsigned char far fd_3D57_0798\[8\]\s*=\s*\{\s*0\s*\}\s*;',source)
    assert gate['nonzero_producer_count']==0
    assert gate['initialized_bytes']==[0]*8
    producer_audit=gate['producer_audit']
    assert producer_audit['direct_writes_to_extent']==0
    assert producer_audit['indexed_write_candidates_in_3D57_frame']==29
    assert producer_audit['conditional_nonzero_producer_count']==0
    assert producer_audit['indexed_alias_candidate_count']==1
    gate_alias_candidate=gate['indexed_alias_candidates'][0]
    assert (gate_alias_candidate['function'],gate_alias_candidate['base'],
            gate_alias_candidate['target'],gate_alias_candidate['index']) == (
                'DoExpMenu','3D57:07B6','3D57:0798','cur == -30 (0xFFE2)')
    other_candidates=[x for x in producer_audit['nearest_candidates'] if x.get('function')!='DoExpMenu']
    assert all('does not reach' in x.get('result','') or 'does not reach' in x.get('range','')
               for x in other_candidates)
    exp=data_by_name['ExpSubStates']; cur_tool=data_by_name['CurExpTool']
    assert (exp['seg'],exp['off'])==(0x3D57,0x07B6)
    assert (cur_tool['seg'],cur_tool['off'])==(0x50F6,0x104C)
    assert cur_tool['save_records']==[{'index':139,'offset':0,'bytes':2}]
    assert any(functions_by_id.get(e['source'])=='DoExpMenu' and e['target']=='ExpSubStates' and e['kind']=='write'
               for e in graph['edges'])
    menu_source=(ROOT/'src/ui/experiment_menu.c').read_text(encoding='utf-8')
    assert 'cur = CurExpTool;' in menu_source and 'ExpSubStates[cur] = n - 2;' in menu_source
    # Confirm the similarly numbered mode table is in the other data segment.
    mode=data_by_name['modeLevels']; unknown=data_by_name['fd_3D57_049E']
    assert (mode['seg'],mode['off'])==(0x50F6,0x049E)
    assert (unknown['seg'],unknown['off'])==(0x3D57,0x049E)
    assert (symbols['modeLevels']['seg'],symbols['modeLevels']['off'])==(0x50F6,0x049E)
    assert (symbols['fd_3D57_049E']['seg'],symbols['fd_3D57_049E']['off'])==(0x3D57,0x049E)
    assert any(functions_by_id.get(e['source'])=='SetModeProd' and e['target']=='modeLevels' and e['kind']=='read'
               for e in graph['edges'])
    assert not any(e['target']=='fd_3D57_049E' and e['kind'] in ('read','write') for e in graph['edges'])
    # Conditional table reads are real instructions, but ordinary index bounds stop before these objects.
    for row in record['objects']:
        for conditional in row.get('conditional_indexed_readers',[]):
            target='AltHistGraphs' if conditional['function']=='drawHistGraph' else 'clip_window_z_order'
            assert any(functions_by_id.get(e['source'])==conditional['function'] and e['target']==target and e['kind']=='read'
                       for e in graph['edges']),(row['symbol'],conditional)
    history=data_by_name['HistGraphColors']; alt=data_by_name['AltHistGraphs']
    assert (alt['seg'],alt['off'],history['seg'],history['off'])==(0x3D57,0x0852,0x3D57,0x087A)
    assert 'graph = (graph & 1) * 5 + (graph >> 1);' in (ROOT/'src/ui/history_window.c').read_text(encoding='utf-8')
    assert 'ev->code >= OBJ_HISTORY_FIRST_GRAPH_BUTTON && ev->code <= OBJ_HISTORY_LAST_GRAPH_BUTTON' in (ROOT/'src/ui/history_window.c').read_text(encoding='utf-8')
    ids=(ROOT/'include/windows_ids.h').read_text(encoding='utf-8')
    assert '#define OBJ_HISTORY_FIRST_GRAPH_BUTTON (WIN_HISTORY | 0x3)' in ids
    assert '#define OBJ_HISTORY_LAST_GRAPH_BUTTON (WIN_HISTORY | 0xc)' in ids
    assert re.search(r'int clip_window_z_order\[32\]',(ROOT/'src/graphics/clip_regions.c').read_text(encoding='utf-8'))
    assert overrides['HistGraphColors']['category']=='persistence'
    assert 'developer/experiment' not in overrides['fd_3D57_0798']['reason']
    assert 'distinct object' in overrides['fd_3D57_049E']['reason']
    report['gate']={'symbol':'fd_3D57_0798','nonzero_producer_count':gate['nonzero_producer_count'],
                    'initialized_bytes':gate['initialized_bytes'],
                    'branch_count':len(gate['branches']),
                    'producer_audit':producer_audit,
                    'indexed_alias_candidates':gate['indexed_alias_candidates']}
    report['conditional_indexed_reader_count']=sum(
        len(row.get('conditional_indexed_readers',[])) for row in record['objects'])
    report['modeLevels_address']='50F6:049E'
    report['result']='PASS'
    (OUT/'static.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print({'result':report['result'],'objects':len(report['objects']),
           'gate_nonzero_producers':report['gate']['nonzero_producer_count'],
           'arithmetic_gate_alias_candidates':len(report['gate']['indexed_alias_candidates']),
           'modeLevels':report['modeLevels_address']})

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--win-root', type=Path, help='Also check sources in this simantw_recon checkout')
mode=parser.add_mutually_exclusive_group()
mode.add_argument('--cases-only', action='store_true', help='Only check static edition comparisons')
mode.add_argument('--static-only', action='store_true', help='Check comparisons and rebuild the DOS graph')
args=parser.parse_args()
verify_cases(args.win_root)
if args.cases_only:
    raise SystemExit(0)
OUT.mkdir(parents=True,exist_ok=True)
if args.static_only:
    verify_static()
    raise SystemExit(0)

sys.path.insert(0,str(ROOT/'tools'))
import behavior as b
import functions

def machine(name):
    return b.Machine(SimpleNamespace(function=functions.get(name),vectors={},delegate={},
        identity={'oracle_sha256':b.exe.load().sha256}))
def at(n): return b.symbol_address(n)
def zero(m,a): return 0
def pointer(m,a): return (0,0x7000)

report={'oracle_sha256':b.exe.load().sha256,'scope':'Constructed inputs, original machine code only. Callbacks model EMS/allocator boundaries; the cursor probe executes only 059F..05CB, not the complete ISR. No external API identity or universal reachability follows from the empty-entry checks.',
        'empty':[], 'ems':[], 'cursor':[]}
registry=json.loads((ROOT/'layout/symbols.json').read_text())['code']
census={'functions':[{'name':name} for name in sorted(registry)
    if not registry[name].get('alias_of') and re.fullmatch(r'(?:f_|o[0-9]+_)[0-9A-F]{4}_[0-9A-F]{4}',name)]}
for row in census['functions']:
    m=machine(row['name'])
    for ax in (0,0x55AA,0xFFFF):
        result=m.run(b.Case(row['name'],args=[7,0xAAAA,0x5555,0xFFFF],return_kind='void',registers={'ax':ax}))
        effects,_=m.semantic_effects(m.written)
        assert not effects,(row['name'],effects)
    report['empty'].append({'name':row['name'],'cases':3,'nonstack_writes':0,
                            'calls':result['raw_trace']})

m=machine('db_init_ems_cache')
reserve=at('db_ems_reserved_page_count')
callbacks={
    'ems_initialize':b.Callback(0,lambda m,a:1),
    'ems_query_page_counts':b.Callback(0,zero),
    'ems_query_page_frame':b.Callback(0,zero),
    'ems_allocate_pages':b.Callback(1,lambda m,a:0x1234),
    'ems_set_handle_name':b.Callback(3,zero),
    'ems_map_page':b.Callback(3,zero),
    'mem_hook_ralloc':b.Callback(5,pointer),
    'atexit':b.Callback(2,zero)}
for kept in (0,1,7,8,16):
    for free in (0,7,8,15,16,24,32):
        for size in (1,0x4000,0x1C001,0x20000,0x7FFFF):
            requested=(size+0x3FFF)>>14
            allocated=min(requested,free-kept)
            result=m.run(b.Case('reserve EMS pages',args=[size&65535,size>>16],return_kind='s16',callbacks=callbacks,
                writes=[(at('ems_version'),b'\x40'),(at('ems_free_page_count'),b.words(free)),
                        (at('ems_page_frame_pointer'),b.words(0,0xE000)),
                        (reserve-4,b.words(0,0,kept)),(0x70000,b.words(0,0x7100)),(0x71000,bytes(6*64))]))
            allocation=[r['args'][0] for r in result['raw_trace'] if r['name']=='ems_allocate_pages']
            assert allocation==([allocated] if allocated>=8 else []),(kept,free,size,allocation)
            assert result['return']==int(allocated>=8)
            report['ems'].append({'reserved_pages':kept,'free_pages':free,'requested_bytes':size,
                                  'allocated_pages':allocation,'return':result['return']})

m=machine('timer_input_interrupt')
seg=functions.get('timer_input_interrupt')['seg']
stop=seg*16+0x5CB
def stop_at_boundary(cpu,address,size,userdata):
    # Explicit bounded-region exit: no instruction at or beyond 05CB executes.
    if address==stop: m._return_far()
hook=m.cpu.hook_add(b.uc.UC_HOOK_CODE,stop_at_boundary,begin=stop,end=stop)
for initial in range(256):
    for drawn in (0,1):
        for suppressed in (0,1):
            for lock in (0,1):
                result=m.run(b.Case('cursor retry branch',return_kind='void',
                    callbacks={'mouse_show_cursor':b.Callback(0,zero)},writes=[
                        (at('cursor_reshow_shift_state'),bytes([initial])),(at('cursor_drawn_flag'),bytes([drawn])),
                        (at('kbd_pointer_suppressed'),bytes([suppressed])),(at('gfx_cursor_draw_lock'),bytes([lock])),
                        (at('cursor_update_lock'),b'\0')]),original_entry={'seg':seg,'off':0x59F})
                expected=int(initial<2 and (drawn or not suppressed) and not lock)
                shown=sum(r['name']=='mouse_show_cursor' for r in result['raw_trace'])
                state=m.read(at('cursor_reshow_shift_state'),1)[0]
                assert shown==expected,(initial,drawn,suppressed,lock,result)
                assert state==(1 if initial<2 else initial>>1)
                report['cursor'].append({'initial':initial,'drawn':drawn,'suppressed':suppressed,
                    'draw_lock':lock,'show_calls':shown,'state_after_bounded_region':state})
m.cpu.hook_del(hook)
(OUT/'bounded.json').write_text(json.dumps(report,indent=2)+'\n')
print({k:len(v) if isinstance(v,list) else v for k,v in report.items()})
