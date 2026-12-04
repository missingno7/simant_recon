"""Join mechanically extracted objects with source-reviewed presentation/event annotations.

No game execution, canonical writes, or external writes. Re-run extract_objects.py first.
"""
import copy
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
raw = json.loads((HERE/'object-records.json').read_text(encoding='utf-8'))
windows = copy.deepcopy(raw['windows'])
byid = {int(w['id'],16):w for w in windows}
names = {0x1200:'Behavior',0x1300:'Caste',0x1500:'History',0x500:'Info',0x1800:'Status / score',
         0x200:'Scenario chooser',0x300:'Intro',0x400:'End game',0xa00:'Quick tools gate',
         0xb00:'Full tools gate',0x1700:'Caste population',0x1a00:'Event / animation dialog',
         0x1b00:'Continue (resource-only)',0x1d00:'Magnify',0x1e00:'Picture / text / tutorial',
         0x1f00:'About / credits',0x2100:'Save / discard / cancel',0x1600:'File selector service boundary'}

def action(event=None,gesture='none',wait_loop=None,result='No object interaction.',evidence=None):
    return dict(event=event,gesture=gesture,wait_loop=wait_loop,result=result,evidence=evidence or [])

def proc(routine,evidence,state,snapshot=(),missing=(),draws=''):
    return dict(routine=routine,evidence=evidence,state=state,snapshot_field=list(snapshot),missing=list(missing),draws=draws)

def obj(code):
    return byid[code&0xff00]['objects'][code&255]

def setaction(code,gesture,wait,result,ev=None,refs=()):
    obj(code)['action']=action(ev or f'0x{code:04X}',gesture,wait,result,list(refs))

def setproc(code,p):
    obj(code)['data_driven']=False
    obj(code)['procedural']=p

def role(code,text): obj(code)['role']=text

def modal(wid,wait,injection,result,refs,missing=()):
    byid[wid]['modal_wait']=dict(wait_loop=wait,injection=injection,result=result,evidence=refs,
                               missing_snapshot_fields=list(missing))

for wid,w in byid.items():
    w['name']=names[wid]
    w['scope']='file-service-only' if wid==0x1600 else 'content-census'
    w['evidence']=['src/window/lifecycle.c:45','src/window/object_geometry.c:42','src/window/drawing.c:219']
    w['features']=[]
    for o in w['objects']:
        o['data_driven']=True
        o['procedural']=None
        o['role']=o['type_name']
        o['raw_selectable']=bool(int(o['flags'],16)&2)
        o['action']=action()
        o['record_evidence']=f"HCEGANT kind 0 id {w['resource_id']}, object {int(o['code'],16)&255}, decoded byte offset {o['resource_offset']}"
        if o['raw_selectable']:
            o['action']=action(o['code'],'source pointer hit (raw selectable bit)',
                               'win_translate_pending_event -> win_dispatch_object_event; owner-specific consumer below',
                               'No semantic branch established beyond generic source object handling.',
                               ['src/window/object_geometry.c:408','src/window/events.c:39'])
        if o['type'] in (12,18):
            o['action']=action(o['code'],'source title drag',
                               'win_dispatch_object_event -> win_track_move',
                               'Source geometry changes only when source WIN_FLAG_TITLE_DRAG is set. Native workspace moves are host-only.',
                               ['src/window/events.c:51'])
    w['frame_actions']=[]
    wf=int(w['flags'],16)
    if wf&4:
        w['frame_actions'].append(action('0xF083','source close control',
             'win_translate_pending_event','win_Close(front), flush; active owner loops observe closure.',
             ['src/window/object_geometry.c:377','src/window/events.c:175']))
    if wf&0x400:
        w['frame_actions'].append(action('0xF082','source lower control',
             'win_translate_pending_event','win_lower_or_dismiss(front), flush. Host layout operations do not invoke this.',
             ['src/window/object_geometry.c:396','src/window/events.c:171']))

