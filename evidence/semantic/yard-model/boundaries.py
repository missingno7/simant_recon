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
    assert nodes == set(range(16)) | {20, 21, 30, 31, 32, 33, 34, 38}
    assert all(t['outChance']['values'][n-30] > 0 for n in nodes if 30 <= n < 38)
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


def edge_cases():
    """Trace actual byte operands, including reads with no surviving output."""
    addr = b.symbol_address

    def reads(vm, base, size=1):
        seen = []

        def observe(cpu, kind, at, width, value, unused):
            if vm.active:
                seen.append((at, vm.read(at, width)[0]))

        vm.cpu.hook_add(b.uc.UC_HOOK_MEM_READ, observe, begin=base, end=base + size - 1)
        return seen

    # StartMigrate has no game caller. Include every row for a 480-line screen
    # and both boundaries of each division (signed IDIV truncates toward zero).
    import inventory
    vm = ev.machine("StartMigrate")
    assert not any(unit == "S06" and target == addr("StartMigrate")
                   for _, _, unit, target, _ in inventory.Inventory().run().call_sites)
    assert addr("IsCarryCaste") + 32 == addr("UnCarryCaste") == addr("YMapPopB") - 16
    seen = reads(vm, addr("IsCarryCaste"), 48 + 192)
    for y in range(480):
        row = int((y - 66) / 10)
        for total in (210, 211, 573, 574):
            seen.clear()
            vm.run(b.Case("migration", args=[total - y, y]))
            assert vm.word(addr("MigrateY")) == row & 65535
            if 211 <= total <= 573 and 0 <= row <= 15:
                want = addr("YMapPopB") + ((total - 238) // 28 if total >= 238 else 0)*16 + row
            else:
                assert vm.word(addr("MigrateX")) == 65535
                want = addr("UnCarryCaste") + row
            assert seen == [(want, vm.read(want, 1)[0])]

    # Exhaust direct signed-word row results, including the offset wrap.
    vm = ev.machine("StartMigrate")
    origin = b.symbol("UnCarryCaste")
    base = origin["seg"]*16
    seen = reads(vm, base, 65536)
    for row in range(-3276, 3277):
        seen.clear()
        vm.run(b.Case("direct", args=[1000, row*10 + 66]))
        assert vm.word(addr("MigrateX")) == 65535
        assert vm.word(addr("MigrateY")) == row & 65535
        want = base + ((origin["off"] + row) & 65535)
        assert seen == [(want, vm.read(want, 1)[0])]

    # Keep competing consumers in the original step. Supply the strategic
    # populations, generate the patch seeds and run the actual transfer.
    import resource_domains
    sine = next(r["payload"] for r in resource_domains.decoder().parse_records("SHARED")[1]
                if r["kind"] == 9 and r["id"] == 1000)
    r = b.match.DGROUP_SEG*16 + 0x7bbe
    for y, tick, seed, steps in ((3, 21646, 4, 8), (2, 167, 0, 258)):
        vm = ev.machine("SeedRRand")
        vm.run(b.Case("seed", callbacks={"TickCount": b.Callback(0, lambda *_: (tick, 0))}))
        initial = vm.read(r, 4)
        vm = ev.machine("RandYard")
        vm.run(b.Case("table", writes=[(r, initial), store("CurGameType", 2)],
                      callbacks=noops("initControls RandWorld")))
        seeds = vm.read(addr("YMapSeeds"), 384)
        assert seeds[24*y:24*y+2] == W(seed)
        vm = ev.machine("XferPatch")
        writes = [store(n, v) for n, v in dict(CurGameType=2, ColonyTotalBlack=2,
                  TERRAINset=1, MeType=16).items()]
        writes += [(addr("YMapPnt"), W(0, y)), (addr("CurYardPnt"), W(1, 1)),
                   (addr("YMapSeeds"), seeds), (addr("YMapPopB")+y, b"\x01"),
                   (addr("sine_quadrant_resource"), W(0, 0x8100)),
                   (0x81000, W(*[int.from_bytes(sine[i:i+2], "big") for i in range(0, 128, 2)]))]
        cb = noops("myBeginSong DrawMap InvalQueenStorageDisp InvalEuMap PictStrnDialog "
                   "Feedback myBeginSound ZapEuMapAt")
        cb["FootFall"] = b.Callback(2)
        vm.run(b.Case("house", writes=writes, callbacks=cb, max_blocks=500000, max_instructions=3000000))
        assert vm.read(addr("CurYardPnt"), 4) == W(0, y)
        probe = addr("LifeA")+65*64 if y == 3 else addr("MapA")+63*64+63
        seen = reads(vm, probe)
        for i in range(steps):
            # Report writes per call. Preserve all original memory between calls.
            vm.written.clear()
            vm.effect_initial.clear()
            seen.clear()
            if y == 2:
                assert vm.word(addr("SpidOn")) and vm.word(addr("SpidY")) == 512 - 4*(i//2)
            vm.run(b.Case("step", callbacks=cb), preserve=True, original_entry=b.symbol("DoAntSim"))
            assert not vm.word(addr("IsGameOver"))
        if y == 3:
            assert [r["args"] for r in vm.raw_trace if r["name"] == "FootFall"] == [[64, 54]]
            assert seen == [(probe, 0)] and vm.word(addr("simulation_lfsr_state")) == 48231
        else:
            assert seen == [(probe, 1)]
            assert [vm.word(addr(n)) for n in ("SpidX", "SpidY", "SpidOn", "simulation_lfsr_state")] == [
                1024, 65532, 0, 0]

    # Isolated nonzero control at the same foot position.
    vm = ev.machine("SimKidInside")
    seen = reads(vm, addr("LifeA") + 65*64)
    cb = noops("myBeginSound")
    cb["FootFall"] = b.Callback(2)
    cb["FindInAList"] = b.Callback(2)
    writes = [(addr("CurYardPnt"), W(0, 3)), (addr("LifeA") + 65*64, b"\x13")]
    writes += [store(n, v) for n, v in dict(NodeNum=0, NodeCnt=0, FootTog=0, MePlane=2,
               BpopT=0, RpopT=0, CurGameType=2, simulation_lfsr_state=1).items()]
    for i in range(8):
        seen.clear()
        vm.run(b.Case("human", writes=[] if i else writes, callbacks=cb), preserve=i > 0)
    assert vm.word(addr("NodeNum")) == 2 and vm.word(addr("NodeCnt")) == 4
    assert [r["args"] for r in vm.raw_trace if r["name"] == "FootFall"] == [[64, 54]]
    assert seen == [(addr("LifeA") + 65*64, 19)]
    assert [r["args"] for r in vm.raw_trace if r["name"] == "FindInAList"] == [[64, 64]]
    assert vm.word(addr("simulation_lfsr_state")) == 2
    assert addr("LifeA") + 8192 == addr("LifeB")
    vm = ev.machine("FootFall")
    seen = reads(vm, addr("LifeB"))
    vm.run(b.Case("last-column", args=[118, 60], writes=[store("BoyDir", 1)],
                  callbacks=noops("myBeginSound")))
    assert seen == [(addr("LifeB"), 0)]

    # Generate a real Experimental yard, then use the tool overlay while paused.
    clock = ev.machine("SeedRRand")
    clock.run(b.Case("seed", callbacks={"TickCount": b.Callback(0, lambda *_: (101, 0))}))
    s = addr("simulation_lfsr_state")
    vm = ev.machine("RandYard")
    vm.run(b.Case("experimental", writes=[store("CurGameType", 3), store("TERRAINset", 0),
                  (r, clock.read(r, 4))], callbacks=noops("initControls InvalEuMap")))
    assert vm.word(s) == 47245 and vm.word(addr("LionIndex")) == 1
    assert [vm.read(addr("LionList"+axis), 1)[0] for axis in "XY"] == [58, 35]

    # Reconstruct the blocked centres from the generator, not a stored map.
    def step(state):
        return ((state << 1) & 65535) ^ (0x1bf5 if state & 32768 else 0)

    state = step(31744)
    assert state % 1024 == 0
    sites = []
    for _ in range(160):
        draws = []
        for limit in (65, 64, 33, 32):
            state = step(state)
            draws.append(state % limit)
        sites.append((sum(draws[:2]), sum(draws[2:])))
    assert sites[-1] == (86, 63) and sites[-1] not in sites[:-1] and state == 55519

    # Carry the affected fields between the world and editor overlay machines.
    editor = ev.machine("ExpKillAnts")
    sizes = dict(MapA=8192, LifeA=8192, LionListX=10, LionListY=10, LionIndex=2,
                 InitialLions=2, SpidX=2, SpidY=2, MapPlane=2, simulation_lfsr_state=2)
    initial = [(addr(k), vm.read(addr(k), v)) for k, v in sizes.items()]
    initial += [(addr("ExpSubStates")+6, bytes([1])), (0x417, bytes(1))]
    def action(name, args):
        editor.run(b.Case(name, args=args, writes=initial, callbacks=noops("ZapEuMapAt myBeginSound")),
                   preserve=not initial, original_entry=b.symbol(name))
        initial.clear()
    action("ExpKillAnts", [58, 35])
    assert editor.word(addr("LionIndex")) == 0
    for x, y in sites[:-1]:
        action("DropWall", [x, y, x, y])
    assert editor.word(s) == 47245
    # Scatter away from the spider (24 draws/click), then rejected ant placements
    # on a blocked tile (one each). No simulation RNG state is injected.
    editor.write(addr("ExpSubStates")+6, bytes(1))
    for _ in range(159):
        action("ExpKillAnts", [2, 2])
    for _ in range(18):
        action("ExpAddAnt", list(sites[0]))
    assert editor.word(s) == 15872 and editor.word(addr("ListIndexA")) == 0
    for key, size in sizes.items():
        vm.write(addr(key), editor.read(addr(key), size))

    seen = reads(vm, addr("LifeA")+88*64)
    phases = []
    for name in ("DoAntLions", "MoveSpider"):
        vm.cpu.hook_add(b.uc.UC_HOOK_CODE, lambda *_: phases.append(vm.word(s)),
                        begin=addr(name), end=addr(name))
    for _ in range(3):
        vm.run(b.Case("step", callbacks=noops("Feedback myBeginSound ZapEuMapAt InvalQueenStorageDisp")),
               preserve=True, original_entry=b.symbol("DoAntSim"))
    assert phases == [31744, 55519, 59302, 45703, 55371, 19763], phases
    assert vm.word(addr("LionIndex")) == 1
    assert [vm.read(addr("LionList" + n), 1)[0] for n in "XYM"] == [86, 63, 0]
    assert seen == [(addr("LifeA") + 88*64, 0)]
    # Direct control for the same pit's active-phase neighbour count.
    vm = ev.machine("DoAntLions")
    seen = reads(vm, addr("LifeA")+88*64)
    vm.run(b.Case("active", writes=[store("LionIndex", 1), (addr("LionListX"), bytes([86])),
                  (addr("LionListY"), bytes([63])), (addr("LionListM"), bytes([1]))],
                  callbacks=noops("ZapEuMapAt")))
    assert seen == [(addr("LifeA")+88*64, 0)]

    # Isolate the creature trajectory from competing consumers of S.
    vm = ev.machine("MoveSpider")
    probe = addr("MapA") + 63*64 + 63
    seen = reads(vm, probe)
    vm.run(b.Case("start", writes=[store("CurGameType", 2), store("TERRAINset", 1),
                  store("simulation_lfsr_state", 5625), (addr("MapA"), bytes([3])*8192)]),
           original_entry=b.functions.get("InitSpider"))
    for i in range(130):
        assert vm.word(addr("SpidOn")) == 1
        if i == 129:
            assert vm.word(addr("simulation_lfsr_state")) == 7686
        seen.clear()
        vm.run(b.Case("wander"), preserve=True)
    assert [vm.word(addr(n)) for n in ("SpidX", "SpidY", "SpidOn", "simulation_lfsr_state")] == [1024, 65532, 0, 30744]
    assert seen == [(probe, 3)]

    # Direct operand controls. The dying pose leaves the supplied words
    # unchanged. Exercise signed shifts, both wraps and the MapB boundary.
    for x, y in ((-32768, -16), (-112, 0), (32767, 32767), (2048, 0)):
        vm = ev.machine("MoveSpider")
        k = 64*(x >> 4) + (y >> 4)
        target = addr("YMapSeeds") + ((384+k) & 65535)
        seen = reads(vm, target)
        fields = dict(SpidX=x, SpidY=y, SpidOn=1, SMode=5, DeathCnt=15,
                      TERRAINset=1, simulation_lfsr_state=1)
        vm.run(b.Case("direct", writes=[store(n, v) for n, v in fields.items()]))
        assert seen == [(target, vm.read(target, 1)[0])] and not vm.word(addr("SpidOn"))
    print("PASS: original migration, foot, lion and spider edge accesses")


def main():
    check_registry()
    result=dict(arrays=sprite_arrays(),grass=grass(),scripts=scripts(),creature_ring=creature_ring(),sow=sow(),sprite_offsets=sprite_offsets())
    out=ROOT/'build/current/semantic/yard-boundaries';out.mkdir(parents=True,exist_ok=True)
    (out/'verification.json').write_text(json.dumps(result,indent=2)+'\n')
    print('PASS: G10 four-array ranges;',result['scripts']['sample_cases'],'indoor samples;',result['creature_ring']['cases'],'creature ring cases; grass init/384 coordinate cases')


if __name__=='__main__':main()
