# Presentation effects on DOS simulation

The DOS game shares its simulation RNG with drawing, audio selection and some modal
animations. Logical view can also alter a transition without drawing anything. The
registry links each effect to the existing execution-model and RNG records, records
which SaveRec writes are visible to the graph, and gives the original Windows and
Macintosh checks where available. [Effect registry](../evidence/semantic/presentation/effects.json) · [Execution model](execution-model.md)

**Stream** means a draw shifts the S LFSR or the R runtime LCG. **Rule** means a
transition, timing, probability or saved value depends on presentation. A rule can
affect a serialized display field without changing ant behavior. In the table, a DOS
replay option always includes the original logical update, clock samples and RNG
ordering. Each alternative describes an independent design choice.

| Effect | Kind | Dependency | DOS consequence | Cross-version verdict | Alternative and trade-off |
| --- | --- | --- | --- | --- | --- |
| Spider palps | Stream | Visible spider, mode, edit regeneration | 27 S draws in 28 test steps with spider in view, zero in the control | Win and Mac retain the same S draw and mode guard | Cosmetic offsets preserve rules and shift the replay |
| Spider speech | Stream + rule | Visible edit, Silly, pause, mode, TickCount | 2 S draws vs zero in the same test | Draw-admitted timer is architectural. Win and Mac retain generation-time coupling | Visual message clock changes timing and S phase |
| Ant speech | Stream + rule | Viewport, Silly, scent layer, candidates, pause, TickCount | 12 selection draws in the 196-step queen-focus run | Architectural. Win and Mac retain five channels and ten direct call sites | Independent speech updates preserve ant rules. Visual sequence and S can differ |
| Balloon composite | Display only | Queue, visible rectangle | At most one drawn. Queue cleared | Mac draws the whole queue before clearing it | Composite a snapshot |
| Rain positions | Stream | Active rain, graphical yard redraw | 62 draw calls, 1,736 S draws vs zero in 590 treatment steps | Mac draws 30 drops, DOS and Win draw 14 | Independent rain particles preserve water behavior |
| Swarm offsets and center | Stream + rule | Graphical yard redraw, mode, stock and limits | 162 S draws vs zero. Saved offsets differ at step 61 | Architectural. Mac retains drawing-side writes with different loop limits | Separate visual particles or preserve DOS offsets for save parity |
| Human speech expiry | Rule | Running, graphical human draw, deadline | Cleared at step 39 after Yard opened. Closed control retained it through step 48 | Architectural. Same pause/expiry coupling in Win and Mac, with a Mac frame exception | Visual clock expiry changes when a stale save flag clears |
| Ribbons and colony redraw flag | Rule | Ribbon clocks, display update, strategic yard | Ribbons expire. Strategic redraw clears a saved flag | Mac uses a dirty gate. Its ribbon deadline rejects early replacement posts | Keep expiry and dirty handling in presentation. Legacy bytes can differ |
| Logical view and origins | Rule | View action, focus, plane, scroll, geometry | Saved camera and view change, then redraw or gate future branches | Undetermined for callback effects. Win and Mac retain logical view readers | Explicit view actions preserve controls independently of paint |
| Tutorial observations | Rule | Focus, camera, selected plane, UI marks, clocks | Advances lessons that can change health, ants or scent | Authored lesson checks. Mac shares verified camera/focus cases. Win skips the lesson-43 action | Record explicit lesson observations. DOS polling needed for exact progression |
| Terrain asset setup | Rule | Overlay selection, cached selector | Changes movement barrier and terrain rules | Architectural coupling. All three retain resource and barrier selection | Assign terrain as model state and choose resources from it |
| Cat walking meow | Stream + rule | Walking, logical yard/house | 102 early returns in 6,249 gated rolls across the idle cohorts | Undetermined. Same gate and early return in DOS, Win and Mac | Gate the interruption independently of view, or make meowing cosmetic and retain both downstream checks |
| Cat spawn clock | Rule | Inactive cat, deadline, speed, pause, modal time | 0–3.91 appearances per 1,000 steps across the idle cohorts | Authored cooldown. Both threshold values and rolls agree across versions | Active time or simulation steps change attempts per second and per step |
| Bird sound and dog bark | Stream + rule | View, feeding/frame/proximity gates, bark deadline | Open idle runs requested 5.76–9.06 barks per 1,000 steps. The closed gate prevents requests | Authored rate/audibility gates. Mac also matches both bark callers | Separate audio RNG/clock changes S and may change exact requests |
| Bird recheck clock | Rule | Absolute outer-pass deadline, step, patch, stock | Idle stock stayed zero. The stocked fixture yielded 10.00–11.88 flights per 1,000 steps | Architectural clock choice. Mac TickCount+180 at both sites. DOS/Win count passes with offsets 30/20 | Explicit cooldown preserves a specified rate. DOS loop replay preserves original expiry |
| Human utterances and mower sound | Stream + rule | Human action/frame, geographical view, mower redraw | Mixed transition and speech rolls. Extra redraws can repeat mower audio | Authored actions. Redraw-based audio is architectural. Mac outdoor branches agree | Keep movement rolls and schedule speech/audio separately |
| In-step sound rolls | Stream + rule | Rain/terrain, feeding, burp, antlion, Experimental tools | Affects S and burp admission. Some randomized arguments are unused by DOS audio | Architectural argument consumption. Mac retains the spider and rain coins | Move audio-only draws and counters to the audio timeline |
| Fight animation | Stream + rule | Cause, edit focus, music and clock | Kind 2 retained a changed tile. Positive Life at a diggable origin also excavated | Win and Mac retain the frame-side operations. Frequency depends on cause and terrain | Explicit Life/terrain transaction with passive animation |
| Insanity animation | Stream + rule | Edit focus, frame deadlines, position/path | Directed paths excavated a queen's tail cells and erased another occupant's Life byte | All three retain both streams and Life calls. Mac uses QuickDraw Random for R | Separate path depiction while preserving any required terrain effects |
| Yellow birth | Stream + rule | Mode, plane, music/events, frame redraw | Writes egg/Life, health, nest-start and caste/population state | Authored birth and replacement. Win stops simulation and Mac uses different waits | Execute the state transaction independently of animation waits |
| Modal song and death text | Stream | Cause, event-dialog option, song availability and completion | Selection advances S during blocking modals | Win and Mac retain the death-song, spider-text and first-completion draws | Cosmetic stream preserves the end/death transition |
| Victory payoff | Stream + rule | Full win, logical view, active weather/swarm and drawing | Forces yard view and can redraw before end dialog | Win and Mac retain the yard transition and redraw. Mac adds a [random tile sweep](cross-version-timing.md) | Passive payoff changes saved view and redraw history |
| Theme and audio completion | Rule | Nest transition, software ticks, IRQs, song completion | Updates theme deadline/index and can change modal frame counts | Architectural completion coupling. Mac retains song completion in the modal. Win uses native timing | Dedicated audio clock, with logical completions for replay |
| Input and controls | Rule | Actions, coordinate conversion, holds and pause | Changes goals, allocation, flight/placement, drag phase and step eligibility | Authored controls. Win host timing differs. Mac shares the pause exception. Its gesture gates are partly open | Semantic commands preserve effects with different gesture timing |
| Outer redraw and clocks | Rule | Speed, pause, focus, redraw phase, IRQ | 1,817 vs 1,770 software ticks in the matched 590-step windows | Architectural. Mac shares Ultra gating. Win uses timer credits | Independent refresh with optional logical DOS redraw events |
| Score dialog | Rule | User opens score. Score inputs at entry | 0 to 27,578 at step 29. Control stayed at 0 | Architectural UI-owned cache. Mac also saves, restores and resets the stored score | Explicit calculation timing or DOS command-triggered persistence |
| Result dialog commands | Rule | Explicit New Game, Load or Quit | Calls session operations with their ordinary RNG and SaveRec effects | Authored commands. Win changes dialog/file routing. Mac keeps a scenario-or-exit path | Invoke the same domain actions from semantic commands |