# Persistent allocation content: static art already supplies labels/triangle contour.
for wid,kind,routine,handler,start in [(0x1200,'behavior','win_DrawModeWindow','ProcModeEvent',200),
                                     (0x1300,'caste','win_DrawCasteWindow','ProcCasteEvent',132)]:
    w=byid[wid]
    w['features']=['record-primitives','picture-hit-region','radio-group','triangle-knob','bar','formatted-text','held-input','picture-help']
    w['summary']='Background picture, labels, triangle contour, title, Auto/Manual and preset hit groups are records/art. Source adds knob, three numbers and bars. Numeric edit fields are a current native convenience, absent from the DOS object database.'
    role(wid+2,'Background illustration with triangle contour and baked-in control/axis labels')
    refs=[f'src/ui/colony_controls.c:{start}']
    setaction(wid+3,'click Help','DoWinHelp',
              f'Draw hidden help picture 0x{wid+14:04X}; leave on win_Events, owner closure, or ButtonHeld release; restore covered content.',refs=refs+['src/ui/scenario_dialogs.c:218'])
    setaction(wid+4,'click Auto',handler,'Set automatic=1 and hide group 4; no nested wait.',refs=refs)
    setaction(wid+5,'click Manual',handler,'Set automatic=0 and show group 4; no nested wait.',refs=refs)
    for i in range(3):
        setaction(wid+6+i,f'click Set {i+1}',handler,
                  f'Save current levels in previous preset, choose preset {i}, copy it, redraw and fall through to Manual.',refs=refs)
        p=proc('DrawControlLevels',['src/ui/colony_controls.c:404','src/ui/colony_controls.c:431'],
               [f'{kind}Levels.frac/mid/weight', 'g_1B62' if wid==0x1200 else 'g_1B64',
                'ModePopB[0..2]' if wid==0x1200 else 'CastePopB[0]'],
               [f'panels.{kind}.frac/mid/weight/percent/population'],
               draws='Direct win_PrintfAtObj: %-ld%% in percent mode, %-ld otherwise; value=(levels[i]*total+0x3fff)/0xffff, total=100 or source population.')
        setproc(wid+9+i,p)
        role(wid+9+i,'Procedurally printed allocation number; raw hit is selectable but consumer has no case for it')
        setaction(wid+9+i,'click raw number region',handler,
                  'No switch case: ignored. Display toggle belongs to objects F/10/11, not these number anchors.',refs=refs)
        setaction(wid+15+i,'click display-mode region',handler,
                  'XOR source percent flag and redraw; no edit or numeric-input wait.',refs=refs)
    setproc(wid+12,proc('DrawControlLevels',['src/ui/colony_controls.c:419','src/ui/colony_controls.c:441'],
           [f'{kind}Levels','g_1B4A' if wid==0x1200 else 'g_1B46','source palette translation'],
           [f'panels.{kind}.frac/mid/weight/bar_colors'],
           draws='Three vertical bars, black outlines and cleared remainder in object C; contour of allocation triangle is in background art.'))
    role(wid+13,'Triangle hit rectangle and procedural animated knob')
    setproc(wid+13,proc(routine,
           [f'src/ui/colony_controls.c:{332 if wid==0x1200 else 365}','src/ui/colony_controls.c:500'],
           [f'{kind}Levels',f'{"mode" if wid==0x1200 else "caste"}_knob_center','knobSize','PIC_TRIANGLE_KNOB=1400'],
           [f'panels.{kind}.triangle/knob/frac/mid/weight'],
           draws='Source SetTriLatPoint positions picture 1400 through hanim; native paints the copied pose without creating source animation sets.'))
    setaction(wid+13,'pointer down within isosceles triangle, ordered held moves, release',handler+' do/while StillDown',
              'Reject outside initial triangle; force Manual; BoundPointToTri/GetTriLatDist and redraw each changed sample; release saves active preset'+
              (' and cvtLevels2IdealCaste(IdealCaste).' if wid==0x1300 else '.'),refs=refs)
    role(wid+14,'Normally hidden help picture; explicit DoWinHelp draws it regardless of normal visible flag')
    if wid==0x1200:
        setaction(wid+2,'click selectable background picture',handler,'No switch case: ignored.',refs=refs)
    if obj(wid+12)['raw_selectable']:
        setaction(wid+12,'click raw bar region',handler,'No switch case: ignored.',refs=refs)
    w['native_extra']='Optional numeric edit commits call enhanced_submit_allocation(owner,axis,percent); this selects a source-reachable triangle pixel and retains the original event/tracker/release tail (actions.c:487). Do not implement independent percentage normalization.'
    modal(wid,handler+' triangle tracker / DoWinHelp',
          'Existing A01-A04/B01-B04 event routes and enhanced_submit_pointer(120D/130D) with enhanced_pointer_update samples; help via I05.',
          'Persistent panel normally returns to DoEvent; only tracker/help branches block.',refs,
          ['Per-window runtime flags for every object while non-front; current allocation copy only publishes objects 3..8.'])

w=byid[0x1500]
w['features']=['record-primitives','picture-hit-region','toggle-selection','plot','held-input','picture-help']
w['summary']='16000 supplies panel labels/buttons; 1503..150C are toggle hit regions. Graph canvas 150E, polylines, labels and held numeric annotations are source-drawn.'
series=['black population','red population','black food','red food','black health','red health','surface food','black eaten','black expired','black killed']
for i,label in enumerate(series):
    role(0x1503+i,label+' toggle')
    setaction(0x1503+i,'click toggle','ProcHistoryEvent -> ToggleHistButton',
              f'Toggle series {i}; retain max four selected graphs, evict oldest, allocate/release source color slot and redraw.',
              refs=['src/ui/history_window.c:39','src/ui/history_window.c:68'])
setaction(0x150d,'click Help','DoWinHelp','Display picture 16001 via hidden object 150F; event/closure/release ends help.',refs=['src/ui/history_window.c:44','src/ui/scenario_dialogs.c:218'])
setproc(0x150e,proc('win_DrawHistoryWindow / drawHistGraph',
        ['src/ui/history_window.c:169','src/ui/history_window.c:198','src/simulation/tables.c:239'],
        ['HistGraphs/AltHistGraphs (paired scale)','HistStart','HistCnt','shownGraphs[4]','histColor[10]','graphColors[4]','HistGraphStrs','hilite argument'],
        ['history.samples/start/count/shown/colors/selection_available'],
        ['History highlight-active flag (hilite=1 during held graph)','Immutable SHARED kind-4 HistGraphStrs=1050 and static graphColors={0x43,0x46,0x49,0x45}; current asset loader excludes kind 4.'],
        'Clear canvas, paired-series integer scale, 64-point ring traversal (63 line segments), slot-offset polylines, named or sprintf("%d",data[j]) endpoint annotation and outlined text box.'))
setaction(0x150e,'press graph and hold; release','ProcHistoryEvent while StillDown',
          'Draw all selected graphs with hilite=1 numeric endpoints; wait until release; redraw normal labels.',refs=['src/ui/history_window.c:47'])
role(0x150f,'Hidden help picture 16001')
modal(0x1500,'ProcHistoryEvent held graph / DoWinHelp',
      'I03 toggles 1503..150C; I04 pointer event 150E with held/release; I05 Help.',
      'Graph hold ends on StillDown=false; no second history-selection implementation.', ['src/ui/history_window.c:39'])

w=byid[0x500]
w['features']=['record-primitives','formatted-text','card-rich-text-links','held-popup','scrolling-text']
w['summary']='Only frame, title template and filled card canvas are kind-0 records. Card kind 17 embeds picture/link records and text frames; kinds 10/19/21 provide text/title/style. The card interpreter/layout and its draw-produced hit tables are additional presentation semantics.'
obj(0x501)['dynamic_text']=dict(routine='DisplayCard -> win_SetObjFormatStr',evidence=['src/ui/info_cards.c:408'],
    format='%s',values='card kind 19 title; underscores changed to spaces',snapshot_field='dialogs.objects[0501].text when Info is front; otherwise decode immutable title via cards.card')
