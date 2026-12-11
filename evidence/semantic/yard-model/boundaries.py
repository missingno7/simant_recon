"""Index/length accounting on original yard instructions; no candidate patches."""
import importlib.util
import json
from pathlib import Path
import re
import struct

ROOT=Path(__file__).resolve().parents[3]
spec=importlib.util.spec_from_file_location('event_contracts',ROOT/'evidence/semantic/events/verify.py')
ev=importlib.util.module_from_spec(spec);spec.loader.exec_module(ev)
b=ev.b
W=b.words


def store(name,value):return b.symbol_address(name),W(value)


def noops(names):return {n:b.Callback(0,lambda *_:0) for n in names.split()}


def accesses(vm,names):
    spans={n:(b.symbol_address(n),2*length) for n,length in names.items()}
    result={n:set() for n in names}
    def observe(cpu,kind,address,size,value,unused):
        if not vm.active:return
        for n,(base,length) in spans.items():
            if base<=address<base+length:
                assert size in (1,2) and (address-base)%2==0
                result[n].add((address-base)//2)
    # Keep hooks scoped to data ranges: the pinned Unicorn version misexecutes
    # a far CRT call with a global MEM_READ hook (384C:02DF instead of29F4:02DF).
    for base,length in spans.values():
        vm.cpu.hook_add(b.uc.UC_HOOK_MEM_READ|b.uc.UC_HOOK_MEM_WRITE,observe,begin=base,end=base+length-1)
    return result


def sprite_arrays():
    counts={'yard_rain_anim_indices':15,'yard_black_swarm_anim_indices':17,'yard_red_swarm_anim_indices':17}
    reports=[]
    for existing in (False,True):
        vm=ev.machine('DrawRain');seen=accesses(vm,counts)
        cb=noops('hanim_SetObjectPos hanim_RemoveAnimObject')
        cb['hanim_AddAnimObject']=b.Callback(6,lambda *_:42)
        cb['SRand1']=b.Callback(1,lambda *_:0)
        writes=[(b.symbol_address(n),W(*([20 if existing else -1]*v))) for n,v in counts.items()]
        writes+=[store('gfx_screen_width_pixels',640)]
        vm.run(b.Case('rain-range',writes=writes,callbacks=cb,return_kind='void',observe_at_calls=False))
        assert seen['yard_rain_anim_indices']==set(range(14))
        assert vm.word(b.symbol_address('yard_rain_anim_indices')+28)==(20 if existing else 65535)
        reports.append(dict(kind='rain',existing=existing,indices=sorted(seen['yard_rain_anim_indices'])))
    for count,stock in [(0,0),(1,1),(15,15),(16,16),(17,17),(50,50),(32767,32767),(-1,20),(20,-1),(20,1)]:
        vm=ev.machine('DrawSwarm');seen=accesses(vm,counts)
        cb=noops('hanim_SetObjectPos hanim_RemoveAnimObject')
        cb['hanim_AddAnimObject']=b.Callback(6,lambda *_:42)
        cb['SRand1']=b.Callback(1,lambda *_:1)
        cb['SRand16']=b.Callback(0,lambda *_:10)
        writes=[(b.symbol_address(n),W(*([20]*v))) for n,v in counts.items()]
        writes += [store(n,v) for n,v in {'MapMode':0,'SwarmCntB':count,'SwarmCntR':count,
                   'QueenStorageB':stock,'QueenStorageR':stock,'gfx_screen_width_pixels':640}.items()]
        writes += [(b.symbol_address(n),bytes(50)) for n in ('SwarmXB','SwarmYB','SwarmXR','SwarmYR')]
        vm.run(b.Case('swarm-range',writes=writes,callbacks=cb,return_kind='void',observe_at_calls=False))
        for name in counts:
            if 'swarm' in name:
                assert seen[name]==set(range(16))
                assert vm.word(b.symbol_address(name)+32)==20
        reports.append(dict(kind='swarm',count=count,stock=stock,indices=list(range(16))))
    # Cleanup includes rain slot14; creation and rendering boundaries are explicit.
    vm=ev.machine('Draw_SimYard');seen=accesses(vm,counts)
    cb=noops('EraseYardCursor DrawDog DrawMower DrawSwarm DrawAnimYardMessage hanim_RenderAnimSet DrawYardCursor hanim_RemoveAnimObject')
    writes=[(b.symbol_address(n),W(*([20]*v))) for n,v in counts.items()]
    writes += [(b.symbol_address('yardAnimHandle'),W(0,0x8100))]
    writes += [store(n,0) for n in ('CatOn','BirdOn','RainOn','ForSaleState','BoyHere')]
    vm.run(b.Case('rain-cleanup',args=[0,0],writes=writes,callbacks=cb,return_kind='void',observe_at_calls=False))
    assert seen['yard_rain_anim_indices']==set(range(15))
    assert vm.read(b.symbol_address('yard_rain_anim_indices'),30)==W(*([-1]*15))
    reports.append(dict(kind='rain-cleanup',indices=list(range(15))))
    return reports


def grass():
    vm=ev.machine('InitGrassMap');seen=accesses(vm,{'GrassMap':12})
    vm.run(b.Case('grass-init',return_kind='void'))
    assert seen['GrassMap']==set(range(12))
    assert vm.read(b.symbol_address('GrassMap'),24)==W(0,0,0,*([-1]*9))
    for x in range(12):
        for y in range(16):
            vm=ev.machine('NotMowed')
            vm.run(b.Case('grass-bit',args=[x,y],writes=[(b.symbol_address('GrassMap'),W(*([-1]*12)))]))
            assert vm.word(b.symbol_address('GrassMap')+2*x)==(65535^(1<<y))
    # Original GetMowDir validates every neighboring coordinate before NotMowed.
    for x in range(12):
        for y in range(16):
            vm=ev.machine('GetMowDir');cb=noops('SendBoyMsg')
            touched=[]
            def queried(vm,a):
                assert 0<=a[0]<12 and 0<=a[1]<16,a
                touched.append(a[:]);return 0
            cb['NotMowed']=b.Callback(2,queried)
            vm.run(b.Case('grass-neighbors',args=[x,y],callbacks=cb,observe_at_calls=False))
            assert touched
    return dict(columns=12,bits_per_column=16,bit_cases=192,neighbor_cases=192)


def tables():
    fields=json.loads((ROOT/'evidence/semantic/yard-model/fields.json').read_text())['fields']
    records={r['symbol']:r for r in fields if r['kind']=='static_table' and r['id'].startswith('src/simulation/yard.c::')}
    source=(ROOT/'src/simulation/yard.c').read_text()
    result={}
    vm=ev.machine('SimKidInside')
    for name,row in records.items():
        match=re.search(r'\b'+re.escape(name)+r'\[\d+\]\s*=\s*\{([^}]+)\};\s*/\*\s*([0-9A-Fa-f]+)',source)
        if not match:continue
        values=[int(n,0) for n in match[1].split(',') if n.strip()]
        width=row['logical_byte_length']//row['dimensions'][0]
        raw=b''.join((n%(1<<(8*width))).to_bytes(width,'little') for n in values)
        address=b.match.DGROUP_SEG*16+int(match[2],16)
        assert vm.read(address,len(raw))==raw,name
        result[name]=dict(values=values,width=width,address=address,length=row['dimensions'][0])
    return result


def scripts():
    t=tables();nodes={0,21};changed=True  # InitSimYard and outdoor return-to-house assignments
    while changed:
        before=set(nodes)
        for node in list(nodes):
            if node<30:
                nodes.update(t[n]['values'][node] for n in ('nodeNext0','nodeNext1','nodeNext2'))
            else:nodes.add(t['outNext']['values'][node-30])
        changed=nodes!=before
    assert not (set(range(16,20))|{36,37}) & nodes
    cases=0
    for node in sorted(nodes):
        samples=range(t['nodeLen']['values'][node]+1) if node<30 else range(1)
        for sample in samples:
            vm=ev.machine('SimKidInside')
            cb=noops('SendBoyMsg myBeginSound')
            cb['SRand1']=b.Callback(1,lambda *_:1)
            writes=[store(n,v) for n,v in {'ForSaleState':0,'NodeNum':node,'NodeCnt':sample-1,
                    'MapMode':1,'YardMode':2,'BpopT':0,'RpopT':0}.items()]
            writes += [(b.symbol_address('CurYardPnt'),W(11,15))]
            vm.run(b.Case('node-sample',writes=writes,callbacks=cb,return_kind='void',observe_at_calls=False))
            for col,out in [('F','BoyFrame'),('X','BoyX'),('Y','BoyY')]:
                name=f'kid{col}{node}' if node<30 else f'out{col}'
                index=sample if node<30 else node-30
                assert index<t[name]['length'],(name,index)
                assert vm.word(b.symbol_address(out))==(t[name]['values'][index]&65535),(node,sample,out)
            cases+=1
    return dict(reachable_nodes=sorted(nodes),sample_cases=cases,
                table_count=len(t),zero_entries_are_terminators=False)


def creature_ring():
    cases=0
    for entry in ('StorePillarMap','ReplacePillarMap'):
        for direction in range(4):
            for x,y in [(-1,0),(0,-1),(0,0),(5,5),(6,6),(127,63),(128,63),(127,64)]:
                vm=ev.machine(entry);seen=accesses(vm,{'PillarMap':6})
                vm.run(b.Case('pillar-ring',args=[x,y],writes=[store('PillDir',direction)],return_kind='void'))
                expected={(x if direction&1 else y)%6} if 0<=x<128 and 0<=y<64 else set()
                assert seen['PillarMap']==expected,(entry,direction,x,y,seen)
                cases+=1
    return dict(cases=cases,ring_indices=list(range(6)))


def sow():
    cases=0
    for direction in range(8):
        for turn in range(3):
            vm=ev.machine('DoSow');rolls=iter([1,0]*3)
            cb={'SRand4':b.Callback(0,lambda *_:next(rolls)),
                'SRand1':b.Callback(1,lambda *_:turn)}
            writes=[(b.symbol_address(n),W(*([v]*3))) for n,v in
                    [('SowDir',direction),('SowX',64),('SowY',32),('SowSave',0)]]
            writes += [(b.symbol_address(n),bytes(8192)) for n in ('MapA','LifeA')]
            vm.run(b.Case('sow-turn',writes=writes,callbacks=cb,return_kind='void',observe_at_calls=False))
            assert vm.read(b.symbol_address('SowDir'),6)==W(*([(direction+turn-1)&7]*3))
            cases+=1
    return dict(cases=cases,slots=[0,1,2],direction_range=[0,7])


def sprite_offsets():
    source=(ROOT/'src/ui/yard_window.c').read_text()
    names=('kidX','kidY','dogWalkX','dogWalkY','catOfs')
    data=[];offset={}
    for name in names:
        match=re.search(r'\b'+name+r'\[\d+\]\s*=\s*\{([^}]+)\}',source)
        offset[name]=len(data)
        data.extend(int(n.strip()) for n in match[1].split(',') if n.strip())
    vm=ev.machine('DrawDog')
    assert vm.read(b.match.DGROUP_SEG*16+0x2A56,len(data))==bytes(n&255 for n in data)
    cases=0
    def at(name,index):
        assert 0<=offset[name]+index<len(data)
        return data[offset[name]+index]
    groups=[('DrawSimKid','BoyFrame',list(range(12))+list(range(20,24))+list(range(100,112))+[200,201,900,901,902,903]),
            ('DrawDog','DogFrame',list(range(12))+list(range(100,104))),
            ('DrawSimCat','CatFrame',list(range(6))+list(range(10,13))+list(range(20,30)))]
    for entry,field,frames in groups:
        for frame in frames:
            vm=ev.machine(entry);positions=[]
            cb={'hanim_AddAnimObject':b.Callback(6,lambda vm,a:positions.append(a[2:4]) or 1)}
            writes=[store(n,v) for n,v in {field:frame,'BoyX':100,'BoyY':100,'DogX':100,'DogY':100,
                'CatX':100,'CatY':100,'ForSaleState':0,'GamePaused':1,'BoyMessOn':0,'gfx_screen_width_pixels':640}.items()]
            writes += [(b.symbol_address('map_viewport_rect'),W(0,0,500,300)),
                       (b.symbol_address('yardBalloon'),W(0,0))]
            vm.run(b.Case('sprite-offset',writes=writes,callbacks=cb,return_kind='void',observe_at_calls=False))
            x=y=0
            if entry=='DrawSimKid':
                if frame<12:x,y=at('kidX',frame),at('kidY',frame)
                elif frame<24:x,y=at('kidX',frame+4),at('kidY',frame-4)
                elif frame<200:x,y=at('kidX',frame-68),at('kidY',frame-68)
            elif entry=='DrawDog':
                if frame<12:x,y=at('dogWalkX',frame),at('dogWalkY',frame)
                else:x,y=at('kidX',frame-20),at('kidX',frame-16)
            elif frame>=10:
                if frame<20:x,y=at('catOfs',frame+2),at('catOfs',frame+6)
                else:x,y=at('catOfs',frame),at('catOfs',frame+10)
            assert positions==[[100+x,100+y]],(entry,frame,positions,x,y)
            cases+=1
    return dict(cases=cases,contiguous_bytes=len(data),max_cat_index=39)


def check_registry():
    import hashlib
    doc=json.loads((ROOT/'evidence/semantic/yard-model/fields.json').read_text())
    rows=doc['animation_boundaries']
    assert {r['id'] for r in rows}=={'G10','indoor-script-samples','surface-creature-indices','sprite-offset-views'}
    known={r['id'] for r in doc['fields']}
    for row in rows:
        assert set(row['field_ids'])<=known
        assert row['category'] in {'irrelevant','essential_behavior','presentation'}
        for ref in row['sources']:
            lines=(ROOT/ref['path']).read_text().splitlines();a,z=ref['lines']
            assert 0<a<=z<=len(lines)
            assert hashlib.sha256('\n'.join(lines[a-1:z]).encode()).hexdigest()==ref['sha256']
    return len(rows)


def main():
    check_registry()
    result=dict(arrays=sprite_arrays(),grass=grass(),scripts=scripts(),creature_ring=creature_ring(),sow=sow(),sprite_offsets=sprite_offsets())
    out=ROOT/'build/current/semantic/yard-boundaries';out.mkdir(parents=True,exist_ok=True)
    (out/'verification.json').write_text(json.dumps(result,indent=2)+'\n')
    print('PASS: G10 four-array ranges;',result['scripts']['sample_cases'],'indoor samples;',result['creature_ring']['cases'],'creature ring cases; grass init/384 coordinate cases')


if __name__=='__main__':main()