## Logical updates with a passive renderer

The [operation contracts](../evidence/semantic/logical-ops/operations.json) describe
which state each update reads and writes, when DOS admits it, and the order and
range of its RNG calls. An admitted redraw can select rain positions, advance swarm
offsets or expire speech before the renderer reads the resulting snapshot. The
reference schedule can issue those redraw events even when no pixels are painted.
Animation frames likewise commit Life and terrain updates before the edit redraw.

The cat's walking branch reads the selected Map and Yard modes. Map mode zero
selects Yard, and Yard modes zero and one select the graphical yard and the cutaway
house. The strategic map and colony bars exclude the meow roll. This predicate
uses two saved words and applies even when the Yard window is closed. A zero
meow roll skips both the sit and chase checks. Win16 and Macintosh retain that
early return in the cat step. [Cat contract](../evidence/semantic/logical-ops/operations.json)

Win16 ribbon drawing uses the map deadline to clear both text pointers.
Macintosh posting stores one deadline and shares a Pascal string between two
QuickDraw destinations. Both Mac painters test its length. The only direct
deadline read rejects an unforced post strictly before the deadline. The
resolved paths support replacement and explicit clearing, with no automatic
timer-driven clearing. [Platform evidence](../evidence/semantic/logical-ops/operations.json)

