# Content windows and DOS-hosted dialogs: renderer census

Source revision: `544f6cfc94617d786a87c1ac46c5d359f4dda9de`.
Scope: the five content windows, twelve compatibility-window IDs, and the file-selector service boundary in the brief. `windows.json` enumerates **116 objects in 17 content windows**, plus a service-only entry for `1600`. `object-records.json` preserves the mechanical extraction, including the selector's 21 records (137 records total). It records input SHA-256 identities, raw flags, groups, layout operands, picture IDs and text. All outputs are in this directory; no canonical changes or commits.

This is a static source/resource census, not a runtime-equivalence receipt. No game was started and no desktop was captured. File names/names of renderer features and proposed snapshot fields below are our design grouping. Source routines, object records and existing publications are facts; the unresolved live use of `1B00` is explicitly unestablished.

## Reading the JSON

Each object has `code`, numeric `type`, `data_driven`, `procedural`, and `action {event, gesture, wait_loop, result}`. Additional fields retain raw evidence, role and provenance. `procedural` includes exact producer references, state, existing snapshot fields and missing observations; `1A01` has separate producer variants. Window entries also describe modal injection boundaries and frame actions.

`data_driven: true` means generic record/art/text painting suffices, **including formatted object text after the source has filled its handle**. It does not mean immutable initial resources contain the current value or selected/visible state. `false` means direct source draw output adds content absent from that record. Type 1 is frequently just an invisible hit/layout/color anchor, not a button with its own caption. Picture labels are often baked into art.

`raw_selectable` is the shipped flag bit 2. Source registers such hit regions independently of visibility (`src/window/object_geometry.c:409`); a selectable object can still have no semantic case. JSON explicitly marks ignored hits. Native layout/focus/moves do not become source close/lower/title-drag actions.

## Shared input and publication boundaries

- `win_GetEvent` consumes a pending event; `win_Events` only translates/tests one. Both run source translation, selection feedback, radio/toggle handling and repeated-click classification (`src/window/events.c:39`, `:153`, `:206`, `:212`). Do not bypass these effects by calling a business operation directly.
- `win_Open` flushes events at its end (`src/window/lifecycle.c:210`). Retain a native intent until this barrier and the active wait are established. Native visibility or an early first paint is insufficient.
- `ButtonHeldInit` arms a two-tick gate. After arming, `ButtonHeld` requires an observed hold before its release result; it is not simply `!mouse_down` (`src/window/menu_helpers.c:357`). Held popups and proximity menus need down/release phase, not just a final selected value.
- `DialogWaitInit(n)` first drains held input with event flushing, then sets `n*18` source ticks. `DialogClearWait` resets to 5400 ticks. `DialogAbort` tests the shared timer or Escape; `DialogAbortOrCont` tests timer or **any nonzero BIOS key**. `myDelay(n)` tests elapsed `n/3` ticks, events and that helper. `MacTickCount` is `TickCount()*3`. See `src/ui/view_dialog_helpers.c:147`, `:166`, `:190`, `:198`, `:377`, `:386`.
- Source aliases in `src/program.json` establish that the address-based calls in `scenario_dialogs.c` are these same routines. In particular `f_218D_03F1=win_GetEvent`, `f_218D_03E8=win_Events`, `f_1FD2_057F/0598=ButtonHeldInit/ButtonHeld`, `f_00F8_02F7=DialogWaitInit`, `f_00F8_05F2=DialogAbortOrCont`, and `f_22BF_0D53=win_PrintfAtObj`.
- Current `dialogs.objects` copies only the **front** source window: type, flags, resolved rectangle, current type-6 bitmap, and text for types 5/9/12/16/17/18 (`snapshot.c:230`). Its capacity 32 fits every target here, but it is not an all-window persistent runtime model. Type-1 direct text draws disappear unless specially observed.
- `dialogs.modal` is derived from flag `0x40` (inhibit auto-dismiss); it is not a description of a wait. `task_token` changes only on observed owner/modal-bit changes, so it cannot identify five producers of `1A00`, nested phases or same-owner reentry. `request_schema_available` is never set. General `enhanced_submit` rejects nonzero `task_token` and sample transcripts; `enhanced_submit_hit` refuses modal fronts (`actions.c:325`, `:617`). A typed adapter is still needed for most waits.