setproc(0x502,proc('DisplayCard / win_PrintStyleTextInRect / PopUpInfoWindow',
    ['src/ui/info_cards.c:374','src/ui/info_cards.c:119','src/ui/info_cards.c:562'],
    ['g_2E26 card','g_2E04[16]/g_2E24 history','kind 17 PicRec/TextRec','kind 10 normalized text','kind 21 StyleRun face=0x100','fd_4EE5_0280 picture links','fd_4EE5_0000 styled word links','active held definition resource'],
    ['cards.card/previous/previous_index/link_count/links/links_available','immutable catalog kinds 10/17/19/21'],
    ['cards.content_available is never assigned true in snapshot.c','Typed decoded card blocks/styles/content validation or a faithful immutable card decoder','Source active popup resource/visibility and its source owner/request generation','Stable card+link occurrence identity adapter (existing observer gives source target and rect, not native layout-independent link intent)'],
    'Picture placement, rich word wrapping, style changes, picture hyperlinks, styled definition words and save-under definition popup. Source strips NUL/control runs and adjusts style positions; raw UTF text splitting is insufficient.'))
setaction(0x502,'click picture link; press/hold highlighted term; release definition popup','ProcInfoEvent; PopUpInfoWindow while StillDown calls win_Events',
    'Picture target 1 goes Previous if prior slot exists; positive target changes card and history ring; negative target or styled term opens definition until release. All are event 0502 plus source hit coordinates, not separate object IDs.',
    refs=['src/ui/info_cards.c:648','src/ui/info_cards.c:639'])
setaction(0x500,'click exposed selectable frame','ProcInfoEvent','Ignored: only 0502 is handled.',refs=['src/ui/info_cards.c:657'])
modal(0x500,'OpenInfoWindow (320-wide only) / PopUpInfoWindow',
      'I01 enhanced_submit_pointer(0502) with translated source link coordinates and held/release. Previous/Top Card native buttons select picture-link targets 1/128 through this same path.',
      'At 320-wide OpenInfoWindow loops until source window closes; larger modes return to main dispatcher. Popup ends only on release.',
      ['src/ui/info_cards.c:534','src/ui/info_cards.c:648','portable/whole_program/platform/sdl3/native_content.inc:199'])
w['native_extra']='Current card_scroll is native presentation state; source DisplayCard always uses firstLine=0. Native scrolling/search must not update source card history or source link tables. Current word-label matching in card_text is a bounded implementation, not proof of rich-style/link equivalence.'

w=byid[0x1800]
w['features']=['record-primitives','formatted-text','picture-hit-region','modal-schema']
w['summary']='13000 supplies score headings. 1802..1805 and Continue 180C are generic formatted-text records whose handles receive runtime values; 1806..180B are bare anchors directly printed by ScoreDialog.'
for i in range(4):
    role(0x1802+i,'Stored formatted score percentage')
    obj(0x1802+i)['dynamic_text']=dict(routine='ScoreDialog -> win_SetObjFormatStr',format='%d%%',
        values=f'CalcScore local scores[{i}]',snapshot_field='dialogs.objects[].text while front; history.score_metrics with availability guard',
        evidence=['src/ui/scenario_dialogs.c:266','src/window/object_attributes.c:369'])
for i in range(4,8):
    setproc(0x1802+i,proc('ScoreDialog',['src/ui/scenario_dialogs.c:277'],
        [f'local scores[{i}]','CurGameType','MiscStrs[16]'],
        ['history.score_metrics/score_metrics_available','panels.game_type'],
        ['Current score request generation/validity; percent observer cache is not reset per ScoreDialog','N.A. display string (MiscStrs[16], SHARED kind 4 id 1800) or captured final text'],
        'Direct "%d%%" for Full (CurGameType==2), otherwise MiscStrs[16]; not stored in object text.'))
for code,desc,state in [(0x180a,'Overall title / experimental explanation','MiscStrs[13]+ScenarioNameStrs[CurGameType]+MiscStrs[14], or MiscStrs[17] when type 3'),
                        (0x180b,'Overall score / experimental explanation','OverallScore via "%ld", or MiscStrs[18] when type 3')]:
    role(code,desc)
    setproc(code,proc('ScoreDialog',['src/ui/scenario_dialogs.c:288'],[state,'CurGameType'],
        ['history.last_overall_score','panels.game_type'],
        ['Exact rendered title/explanation strings and current request validity, or immutable kind-4 MiscStrs/ScenarioNameStrs'],
        'Direct centered text, not an object text handle.'))
obj(0x180c)['dynamic_text']=dict(routine='ScoreDialog -> win_SetObjFormatStr',format='%s',values='WindPromptStrs[14]',snapshot_field='dialogs.objects[180C].text',evidence=['src/ui/scenario_dialogs.c:270'])
role(0x180c,'Continue text; visible but NOT source-selectable (flags 0801)')
obj(0x180c)['action']=action('0x1800','click Continue text through underlying selectable root; native control ID is 180C',
    'ScoreDialog win_GetEvent loop','First fetched non-system event (!(code&0x8000)) ends wait; source closes, flushes, unlocks. A synthetic 180C would pass this predicate too but is not its shipped registered hit.',
    ['src/ui/scenario_dialogs.c:302','portable/whole_program/platform/sdl3/native_workspace.c:1573','src/window/object_geometry.c:422'])
setaction(0x1800,'click dialog/root','ScoreDialog win_GetEvent loop','Any fetched event without high bit exits. Keyboard Return/Escape are not directly tested in ScoreDialog.',refs=['src/ui/scenario_dialogs.c:302'])
modal(0x1800,'ScoreDialog while win_IsWinOpen',
      'Retain existing native Continue pointer-down/up route after source win_Open has completed its flush; route through source hit translator. General enhanced_submit rejects modal intents.',
      'Non-system fetched event or source window closure; then win_Close, win_FlushEvents, unlock.',
      ['src/ui/scenario_dialogs.c:302','portable/whole_program/platform/sdl3/native_workspace.c:1573'],
      ['Typed ScoreDialog wait identity and fresh complete text/score publication'])
w['native_extra']='Do not call CalcScore on repaint. Existing score observer captures percentages via font_PrintStr, caches them across requests and only requires bits 0..3 outside Full; type-3 explanations are not numeric score text.'

