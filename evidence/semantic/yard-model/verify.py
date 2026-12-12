"""Check yard-model evidence against current canonical source and save schema.

Run from any directory: python evidence/semantic/yard-model/verify.py [--original]
Optional --drafts checks the proposed whole-module token streams and macro prelude.
No tracked file is written. --original reads the pinned oracle via existing tools.
This verifies anchors and inventory completeness, not arbitrary C alias analysis or
the truth of prose by itself. Historical acceptance remains tools/validate.py.
"""
import json, re, sys
sys.dont_write_bytecode=True
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
LITERAL_CONSTANTS={name:int(value,0)
    for family in ('ant','world','yard')
    for name,value in re.findall(r'^#define\s+(\w+)\s+(-?(?:0[xX][0-9a-fA-F]+|\d+))\s*$',
        (ROOT / ('include/'+family+'_ids.h')).read_text(),re.M)}
def dimensions(declaration):
    """Keep named literal bounds in the same exhaustive definition census."""
    result=[]
    for value in re.findall(r'\[\s*(\w*)\s*\]',declaration):
        if not value:result.append(None)
        elif value in LITERAL_CONSTANTS:result.append(LITERAL_CONSTANTS[value])
        else:result.append(int(value,0))
    return result
def clean(s):
    return re.sub(r'/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', lambda m: ''.join('\n' if c=='\n' else ' ' for c in m[0]), s, flags=re.S)
SYMS=json.loads((ROOT/'layout/symbols.json').read_text())
def canonical(n,kind='data'):
    seen=set()
    while n in SYMS[kind] and SYMS[kind][n].get('alias_of') and n not in seen:
        seen.add(n); n=SYMS[kind][n]['alias_of']
    return n
SOURCES={}
FUNCTIONS=[]
DEFS=[]
for p in sorted((ROOT/'src').rglob('*.c')):
    rel=p.relative_to(ROOT).as_posix(); raw=p.read_text(); s=clean(raw); spans=[]
    for m in re.finditer(r'(?m)^([A-Za-z_][^#;{}\n]+?\b(\w+)\s*\([^;{}]*?\))\s*\n?\{',s):
        start=m.start(); b=s.index('{',m.start()); depth=1; e=b+1
        while depth and e<len(s):
            depth+=(s[e]=='{')-(s[e]=='}'); e+=1
        spans.append((start,e)); FUNCTIONS.append(dict(path=rel,name=canonical(m[2],'code'),spelling=m[2],start=start,end=e,body=s[b+1:e-1],raw=raw[start:e],line=s.count('\n',0,start)+1))
    top=list(s)
    for a,b in spans: top[a:b]=['\n' if c=='\n' else ' ' for c in s[a:b]]
    top=''.join(top)
    pat=r'(?m)^\s*((?:(?:static|unsigned|signed|char|short|int|long|far|near|const)\s+)+)(\w+)\s*((?:\[\s*\w*\s*\]\s*)*)(?:=\s*(\{[^}]*\}|[^;\n]+))?\s*;'
    for m in re.finditer(pat,top):
        if '(' in m[0]: continue
        dims=dimensions(m[3])
        DEFS.append(dict(path=rel,name=m[2],canonical=canonical(m[2]),type=m[1].strip(),dimensions=dims,initializer=m[4],line=top.count('\n',0,m.start(1))+1,declaration=raw[m.start(1):m.end()].strip()))
    SOURCES[rel]=dict(raw=raw,clean=s)
def cite(path,anchor,fn=None):
    raw=SOURCES[path]['raw'] if path in SOURCES else (ROOT/path).read_text()
    if fn:
        f=next(f for f in FUNCTIONS if f['path']==path and f['name']==fn)
        pos=raw.index(anchor,f['start'],f['end'])
    else: pos=raw.index(anchor)
    d=dict(path=path,line=raw.count('\n',0,pos)+1,anchor=anchor)
    if fn: d['function']=fn
    return d