## A. Content windows

### Behavior `1200` and Caste `1300` — 18 objects each

The record picture `1202=4600` / `1302=4620` supplies the background, control/axis labels and triangle contour. Titles, Help hit region `03`, Auto/Manual `04/05` (group 3), Set 1–3 `06..08` (group 4), hidden help picture `0E=4601/4621`, and hit geometry are data. The source does not draw the triangle contour in `DrawControlLevels`.

Procedural content:

| Target | Producer and evidence | State/publication |
|---|---|---|
| `09..0B`: allocation numbers | `DrawControlLevels`, `src/ui/colony_controls.c:404`, `:431` | Levels, percent flag `g_1B62/g_1B64`, total `ModePopB[0]+[1]+[2]` or `CastePopB[0]`. All copied in `panels.behavior/caste`. |
| `0C`: three bars, outlines and cleared remainder | Same, `:419`, `:441` | Levels and translated `g_1B4A/g_1B46` colors; copied as `bar_colors`. |
| `0D`: live knob picture 1400 | `win_DrawModeWindow :332`, `win_DrawCasteWindow :365`, `SetTriLatPoint :500` | Copied triangle rectangle, knob center and levels. Source owns hanim creation/removal. Native repaint only paints copied pose. |

Numbers use `%-ld%%` with `(100*level+0x3fff)/0xffff`, or `%-ld` with the source population total. Their type-1 anchors do not contain the resulting text.

Actions: `1204/05`, `1304/05` select Auto/Manual; `06..08` save the old preset, load the chosen preset and fall through to Manual. `0F/10/11` toggle percent/count. **The raw selectable number anchors `09..0B` are ignored by these event switches.** Behavior's selectable background and Caste's selectable bar area are also ignored. Full inert-object enumeration is in JSON.

Triangle `120D/130D` enters `ProcModeEvent` / `ProcCasteEvent`'s `do/while StillDown` (`colony_controls.c:200`, `:132`). Reject an initial point outside the isosceles triangle; preserve changed pointer samples, clamping, fixed-point `GetTriLatDist`, redraw, and release. Release saves the preset; Caste additionally runs `cvtLevels2IdealCaste`. Existing A03/B03 pointer actions retain this path. Independent normalized sliders would change it.

Help `1203/1303` enters `DoWinHelp` (`scenario_dialogs.c:218`): explicit hidden picture draw, deactivate pointer regions, flush, wait for an event/closure/ButtonHeld release, flush and restore. Preserve this even if native help paints a picture directly.

The current native numeric edit fields are **not DOS objects**. They are an optional native convenience through `enhanced_submit_allocation` (`actions.c:487`), which finds a source-reachable triangle pixel and retains the original event/release tail. No additional editable field is required for a faithful renderer. Existing dedicated allocation snapshots cover numerical display state; a generic renderer still needs live flags for all objects while non-front, beyond the copied `control_flags[6]` for objects 3..8.

### History `1500` — 16 objects

Picture `1502=16000` supplies headings/button art. `1503..150C` are ten source toggles: black/red population, black/red food, black/red health, surface food, eaten, expired, killed. `ToggleHistButton` (`src/ui/history_window.c:68`) owns the max-four selection, eviction, ordering and color allocation. `150D` displays hidden help picture `150F=16001` through `DoWinHelp`.

Canvas `150E` is procedural: `win_DrawHistoryWindow :169`, `drawHistGraph :198` clear it, scale against paired `HistGraphs/AltHistGraphs`, traverse the ring, offset paths by slot, and draw line-end labels/boxes. The graph selection index is transformed by `(g&1)*5+(g>>1)`; the backing/paired tables are `src/simulation/tables.c:239`. Scale is source integer multiply/divide logic, not the current native painter's per-series normalization.

`history.samples[10][64]`, `start/count`, `shown[4]`, `colors[10]` and `selection_available` already cover dynamic graph data and choice. Names come from `HistGraphStrs` (SHARED kind 4 ID 1050); palette slots are static `{0x43,0x46,0x49,0x45}`. The asset loader currently omits kind 4. A press on `150E` redraws endpoints as `sprintf("%d",data[j])`, waits in `while(StillDown())`, then restores names (`history_window.c:47`). Add an observed highlight-active phase if presentation depends only on snapshots. I03/I04 already route toggles/held graph to source.