w=byid[0x200]
w['features']=['record-primitives','picture-hit-region','modal-schema']
w['summary']='Fully described frame, picture 2500 and six click regions. No procedural content hook in DoScenario.'
choices={2:'Quick; NewGame sets CurGameType=1',3:'Full; CurGameType=2',4:'Experimental; CurGameType=3',5:'Cancel; NewGame returns -1',6:'Tutorial; CurGameType=0',7:'Load; invoke canonical LoadGame, retry chooser if load fails'}
for i,result in choices.items():
    role(0x200+i,result.split(';')[0])
    setaction(0x200+i,'click picture-backed choice','DoScenario do/while win_GetEvent -> DialogClearWait/Callback DialogAbort',
              f'Return unchanged object code 0x{0x200+i:04X}; {result}.',refs=['src/ui/scenario_dialogs.c:180','src/startup/game_session.c:269'])
modal(0x200,'DoScenario',
      'S01/S02 need per-wait queue delivery of 0202..0207 after win_Open and initial win_FlushEvents. Do not send through main DoEvent while nested.',
      'Any fetched high byte 02 returns that code; DialogAbort closes and returns 0205. Loop calls DialogClearWait each unsuccessful poll, so timeout is repeatedly rearmed; Escape is explicitly read by DialogAbort.',
      ['src/ui/scenario_dialogs.c:184','src/ui/view_dialog_helpers.c:190','src/ui/view_dialog_helpers.c:377'],
      ['Active DoScenario wait schema/result set; request_schema_available currently remains zero'])

w=byid[0x300]
w['features']=['record-primitives','modal-schema']
w['summary']='Two static title/logo pictures 2000 and 2001 plus container; ShowIntro has no procedural frame animation loop. Registration blocks are decoded in memory but no additional intro text is drawn there.'
setaction(0x300,'click selectable splash root; keyboard key via BIOS queue','ShowIntro while win_IsWinOpen',
          'win_Events() or DialogAbortOrCont() closes; DialogWaitInit(40) gives shared secs*18 timer; no object-specific result.',refs=['src/ui/intro_credits.c:240','src/ui/intro_credits.c:273'])
modal(0x300,'ShowIntro',
      'Deliver source pointer/event or BIOS key to original poll after DialogWaitInit held-button flush; source owns 40-second timer and intro song.',
      'Window closes on event, nonzero BIOS key, or shared timer; source flushes at end.',
      ['src/ui/intro_credits.c:247','src/ui/intro_credits.c:273','src/ui/view_dialog_helpers.c:386'],
      ['ShowIntro wait identity, allowed dismissal channel and deadline; current dialog snapshot only gives owner/flags',
       'Explicit Intro publication seam: enhanced_source_poll does not publish for shipped owner0300 flags0801 unless another qualifying wait condition holds'])

w=byid[0x400]
w['features']=['record-primitives','formatted-text','modal-schema']
w['summary']='16100 supplies endgame panel. Type-1 anchors 0402..0404 receive source-selected scenario name, local final score and rating text directly.'
for code,state,desc in [(0x402,'ScenarioNameStrs[CurGameType]','scenario'),(0x403,'local score=CalcScore(scores)','final score via %ld'),(0x404,'EndGameRatingStrs[level]; level from local score, CurGameType, BlackWon','rating')]:
    role(code,desc)
    setproc(code,proc('EndGameDialog',['src/ui/scenario_dialogs.c:505','src/ui/scenario_dialogs.c:519','src/ui/scenario_dialogs.c:538'],
        [state],['panels.game_type'],
        ['Final score, selected scenario/rating strings or source-selected rating index, and BlackWon if showing outcome; local score is NOT copied to OverallScore here.'],
        'win_PrintfAtObj direct text; no object text handle.'))
setaction(0x400,'click selectable root; Return/Escape/any nonzero BIOS key via helper','EndGameDialog while open',
          'win_Events or DialogAbortOrCont ends it; after DialogWaitInit(100), shared timer also ends it. No distinct Continue object.',refs=['src/ui/scenario_dialogs.c:543'])
modal(0x400,'EndGameDialog',
      'I06 result adapter supplies event or BIOS key at active original wait, after initial DialogWaitInit. Do not return an independently computed score.',
      'Source closes on event/key/100-second timeout; source song continuation may call SRand2, then canonical post-dialog flow runs.',
      ['src/ui/scenario_dialogs.c:543'],['Local final score/rating/scenario text; wait deadline and song/request identity'])

for wid in [0xa00,0xb00]:
    w=byid[wid];w['features']=['record-primitives','picture-hit-region','proximity','held-input','modal-schema']
    w['summary']='Picture '+str(5010 if wid==0xa00 else 5011)+' and object geometry fully describe content; no extra procedural paint. '+('0A02 is the sole Experimental acceptance item.' if wid==0xa00 else 'There is no selectable acceptance item >=0B02: this is a restriction notice, not permission to enter Experimental.')
    setaction(wid,'click exposed root or dismiss outside','win_DoProxMenu',
              'Root code is in window range but below owner+2, so result remains -1. Outside auto-dismiss closes window and returns -1.',refs=['src/window/object_attributes.c:595'])
    if wid==0xa00:
        role(wid+2,'EXPERIMENTAL hit/proximity region')
        setaction(wid+2,'click item, or held pointer hover then release','win_DoProxMenu -> ButtonHeld / win_GetEvent / win_GetProxEvent',
                  '0A02 -> result 0. Caller SetExpTool(saved), CurGameType=3, ClearMyLife, MeMode=2, InitSpider, SetEditWinTitle, accept sound.',refs=['src/window/object_attributes.c:595','src/ui/editor_menus.c:73','src/ui/minimap.c:125'])
    modal(wid,'win_DoProxMenu',
          'Existing seams.c __wrap_win_DoProxMenu and __wrap_ButtonHeldInit supply a native choice as original logical event; source keeps lifecycle/selection/result. Release branch uses source lastProxObj.',
          'In-range event >=owner+2 returns event-owner-2; container event/closure returns -1. Full caller ignores result. No direct BIOS Return/Escape test in this loop.',
          ['src/window/object_attributes.c:595','src/window/menu_helpers.c:357','portable/whole_program/enhanced/seams.c:151'],
          ['For a unified future adapter: explicit proximity wait kind, permitted item/result set, held/armed phase (not just lastProxObj)'])