`python evidence/semantic/logical-ops/verify.py` compares directed fixtures
against the original DOS executable. It compares projected state, emitted
requests and frame snapshots, clock samples and original RNG calls. Each
contract gives its tested scope and the paths still supported by static evidence.

## Rule details

### Animal rates under the ideal clock

Seeded original-DOS Full Games ran for 320 measured steps after warmup, with the
Events option off. Each speed used 18–20 complete idle pairs. The separate stocked
fixture used 10–12 complete pairs per speed and cadence. Values below are per
1,000 steps, with closed and open Yard views in that order. The results include
the 95% seed-cluster intervals on both step and emulated-second rates and their
paired differences. [Counts, intervals and exclusions](../evidence/semantic/presentation/probe-results.json)

| Speed | Cat appearances | Cat sits | Cat chases | Dog barks | Bird flights with stock |
| --- | ---: | ---: | ---: | ---: | ---: |
| Slow | 3.91 / 3.59 | 0.31 / 0.31 | 4.22 / 3.44 | 0 / 8.13 | 11.20 / 11.72 |
| Normal | 2.03 / 2.03 | 0.16 / 0.31 | 2.50 / 2.34 | 0 / 9.06 | 10.94 / 11.56 |
| Fast | 0.35 / 0.52 | 0.17 / 0.35 | 1.22 / 1.04 | 0 / 7.47 | 10.00 / 10.63 |
| Ultra | 0 / 0.33 | 0.16 / 0.33 | 0.99 / 0.82 | 0 / 5.76 | 11.08 / 11.08 |

Closed Slow and Fast saw 0.010 and 0.013 cat appearances per second, with
95% intervals of 0.007–0.013 and 0–0.034. Fast stocked birds flew at 0.387/s
closed (0.327–0.436) and 0.209/s open (0.185–0.234). The Fast open yard spent
about twice the emulated time per step. Open dog requests rose from 0.022/s
(0.014–0.029) at Slow to 0.329/s (0.235–0.422) at Ultra. Closed barks are
structurally zero. Zero-event intervals elsewhere have no empirical spread.
The receipt gives the exact upper bound on the chance of any event per run
when a cell saw none. [Cohort design](../evidence/semantic/presentation/recipes.md)

Cat spawn checks fell from 46.9 to 2.5 per 1,000 steps from Slow to Ultra when
closed, and from 51.1 to 3.8 when open. Each check uses the same range-16 S
roll. All paired cat outcome intervals per step included zero. At Fast,
the open lane had 0.026 fewer chases per second (95% interval 0.003–0.053
fewer) alongside the longer step exposure. These are individual intervals.
Open added 6,249 cat meow rolls and 29,988 rain draws across the idle pairs. Bird polling
without stock was 46.875 per 1,000 steps at every speed and both views over
these windows. Stocked play adds feeding-cycle and stock effects. The stocked
open lane recorded 143 post-feeding sound coins at natural cadence. Each took
one extra S draw after feeding. Bark's 188 successful idle gates took one
additional S range-30 draw each to schedule the next allowed bark.