### Info `0500` — 3 objects

The kind-0 records only describe frame `0500`, title template `0501=%s`, and filled canvas/hit target `0502`. `DisplayCard` (`src/ui/info_cards.c:374`) interprets selected card kind 17: `P` picture records include picture/link rectangles, and `T` records contain text rectangles and text-frame IDs. Kinds 10/19/21 supply body/title/style. `0501`'s source-formatted title replaces underscores with spaces and is generically renderable from the text handle while front.

Canvas content needs a card interpreter, rich wrapping/style layout and links. Source also strips NUL/control runs and adjusts style positions (`info_cards.c:481`); `win_PrintStyleTextInRect :119` derives definition hit rectangles from face `0x100`. A plain word/label matcher is not the complete style semantics. `PopUpInfoWindow :562` directly draws rich definition text into a save-under panel while the pointer remains down.

Existing `cards.card/previous/previous_index`, source link rectangles/targets/labels and `links_available` are copied by `card_observer.inc`. The immutable catalog already loads kinds 10/17/19/21. **`cards.content_available` remains zero**; parsed block/style content validity, an active source popup resource/phase and stable card/link occurrence identity are not published. It is reasonable to decode immutable card blocks in native presentation, but map native hit boxes to the source-produced link identity/coordinates; keep the source hit-table draw running.

All semantic clicks use `0502`: picture target 1 = Previous, positive target = new card (128 is Top Card), negative target = held definition; styled terms also open held definitions (`ProcInfoEvent :648`). Source `PopUpInfoWindow` loops on `StillDown` while servicing `win_Events`, then restores. No separate source objects exist for native Previous/Top Card buttons. Existing I01 pointer route translates to source link coordinates. At 320-pixel width `OpenInfoWindow :534` itself loops until source closes; otherwise main dispatch handles Info.

Current native `card_scroll` is host viewport state. Source `DisplayCard` renders `firstLine=0`; host scrolling/search must leave card history and source link tables alone. The shared renderer needs card clipping and optional host scroll, not a new game scrolling state.

### Status / score `1800` — 13 objects

Picture `1801=13000` supplies score headings. `ScoreDialog` (`src/ui/scenario_dialogs.c:259`) calls `CalcScore` once, stores `OverallScore`, and fills **formatted text handles** `1802..1805` with `%d%%` and `180C` with `WindPromptStrs[14]`. These are generic object text once populated (`win_SetObjFormatStr`, `src/window/object_attributes.c:369`).

`1806..1809` are type-1 anchors directly printed as Full-game percentages or `MiscStrs[16]` (N.A.); `180A/B` are direct overall title/value or the two Experimental explanations (`scenario_dialogs.c:277`, `:288`). Title concatenates `MiscStrs[13]+ScenarioNameStrs[CurGameType]+MiscStrs[14]`; value uses `%ld`. Experimental mode must retain its explanatory strings, not blindly print an overall number.

`history.score_metrics`, `score_metrics_available`, `last_overall_score` and `panels.game_type` exist. Percent observation in `snapshot.c:49` retains a cache across requests; outside Full its availability only requires the first four fields. Add current-request validity and final display strings (or immutable kind-4 Misc/Scenario lists). Never call `CalcScore` on repaint. A passive docked Status view also must not imply a fresh source score transaction.

`ScoreDialog :302` consumes the first fetched event with `!(code&0x8000)` or leaves on source closure, then closes/flushes/unlocks. **`180C` is a native control ID and visible Continue text, but shipped flags `0801` do not register it as selectable.** Clicking it hits the selectable root `1800`; a synthetic `180C` would also satisfy the loop predicate. Current native code retains the early click and sends original hosted pointer down/up after source front/flush (`native_workspace.c:1573`). Preserve that barrier. The loop has no direct Return/Escape handling or timeout.

## B. Compatibility clients

### Scenario chooser `0200` — 8 objects