def refs(name,static_path=None):
    aliases={n for n in SYMS['data'] if canonical(n)==name}|{name}
    if static_path: aliases={name}
    out=[]
    for f in FUNCTIONS:
        if static_path and f['path']!=static_path: continue
        s=SOURCES[f['path']]['clean']; raw=SOURCES[f['path']]['raw']
        for m in re.finditer(r'\b(?:'+ '|'.join(map(re.escape,aliases))+r')\b',s[f['start']:f['end']]):
            a=f['start']+m.start(); b=f['start']+m.end(); end=b
            while True:
                z=re.match(r'\s*\[',s[end:])
                if not z:
                    member=re.match(r'\s*(?:\.|->)\s*\w+',s[end:])
                    if member:
                        end+=member.end(); continue
                    break
                end+=z.end(); depth=1
                while depth:
                    depth+=(s[end]=='[')-(s[end]==']'); end+=1
            after=s[end:]; before=s[max(f['start'],a-80):a]
            op=re.match(r'\s*(\+\+|--|(?:<<|>>|[+*/%&|^-])=|=(?!=))',after)
            prefix=re.search(r'(\+\+|--)\s*$',before)
            role='read'
            if op or prefix: role='write' if op and op[1]=='=' else 'read_write'
            elif re.search(r'(?:^|[=(,?:])\s*&\s*$',before): role='address'
            line=raw.count('\n',0,a)+1
            anchor=raw.splitlines()[line-1].strip()
            item=dict(function=f['name'],spelling=m[0],role=role,citation=dict(path=f['path'],line=line,anchor=anchor,function=f['name']))
            if item not in out: out.append(item)
    return out

def require(ok,message):
    if not ok: raise ValueError(message)

def walk_citations(node):
    if isinstance(node,dict):
        if {'path','line','anchor'}<=node.keys():yield node
        for value in node.values():yield from walk_citations(value)
    elif isinstance(node,list):
        for item in node:yield from walk_citations(item)

def check_citation(c):
    p=(ROOT/c['path']).resolve()
    require(p.is_relative_to(ROOT),'citation outside worktree: '+c['path'])
    require(p.is_file(),'missing citation: '+c['path'])
    raw=p.read_text(); start=sum(len(x) for x in raw.splitlines(keepends=True)[:c['line']-1])
    require(c['anchor'] in raw[start:],'missing citation anchor '+str(c))
    # The supplied line is a locator, not a way to accept the same text elsewhere.
    pos=raw.find(c['anchor'],start)
    require(raw.count('\n',0,pos)+1==c['line'],'moved citation anchor '+str(c))
    if c.get('function'):
        spans=[f for f in FUNCTIONS if f['path']==c['path'] and f['name']==c['function']]
        require(any(f['start']<=pos and pos+len(c['anchor'])<=f['end'] for f in spans),'anchor not inside claimed function '+str(c))

def save_records():
    s=SOURCES['src/ui/save_load.c']['raw']; s=s[s.index('struct SaveRec far save_record_table[308] ='):]
    rows=[]; offset=0
    for i,m in enumerate(re.finditer(r'\{\s*(\d+),\s*(\d+),\s*\(void far \*\)\s*(&\w+|\(\w+ \+ \d+\))\s*\}',s)):
        symbol=re.search(r'[A-Za-z_]\w*',m[3])[0]; bias=int(re.search(r'\+ (\d+)',m[3])[1]) if '+' in m[3] else 0
        sd=SYMS['data'][symbol]; size,count=int(m[1]),int(m[2]); length=size*count
        rows.append(dict(index=i,size=size,count=count,byte_length=length,stream_offset=offset,symbol=canonical(symbol),address=sd['seg']*16+sd['off']+bias))
        offset+=length
    require(len(rows)==307,'SaveRec traversal must have307 nonzero records')
    return rows,offset