### Redraw cadence under the ideal clock

The directed clock fixture held the five ant balloon channels eligible,
centered Edit on the spider and armed expired ribbons and a human utterance.
Counts below are per 384 steps for one paired seed. Each cell gives native
cadence followed by keeping every fourth eligible periodic window redraw.
Input pumps, waits and redraws called outside that block still run. Ultra
already admits only one pass in four. [Full timer counts](../evidence/semantic/presentation/probe-results.json)

| Speed | Periodic redraws | Software ticks, open | Spider expiry/reset, closed | Ant deadline updates, open¹ | Human flag clears, open | Edit and yard ribbon clears, open |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Slow | 384 → 97 | 2,680 → 2,680 | 4/3 → 9/3 | 33/35/15/14/17 → 29/31/14/14/16 | 4 → 1 | 15/15 → 14/14 |
| Normal | 384 → 97 | 1,152 → 1,152 | 5/3 → 7/2 | 16/15/7/6/8 → 15/14/7/6/8 | 3 → 3 | 7/7 → 6/6 |
| Fast | 384 → 97 | 478 → 193 | 2/72 → 2/2 | 7/6/3/3/4 → 3/3/2/1/2 | 2 → 2 | 3/3 → 2/1 |
| Ultra | 97 → 25 | 186 → 87 | 2/2 → 1/3 | 3/3/1/1/2 → 1/2/1/1/1 | 2 → 1 | 1/1 → 1/1 |

¹ Black fight, red fight, egg, queen, rest. The configured spider was drawn in
the closed lane. Opening Yard changed the fixture's view and suppressed its
spider drawing. In the closed lane the map ribbon cleared 8 → 7, 7 → 6,
1 → 1 and 1 → 1 times at the respective speeds. Cat appearance checks in
the open fixture were 22 → 29, 16 → 17, 7 → 1 and 3 → 2. The inactive bird
polled 18 times in every cell. These counts include the effects of unequal
RNG histories and available targets. Theme never had a nest-transition
opportunity. A direct DOS call kept the prior theme at elapsed 7,199 software
ticks and advanced it at 7,200 and 7,201. In a directed replay of the actual
open-view clock samples, with a hypothetical nest transition every step and
60 ticks left on the cooldown, the original gate first admitted at steps
10 → 10, 20 → 20, 45 → 117 and 138 → 254 respectively.

### Spider speech

The spider expiry branch is strict and unpaused. It sets `TickCount()+180+SRand64()`,
then uses `SRand2()==0` to arm speech and cycle through five variants. The independent
mode-change or mode-above-four branch cancels speech and sets
`TickCount()+30+SRand32()`, including during pause. Mac CODE 5:0078 uses
the same gate and draws, with direct speech drawing from its STR# 1210 table.
[DOS edit drawing](../src/ui/edit_view.c)

### Ant speech

The simulation collects eligible targets, then rendering adopts them and advances five logical
channels, in order from black fight and red fight to egg, queen and rest. Both fights use
`60+SRand32()` with a two-way variant, then egg and queen use `170+SRand32()` and
`180+SRand32()` with four-way variants. Rest uses `120+SRand64()` with a two-way
variant. Scent overlay disables this selector. Win16 can blit a retained buffer
without rerunning these effects. Mac CODE 5:547A runs all five channels, with
matching option, scent, candidate, pause and RNG guards. Mac then draws each
queued balloon in the edit update. DOS attempts one composite. [DOS edit drawing](../src/ui/edit_view.c) · [Win16 comparison](dos-windows.md)

### Swarm offsets

DOS writes the swarm center whenever the graphical update reaches `DrawSwarm` with
`MapMode==0`. It draws at most `min(SwarmCnt, QueenStorage, 16)` particles per color.
A black offset outside ±15 on either axis gets two `SRand16()-10` resets, while red
gets zeros. Both then walk by two `SRand1(3)-1` draws. Macintosh CODE 5:32FC uses the
same reset/walk structure and direct QuickDraw operations. Its two particle loops
test the swarm counts. Particle-buffer capacity at those limits remains a separate
question. The DOS bird reads stock and patch location as part of its own step.
[DOS yard drawing](../src/ui/yard_window.c)