Frame, picture 2500 and six click regions are entirely record/art-driven. `DoScenario`, `src/ui/scenario_dialogs.c:180`, opens and flushes before its own poll. Inject an original event into that wait, not into reentrant main `DoEvent`.

| Event | `DoScenario` / canonical caller result |
|---|---|
| `0202` | Return code; `NewGame` selects Quick = 1. |
| `0203` | Full = 2. |
| `0204` | Experimental = 3. |
| `0205` | Cancel; `NewGame` returns -1. |
| `0206` | Tutorial = 0. |
| `0207` | Canonical LoadGame; failed/cancelled load retries chooser. |

The loop returns any fetched high-byte-02 event unchanged; only the six shipped regions have meaningful caller cases (`src/startup/game_session.c:269`). `DialogAbort` also closes/returns `0205`. Each unsuccessful iteration calls `DialogClearWait`, repeatedly rearming its timer, so do not impose an independent fixed chooser timeout. Add typed chooser request/result availability.

### Intro `0300` — 3 objects

Pictures 2000/2001 and container are sufficient visual data. `ShowIntro`, `src/ui/intro_credits.c:240`, does not animate these pictures frame by frame. It starts the intro song and `DialogWaitInit(40)`, decodes optional registration blocks in memory, then closes on `win_Events()` or `DialogAbortOrCont()` and flushes (`:273`). The selectable root event is `0300`; BIOS keys and source shared timeout are separate paths. Missing state is the active wait/deadline/held-input barrier and a guaranteed publication seam: `enhanced_source_poll` does not publish for shipped Intro flags `0801` alone. Do not infer extra intro animation from the inventory wording.

### End game `0400` — 5 objects

Picture 16100 is static data. `EndGameDialog`, `src/ui/scenario_dialogs.c:505`, directly prints `ScenarioNameStrs[CurGameType]` at `0402`, local `score` via `%ld` at `0403`, and `EndGameRatingStrs[level]` at `0404` (`:538`). `level` comes from source score thresholds, game type and `BlackWon`; the UI must not recompute it. This local score is **not assigned to `OverallScore`** here: existing `history.last_overall_score` is not a substitute.

Capture final score plus selected scenario/rating text or rating index/outcome. Click root event `0400`, any pending event, any nonzero BIOS key through helper, or the `DialogWaitInit(100)` timer ends the wait (`:543`). Source owns song completion/continuation, including its `SRand2` choice, and post-dialog flow. There is no separate Continue object.

### Quick/Full tools gates `0A00` / `0B00` — 3 / 2 objects

Both are record/art-driven: pictures 5010 / 5011. Quick has a single Experimental hit/proximity region `0A02`; Full has no acceptance item `>=0B02`. Do not invent a Full-mode conversion button.

`win_DoProxMenu`, `src/window/object_attributes.c:595`, owns open, initial selection, `ButtonHeldInit`, event/proximity release loop and close. An in-range event `>=owner+2` returns `event-owner-2`; `0A02` gives 0. Root `0A00/0B00` or auto-dismiss returns -1. The loop has no direct BIOS Return/Escape branch. Full caller ignores its result.

Quick acceptance runs the canonical caller's saved tool selection, `CurGameType=3`, `ClearMyLife`, `MeMode=2`, spider initialization, title update and accept sound (`src/ui/editor_menus.c:73`, `src/ui/minimap.c:125`). Existing proximity wrappers in `seams.c:151`, `:160` already inject a logical event after initialization and retain original result/lifecycle. A unified adapter needs this wait's valid items and held/armed phase; `lastProxObj` alone is insufficient.

### Caste population `1700` — 5 objects

14002 supplies headings; `1702` is the chart canvas and `1703/04` color anchors. `DrawCastePopUp`, `src/ui/scenario_dialogs.c:321`, sets `LessonTemp=1`, chooses font/spacing, prints `sprintf("%d",CastePopB/R[i])`, and draws paired horizontal bars for indices 1..5 (`:357`, `:364`). Total index 0 has text only and is excluded from the shared bar maximum. Native repaint must not call this effectful routine.

Black six counts already exist as `panels.caste.population`; **red `CastePopR[6]` is missing**. Red total alone cannot produce this chart. Palette anchors, font metrics and record geometry describe the remaining presentation.

