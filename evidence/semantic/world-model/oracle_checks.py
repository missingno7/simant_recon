"""Bounded original-DOS checks of world encoding and local update contracts.

This executes the immutable SIMANT.EXE through the existing Unicorn machine.
It does not execute a second game implementation or grant a matching claim.
The smoothing tests model SRand8 as a fixed returned variant (3). Blocked-move
checks fix the selected exit direction; rain checks suppress drowning and draw
invalidation helpers. A one-attempt AddFood probe fixes placement/RNG and its
trigonometric helper results. Other helpers execute original instructions. Output is
restricted to an ignored directory under build/.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
import behavior as b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='build/workers/world-model/oracle-receipt.json')
    args = ap.parse_args()
    out = (ROOT / args.out).resolve()
    assert out.is_relative_to((ROOT / 'build').resolve())
    counts = Counter()
    machines = {}
    vectors = {b.exe.MANAGER_SEG * 16 + x.offset: x for x in b.exe.load().vectors}

    def vm(fn):
        if fn not in machines:
            pair = SimpleNamespace(function=b.functions.get(fn), vectors=vectors)
            machines[fn] = b.Machine(pair)
        return machines[fn]

    def run(fn, argv=(), writes=(), observe=(), callbacks=None):
        c = b.Case(f'{fn}/{counts[fn]}', args=list(argv), writes=list(writes),
                   observe=list(observe), callbacks=callbacks or {},
                   return_kind='void' if observe else 's16')
        r = vm(fn).run(c)
        counts[fn] += 1
        return r

    def addr(n): return b.symbol_address(n)
    def cell(n,x,y,stride=64): return addr(n)+x*stride+y
    def observe(n,size): return b.Range(n,addr(n),size)

    # Complete byte domains for tile predicates and house-hole conversion.
    for tile in range(256):
        for fn,argv,want in [
            ('IsItNFood',[tile],0x10<=tile<=0x13),
            ('IsItDirt',[tile],0x20<=tile<=0x2e),
            ('RIsItDirt',[tile],0x20<=tile<=0x2f or tile>=0x4f),
            ('IsThisGrass',[2,tile],0x1c<=tile<=0x1f),
            ('IsYellowAnt',[tile],tile in (254,255)),
            ('IsThisPebble',[0,tile],False),
            ('IsThisPebble',[1,tile],0x51<=tile<=0x53),
            ('IsThisPebble',[2,tile],0x30<=tile<=0x31),
        ]:
            got=run(fn,argv)['return']
            assert got==int(want),(fn,tile,got,want)
        for terrain in [0,1]:
            want=(0x48<=tile<=0x4b) if terrain==0 else (0x18<=tile<=0x27)
            got=run('IsItFood',[tile],[(addr('TERRAINset'),b.words(terrain))])['return']
            assert got==int(want),('IsItFood',tile,terrain,got)
        want={0:0x86,2:0x8a,3:0x8a,0x66:0x85,0x68:0x84}.get(tile, tile+0x22 if 0x5e<=tile<0x62 else 0)
        assert run('CanBeHouseHole',[tile])['return']==want,tile

    # Direction return uses center=0 and octants 1..8, whereas Dx8 uses 0..7.
    for dx,dy,want in [(0,0,0),(0,-1,1),(1,-1,2),(1,0,3),(1,1,4),(0,1,5),(-1,1,6),(-1,0,7),(-1,-1,8)]:
        assert run('GetDir',[7,9,7+dx,9+dy])['return']==want

    # No modulo behavior is assumed for generic coordinate accessors.
    for fn in ['GetMap','GetLife']:
        for plane in [-1,0,1,2,3,4]:
            for x,y in [(0,0),(63,63),(64,0),(127,63),(128,0),(-1,0),(0,-1),(0,64)]:
                valid=plane in (0,1,2,3) and 0<=x<(128 if plane<=1 else 64) and 0<=y<64
                for value in [0,37,254,255]:
                    writes=[]
                    if valid:
                        name=('Map' if fn=='GetMap' else 'Life')+('A' if plane<=1 else 'B' if plane==2 else 'R')
                        writes=[(cell(name,x,y),bytes([value]))]
                    want=value if valid and (value!=0 or fn=='GetMap') else -1
                    assert run(fn,[plane,x,y],writes)['return']==want,(fn,plane,x,y,value)

    # All intensity bytes in one call per decay array.
    source=bytes(range(256))*8
    for suffix in ['BN','RN','BT','RT']:
        name='PherMap'+suffix
        want=bytes(max(x-1,0) if suffix.endswith('N') else (0 if x<8 else (x+1)//2) for x in source)
        r=run('ColonySmell'+suffix,writes=[(addr(name),source)],observe=[observe(name,2048)])
        assert bytes.fromhex(r['ranges'][name])==want,suffix

    for old in [0,7,8,199,200,255]:
        for level in [0,1,7,201,255]:
            at=cell('PherMapA',9,5,32)
            for fn,want in [('AlarmHere',min(old+level,200)),('AlarmHere2',max(old,level))]:
                r=run(fn,[18,10,level],[(at,bytes([old]))],[b.Range('cell',at,1)])
                assert int(r['ranges']['cell'],16)==want,(fn,old,level)

    # Edge impulses discriminate fixed /4 neighbor sum from edge normalization;
    # uniform levels discriminate threshold >8 from >=8 and floor from ceil.
    rng=random.Random(0x1496)
    fixtures=[]
    for x,y in [(0,0),(1,0),(63,31),(32,16)]:
        a=bytearray(2048);a[x*32+y]=255;fixtures.append(a)
    fixtures += [bytearray([8])*2048,bytearray([9])*2048,
                 bytearray(rng.randrange(256) for _ in range(2048))]
    for source in fixtures:
        want=bytearray(2048)
        for x in range(64):
            for y in range(32):
                total=sum(source[nx*32+ny] for nx,ny in [(x-1,y),(x+1,y),(x,y-1),(x,y+1)] if 0<=nx<64 and 0<=ny<32)
                level=(source[x*32+y]+total//4)//2
                want[x*32+y]=level if level>8 else 0
        r=run('SmoothAlarm',writes=[(addr('PherMapA'),bytes(source))],observe=[observe('PherMapA',2048),observe('pheromone_diffusion_snapshot',2048)])
        assert bytes.fromhex(r['ranges']['PherMapA'])==want
        assert bytes.fromhex(r['ranges']['pheromone_diffusion_snapshot'])==source
    # These are deliberately competing semantic interpretations, rejected by the
    # corner-impulse observations rather than by a token comparison.
    corner=fixtures[0]
    r=run('SmoothAlarm',writes=[(addr('PherMapA'),bytes(corner))],observe=[observe('PherMapA',2048)])
    got=bytes.fromhex(r['ranges']['PherMapA'])
    assert got[1] != (255//3)//2, 'edge-renormalized alternative survived'
    assert got[33] != (255//4)//2, 'diagonal-neighbor alternative survived'

    # House AddFood accepts base IDs4..7 although its byte result20 is outside
    # the house IsItFood interval24..39. Do not repair this observable mismatch.
    for tile in range(24):
        at=cell('MapA',20,20)
        writes=[(addr('TERRAINset'),b.words(1)),(at,bytes([tile])),
                (cell('LifeA',20,20),bytes([0])),(addr('FoodA'),b.words(0))]
        callbacks={
            'SRand128':b.Callback(0,handler=lambda _m,_a:20),
            'SRand64':b.Callback(0,handler=lambda _m,_a:20),
            'SRand8':b.Callback(0,handler=lambda _m,_a:0),
            'SRand256':b.Callback(0,handler=lambda _m,_a:0),
            'SRand1':b.Callback(1,handler=lambda _m,_a:0),
            'fracSIN':b.Callback(1,handler=lambda _m,_a:0),
            'fracCOS':b.Callback(1,handler=lambda _m,_a:32767)}
        r=run('AddFood',[1,0],writes,[b.Range('tile',at,1),observe('FoodA',2)],callbacks)
        want=((tile+6)<<2) if tile<4 else (((tile-8)&0xfc)+0x18)&255
        assert int(r['ranges']['tile'],16)==want
        assert int.from_bytes(bytes.fromhex(r['ranges']['FoodA']),'little')==1
        if 4<=tile<=7:
            assert want==0x14 and not 0x18<=want<=0x27

    # Load rebuilds count..0 inclusively. This diagnostic first-inactive entry
    # distinguishes that behavior from a conventional count-1..0 reconstruction.
    writes=[(addr('TERRAINset'),b.words(1)),(addr('MeMode'),b.words(1))]
    expected={}
    for suffix,size in [('A',8192),('B',4096),('R',4096)]:
        name='Life'+suffix
        writes += [(addr(name),bytes([77])*size),(addr('ListIndex'+suffix),b.words(1)),
                   (addr(suffix+'listX'),bytes([10,11])),
                   (addr(suffix+'listY'),bytes([12,13])),
                   (addr(suffix+'listT'),bytes([0x10,0x18]))]
        want=bytearray(size);want[10*64+12]=0x10;want[11*64+13]=0x18
        expected[name]=want
    callbacks={n:b.Callback(count,handler=lambda _m,_a:0) for n,count in
               [('OverlayTileSet',2),('FullCount',0),('o15_384C_037F',0),
                ('f_0250_0FC4',2),('SetDefaultWindPrompt',1)]}
    r=run('DoLoadInitializations',writes=writes,
          observe=[observe(n,len(data)) for n,data in expected.items()],callbacks=callbacks)
    for name,want in expected.items(): assert bytes.fromhex(r['ranges'][name])==want

    for colony in ['B','R']:
        name='Map'+colony
        at=cell(name,20,20)
        for wet in [False,True]:
            for mask in range(16):
                source=bytearray([0])*4096
                source[20*64+20]=0x4f if wet else 0x2e
                for bit,x,y in [(1,20,19),(2,21,20),(4,20,21),(8,19,20)]:
                    source[x*64+y]=0x2e if mask&bit else 0
                want=(0x1f+mask+(0x2f if wet else 0)) if mask else (0x4e if wet else 3)
                r=run('SmoothEdges'+colony,[20,20],[(addr(name),bytes(source))],[b.Range('cell',at,1)],{'SRand8':b.Callback(0,handler=lambda _m,_a:3)})
                assert int(r['ranges']['cell'],16)==want,(colony,wet,mask)
        for y in [0,1,2,63]:
            for tile in [0,0x18,0x2e]:
                ep='ExitMap'+colony
                source=bytearray([0])*4096
                source[20*64+max(0,y-1)]=120
                source[21*64+y]=200
                writes=[(addr(ep),bytes(source)),(cell(name,20,y),bytes([tile]))]
                r=run('FixExitMap'+colony,[20,y],writes,[b.Range('cell',cell(ep,20,y),1)])
                assert int(r['ranges']['cell'],16)==((255 if tile==0x18 else 254) if y<2 else 199)
        # Diagnostic invocation outside the nonnegative-y contract: the DOS
        # address arithmetic aliases a prior column, or the preceding map at x0.
        for x in [0,20]:
            at=cell(name,x,-1)
            prior=('MapA' if colony=='B' else 'MapB')
            if x==0:
                assert at==addr(prior)+(8192 if prior=='MapA' else 4096)-1
            else:
                assert at==cell(name,x-1,63)
            r=run('SmoothEdges'+colony,[x,-1],[(addr(name),bytes(4096)),(at,bytes([0x2e]))],
                  [b.Range('aliased_cell',at,1)])
            assert int(r['ranges']['aliased_cell'],16)==(0x28 if x==0 else 0x20)

    # Blocked movement has an actual black/red underflow asymmetry. The selected
    # direction is a parameter boundary; tile test/decrement execute in the DOS VM.
    for colony in ['B','R']:
        for old in [0,1,254,255]:
            at=cell('ExitMap'+colony,20,20)
            writes=[(addr('Tindex'),b.words(0)),(at,bytes([old])),
                    (cell('Map'+colony,21,20),bytes([0x30]))]
            callbacks={'GetExitDir'+colony:b.Callback(3,handler=lambda _m,_a:3)}
            r=run('DoDigOut'+colony,[20,20,0x10 if colony=='B' else 0x90],writes,
                  [b.Range('cell',at,1)],callbacks)
            want=(old-1)&255 if colony=='B' else max(old-1,0)
            assert int(r['ranges']['cell'],16)==want,(colony,old)

    # Rain and bulk-flood transforms intentionally differ on the same input IDs.
    for start in range(0,256,64):
        writes=[]
        for name in ['MapB','MapR']:
            for x in range(64): writes.append((cell(name,x,20),bytes([start+x])))
        callbacks={n:b.Callback(1 if n!='ZapEuMapAt' else 3,handler=lambda _m,_a:0)
                   for n in ['f_0EC1_037B','f_0EC1_03D9','ZapEuMapAt']}
        ranges=[observe('MapB',4096),observe('MapR',4096)]
        r=run('AddWater',[20],writes,ranges,callbacks)
        for name in ['MapB','MapR']:
            got=bytes.fromhex(r['ranges'][name])
            for x in range(64):
                tile=start+x
                assert got[x*64+20] == (0x4e if tile<0x20 else (tile+0x2f)&255)
    source=bytes(range(64))*64
    want=bytearray(source)
    for x in range(64):
        for y in range(3,64):
            val=source[x*64+y]
            if 0x20<=val<=0x2d: want[x*64+y]=val+0x31
            elif val<=0x13: want[x*64+y]=0x50
    r=run('FloodNestB',writes=[(addr('MapB'),source)],observe=[observe('MapB',4096)])
    assert bytes.fromhex(r['ranges']['MapB'])==want
    assert want[3]==0x50 and want[32]==0x51  # would be 0x4e,0x4f in AddWater

    receipt={'schema':'simant-world-model-original-checks-v1','oracle_sha256':b.exe.load().sha256,
             'unicorn_version':b.uc.__version__,
             'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
             'case_counts':dict(sorted(counts.items())),'total_cases':sum(counts.values()),
             'result':'PASS','semantic_negative_controls':['edge-renormalized alarm','diagonal alarm','unified rain/bulk flood'],
             'boundaries':{'SRand8':'fixed result3 only for empty-neighbor tunnel smoothing; no real RNG claim',
                           'GetExitDirB/R':'fixed return3 only for blocked-move decrement tests',
                           'AddWater helpers':'f_0EC1_037B, f_0EC1_03D9 and ZapEuMapAt return0; their drowning/invalidation effects excluded',
                           'AddFood placement':'one attempt centered20,20 with radius-offset0; SRand128/64=20, SRand8/256/1=0, fracSIN=0, fracCOS=32767; only terrain mapping/counter asserted',
                           'DoLoadInitializations helpers':'OverlayTileSet, FullCount, o15_384C_037F, f_0250_0FC4, SetDefaultWindPrompt return0; only occupancy rebuild asserted, MeMode1 suppresses player deposition'},
             'limits':['Original-only contract checks, not candidate equivalence or whole-game closure.','No full world generation/creature replay.','Negative-y alias tests are diagnostic invocations, with no shipped reachability proof.']}
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(receipt,indent=2)+'\n')
    print(f'PASS: {sum(counts.values())} original-DOS cases across {len(counts)} functions; {out.relative_to(ROOT)}')


if __name__=='__main__':
    main()