w=byid[0x1700]
w['features']=['record-primitives','formatted-text','bar','held-input','modal-schema']
w['summary']='14002 supplies row headings/art; 1702 is the numerical/bar chart canvas and 1703/1704 are palette anchors. DrawCastePopUp sets LessonTemp=1 and draws six rows for black and red; total row has text only.'
setproc(0x1702,proc('DrawCastePopUp',['src/ui/scenario_dialogs.c:321','src/ui/scenario_dialogs.c:357','src/ui/scenario_dialogs.c:364'],
    ['CastePopB[6]','CastePopR[6]','font metrics','palette objects 1703/1704','screen width'],
    ['panels.caste.population (CastePopB all six)'],['CastePopR[6]; panels.population_red is only total and is insufficient'],
    'Two sprintf("%d") counts per row, paired horizontal bars for indices 1..5, shared max excludes total index 0, spacing from source font/rect.'))
for code in [0x1701,0x1702]:
    setaction(code,'click content or held release','DrawCastePopUp do/while',
              'Calls win_Events for service but does not inspect a result code; loop ends when owner closes or ButtonHeld returns false; outside click auto-dismisses. A content event alone does not necessarily end it.',refs=['src/ui/scenario_dialogs.c:386'])
modal(0x1700,'DrawCastePopUp',
      'Existing enhanced_submit_wait_dismiss queues FF00 outside at source poll with token/owner guard; source auto-dismiss executes. Preserve ButtonHeldInit twice and held-release behavior.',
      'Owner closure or ButtonHeld false; win_Close(1700). No OK/result value.',
      ['src/ui/scenario_dialogs.c:386','portable/whole_program/enhanced/actions.c:393'],['CastePopR[6], explicit held-popup wait identity/phase'])

w=byid[0x1a00]
w['features']=['record-primitives','animation-scene','formatted-text','held-input','modal-schema']
w['summary']='One shared picture object 1A01 is changed to each background/help picture and auto-sized; 1A02 is a direct text anchor. Same owner has multiple incompatible waits; bitmap alone cannot identify their semantics.'
variants=[
    proc('YellowDialog',['src/ui/yellow_commands.c:808','src/ui/yellow_commands.c:822'],
         ['bitmap argument','promptIndex argument','WindPromptStrs[promptIndex+23]','YellowEatPnt','gfx_screen_width_pixels','OptionStates[3]'],
         ['dialogs.objects[1A01].bitmap/rect (background only)','panels.options[3]'],
         ['YellowDialog variant, prompt string, eating overlay pose/completion; no generic procedural dialog frame publication'],
         'Birth/death backgrounds 9101/9100 plus direct prompt and myDelay(300); eating 9110 then 9111 overlay after myDelay(45), sound and another delay.'),
    proc('LionDialog',['src/ui/yellow_commands.c:755'],
         ['frame local','t1/t2 locals','LionTrapPnts[frame]','MacTickCount','sound completion','OptionStates[3]'],
         ['dialogs.objects[1A01].bitmap/rect (base 9200 only)'],
         ['Source-selected 9201..9203 overlay poses and complete retained scene; initial sound-wait phase and request identity'],
         'Background 9200; sound-finish wait, then 9201..9203 at source-selected positions, frame repeats 2/3, fight sound on odd frames. Next frame +30 Mac ticks; deadline +300.'),
    proc('SpiderDialog',['src/ui/scenario_dialogs.c:563'],
         ['bmp/frame/t locals','AnTab[frame]','gfx_screen_width_pixels','MacTickCount','source RNG death-message choice'],
         ['dialogs.objects[1A01].bitmap/rect (background 12000 only)'],
         ['Selected AnTab frame picture+pose, retained composite, nested death-message request text and wait phase'],
         'Overlay AnTab[frame]+12001 at base rect, with +46,+77 at non-320 width, updates every 8 Mac ticks; effect repeats when frame wraps. Nested PictStrnDialog picks death text using SRand1(2).'),
    proc('DrawSimPayoff',['src/ui/intro_credits.c:53'],
         ['row local','nextFrame/deadline locals','g_2C2C[6][2] positions','screen-width correction','source song sequence'],
         ['dialogs.objects[1A01].bitmap/rect (background 16200 only)'],
         ['Six source-selected overlay poses, frame row, complete scene, payoff phase/deadline; background snapshot world overlays do not contain this dialog'],
         'Six copies of row+16210; source cycles row 1/2/0, next frame initially +30 then +8 Mac ticks, deadline +600; source delay before/after. Low-res temporarily changes picture layout.'),
    proc('YellowHelp',['src/ui/yellow_commands.c:1045'],
         ['MeMode','MeType','selected bitmap'],['dialogs.objects[1A01].bitmap/rect','world.player_mode/player_type'],[],
         'Select queen/ant/spider help background; no overlay animation. Painting itself is generic picture once selection is copied.')]
setproc(0x1a01,proc('YellowDialog / LionDialog / SpiderDialog / DrawSimPayoff / YellowHelp',
    ['src/ui/yellow_commands.c:755','src/ui/yellow_commands.c:808','src/ui/scenario_dialogs.c:563','src/ui/intro_credits.c:53','src/ui/yellow_commands.c:1045'],
    ['Source-local frame selectors, bitmap, pose, timer/sound phase and variant'],['dialogs.objects[1A01].bitmap/rect'],
    ['Per-dialog retained animation scene and active producer/wait identity'],
    'Generic background picture plus producer-specific overlays. See variants.'))
obj(0x1a01)['procedural']['variants']=variants
setproc(0x1a02,proc('YellowDialog',['src/ui/yellow_commands.c:824'],
    ['promptIndex','WindPromptStrs[promptIndex+23]'],[],['Direct prompt string or prompt resource+index; type-1 text anchor is not copied by dialogs_snapshot'],
    'Direct win_PrintfAtObj; default empty anchor is not the selected prompt.'))