`DrawCastePopUp :386` initializes ButtonHeld again, calls `win_Events()` for service and continues while owner is open and `ButtonHeld()` is true. It does not inspect a content-event result code. Clicks on `1701/02` need not dismiss it; release or outside auto-dismiss closes it. Current `enhanced_submit_wait_dismiss` (`actions.c:393`) uses a token/owner-guarded outside `FF00` event. Preserve both initialization barriers and original close.

### Shared event/animation window `1A00` — 3 objects, five producers

`1A01` is a type-6 **current background picture** with auto-size; `1A02` is a type-1 direct prompt anchor. Existing dialog snapshots give current background ID/resolved rectangle but none of the direct overlay frames/text below. World overlays do not contain these dialog scenes. Capture a retained source-selected scene: picture IDs, positions, paint order, prompt and producer/request phase. Preserve source draws, RNG, sound and clock; native repaints must consume none of them.

| Producer | Direct content beyond current object picture | Actual wait/injection boundary |
|---|---|---|
| `YellowDialog`, `src/ui/yellow_commands.c:808` | Birth/death 9101/9100 plus `WindPromptStrs[promptIndex+23]`; eating 9110 then 9111 overlay at `YellowEatPnt` with low-res correction. Prompt and overlay are missing. | Birth/death `myDelay(300)`; eating sound, `myDelay(45)`, overlay, sound, `myDelay(45)`. Extra 3-second helper/event loop occurs only under **`!win_Events() && kbd_poll_bios_key()` as written**, then flush/unlock/close. Do not replace this condition with a guessed normal dialog rule. |
| `LionDialog`, `yellow_commands.c:755` | Base 9200, frames 9201..9203, `LionTrapPnts` positions in non-320 mode; repeats 2/3. Local frame/deadlines/scene missing. | Initial `mySoundIsDone` busy wait has **no dismissal**. Then event/owner closure or +300 Mac ticks; frames every 30 Mac ticks; source fight sounds. |
| `SpiderDialog`, `src/ui/scenario_dialogs.c:563` | Base 12000; `AnTab[frame]+12001` overlay, +46/+77 placement in non-320 mode; local frame/scene missing. | `DialogWaitInit(8)`, event/helper exit; updates each 8 Mac ticks. Then source `SRand1(2)` selects death text and opens **nested `1E00`** before parent flush/unlock/close. |
| `DrawSimPayoff`, `src/ui/intro_credits.c:53` | Base 16200; six stamps of `row+16210` at `g_2C2C` positions, low-res placement and temporary layout change. Row cycles 1/2/0. | Initial +30 then +8 Mac-tick frame scheduling, +600 Mac-tick deadline, `DialogWaitInit(10)` helper, source song sequence, delays before/after. Capture scene and phase, not native frame timing. |
| `YellowHelp`, `yellow_commands.c:1045` | Source-selected queen/ant/spider help background; current bitmap snapshot is enough for its painting. | `DialogWaitInit(30)`; while owner open and helper false, fetched high-byte-1A event ends it. No universal shared `1A` result/default. |

The selectable container is `1A00`; subpicture/prompt are not registered click buttons. Per-producer event/BIOS/held/sound phase determines whether input is accepted. `OptionStates[3]` gates Yellow/Lion (already in `panels.options`); source call paths also gate some others. Observing only `1A00` or a bitmap does not create a complete modal request schema.

### Continue `1B00` — 2 objects; live consumer unestablished

The shipped record has a selectable filled container `1B00` and nonselectable plain text `1B01`, “Click here to continue.” The direct-caller scan found no use of `WIN_CONTINUE_PROMPT`, `0x1B00`, decimal 6912 or `1B01` in canonical C/ASM. The constant exists at `include/windows_ids.h:480`; the docs catalog lists the ID, but that is not a wait-loop witness.

Painting is entirely generic. **No live opener, default, timeout, result or injection point is established.** Reusing the visual Continue component is a design hypothesis; routing this resource to PictureDialog/YellowDialog/low-level alerts is not supported by this census. This is an explicit evidence gap, not an omitted implementation.

### Magnify `1D00` — 5 objects