### Human speech expiry

DOS `DrawSimKid` clears the saved speech flag only during an eligible running draw
after `MacTickCount()>BoyMsgCnt`. `SendBoyMsg` sets the offset and a 300-Mac-tick
deadline. The Win16 counterpart keeps draw-time expiry. Macintosh CODE 5:2EC8
compares Toolbox TickCount and clears the word at 2EDE. Its special frame â‰Ą200
branch bypasses the expiry block. This can leave an expired message armed until a
later eligible frame. The controlled DOS save starts with an expired message.
The treatment clears the flag by the first step after Yard opens. The control
keeps it armed for all ten measured steps. [DOS yard drawing](../src/ui/yard_window.c) · [Mac/Win instruction citations](../evidence/semantic/presentation/effects.json)

### Ribbons and colony redraw

Ribbons expire inside Edit, Map or Yard updates, including a message-only update.
Strategic and graphic yard draws clear the saved colony flag. The Mac painter also
reads its flag to decide whether to redraw when it is unforced. The DOS source
contains stores and serialization for its flag. [DOS yard drawing](../src/ui/yard_window.c)

### Logical view and origins

Map/Yard commands and a Map paint callback can change the logical plane, mode and
camera. Logical MapMode and YardMode gate creature sounds even if the yard does
not redraw. [View commands](../src/ui/view_commands.c)

### Tutorial observations

A lesson can wait for a focus change, plane, scroll, UI flag or timeout. Centering, the caste popup,
help and attempted exchange write the lesson marker. Individual lessons can set
health, add ants or clear scent, so changing admission can change model state.
Mac CODE 11:1570 uses the same scroll-or-timeout check. Its lessons 10 and 12
check the front window, and STR# 11022 explicitly directs the player back to Edit.
Mac retains the marker check for lesson 43, which Win16 skips. Mac Center Ant,
Go to My Ant, Map Help, the caste popup and a body-exchange attempt all write
one to the same marker.
[View commands](../src/ui/view_commands.c) · [Tutorial](../src/simulation/tutorial.c)

### Terrain setup

The yard/house terrain setup stores set 0/1 and pairs them with barrier tiles
`0x50`/`0x90`. The loader writes the selector before hardware-specific work.
Water, terrain traversal, excavation and creatures consult these state values.
Mac CODE 3:1992 through 19C2 stores the resource ID minus 1000 and the same barrier values
before it looks up the TILE resource. Mac yard and terrain consumers read those words.
[Terrain setup](../src/ui/edit_view.c)

### Score dialog

The score dialog stores its calculation before opening the window, including in
Experimental. History reset clears the field. The end dialog calculates its own
local value. Win16 retains the score store and delegates paint to a separate hook.
Mac CODE 7:323E calls the same calculator as its result dialog and stores its
return at 3242. CODE 8 packs the score long at offset 0x28 in its 0xC62-byte
save block and restores it on load. The history initializer clears it for argument 1.
The DOS Status run stored 27,578 by step 29 and retained it through step 80. The
control remained at zero. [Scoring dialog](../src/ui/scenario_dialogs.c) [Save table](../src/ui/save_load.c)

### Cat walking meow

Walking first runs the movement coin. Only a logical graphical yard/house
takes the following `SRand64` draw. Zero requests sound and skips both the
sit and chase tests. Mac CODE 12:2FD4 through 305A has the same gate and return. This is
evidence of shared code and leaves the early return's design intent open.

With sit and chase prerequisites held true, advancing S once without the
early return changes 4,096 of the 65,535 individual choices. Both the unshifted
and shift-only lanes yield 4,095 sits and 61,440 chases. The real early return
then replaces 511 of the shift-only sits and 512 of its chases with meows. This
finite comparison weights each nonzero pre-gate S state equally. [Cat implementation](../src/simulation/yard.c)

### Cat appearance clock