def check_registry(fields,machines):
    rows=fields['fields']; byid={r['id']:r for r in rows}
    require(len(rows)==len(byid),'duplicate field/value identifier')
    # Exhaustive owned definitions, including every private node-script table.
    for d in DEFS:
        if d['path'] not in fields['scope']['owned_sources']:continue
        key=d['path']+'::'+d['canonical'] if 'static' in d['type'] else d['canonical']
        require(key in byid,'owned definition omitted: '+key)
    saves,total=save_records()
    require(total==fields['save_schema']['total_stream_bytes'],'save total drift')
    function_names={f['name'] for f in FUNCTIONS}
    for r in rows:
        if r['kind'] not in ['global','static_table']:continue
        for key in ['meaning','units_range_sentinels','initialization_lifetime','consumer_type','dimensions','writers','readers','save_records','citations']:
            require(key in r,'missing '+key+' in '+r['id'])
        static=r['storage_declarations'][0]['citation']['path'] if r['kind']=='static_table' else None
        current=refs(r['symbol'],static)
        require(current==r['accesses'],'direct access inventory drift: '+r['id'])
        for access in current+r.get('overlapping_view_accesses',[]):
            if access['role'] in ['write','read_write']:require(access['function'] in r['writers'],'unlisted writer: '+r['id'])
            if access['role'] in ['read','read_write']:require(access['function'] in r['readers'],'unlisted reader: '+r['id'])
        require(set(r['writers']+r['readers'])<=function_names,'unknown function in '+r['id'])
        membership=[]
        if 'original_base' in r:
            base=int(r['original_base']['segment'],16)*16+int(r['original_base']['offset'],16)
            sym=SYMS['data'][r['symbol']]
            require(base==sym['seg']*16+sym['off'],'registered address drift: '+r['id'])
            for record in saves:
                a,b=max(base,record['address']),min(base+r['logical_byte_length'],record['address']+record['byte_length'])
                if a<b:membership.append({**record,'field_offset':a-base,'record_offset':a-record['address'],'overlap_bytes':b-a})
        actual=[{k:v for k,v in x.items() if k!='citation'} for x in r['save_records']]
        require(actual==membership,'SaveRec membership drift: '+r['id'])
        if membership:
            require('LoadGame' in r['writers'] and 'SaveGame' in r['readers'],'generic serialization missing: '+r['id'])
    tutor=next(m for m in machines['machines'] if m['id']=='tutorial-controller')
    require([x['lesson'] for x in tutor['lessons']]==list(range(1,57)),'tutorial lesson coverage drift')
    require(all(x['next_lesson']==x['lesson']+1 for x in tutor['lessons']),'tutorial transition drift')
    for record in rows:
        if record['kind']=='array_field' and record['parent']=='OptionStates':
            require(record['save_record']['index']==100 and record['save_record']['record_offset']==2*record['index'],'option subfield SaveRec offset drift')
    return len(rows)

def check_original(anchors,fields):
    sys.path.insert(0,str(ROOT/'tools'))
    sys.path.insert(0,'C:/tools/capstone-5.0.3')
    from capstone import Cs,CS_ARCH_X86,CS_MODE_16
    import exe,functions
    x=exe.load(); decoder=Cs(CS_ARCH_X86,CS_MODE_16); cache={}
    for a in anchors:
        if a['function'] not in cache:
            f=functions.get(a['function']); base,data=x.unit_bytes(f['unit']); linear=f['seg']*16+f['off']
            cache[a['function']]={i.address:(i.mnemonic,i.op_str) for i in decoder.disasm(data[linear-base:linear-base+f['size']],f['off'])}
        require(cache[a['function']].get(int(a['offset'],16))==(a['mnemonic'],a['operands']),'original instruction drift: '+str(a))
    zeros=0
    section=x.sections[27]
    for r in fields:
        if not r.get('initial',{}).get('original_zero_load'):continue
        address=int(r['original_base']['segment'],16)*16+int(r['original_base']['offset'],16)-section.load_linear
        length=r['logical_byte_length']
        require(0<=address and address+length<=len(section.data),'zero load view outside original section: '+r['id'])
        require(not any(section.data[address:address+length]),'original initial bytes not all zero: '+r['id']);zeros+=1
    return len(anchors),zeros