Picture 4510 supplies panel labels. `MagnifyMenu`, `src/ui/editor_menus.c:151`, obtains life byte `t` from selected plane/tile, returns -1 immediately if empty, and directly prints at `1D02..04`: `EggStr[t&7]` or `CasteStr[(t&0x78)>>3]`, `ModeStr[k]` from matching ant-list lookup/`*listM` (fallback k=0), and `LoadStr[caste]` (`:178`). This is source-selected text, not a native reconstruction of ant activity.

The special `font_PrintStr` observer (`snapshot.c:49`, `:262`) already supplies these strings as `dialogs.objects[].text` while owner is `1D00`, with native “Behavior:” / “Carrying:” prefixes. Its retained three-string cache needs a new-request validity/reset contract. Raw tile/plane/t are missing if a richer view needs them; they are not needed just to paint the selected strings.

All five raw selectable regions lack individual semantic branches here. The source loop only tests `win_IsWinOpen && ButtonHeld`; then `ButtonHeldEnd` drains release/flushes, source closes, and returns **the original local t** (`editor_menus.c:208`). Existing Magnify/ButtonHeld wrappers (`seams.c:105`, `:160`) present native strings and let this path finish. Do not synthesize a fresh tile value on return.

### Picture/text/tutorial `1E00` — 3 objects

Frame, color anchor `1E01` and static Continue label `1E02` are data. `PictureDialog`, `src/ui/scenario_dialogs.c:443`, receives `strings[]`, `count`, `picture`, `force`, measures fonts/line widths and bitmap, opens with dynamic rectangle arguments, then directly paints a centered bitmap and centered lines (`:469`, `:479`). **None of those call arguments is in the kind-0 records or existing snapshots.** Root resolved bounds alone cannot recover the content.

Capture picture ID, copied final lines/count, chosen font/color, layout/paint rectangles and nested request identity. `PictStrnDialog :415` supplies kind-4 string lists; `CustomerIDDialog :618` supplies six runtime strings, some from decoded startup registration handles. A catalog of immutable art cannot supply those values. `force` is a gating input in the caller, not a different dismissal policy inside PictureDialog.

After `DialogWaitInit(15)`, the source exits on any fetched non-system event, helper key/timer or source closure (`:486`); then closes and restores font. `1E02` is not selectable: pointer hits the root `1E00`. Native results must resume this wait and then let its caller release text/resources. Nested `1E00` over Spider `1A00` needs parent request restoration.

### About/credits `1F00` — 3 objects

Picture 3000 supplies background; 3001 is the initial/fallback panel and rectangle/color anchor. `AboutDialog`, `src/ui/intro_credits.c:141`, loads **STR_CREDITS=1700 from SHARED kind 4**, then uses local `line`, `pix`, `count`, `timer`, `drawn` and font height for clipped scrolling. It copies screen up one pixel and draws/clears incoming text rows (`:173`, `:192`). After initial `WaitedEnough(0x5a)`, scrolling normally waits one source tick, with a special `0x36` delay for first-line/pix=1.

Missing: decoded credits string list, current source line/pixel/visible scene and input gate phase. Source owns scroll progression; native paint must not advance it. The current immutable loader excludes kind 4 and snapshot has no credits progress.

There is **no selectable credits object** (root flags `0801`). Any source event—including a desktop click—or helper BIOS key can affect the two delay loops, but exit is gated: initial delay requires `count>1`, scroll delay `count>3`; earlier input flushes and breaks a delay rather than leaving (`:161`, `:183`). Each delay calls `DialogClearWait`. Existing `enhanced_cancel_credits` makes wrapped helper return 1, but canonical count gates remain (`seams.c:9`). On exit source frees/purges/flushes/closes (`intro_credits.c:222`).

### Save/discard/cancel `2100` — 6 objects

Buttons `2103` DON'T SAVE, `2104` Save, `2105` Cancel are genuine type-5 text buttons. `2101` is a direct message anchor; `2102` is a layout/anchor object. `ui_prompt_save_discard_cancel`, `src/startup/game_session.c:194`, loads kind10 message ID `(0x41-which)*2`, wraps it into `2101` and optionally adds a 2-pixel outline in `gfx_display_mode&1`. `which=0` is LoadGame; 1 is MenuQuit. Snapshot `panels.prompt` is unrelated EditMessage text: capture this prompt argument/resource/text separately.