setaction(0x1a00,'click selectable container; key through original helper, depending on active variant',
    'YellowDialog / LionDialog / SpiderDialog / DrawSimPayoff / YellowHelp',
    'Variant-specific; see modal_wait. No universal Continue code/default.',refs=['src/ui/yellow_commands.c:808','src/ui/scenario_dialogs.c:563','src/ui/intro_credits.c:53'])
modal(0x1a00,'Five producer-specific waits',
      'I06/P10 needs a typed adapter at original win_Events/win_GetEvent/DialogAbortOrCont/StillDown or sound-wait seam. Never dispatch DoEvent recursively. Background picture selections already flow through object snapshots.',
      'YellowDialog: myDelay uses elapsed ticks/3, win_Events and DialogAbortOrCont; extra DialogWaitInit(3) loop runs only if !win_Events() && kbd_poll_bios_key() as written. Lion: initial mySoundIsDone busy wait has no dismissal, then any win_Events/closed/deadline. Spider: 8-second DialogWaitInit, event or helper ends animation, then mandatory nested 1E death text and cleanup. Payoff: DialogWaitInit(10), helper or +600 Mac ticks, plus source delays. YellowHelp: 30-second helper or fetched high-byte 1A event, while window open.',
      ['src/ui/yellow_commands.c:773','src/ui/yellow_commands.c:822','src/ui/scenario_dialogs.c:578','src/ui/intro_credits.c:87','src/ui/yellow_commands.c:1060'],
      ['Source variant/phase, allowed dismissal channel, deadline/held barrier, overlay scene and direct text'])

w=byid[0x1b00];w['features']=['record-primitives','modal-schema'];w['status']='resource_only_no_direct_caller_found'
w['summary']='Resource has selectable filled root 1B00 and plain text 1B01. No WIN_CONTINUE_PROMPT, literal 0x1B00 (case-insensitive), decimal 6912 or 1B01 direct use was found in src C/ASM. The docs inventory alone does not establish a modal loop or a live action.'
setaction(0x1b00,'click raw selectable root','UNESTABLISHED',
    'Resource establishes event 1B00 only. No proven consumer/end predicate. Do not infer the PictureDialog, YellowDialog or alert loop.',refs=['include/windows_ids.h:480'])
modal(0x1b00,'UNESTABLISHED',
      'No approved injection point until a live caller is demonstrated. Proposed reuse of a shared Continue renderer is a hypothesis, not a source behavior claim.',
      'Unknown.', ['include/windows_ids.h:480'],['Live caller/wait/result policy'])

w=byid[0x1d00];w['features']=['record-primitives','formatted-text','held-input','modal-schema']
w['summary']='4510 supplies magnifier panel. Three type-1 anchors receive caste/egg-stage, activity and load strings selected by source life byte and ant-list lookup.'
for code,values in [(0x1d02,'EggStr[t&7] if caste==0 else CasteStr[(t&0x78)>>3]'),
                    (0x1d03,'ModeStr[k], k from FindInAList/FindInBList/FindInRList and corresponding *listM[i], or 0'),
                    (0x1d04,'LoadStr[caste]')]:
    setproc(code,proc('MagnifyMenu',['src/ui/editor_menus.c:151','src/ui/editor_menus.c:178'],
        ['x/y/plane arguments','LifeA/LifeB/LifeR t',values],
        [f'dialogs.objects[{code:04X}].text via completed font_PrintStr observer'],
        ['Text observer request validity/clear-on-new-magnify (cache currently retained); optional raw t/plane/tile context if renderer needs more than already-selected strings'],
        'Direct win_PrintfAtObj; snapshot.c observes strings and prepends Behavior:/Carrying: for objects 3/4.'))
for code in range(0x1d00,0x1d05):
    setaction(code,'click raw panel or hold/release original inspection gesture','MagnifyMenu while win_IsWinOpen && ButtonHeld',
        'No event result inspected here. Closure or ButtonHeld=false ends loop; ButtonHeldEnd drains release/flushes, source closes, returns life byte t. Empty tile returns -1 before opening.',refs=['src/ui/editor_menus.c:208'])
modal(0x1d00,'MagnifyMenu',
      'Existing seams.c MagnifyMenu/ButtonHeldInit/ButtonHeld native proximity wrapper shows copied strings then source ButtonHeld returns false; original ButtonHeldEnd/close/t return remain canonical.',
      'Return t on released/closed popup; -1 before open if t==0. Do not return a newly queried native tile value.',
      ['src/ui/editor_menus.c:208','portable/whole_program/enhanced/seams.c:105','portable/whole_program/enhanced/seams.c:160'],
      ['Explicit held-magnifier schema and fresh request-scoped observed strings'])

w=byid[0x1e00];w['features']=['record-primitives','picture-hit-region','measured-text-lines','modal-schema']
w['summary']='Frame, color anchor and Continue text are records. PictureDialog computes size from supplied picture and line widths, then directly draws picture and each centered caller-supplied line. A kind-0 decoder cannot recover its call arguments.'
setproc(0x1e01,proc('PictureDialog / PictStrnDialog / CustomerIDDialog',
    ['src/ui/scenario_dialogs.c:415','src/ui/scenario_dialogs.c:443','src/ui/scenario_dialogs.c:618'],
    ['strings[]/count/picture/force arguments','font_StringWidth/font_FontHeight','screen size','PictStrnDialog kind-4 resource','CustomerID registration handles'],
    ['dialogs.objects[].rect (computed root bounds only)'],
    ['PictureDialog request picture ID, copied lines/count and resolved line/paint rectangles/font/color; nested request identity','CustomerID selected six strings (some are decoded startup data, not immutable art)'],
    'Centered supplied bitmap and text lines; lines can come from tutorial/event kind-4 resources or six runtime registration strings. force is not a distinct dismissal rule inside PictureDialog.'))