def tokens(text):
    # Preserve literals while removing comments, directives, and macro declarations.
    text=re.sub(r'/\*.*?\*/|//[^\n]*',lambda m:'\n'*m[0].count('\n'),text,flags=re.S)
    text=re.sub(r'(?m)^\s*#[^\n]*','',text)
    return re.findall(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[A-Za-z_]\w*|0[xX][0-9a-fA-F]+[uUlL]*|\d+[uUlL]*|\S',text)

def check_drafts():
    directory=ROOT/'build/workers/yard-model'; proposal=json.loads((directory/'drafts.json').read_text()); header=(directory/'include/yard_ids.h').read_text()
    defines=dict(re.findall(r'(?m)^#define (\w+) (-?(?:0x[0-9a-f]+|\d+))\s*$',header))
    for row in proposal:
        draft=(ROOT/row['draft']).read_text()
        if draft.startswith(header):draft=draft[len(header):]
        draft=re.sub(r'\b(?:'+ '|'.join(defines)+r')\b',lambda m:defines[m[0]],draft)
        require(tokens(draft)==tokens((ROOT/row['source']).read_text()),'draft changed non-comment/non-constant token: '+row['source'])
    return len(proposal),len(defines)

def main():
    import argparse,copy
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--original',action='store_true');ap.add_argument('--drafts',action='store_true');ap.add_argument('--negative-controls',action='store_true');a=ap.parse_args()
    directory=Path(__file__).parent
    fields=json.loads((directory/'fields.json').read_text());machines=json.loads((directory/'state-machines.json').read_text())
    count=0
    for citation in walk_citations([fields,machines]):check_citation(citation);count+=1
    for access in fields.get('layout_accesses',[]):
        for symbol,address in access['anchors'].items():
            sd=SYMS['data'][symbol];require(address==f"{sd['seg']:04X}:{sd['off']:04X}",'layout anchor drift: '+symbol)
    print('PASS:',check_registry(fields,machines),'field/value records;',count,'source citations;307 SaveRec records.')
    if a.original:
        import boundaries
        boundaries.edge_cases()
        nodes = boundaries.scripts()["reachable_nodes"]
        print("PASS: original indoor closure", nodes)
        n,z=check_original(fields['original_instruction_anchors'],fields['fields']);print('PASS:',n,'pinned original instruction anchors and',z,'zero-load views.')
    if a.drafts:
        n,c=check_drafts();print('PASS:',n,'whole drafts preserve tokens after expanding',c,'literal macros.')
    if a.negative_controls:
        tests=[]
        changed=copy.deepcopy(fields);changed['fields']=[r for r in changed['fields'] if r['id']!='SMode'];tests.append(lambda:check_registry(changed,machines))
        bad={'path':'src/simulation/spider.c','line':1,'anchor':'NOT_AN_ORIGINAL_ANCHOR'};tests.append(lambda:check_citation(bad))
        badfields=copy.deepcopy(fields);next(r for r in badfields['fields'] if r['id']=='LionListM')['save_records'][0]['count']+=1;tests.append(lambda:check_registry(badfields,machines))
        for test in tests:
            try:test()
            except ValueError:continue
            raise ValueError('negative control was incorrectly accepted')
        print('PASS: rejected missing owned field, invented citation, and mutated SaveRec membership controls.')
    return 0
if __name__=='__main__':
    try:raise SystemExit(main())
    except (ValueError,KeyError,StopIteration) as error:print('FAIL:',error,file=sys.stderr);raise SystemExit(1)