| Input | Source return |
|---|---|
| `2103`, **Return**, D/d | 0 = discard |
| `2104`, S/s | 1 = save |
| `2105`, Escape, C/c | 2 = cancel |

The `for(;;)` polls BIOS keys and `win_GetEvent`, accepts only these branches, then unlocks/releases message and closes (`game_session.c:217`, `:236`, `:249`). No timer or source close-control bit. A native common prompt's default Save button would change Return behavior. Preserve canonical callers' save/retry/dirty policy after this result.

## File selector `1600`: service injection only

The service is **`o09_35F5_03C6(name,title,verb,save)`**, definition `src/ui/save_load.c:264` (FileSelect), not SaveGame/LoadGame. Interpose that presentation boundary, or an equivalent explicit request around its call, and resume the canonical caller with integer result plus a DOS-visible path in `name`.

| Call site | Request/result continuation |
|---|---|
| `LoadGame`, `save_load.c:117` | title “Load Game”, verb “LOAD”, save=0. Nonzero result lets source update `save_last_filename`, open/read its record schema and run original post-load initializations. |
| `SaveGame`, `:167` | title “Save Game”, verb “SAVE”, save=1. Zero cancels; success continues original overwrite/open/write flow. `useLast` can bypass selector. |
| Selector close/return, `:513` | Result 1 = selected; 0 = cancelled. Source normalizes basename (8 characters, space/comma to `_`, `.ant`), remembers directory/drive, builds DOS path and restores CWD to `startup_working_directory`. |

Use the existing DOS virtual-drive/file service mapping; never inject an arbitrary native Unicode host path into the 100-byte caller buffer. Define encoding, representable names and length at the bridge. Preserve remembered directory/drive policy and avoid duplicate overwrite decisions: `SaveGame :172` still owns `ui_choice_prompt` and retry. Cancellation is the **integer result**, not an empty-path test: historical cleanup may leave a directory prefix in `name` even on cancel. Source reads the initial name before clearing it although these callers do not initialize the local; do not make a new native contract depend on that uninitialized input.

No common-dialog result adapter was found in the examined code. Needed: pending file request/result token, source-clock/audio/event servicing policy during OS modal interaction, and DOS/native path mapping. Custom file-list/edit/scroll rendering is out of scope; OS common dialog owns these controls. Canonical serialization (307 records), dirty prompts and post-load logic remain in source.

## Smallest renderer feature set

These are capabilities, not a separate implementation per window. They can share one retained display-list model and original action routing.

| Capability | Windows |
|---|---|
| Generic ordered picture/mask, clip, fill/outline/frame, font/text/justification, formatted object text; live geometry/visible/enabled/selected state | All; `1B00` visual-only until its wait is established |
| Picture-backed independent hit regions, momentary/toggle feedback, radio/preset groups | `0200`, `0A00/B00`, `1200/1300`, `1500`, `1800`, `1D00`; text buttons at `2100` |
| Numeric text and vertical/horizontal bars | `1200/1300`, `1700`; score formatted text `1800`, `0400` |
| Triangle knob with source pointer tracker | `1200/1300` |
| Ring plot with paired scale and endpoint label/numeric box | `1500` |
| Card picture/text/style blocks, native link layout mapped to source identity, held rich-text definition popup | `0500` |
| Measured runtime centered/wrapped text lines with optional picture | `1E00`, `2100`; direct anchor text also covers `0400`, `1800`, `1D00`, `1A02` |
| Retained source-selected animation stamps/composition and source-owned progression | `1A00`; source-owned credits scene at `1F00` |
| Clipped scrolling text | `1F00`; optional host-only Info viewport at `0500` |
| Temporary picture-help layer | Behavior/Caste/History hidden help pictures; selected `1A00` help |
| Held capture/release/proximity device plus typed source-modal request stack | All held/modal families above; preserves source flush/default/timeout/result/cleanup |
| Common file-dialog request/result service | `1600`; no custom list widget required for this brief |

Editable number fields are an existing optional native affordance, not necessary for a complete DOS object renderer. No other source text-entry field occurs in this target family once `1600` is delegated. A renderer should support standard keyboard/focus presentation without inventing source keyboard defaults.