role(0x1e02,'Static Continue text; nonselectable, hit reaches 1E00')
setaction(0x1e00,'click selectable container; BIOS key','PictureDialog win_GetEvent loop',
          'After DialogWaitInit(15), any fetched non-system event, DialogAbortOrCont key/timer, or source closure ends wait; source closes and resets font.',refs=['src/ui/scenario_dialogs.c:486'])
modal(0x1e00,'PictureDialog',
      'Capture request at PictureDialog entry and completed draw; input adapter feeds original non-system event/BIOS key after initial held-button flush. Nested 1E over Spider 1A needs parent request restoration.',
      '15-second shared timer or any nonzero BIOS key or fetched !(code&8000) or window closure. Caller frees its own text/resources after return.',
      ['src/ui/scenario_dialogs.c:469','src/ui/scenario_dialogs.c:486'],['Picture ID/lines/count/font/geometry and nested request/parent identity'])

w=byid[0x1f00];w['features']=['record-primitives','scrolling-text','animation-scene','modal-schema']
w['summary']='3000 is credits background; 3001 is the initial/fallback credits panel and its rectangle/color anchor. AboutDialog replaces the latter with clipped scrolling STR_CREDITS text using source timer and pixel/line locals.'
setproc(0x1f02,proc('AboutDialog',['src/ui/intro_credits.c:141','src/ui/intro_credits.c:173','src/ui/intro_credits.c:192'],
    ['STR_CREDITS=1700 kind 4','list/n locals','count','line','pix','timer','drawn','font height'],[],
    ['Immutable decoded SHARED kind-4 credits strings (not loaded by current catalog)','Source scroll origin/line/pixel, current visible text scene and acceptance gate count/request phase'],
    'Redraw background, wait 0x5a ticks, then scroll one pixel per WaitedEnough(1), with 0x36 pause at first line/pix==1; copy screen up 1 and draw/clear clipped lines; repeat. Source frame timing owns the scroll.'))
w['window_level_input']=action('any source event, including desktop 0xFF00; helper BIOS key',
    'click or key, subject to source count gate','AboutDialog two nested WaitedEnough loops',
    'Initial pause allows exit only if count>1; scrolling wait only if count>3. Earlier input flushes and breaks its current delay rather than exiting. DialogClearWait rearms helper to 5400 ticks each delay.',
    ['src/ui/intro_credits.c:161','src/ui/intro_credits.c:183'])
modal(0x1f00,'AboutDialog',
      'Current enhanced_cancel_credits makes wrapped DialogAbortOrCont return 1, but source count gates still decide when out is reached. New renderer must observe scrolling scene at source-selected timing, without advancing timers on paint.',
      'Gated event/helper -> out; free list, purge kind4, flush, close. There is no selectable credits object; 1F00 flags0801 is not selectable.',
      ['src/ui/intro_credits.c:161','src/ui/intro_credits.c:222','portable/whole_program/enhanced/seams.c:9'],
      ['Source credits progress/frame and acceptance gate; request-scoped string content'])

w=byid[0x2100];w['features']=['record-primitives','text-button','measured-text-lines','modal-schema']
w['summary']='Three real text buttons are data-driven. Source loads message kind10 id (0x41-which)*2 and directly wraps it into 2101; 2102 is a layout/anchor object. Low-res outline is another source draw operation.'
setproc(0x2101,proc('ui_prompt_save_discard_cancel',['src/startup/game_session.c:194','src/startup/game_session.c:203'],
    ['which argument','kind 10 resource id (0x41-which)*2','gfx_display_mode/screen width'],[],
    ['Prompt which/message resource ID or copied final wrapped text; not panels.prompt/EditMessage'],
    'win_PrintTextInRect into 2101; optional 2-pixel outline when gfx_display_mode&1. which=0 for LoadGame, 1 for MenuQuit.'))
for code,key,result in [(0x2103,'Return or D/d',0),(0x2104,'S/s',1),(0x2105,'Escape or C/c',2)]:
    setaction(code,'click text button; '+key,'ui_prompt_save_discard_cancel for(;;)',
        f'Return {result}: '+['discard','save','cancel'][result]+'; unlock/release message resource, close window. Return is discard, not Save.',
        refs=['src/startup/game_session.c:217'])
modal(0x2100,'ui_prompt_save_discard_cancel',
      'S05 typed adapter feeds 2103/2104/2105 to original win_GetEvent, or original exact BIOS key. Do not turn OS dialog defaults into different return codes.',
      '2103/Return/Dd ->0; 2104/Ss ->1; 2105/Escape/Cc ->2; unrecognized input stays in loop. No timeout or source close-control bit.',
      ['src/startup/game_session.c:217','src/startup/game_session.c:236'],['which/message text and active prompt generation'])

# File selector deliberately has no per-widget renderer/action proposal.
w=byid[0x1600];w['objects']=[];w['features']=['common-file-dialog-service'];w['scope']='service boundary only; raw records retained mechanically in object-records.json'
w['summary']='FileSelect is o09_35F5_03C6(name,title,verb,save), not SaveGame/LoadGame. Interpose this presentation service; return 1 and a DOS-visible selected path in name, or 0 on cancellation. Keep serializers, overwrite prompt, dirty policy and post-load initialization in their canonical callers.'
w['service_boundary']=dict(routine='o09_35F5_03C6',evidence=['src/ui/save_load.c:264','src/ui/save_load.c:117','src/ui/save_load.c:167','src/ui/save_load.c:513'],
    request='name output buffer, title, verb, save=0 load / 1 save; canonical caller local name[100]. Historical name input is read before selector clears it, although these callers do not initialize that local.',
    response='int 1 success, name receives DOS drive/path plus source-normalized basename ending .ant; int 0 cancelled, caller ignores name. Historical cancel path may still contain directory prefix after close; do not treat an empty path as the result contract.',
    preserve='Virtual DOS-drive/native-path mapping; source 8-character basename normalization (space/comma -> _, .ant); remembered directory/drive behavior, process CWD restoration to startup_working_directory. SaveGame(useLast) can bypass service. Avoid duplicate native overwrite decisions: source SaveGame owns ui_choice_prompt and retry.',
    existing='No general native common-dialog service adapter in current source examined; existing drive_directory provider is file I/O, not dialog-result injection.',
    missing='Typed pending file request/result token, path mapping/encoding/length contract, remembered directory policy and clock/audio/event servicing during native modal dialog.',
    excluded='No custom file-list/edit/scroll renderer required here. Do not port FileSelect filesystem enumeration or the 307-record serializer into native UI.')

