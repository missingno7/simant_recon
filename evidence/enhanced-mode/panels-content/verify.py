"""One final read-only-input verification round; only receipt writes are local."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

sys.dont_write_bytecode = True
from extract_objects import extract

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
recorded = json.loads((HERE/'object-records.json').read_text(encoding='utf-8'))
fresh = extract(Path(recorded['assets']))
assert recorded == fresh, 'Resource metadata changed or extraction is stale'
census = json.loads((HERE/'windows.json').read_text(encoding='utf-8'))
assert census['source_revision'] == subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
expected = {w['id']:w for w in fresh['windows']}
assert len(expected)==len(census['windows'])==18
seen=[]
procedural_count=interactive_count=0
for w in census['windows']:
    base=expected[w['id']]
    assert w['count']==base['count']
    if w['id']=='0x1600':
        assert w['objects']==[] and w['service_boundary']['routine']=='o09_35F5_03C6'
        continue
    assert len(w['objects'])==base['count']
    for o,b in zip(w['objects'],base['objects']):
        assert all(o[k]==v for k,v in b.items()), (w['id'],o['code'],'raw record differs')
        assert o['code'] not in seen
        seen.append(o['code'])
        assert isinstance(o['data_driven'],bool)
        assert set(['event','gesture','wait_loop','result']) <= o['action'].keys()
        assert o['raw_selectable']==bool(int(o['flags'],16)&2)
        if o['raw_selectable']:
            interactive_count+=1
            assert o['action']['event'] is not None, o['code']
            assert o['action']['wait_loop'] is not None, o['code']
        if not o['data_driven']:
            procedural_count+=1
            assert set(['routine','evidence','state','snapshot_field','missing','draws']) <= o['procedural'].keys()
            assert o['procedural']['evidence'] and o['procedural']['state']
        else:
            assert o['procedural'] is None
assert len(seen)==116
assert sum(w['count'] for w in fresh['windows'])==137

# Check cited source locations, not just presence of a path. Semantic anchors below
# additionally pin important function definitions and behavior clauses.
references=set()
refpattern=re.compile(r'((?:src|portable|include)/[A-Za-z0-9_./-]+\.(?:c|h|inc)):(\d+)')
for path in [HERE/'windows.json',HERE/'RESULT.md']:
    references.update((p,int(n)) for p,n in refpattern.findall(path.read_text(encoding='utf-8')))
source_hashes={}
reference_lines={}
for path,line in sorted(references):
    source=ROOT/path
    lines=source.read_text(encoding='utf-8').splitlines()
    assert 1<=line<=len(lines), (path,line)
    reference_lines[f'{path}:{line}']=lines[line-1].strip()
    source_hashes[path]=hashlib.sha256(source.read_bytes()).hexdigest()

anchors={
 'src/ui/colony_controls.c': {
    132:'void far ProcCasteEvent(',200:'void far ProcModeEvent(',
    332:'void far win_DrawModeWindow(',365:'void far win_DrawCasteWindow(',
    404:'void far DrawControlLevels(',435:'win_PrintfAtObj(obj, "%-ld%%", val)',
    438:'win_PrintfAtObj(obj, "%-ld", val)'},
 'src/ui/history_window.c':{39:'void far ProcHistoryEvent(',68:'void far ToggleHistButton(',198:'void far drawHistGraph('},
 'src/ui/info_cards.c':{374:'void far DisplayCard(',534:'void far OpenInfoWindow(',562:'void far PopUpInfoWindow(',648:'void far ProcInfoEvent('},
 'src/ui/scenario_dialogs.c':{180:'int far DoScenario(',218:'void far DoWinHelp(',259:'void far ScoreDialog(',
    321:'void far DrawCastePopUp(',443:'void far PictureDialog(',505:'void far EndGameDialog(',563:'void far SpiderDialog('},
 'src/ui/intro_credits.c':{53:'void far DrawSimPayoff(',141:'void far AboutDialog(',240:'void far ShowIntro('},
 'src/ui/yellow_commands.c':{755:'void far LionDialog(',808:'void far YellowDialog(',841:'if (!win_Events() && kbd_poll_bios_key())',1045:'void far YellowHelp('},
 'src/ui/editor_menus.c':{151:'int far MagnifyMenu('},
 'src/startup/game_session.c':{194:'int far ui_prompt_save_discard_cancel(',218:'case 0x0d:',221:'result = 0;'},
 'src/ui/save_load.c':{264:'int far o09_35F5_03C6('},
 'src/window/object_attributes.c':{369:'void far win_SetObjFormatStr(',595:'int far win_DoProxMenu(',664:'void far win_PrintfAtObj('},
 'src/window/events.c':{39:'void _fastcall win_dispatch_object_event(',206:'int far win_Events(',212:'int _fastcall win_GetEvent('},
 'src/window/menu_helpers.c':{357:'void far ButtonHeldInit(',364:'int far ButtonHeld('},
 'src/window/lifecycle.c':{210:'void far win_Open('},
 'src/window/object_geometry.c':{42:'void _fastcall RepointObjects(',409:'void _fastcall win_activate_pointer_regions('},
 'portable/whole_program/enhanced/snapshot.c':{49:'void __wrap_font_PrintStr(',230:'static void dialogs_snapshot('},
}
anchor_count=0
for path,checks in anchors.items():
    data=(ROOT/path).read_bytes()
    lines=data.decode('utf-8').splitlines()
    source_hashes[path]=hashlib.sha256(data).hexdigest()
    for n,s in checks.items():
        assert s in lines[n-1], (path,n,s,lines[n-1])
        anchor_count+=1

patterns=[r'\bWIN_CONTINUE_PROMPT\b',r'\b0x1b0[01]\b',r'\b691[23]\b']
direct_callers=[]
for p in (ROOT/'src').rglob('*'):
    if p.suffix.lower() not in ['.c','.asm']: continue
    for i,line in enumerate(p.read_text(encoding='utf-8').splitlines(),1):
        if any(re.search(q,line,re.I) for q in patterns):
            direct_callers.append(f'{p.relative_to(ROOT).as_posix()}:{i}:{line}')
assert not direct_callers, direct_callers
assert next(w for w in census['windows'] if w['id']=='0x1B00')['status']=='resource_only_no_direct_caller_found'

artifacts=['RESULT.md','windows.json','object-records.json','extract_objects.py','build_census.py']
receipt=dict(status='PASS',source_revision=census['source_revision'],
    method='Fresh read-only original resource reparse, complete record metadata equality, schema/coverage checks, reference bounds, semantic source anchors and direct-call scan. No game execution.',
    checks=dict(resource_windows=18,resource_records=137,content_windows=17,content_objects=len(seen),
                raw_selectable_content_objects=interactive_count,procedural_content_regions=procedural_count,
                cited_locations=len(references),semantic_source_anchors=anchor_count,
                file_selector='service boundary only',direct_continue_callers=direct_callers,
                background_game_processes='none started'),
    input_sha256=recorded['inputs'],source_sha256=source_hashes,
    reference_lines=reference_lines,
    artifact_sha256={n:hashlib.sha256((HERE/n).read_bytes()).hexdigest() for n in artifacts},
    limits=['No dynamic equivalence/timing run','No whole-repository gate (would write outside authorized scratch)',
            '1B00 live consumer remains unestablished; proposed source observations are not implemented'])
(HERE/'verification.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':'PASS',**receipt['checks']},indent=2))
