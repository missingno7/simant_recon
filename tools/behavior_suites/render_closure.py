"""Additional semantic classes for the two non-exact rendering routines.

Extends render_small's existing real-Ralloc fixtures and boundary policy.
It supplies no original bytes as candidate code or expected output.
"""
import itertools
import struct
from collections import defaultdict

import behavior as b
from behavior_suites import render_small as r


def put(case,name,data):
    case.writes.append((b.symbol_address(name),data))


def word(case,name,value):put(case,name,b.words(value))


def no_rng(case):
    for name in ('SRand1','SRand2','SRand4','SRand8','SRand16','SRand32','SRand64','SRand128','RRand'):
        case.callbacks[name]=b.Callback(1 if name in ('SRand1','RRand') else 0)
    case.writes += [(b.symbol_address('simulation_lfsr_state'),b.words(0x1234)),
                    (b.match.DGROUP_SEG*16+0x7BBE,struct.pack('<I',0x94A113FA))]
    case.observe += [b.Range('closure_S',b.symbol_address('simulation_lfsr_state'),2),
                     b.Range('closure_R',b.match.DGROUP_SEG*16+0x7BBE,4)]
    case.metadata['rng_expectation']='No S/R primitive entered; states unchanged across this invocation and modeled services.'
    return case


def calc_cases():
    for plane,life in itertools.product(range(4),range(256)):
        yield r._mapdata_case(f'closure/life-byte/p{plane}/{life:02x}',
                             'DoCalcTile',3,4,plane,-1,0x70,life)
    for view,pher in itertools.product(range(5),range(256)):
        yield r._mapdata_case(f'closure/scent-byte/v{view}/{pher:02x}',
                             'DoCalcTile',3,4,1,view,0x42,1,pher=pher)
    for plane,life,typ in itertools.product((1,2,3),(0xFE,0xFF),(0,7,8,0x10,0x40)):
        case=r._mapdata_case(f'closure/player/p{plane}/l{life:02x}/t{typ}',
                            'DoCalcTile',3,4,plane,-1,0x70,life)
        for name,value in [('MeBase',0x80),('MeType',typ),('MeDir',7),('MeEgg',6)]:word(case,name,value)
        yield case
    for plane,tile in itertools.product((2,3),(0,0x6F,0x70,0x71,0xFF)):
        yield r._mapdata_case(f'closure/nest-terrain/p{plane}/{tile:02x}',
                             'DoCalcTile',3,4,plane,-1,tile,0)
    for plane in (-32768,-1,4,32767):
        yield r._mapdata_case(f'closure/invalid-plane/{plane}',
                             'DoCalcTile',3,4,plane,-1,0x42,1)
    def s16(x):return (x+32768)%65536-32768
    # Carry above row63 occurs only once, then masks low6 bits; horizontal
    # masking is separate. Negative rows are deliberately not normalized.
    for plane,origin,args in itertools.product(range(4),
            ((0,0),(63,63),(127,63)),((0,0),(1,1),(3,64),(3,128),(-1,0),(0,-1))):
        mx,my=s16(origin[0]+args[0]),s16(origin[1]+args[1])
        if my>63:mx=s16(mx+64);my&=63
        mx&=127 if plane<2 else 63
        case=r._mapdata_case(f'closure/address/p{plane}/o{origin}/a{args}',
                            'DoCalcTile',mx,my,plane,-1,0x71,0x22)
        case.args=list(args);put(case,'MapPnt',b.words(*origin))
        for name,value in [('MapA' if plane<2 else 'MapB' if plane==2 else 'MapR',0x71),
                           ('LifeA' if plane<2 else 'LifeB' if plane==2 else 'LifeR',0x22)]:
            sym=b.symbol(name)
            address=sym['seg']*16+((sym['off']+64*mx+my)&65535)
            case.writes.append((address,bytes([value])))
        yield case