features=[
 ('record-primitives','Ordered clip/fill/frame/outline, picture (incl mask), font/text/justification, runtime formatted text, resolved geometry/visibility/selection',['all']),
 ('picture-hit-region','Picture/label plus independent event hit region (including invisible selectable objects)',['0200','0A00','0B00','1200','1300','1500','1800','1D00']),
 ('radio-group','Exclusive sticky Auto/Manual and three presets; dynamic visible/enabled/selected flags',['1200','1300']),
 ('toggle-selection','Ten independent history toggles with source max-four/color state',['1500']),
 ('bar','Three vertical allocation bars; paired horizontal caste-population rows',['1200','1300','1700']),
 ('triangle-knob','Static triangle picture plus copied knob position and canonical held tracker',['1200','1300']),
 ('plot','Multi-series ring polylines, source paired scale, names/numeric endpoint boxes',['1500']),
 ('card-rich-text-links','Kind17 picture/text frames + kind10/19/21 text/title/styles; native link layout mapped to original source link intent',['0500']),
 ('held-popup','Definition text panel while source StillDown, restored on release',['0500']),
 ('picture-help','Temporarily draw hidden help picture through original hold/event wait',['1200','1300','1500','1A00']),
 ('measured-text-lines','Wrapped/centered runtime lines, optional picture, measured dialog size',['1E00','2100']),
 ('animation-scene','Retained source-selected picture stamps/poses, no native RNG/time authority',['1A00','1F00']),
 ('scrolling-text','Source-driven credits scrolling; optional independent native Info viewport scrolling',['1F00','0500']),
 ('held-input','Capture/down/ordered move/release and source ButtonHeld/proximity phase; cancellation preserves source tail',['1200','1300','1500','0500','1700','1D00','0A00','0B00']),
 ('proximity','Source lastProxObj highlighting and click/held-release choice',['0A00','0B00']),
 ('modal-schema','Per-producer request stack/token, input/result policy, default/timeout/flush/cleanup owned by source',['0200','0300','0400','1800','1700','1A00','1B00 (unestablished)','1D00','1E00','1F00','2100']),
 ('common-file-dialog-service','Native OS editable file picker returns path/result at FileSelect boundary',['1600']),
]
result=dict(schema_version=1,task='panels-content-census',
    source_revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
    provenance=dict(input_assets=raw['assets'],sha256=raw['inputs'],method='Static source tracing and read-only shipped-resource parsing; no game run or desktop capture.',
                    source_aliases='src/program.json binds address aliases used in scenario_dialogs.c to win_GetEvent/win_Events, win_Open/Close, ButtonHeldInit/ButtonHeld, DialogWaitInit/DialogClearWait/DialogAbort/DialogAbortOrCont, win_SetObjFormatStr and win_PrintfAtObj.'),
    semantics=dict(data_driven='True means paint description exists as record/art/text, including generic formatted-object text once source has filled its handle. Runtime state is still required. False means this region also receives direct procedural draw output not represented in its object record.',
                   objects='All shipped objects in the 17 content windows, including noninteractive/layout/hidden objects. File selector has only a service entry per brief; its mechanically decoded records remain in object-records.json.',
                   procedural='Null for generic record primitives; non-null gives producer evidence/state/publication gaps. Multiple effects targeting one object are variants, not invented object IDs.',
                   actions='raw_selectable is shipped flags&2, not a semantic command guarantee. Ignored hits are explicit. Source F083/F082 frame actions are separate from host layout. Window-level input covers waits that inspect any event rather than an object code.',
                   missing='Strings listed under missing are proposed observations/adapters, not implemented snapshot fields.',
                   inference='Renderer feature grouping and proposed observation schemas are design recommendations. 1B00 live use is unestablished. No runtime equivalence or unseen Windows reference behavior is claimed.'),
    common_evidence=['src/window/events.c:39','src/window/events.c:153','src/window/events.c:206','src/window/events.c:212',
                     'src/window/lifecycle.c:210','src/window/menu_helpers.c:357','src/ui/view_dialog_helpers.c:190',
                     'portable/whole_program/enhanced/snapshot.c:230','portable/whole_program/enhanced/actions.c:325',
                     'portable/whole_program/enhanced/seams.c:238'],
    snapshot_limits=[
      'dialogs.objects is only the front source owner; limit 32 fits all targets here (max21) but is not a persistent all-window runtime model.',
      'dialogs.task_token changes only on observed owner/modal-bit changes, not producer/phase/reentry at same owner. request_schema_available remains zero (frame is memset then never assigned).',
      'modal is flags&0x40 (inhibit auto-dismiss semantics), not a catalog of source wait kinds or keyboard defaults.',
      'Only types5/9/12 inline and16/17/18 formatted text are generally copied. Type1 direct draw anchors lose text except the explicit Magnify observer.',
      'Type6 current bitmap copied; direct win_DrawBitMap overlays, credits scroll, PictureDialog picture/lines and save-prompt message are not copied.',
      'Score percent observer and magnify_text caches lack request-local reset/validity; history.last_overall_score is not EndGameDialog local score.',
      'Current assets.c loads pictures and card kinds10/17/19/21 plus selected tile banks, FONT2 only; excludes kind0 and kind4. New objects decoder supplies kind0; kind4/string lists and all needed font choices remain separate requirements.',
      'Generic task-result submission is unavailable: enhanced_submit rejects nonzero task_token/sample_count; enhanced_submit_hit refuses modal front windows. Existing dedicated seams cover proximity, magnifier and limited dismissals only.'
    ],
    renderer_features=[dict(id=i,description=d,windows=ws) for i,d,ws in features],windows=windows)
(HERE/'windows.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
print(f"Wrote {len(windows)} windows; {sum(len(w['objects']) for w in windows)} content objects; file selector boundary only.")
