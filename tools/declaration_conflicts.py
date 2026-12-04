"""Classify physical type differences, keeping compiler proof and semantics separate.

No failed/untested experiment is labelled byte-identical. An incompatible C view
can also have a necessary historical spelling; assessments retain both axes.
"""
import copy
import hashlib
import json
from pathlib import Path
import declarations as D
ROOT = Path(__file__).resolve().parents[1]
RECORDS = {}
from collections import Counter, defaultdict


def signature(t,seen=()):
    t=copy.deepcopy(t)
    if t['kind'] in {'struct','union'}:
        rid=t.pop('record')
        if rid not in RECORDS:
            t['tag']=rid.split(':')[0].split()[-1];t['incomplete']=True
        elif rid in seen:
            t['tag']=RECORDS[rid]['tag'];t['recursive']=True
        else:
            rec=RECORDS[rid];t['tag']=rec['tag']
            t['fields']=[dict(f,type=signature(f['type'],seen+(rid,))) for f in rec['fields']]
    for k in ('to','of','returns'):
        if k in t:t[k]=signature(t[k],seen)
    if t.get('parameters') is not None:t['parameters']=[signature(p,seen) for p in t['parameters']]
    return t


def compatible(a,b):
    if a==b:return True
    if a['kind']!=b['kind']:return False
    k=a['kind']
    if k=='array':
        return (a['dimension'] is None or b['dimension'] is None or a['dimension']==b['dimension']) and a['qualifiers']==b['qualifiers'] and compatible(a['of'],b['of'])
    if k=='pointer':return a['qualifiers']==b['qualifiers'] and compatible(a['to'],b['to'])
    if k=='function':
        if not compatible(a['returns'],b['returns']):return False
        x,y=a['parameters'],b['parameters']
        if x is None or y is None:
            # Old-style declarations are compatible only when no parameter is
            # changed by default promotions and there is no variadic tail.
            return all(p['kind']=='pointer' or p['kind']=='scalar' and p['name'] in {'signed int','unsigned int','signed long','unsigned long','double'} for p in (x or y or []))
        return len(x)==len(y) and all(compatible(p,q) for p,q in zip(x,y))
    if k in {'struct','union'} and (a.get('incomplete') or b.get('incomplete')):
        return a.get('tag')==b.get('tag') and a.get('qualifiers',[])==b.get('qualifiers',[])
    return False


def effective(t):
    """Normalize only established MSC /AL pointer/function defaults.

    Object storage near/far is deliberately left alone: declaring a DGROUP
    target far can be a necessary historical access view.
    """
    t=copy.deepcopy(t)
    if t['kind']=='pointer':
        child=effective(t['to'])
        if child['kind']!='function' and not set(child.get('qualifiers',[])) & {'near','far','huge'}:
            child['qualifiers']=sorted(child.get('qualifiers',[])+['far'])
        t['to']=child
    elif t['kind']=='array':t['of']=effective(t['of'])
    elif t['kind']=='function':
        t['returns']=effective(t['returns'])
        if not set(t['returns'].get('qualifiers',[])) & {'near','far','huge'}:
            t['returns']['qualifiers']=sorted(t['returns'].get('qualifiers',[])+['far'])
        if t['parameters'] is not None:t['parameters']=[effective(p) for p in t['parameters']]
    return t


def effective_object(t):
    t=effective(t)
    outer=t
    while outer['kind']=='array':outer=outer['of']
    if not set(outer.get('qualifiers',[])) & {'near','far','huge'}:
        outer['qualifiers']=sorted(outer.get('qualifiers',[])+['far'])
    return t


def differences(a,b,path='type'):
    out=[]
    if type(a)!=type(b):return [dict(path=path,reference=a,other=b)]
    if isinstance(a,dict):
        for key in sorted(set(a)|set(b)):
            if key not in a or key not in b:out.append(dict(path=path+'.'+key,reference=a.get(key),other=b.get(key)))
            else:out.extend(differences(a[key],b[key],path+'.'+key))
    elif isinstance(a,list):
        if len(a)!=len(b):out.append(dict(path=path+'.length',reference=len(a),other=len(b)))
        else:
            for i,(x,y) in enumerate(zip(a,b)):out.extend(differences(x,y,path+f'[{i}]'))
    elif a!=b:out.append(dict(path=path,reference=a,other=b))
    return out