## Missing publications and recommended observation seams

| Missing observation (proposed, not implemented fields) | Smallest source/port seam |
|---|---|
| Typed modal `producer`, request generation, parent request, phase, permitted input channels/results, original flush/held barrier, source deadline/acceptance gate | Entry/completed-draw/poll/exit observations of each loop named above; `1A00` must distinguish producers and nested `1E00`. Keep request stack in port layer; do not modify game logic or run it from paint. |
| All-window runtime object flags/text/geometry if a generic renderer retains inactive panels | Copy source object views at completed lifecycle/state-change/draw seams; current dialogs copy is front-only. Immutable `objects.h` definitions cannot provide this. |
| `history.highlight_active`; immutable graph labels and color-slot mapping | Observe `ProcHistoryEvent` highlight/restore transition; use source ring/selection already published. Load SHARED kind4 ID 1050 as immutable catalog metadata. |
| Card parsed-content validity and active definition resource/visibility, stable card/link occurrence identity | Observe completed `DisplayCard` and `PopUpInfoWindow` lifetime; decode existing immutable kinds17/10/19/21 with source normalization/style semantics. Existing link observer remains source authority. |
| Current-request score fields/title/value/explanations | Copy `ScoreDialog` selected text/metrics at completed producer output. Reset validity each request; keep Last OverallScore separate from EndGame local score. |
| EndGame final score, outcome and selected scenario/rating | Observe `EndGameDialog` locals or its completed text outputs; no recomputation by native UI. |
| `CastePopR[6]` | Copy beside existing `CastePopB[6]` allocation population; no recount. |
| Animation producer scene: selected picture IDs/poses/order and direct prompt | Observe source draw outputs of the five `1A00` producers; publish a retained semantic scene at original timing. Current bitmap-only object snapshot is insufficient. |
| PictureDialog copied lines/count/picture and resolved layout; runtime CustomerID text | Observe `PictureDialog` request/completed draw before caller frees strings. Kind4 alone cannot supply arbitrary/runtime lines. |
| Credits source `line/pix/count` or complete semantic visible text frame, strings and acceptance gate | Observe AboutDialog's original timer-selected progress; immutable kind4 STR_CREDITS plus source frame offset. |
| Fresh magnifier strings (and optionally source tile context) | Reset/validate current font_PrintStr observer on Magnify entry and completed output. |
| Save-prompt `which`/message resource/text; file-dialog request/path result | Observe `ui_prompt_save_discard_cancel` and interpose FileSelect service, respectively. Neither is EditMessage. |
| Complete immutable string-list/font catalog support | Current assets.c loads pictures, card kinds10/17/19/21 and FONT2, excluding kind0/kind4. Other worker adds kind0; kind4 is source length-prefixed list format (`src/resources/game_strings.c:104`), not kind10 text. Source uses multiple font choices; map/decode those choices explicitly. |

This census does not require more gameplay simulation state or a second score/activity/allocation implementation. It needs copied source-selected presentation results and precise waits. Native view state such as scroll position, text reflow and HWND focus remains presentation-owned.

## Reproduction and verification

Run from the worktree root:

```powershell
python evidence/enhanced-mode/panels-content/extract_objects.py --assets D:/Prog/simant_recon/build/current/portable/runtime-assets
python evidence/enhanced-mode/panels-content/build_census.py
python evidence/enhanced-mode/panels-content/verify.py
```

The extractor uses the repository's independent test LZSS decoder (with bytecode writing disabled), follows RepointObjects' count/pointer-tail/record-stride rules, and requires complete resource extents. Verification reparses original read-only inputs, checks SHA-256 identities and each object/type/flags/picture/text entry, validates required action/procedural fields and evidence locations, records source-file hashes, checks direct `1B00` callers, and confirms tracked files remain unchanged. `verification.json` contains the final receipt. No whole-repository gate was run: it writes outside the task's permitted scratch directory and this work changes no game/build sources.

Open evidence limits: `1B00` consumer unestablished; native-equivalence and timing checks were not executed; new observation/injection APIs are recommendations, not implemented fixes. All known publication gaps are deliberately retained in JSON and this report.