The spawn rule polls `MacTickCount()>CatDelay` while inactive, then schedules a
200-tick check and uses `SRand16()==0` or debug key `0x8d`. Chase expiry sets a
600-tick deadline. Mac CODE 12:30E4 through 311E uses Toolbox TickCount and the
same deadlines. Window state can shift the S phase and the clock exposure;
the spawn test itself has no view gate. [Cat implementation](../src/simulation/yard.c)

### Bird recheck clock

Bird attacks update stock before an optional S sound coin. The spawn check uses
the outer-pass deadline, then patch x â‰Ą5, the S coin, and positive swarm stock.
Mac CODE 12:2DE2â€“2F14 uses absolute TickCount+180 for both deadlines. Win16 retains
the DOS literals and reads a timer pass count. [Yard simulation](../src/simulation/yard.c)

### Bird sound and dog bark

The bird sound coin runs after feeding under the logical view gate. Dog bark
uses the view and a strict absolute deadline, then stores now+60+SRand1(30). Mac CODE 12:3394â€“342E preserves
that bark rule. Its audio request uses a Mac resource number. The open DOS lane
changed the deadline three times, first at step 322. View-independent
sound can preserve the probability and duration model while changing S order.
[Yard simulation](../src/simulation/yard.c) · [Win16 comparison](dos-windows.md)

### Human transitions and mower sound

The outdoor human's state-1 rolls of 900 and 600 can advance the actor toward
mowing or toward leaving and also select speech. The range-200 roll in the
remaining branch only admits a speech variant. While mowing, a range-100 roll
admits speech and a distinct range-200 roll can end the action and also speak.
Mac CODE 12:20A8â€“21C8 has these outdoor branches. Indoor footstep sound has a
logical-view gate, and the mower requests sound per eligible running draw in
DOS, Win16 and Mac. [Human state machine](../src/simulation/yard.c)

### In-step audio rolls

Rain sound, spider feeding and burps, the antlion no-op call,
and two Experimental tool sound arguments have exact RNG sites in the registry.
Mac retains the spider guards and the rain sound coin. The Mac water step reaches
that coin from RainOn alone. A permitted Mac Full Game transfer from a
raining yard retains RainOn in the house. The house rain phase returns
before decrementing its duration, then the water phase still runs. DOS
also checks the terrain selector. Mac
antlions retain the prey S(8) sound gate and the unconditional obstruction
effect request. Mac Experimental tools retain S(10000)+2000 for food/wall
and S(1000)+0x278F for kill.
[Human state machine](../src/simulation/yard.c) · [RNG calls](../evidence/semantic/execution-model/rng.json)

### Fight animation

Fight frames vary by kind, edit focus and audio. Kind 10 flickers a terrain byte
and restores it after the loop. In the background kind-2 probe, eight frames
left the surface tile at 0x3C from 0x50. Immediate song completion skipped
those stores. The kind-0 start on black nest dirt dug the origin and smoothed
four neighbors. Its clear-floor control had no final map or Life changes.
Each retained fight frame draws an S direction. Mac CODE 10:0714 retains
both terrain writes, music completion and the same focus counts.
[Fight animation](../src/simulation/yellow_ant.c)

### Insanity animation

The animation uses two R draws at the origin before the last frame and an S
fallback when path selection fails. Its head path rejects dirt. A directed
worker case dug at its dirt origin. A queen starting with a clear head and tail
dug six tiles through later tail writes. A worker steered into an occupied
fallback tile cleared its Life byte on departure. That probe had no terrain
change. Mac CODE 10:0904 uses QuickDraw Random for the two offsets.
[Life and digging](../src/simulation/life_tiles.c) · [Directed results](../evidence/semantic/presentation/probe-results.json)

### Birth transaction

Both DOS probes ended with `MeNestStarted=1` and health 100. Mode 0 left the
respawned worker at its black-nest tile with Life 255 and the egg counter at 7.
Mode 1 on dirt retained three dug cells, installed a queen head and tail and
moved the player two tiles behind the initial head. The black population word
increased from two to three. Mac CODE 10:51EE retains the transaction and uses
Toolbox TickCount for frame deadlines. Its egg loop omits the per-frame event
break, and the initial egg sound proceeds directly to the reset call.
[DOS birth](../src/ui/yellow_commands.c)

