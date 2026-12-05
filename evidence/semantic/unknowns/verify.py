"""Bounded original-only experiments; no candidate or reconstructed game runs."""
import json, sys, re
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'build/current/semantic/unknowns'
OUT.mkdir(parents=True,exist_ok=True)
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