SPECIAL={
 'TickCount':('Original root:1B73:0504 loads AX from CS:+12 and DX from CS:+14, then RETF. It returns all 32 counter bits; these instructions establish no signed C return type.',
             'Use a uint32 tick counter with modulo wrap. Preserve caller-specific signed interval comparisons explicitly instead of globally changing their comparison domain.',
             ['build/workers/decl-types/TickCount.context.txt']),
 'kbd_read_bios_char':('The BIOS path executes CBW after obtaining AL; the pending-key path clears AH and returns the pending low byte. The full AX result is path-dependent; it is not uniformly a signed or unsigned byte.',
                       'Return the full int16/word AX result with the original pending-key protocol. Apply signed-byte truncation only at callers that declared a char result.',
                       ['build/workers/decl-types/kbd_read_bios_char.context.txt','src/platform/bios_helpers.asm']),
 'kbd_read_key_code':('Original root:1F58:0090 tests AX from kbd_read_bios_char. If zero, it calls again and writes AH=8; otherwise it returns the first AX unchanged.',
                      'Return an explicit 16-bit key code. The void caller view discards this result; it is not the callable result contract.',
                      ['build/workers/decl-types/kbd_read_key_code.context.txt','src/platform/bios_helpers.asm']),
 'ui_startup_query_empty_hook':('Original root:00F8:02EF clears AX, calls the pinned successful stack-check routine and returns without changing AX. The existing register-return packet establishes stack-check AX preservation.',
                                'Return an explicit int16 zero; the canonical void spelling does not express this consumed register result.',
                                ['build/workers/decl-types/ui_startup_query_empty_hook.context.txt','evidence/canonical/native-register-returns/contracts.json']),
 'gfx_text_pen_x':('bios_bitmap.asm defines adjacent word globals gfx_text_pen_x and gfx_text_pen_y. C pair views starting at x span both words; scalar views access x only. Point/Pt tags do not establish another allocation.',
                    'Use one drawing-pen record with signed 16-bit x/y members and explicit scalar projections. Preserve the two-word ordering at the DOS boundary.',
                    ['src/platform/video/bios_bitmap.asm:117','src/graphics/bitmap_text.asm:208']),
 '_fmemcpy':('The pinned MSC MEMORY.H declares a far void destination, const far void source and size_t count (unsigned 16-bit under this profile). Conflicting game declarations do not change the pinned runtime ABI.',
             'Use a byte-span copy with explicit uint16 count narrowing at the DOS boundary and a read-only source.',
             ['C:/tools/msc-6.00ax-archive/INCLUDE/MEMORY.H:52','layout/toolchain.json']),
 'read':('The pinned MSC IO.H declares read(int, void far *, unsigned int), returning int. Character-buffer versus void-buffer declarations differ in C pointee type, not the DOS argument width.',
         'Use a writable byte span, uint16 requested count and int16 DOS result/error boundary; a host file service can use its native types internally.',
         ['C:/tools/msc-6.00ax-archive/INCLUDE/IO.H:39','layout/toolchain.json']),
 'sprintf':('The pinned MSC STDIO.H declares int sprintf(char far *, const char far *, ...). Existing mutable-format declarations do not establish that the formatter writes the format string.',
            'Use a read-only format and explicit formatting arguments, preserving DOS formatting/narrowing where the rendered text is part of a resource or persistence contract.',
            ['C:/tools/msc-6.00ax-archive/INCLUDE/STDIO.H:194','layout/toolchain.json']),
 'BlockMove':('Callee reads a 16-bit count at BP+0E; ant_lists passes a long and removes both words. Whole-module unification changes RemoveFromAList from 274 to 258 bytes.',
             'Use a buffer-copy API with an explicit DOS uint16 count boundary; preserve source/destination order and evaluation. Do not copy the contradictory long prototype.',
             ['build/workers/decl-types/BlockMove.context.txt']),
 'GetDis':('DOS callee computes signed 32-bit squared distance after 16-bit coordinate subtraction; callers consume AX alone, signed DX:AX, or unsigned DX:AX. These are different narrowing/comparison domains.',
           'Expose the signed 32-bit result and spell caller-specific low-word narrowing / unsigned comparison explicitly; coordinate differences still wrap at 16 bits.',
           ['src/simulation/food_water_counts.c:486']),
 'myButton':('The C definition is void but DOS returns StillDown in AX, consumed by minimap predicates. A void prototype makes those uses invalid C.',
             'Return the StillDown boolean/word explicitly after servicing sound.',
             ['evidence/canonical/native-register-returns/contracts.json','docs/data-adjacency.md#u01--mybutton-returns-the-last-callees-ax']),
 'win_Swap':('DOS reads four caller stack words beyond the supplied from/to arguments into window parameters. This is actual pointer/control residue, not zero defaults.',
             'Use an explicit window-parameter contract; preserve the observed DOS residue only in a compatibility model. The shipped destinations have no parameter-dependent geometry observer.',
             ['evidence/canonical/native-window-boundary/review.md','evidence/canonical/native-window-boundary/win_Swap.txt']),
 'GameSpeed':('An exact 14-byte owner contains a leading word followed by six signed delay words, exposed by the +2 alias game_speed_delay_table.',
               'Use a named option value plus a six-element int16 delay table with explicit serialization; do not model GameSpeed as one isolated int.',
               ['src/program.json#/aliases','evidence/semantic/execution-model/schedule.json']),
 'Cycle':('Most users access a signed word; yellow_ant deliberately reads only the low byte. Serialization addresses the bytes. A one-byte global definition would discard established word state.',
           'Keep the word state and make the yellow-ant low-byte projection explicit.', ['src/simulation/world_generation.c','src/simulation/yellow_ant.c']),
 'startup_info_block_handle':('The canonical declarations disagree between one handle and an array-of-handles view; earlier name evidence explicitly retains that representation uncertainty.',
                            'Resolve the allocation/pointer depth before selecting one host type; do not infer an array extent from the [0] access.', ['src/startup/application_windows.c','src/ui/intro_credits.c']),
}