### Player-directed animation replays

The original under ideal-v1 completed eight seeded runs each of a surface
attack, a starving worker's nest walk and the queen's founding command.
These prepared Full Game saves admit the wanted actions early. Timed Enter
presses dismiss modals and both combat outcomes resume with the same keyboard
command. Counts apply to the scripted exposure after load.
[Per-run evidence](../evidence/semantic/presentation/active-animation-results.json)

| Replay and animation | Entries / steps | Entries per 1,000 steps (95% whole-run bootstrap) | Runs with an entry (95% Wilson) | Life retained at both observations | Terrain retained at both observations |
|---|---:|---:|---:|---:|---:|
| Surface attack, fight | 8 / 200 | 40 (40–40) | 8/8 (68–100%) | 3/8 | 0/8 |
| Surface attack, replacement birth | 3 / 200 | 15 (5–30) | 3/8 (14–69%) | 3/3 | 0/3 |
| Starving nest walk, insanity | 8 / 744 | 10.75 (10.75–10.75) | 8/8 (68–100%) | 8/8 | 0/8 |
| Starving nest walk, replacement birth | 8 / 744 | 10.75 (10.75–10.75) | 8/8 (68–100%) | 8/8 | 0/8 |
| Queen founding, birth | 8 / 744 | 10.75 (10.75–10.75) | 8/8 (68–100%) | 8/8 | 8/8 |

The observer compares bytes at entry and return, then checks whether any
changed byte still has its return value at the first and fifth completed
step boundaries. The fight clears the player's Life at return. The five
wins restore it before the next observation. The three losses retain the
clear and place a replacement elsewhere. Starvation retains the player's
own Life clear and replacement placement. Founding leaves seven changed
terrain bytes, including floor and smoothing, and three changed Life bytes
per run. No run showed a retained clear of another occupant.