def balloon_cases():
    for count,messages in [(0,[]),(1,[False]),(3,[False,True,True]),
                           (3,[True,False,True]),(6,[True]*6),(-1,[])]:
        case=r._balloon_case(f'closure/queue/count{count}/{messages}')
        word(case,'message_balloon_count',count)
        put(case,'CurBalloonPnts',b.words(640,480)*6)  # all invisible
        put(case,'CurBalloonMsgs',b''.join(struct.pack('<HH',*r.BALLOON_TEXT) if value else bytes(4)
                                         for value in messages)+bytes(4*(6-len(messages))))
        yield no_rng(case)
    for index in range(6):
        case=r._balloon_case(f'closure/queue/first-visible-{index}')
        # A later-visible record has a separate frame-alias boundary below.
        # Stop after that record for these completed-call comparisons.
        word(case,'message_balloon_count',6 if index==0 else index+1)
        put(case,'CurBalloonPnts',b.words(640,480)*index+b.words(80,80)*(6-index))
        put(case,'CurBalloonMsgs',struct.pack('<HH',*r.BALLOON_TEXT)*6)
        put(case,'CurBalloonPlane',b.words(0)*6)
        put(case,'CurBalloonFlags',b.words(0)*6)
        yield no_rng(case)
    for x,y in [(64,112),(80,96),(80,112),(224,176),(240,176),(224,192),(224,191)]:
        case=r._balloon_case(f'closure/visibility/{x}/{y}',plane=1,x=x,y=y)
        put(case,'MapPnt',b.words(5,4));word(case,'edit_view_columns_tiles',10);word(case,'edit_view_rows_tiles',8)
        yield no_rng(case)
    case=r._balloon_case('closure/visibility/plane-mismatch',plane=1)
    word(case,'MapPlane',2)
    yield no_rng(case)
    for mode in (1,2,3):
        for label,x,y,picw,pich,rows in [
            ('negative-background-row',0,48,1,80,30),
            ('cache-last-and-above',624,480,40,1,40),
            ('whole-tiles',76,84,16,16,30)]:
            # A 16x16 opaque fixture would exceed the retained picture block;
            # use 16x12 to exercise exact horizontal alignment.
            if picw*pich>212:pich=12
            case=r._balloon_case(f'closure/geometry/m{mode}/{label}',mode=mode,plane=1,
                                 x=x,y=y,picw=picw,pich=pich)
            word(case,'edit_view_rows_tiles',rows)
            yield no_rng(case)
        for life in (0,1):
            case=r._balloon_case(f'closure/background/m{mode}/life{life}',mode=mode,plane=1)
            put(case,'LifeA',bytes([life])*8192)
            yield no_rng(case)
    case=r._balloon_case('closure/ems-map-boundary',plane=2)
    case.writes.append((b.match.DGROUP_SEG*16+0x19D0,b.words(1)))
    for name,argc in [('ems_save_handle_map',1),('ems_map_multiple_pages',4),('ems_restore_handle_map',1)]:
        case.callbacks[name]=b.Callback(argc,lambda *_:0)
    yield no_rng(case)
    for mode in (0,4):
        case=r._balloon_case(f'closure/unsupported-renderer-empty/{mode}')
        word(case,'edit_tile_renderer_kind',mode);word(case,'message_balloon_count',0)
        yield no_rng(case)


def check_no_rng(result):
    for side in (result.original,result.candidate):
        assert not any(e['name'].startswith('SRand') or e['name']=='RRand' for e in side['raw_trace'])
        if 'closure_S' in side['ranges']:
            assert side['ranges']['closure_S']==b.words(0x1234).hex()
            assert side['ranges']['closure_R']==struct.pack('<I',0x94A113FA).hex()


class BranchCoverage:
    """Record both successors of every decoded original conditional jump."""
    def __init__(self,pair):
        from capstone import Cs,CS_ARCH_X86,CS_MODE_16
        fn=pair.function;self.base=fn['seg']*16
        raw=b.exe.load().read(fn['unit'],self.base+fn['off'],fn['size'])
        self.branches={ins.address:(ins.mnemonic+' '+ins.op_str,int(ins.op_str,16))
                       for ins in Cs(CS_ARCH_X86,CS_MODE_16).disasm(raw,fn['off'])
                       if ins.mnemonic.startswith('j') and ins.mnemonic!='jmp'}
        self.seen=defaultdict(set);self.pending=None
        def hook(cpu,pc,size,unused):
            off=pc-self.base
            if self.pending is not None:
                previous=self.pending;self.seen[previous].add(off==self.branches[previous][1])
            self.pending=off if off in self.branches else None
        self.hook=pair.original_machine.cpu.hook_add(b.uc.UC_HOOK_CODE,hook,
            begin=self.base+fn['off'],end=self.base+fn['off']+fn['size']-1)

    def report(self):
        return [dict(offset=f'{pc:04X}',instruction=text,
                     taken=True in self.seen[pc],fallthrough=False in self.seen[pc])
                for pc,(text,_) in self.branches.items()]


def stale_queue_boundary(pair):
    """Observe an invalidated-visibility queue before a repeated acquisition.

    Deliberate service-entry frontier; the freed picture is never reacquired.
    This is not a completed-call equivalence claim or an ordinary-play witness.
    """
    from dataclasses import replace
    case=next(c for c in balloon_cases() if c.label.endswith('first-visible-2'))
    word(case,'message_balloon_count',6)
    marker='intentional second balloon acquisition frontier'
    rows=[]
    for side,vm in [('original',pair.original_machine),('candidate',pair.candidate_machine)]:
        callbacks=dict(case.callbacks);service=callbacks['f_1629_000C'];attempts=[]
        def acquire(vm,args):
            attempts.append(args[:])
            if len(attempts)==2:
                vm.error=marker;vm.cpu.emu_stop()
                return vm.state['resource_handle']
            return service.handler(vm,args)
        callbacks['f_1629_000C']=replace(service,handler=acquire)
        frontier=False
        try:vm.run(replace(case,callbacks=callbacks))
        except b.ExecutionError as error:
            if marker not in str(error):raise
            frontier=True
        rows.append(dict(side=side,acquisition_attempts=len(attempts),
                         stopped_before_second_service=frontier))
    assert rows[0]['acquisition_attempts']==2,rows
    return dict(observations=rows,ordinary_reach='unresolved; requires viewport/queue lifetime audit',
                scope='Original handle low word FFFC, first visible queue index2, later nonnull visible rows; bounded service-entry observation.')