def index(data):
    """Index physical declarations without depending on generated ordinal ids."""
    out = defaultdict(list)
    for row in data['declarations']:
        out[(row['path'], row['name'], row['kind'], row['role'], row['scope'])].append(row)
    return out


def classify(inventory_path, output, target_path=None, proof_path=None, regressions_path=None):
    """Classify current parsed views; a proposed type needs fresh pinned proof.

    Inventory and proof inputs are generated, never historical classification
    labels. A regression control records the precise attempted change and the
    failing historical comparison. No capacity or original C spelling is inferred.
    """
    global RECORDS
    inventory_path = inventory_path.resolve()
    inv = json.loads(inventory_path.read_text())
    RECORDS = {r['id']: r for r in inv['records']}
    rows = {r['id']: r for r in inv['declarations']}
    target = json.loads(target_path.read_text()) if target_path else inv
    target_records = {r['id']: r for r in target['records']}
    by_key = index(target)
    projected = {}
    for key, originals in index(inv).items():
        proposed = by_key.get(key, [])
        if len(originals) == len(proposed):
            for a, b in zip(originals, proposed):
                RECORDS = target_records
                projected[a['id']] = signature(b['type'])
    RECORDS = {r['id']: r for r in inv['records']}
    proof = json.loads(proof_path.read_text()) if proof_path else None
    admitted = {}
    if target_path:
        if not proof or proof['inventory_sha256'] != hashlib.sha256(inventory_path.read_bytes()).hexdigest():
            raise ValueError('proposal inventory proof is stale')
        if proof['target_inventory_sha256'] != hashlib.sha256(target_path.read_bytes()).hexdigest():
            raise ValueError('proposal target proof is stale')
        plan = ROOT/proof['canonical_plan']['path']
        if hashlib.sha256(plan.read_bytes()).hexdigest() != proof['canonical_plan']['sha256']:
            raise ValueError('proposal canonical plan proof is stale')
        files = {f['source']:f for f in json.loads(plan.read_text())['files']}
        for p in proof['modules']:
            if not p['equal']:
                continue
            if inv['files'][p['source']] != p['original_source_sha256']:
                raise ValueError('proposal source proof is stale')
            if target['files'][p['source']] != p['candidate_source_sha256']:
                raise ValueError('proposal candidate proof is stale')
            item = files.get(p['source'], {})
            if item.get('prior_sha256') != p['original_source_sha256'] or item.get('sha256') != p['candidate_source_sha256']:
                raise ValueError('proposal module is absent from the pinned canonical plan')
            admitted[p['source']] = p
        log = ROOT/proof['verify_log']
        if hashlib.sha256(log.read_bytes()).hexdigest() != proof['verify_log_sha256']:
            raise ValueError('proposal verification log proof is stale')
        if 'VERIFY-ONLY OK: canonical publication' not in log.read_text():
            raise ValueError('proposal lacks fresh canonical verification')
    regressions = json.loads(regressions_path.read_text()) if regressions_path else {'controls': []}
    negative = {}
    for r in regressions['controls']:
        if inv['files'].get(r['source']) != r['source_sha256']:
            raise ValueError('regression source proof is stale: '+r['source'])
        if not r['failure'] or not r['probe_edits']:
            raise ValueError('regression lacks a concrete failing comparison')
        negative[(r['source'], r['symbol'])] = r
    entries = []
    for group in inv['disagreements']:
        rs = [rows[d] for variant in group['variants'] for d in variant['declarations']]
        defs = [r for r in rs if r['role'] == 'definition']
        reference = defs[0] if len(defs) == 1 else rs[0]
        ref = projected.get(reference['id'], signature(reference['type']))
        entry = dict(symbol=group['symbol'], reference=reference['id'],
                     reference_policy='one canonical definition' if len(defs)==1 else 'comparison anchor only; no unique defining C type in this scope',
                     declarations=[r['id'] for r in rs], assessments=[])
        for row in rs:
            typ = signature(row['type'])
            norm = effective_object if row['kind']=='object' else effective
            assessment = dict(declaration=row['id'], classification='c', differences=differences(ref, typ),
                reason='Incompatible C access, representation or ABI views; the DOS access types are retained, without inferring a unique historical source type or an allocation extent.',
                modern='Use fixed DOS widths and explicit per-use access or call adapters; retain the storage registry capacity uncertainty.')
            if compatible(norm(ref), norm(typ)):
                assessment = dict(declaration=row['id'], classification='compatible',
                    reason='Compatible parsed type under the established /AL defaults, incomplete array/record or old-style prototype rules.')
            elif row['path']=='src/ui/save_load.c' and row['line']>=610 and row['type']['kind']=='array' and row['type']['dimension'] is None and row['type']['of'].get('name')=='unsigned char' and row['scope']=='file':
                assessment.update(classification='a', proof_kind='documented deliberate serialization address view',
                    reason='SaveRec target-only byte externs assert addresses, not target C types or allocation extents; record lengths remain the persistence contract.',
                    evidence=['src/ui/save_load.c'])
            elif target_path and compatible(norm(ref),norm(projected.get(row['id'],typ))) and (row['path'] in admitted or reference['path'] in admitted):
                p = admitted.get(row['path'], admitted.get(reference['path']))
                assessment.update(classification='b', proof_kind='fresh whole-module strict verification',
                    reason='Reparsed proposed types unify this view; the joint plan re-proves all exact claims and the whole live object contribution is identical.',
                    draft=p['candidate'], verify_log=proof['verify_log'])
            elif (row['path'], row['symbol']) in negative:
                p = negative[(row['path'],row['symbol'])]
                assessment.update(classification='a', proof_kind='isolated whole-module byte/fixup regression',
                    reason='The isolated declaration-only control changes an exact DOS claim.',
                    failure=p['failure'], probe_edits=p['probe_edits'], probe_module=p['module'],
                    probe=p['candidate'], verify_log=p['verify_log'])
            entry['assessments'].append(assessment)
        if group['symbol'] in SPECIAL:
            fact, modern, refs = SPECIAL[group['symbol']]
            entry.update(DOS_finding=fact, modern=modern, evidence=refs)
        entries.append(entry)
    counts=Counter(a['classification'] for e in entries for a in e['assessments'])
    result=dict(schema='simant-declaration-conflicts-v1', inventory=inventory_path.relative_to(ROOT).as_posix(),
        inventory_sha256=hashlib.sha256(inventory_path.read_bytes()).hexdigest(),
        policy={'a':'Documented address-only serialization view or an isolated strict regression; proof_kind distinguishes them.',
                'b':'Fresh whole-program strict verification, equal live contribution and reparsed compatible target types.',
                'c':'Incompatible representation/access/ABI; no guessed historical type or allocation extent.',
                'compatible':'Compatible under established period defaults and C compatibility rules.'},
        counts=dict(counts), conflicts=entries, records=inv['record_groups'], drafts=[],
        limits=['MASM entries establish assembly width/distance, not C signedness, prototypes or capacity.',
                'Byte equality does not recover the original historical C spelling.'])
    output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf8',newline='\n')
    print('Classified',len(entries),'symbols:',dict(counts))
    return result