Among runs with entries, 95% Wilson intervals are 14–69% for retained
fight Life and 68–100% for retained Life in the eight-run nest and founding
rows. Zero of eight gives 0–32%. Three of three and zero of three give
44–100% and 0–56%. Identical entry counts per replay make some bootstrap
intervals collapse. [Reproduction](../evidence/semantic/presentation/recipes.md#active-animation-replays)

### Victory payoff

The win payoff can switch logical view and redraw before its timed animation.
Win16 retains these view calls. Mac CODE 5:361E foregrounds the yard, sets mode
and plane as needed, redraws, and runs its timed victory sequence. [Victory payoff](../src/ui/intro_credits.c)

### Theme and audio completion

Song completion can skip remaining fight frames and admits the first end-theme
draw. Mac nest entry and exit call CODE 9:0D94, which uses the same inclusive
7,200-tick threshold and wraps the theme index after two. The DOS interrupt
clock also runs during applicable waits. [Windows scheduling](dos-windows.md)

### Outer redraw and clocks

Speed changes step-relative effects even with identical threshold literals. The
loop and IRQ clocks keep running when simulation pauses, and Ultra skips three
phases out of four for normal redraw admission. Mac CODE 2:0004 has the
same step exception and Ultra mask. It has only the timed in-block pump.
[Main loop](../src/startup/main.c)

### Input and controls

Ordinary input commands set real model state through movement, allocation,
transfer and Experimental tools. The walking exception permits complete
steps even under pause. Held Experimental tools also advance the redraw phase.
[Main loop](../src/startup/main.c) · [Victory payoff](../src/ui/intro_credits.c) · [Windows scheduling](dos-windows.md)

### Result dialog commands

After the result dialog, the explicit new-game chooser can generate or load
a game, or exit along the quit path. The graph receipt attributes the RNG
and saved-state descendants through those command boundaries.
[End-game dialog](../src/ui/scenario_dialogs.c)

## Ordinary-play incidence (2026-12-05)

The original under ideal-v1 completed 36 fresh-game captures: three paired S/R
continuations, six corpus policies, Sound Modes 0 and 6, and 55,452 completed-step
intervals. Policies cover long Quick Game, Full Game yard and nest views, Full Game
play, Experimental painting and interactive play. There are no prepared encounters
or ANT fixtures. Eighteen additional control-handler observation repeats preserve
every semantic snapshot and raw span byte; they add no independent exposure.
[All 27 rates, intervals and per-run receipts](../evidence/semantic/presentation/incidence-results.json)

| Observed operation | Count | Per 1,000 steps (95% seed-cluster bootstrap) |
|---|---:|---:|
| Spider palp jitter | 246 | 4.44 (2.92–6.38) |
| Spider speech deadline roll | 77 | 1.39 (1.30–1.57) |
| Rain redraw, 28 S draws each | 1,645 | 29.67 (0–68.22) |
| View-gated cat meow roll | 2,125 | 38.32 (27.16–47.66) |
| Replacement birth | 2 | 0.036 (0–0.054) |

The two births, both in interactive Sound Mode 0 runs, each retain one new nest
Life cell at the first and fifth subsequent steps; neither changes terrain. Their
complete calls consume no S or R draws. There are 33 cat meow early returns, but
none suppresses an immediate sit/chase in the local comparison retaining the meow
draw. Speech clears an armed human flag 79 times; 75 retain the clear at both
follow-ups. Bark requests change the saved deadline 170 times. The registry gives
the corresponding outcome intervals and censored follow-up denominators.

The sample consumes 7,363,331 S and 307,627 R draws. Registered effect sites account
for 169,278 S draws and zero R draws, including the cat/human families' ordinary
decision rolls. Separate complete-call counts include redraw descendants and overlap
other families. No fight or insanity animation occurs. A zero count over these
three independent seed clusters bounds the chance of any event in the same policy
mix by 63.2% (one-sided 95%); the much smaller 0.054/1,000-step intensity bound
requires a homogeneous Poisson assumption.

These are script- and starting-world-conditional measurements, with coarse intervals
from only three clusters. Tutorial progression, house transfers/alternate terrain,
Status and victory/result choices were not exercised. Generated terrain precedes
the seed intervention. The sample does not estimate freely chosen human policies
or a distribution of starting maps. [Reproduction and event units](../evidence/semantic/presentation/recipes.md#ordinary-play-incidence)

## Reproduction and limits

The DOS measurements use the original executable, controlled save inputs and
named oracle admissions. Block-level counts show the variation within the
590-step cohort. Individual steps share creature state and RNG history, so a
binomial confidence interval over them would overstate independence. The exhaustive
pre-gate count quantifies the isolated cat branch without that sampling assumption.
The multi-seed estimates resample whole paired runs. Three idle and ten stocked
trials stalled or faulted and their partners were excluded from the relevant
paired estimates. Idle bird stock stayed zero. The zero-count bootstrap intervals
for rare events describe the observed sample. The results also give a one-sided
95% bound for the chance of any event in a comparable run when every run has
zero events.

The completed idle pairs cover 49,280 steps without a fight, insanity or birth
animation entry. Two incomplete idle prefixes contain a completed fight
animation and no observed descendant dig. This bounds the observed exposure
and demonstrates reach in idle play. The active replays measure scripted
encounters. Incidence over unstructured play and other terrain remains
open. The directed original-code probes model UI, audio and
clock services and retain the Life, path-selection and dig implementations.
[Recipes](../evidence/semantic/presentation/recipes.md) · [Result details](../evidence/semantic/presentation/probe-results.json)

The verifier traverses resolved calls and tail calls from presentation categories,
checks RNG and SaveRec write endpoints, and attributes session-command descendants
through the explicit result-dialog boundaries. Runtime entry grouping in the
graph can make a stack-check call appear to reach program startup. Coverage
terminates at the stack-check entry and binds the shared `rand`/`srand` range as
one draw edge. The graph omits unresolved indirect callbacks, path feasibility and
some indexed writes. The registry records source checks for known cases outside
the graph and marks Mac correspondences still open. [Verifier](../evidence/semantic/presentation/verify.py)
