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
| Ribbons and colony redraw flag | Rule | Ribbon clocks, display update, strategic yard | Ribbons expire. Strategic redraw clears a saved flag | Architectural. Mac uses a dirty gate, Win redraw policy differs | Keep expiry and dirty handling in presentation. Legacy bytes can differ |
| Logical view and origins | Rule | View action, focus, plane, scroll, geometry | Saved camera and view change, then redraw or gate future branches | Undetermined for callback effects. Win and Mac retain logical view readers | Explicit view actions preserve controls independently of paint |
| Tutorial observations | Rule | Focus, camera, selected plane, UI marks, clocks | Advances lessons that can change health, ants or scent | Authored lesson checks. Mac shares verified camera/focus cases. Win skips the lesson-43 action | Record explicit lesson observations. DOS polling needed for exact progression |
| Terrain asset setup | Rule | Overlay selection, cached selector | Changes movement barrier and terrain rules | Architectural coupling. All three retain resource and barrier selection | Assign terrain as model state and choose resources from it |
| Cat walking meow | Stream + rule | Walking, logical yard/house | 5 early returns in 174 gated calls. Zero without gate | Undetermined. Same gate and early return in DOS, Win and Mac | Gate the interruption independently of view, or make meowing cosmetic and retain both downstream checks |
| Cat spawn clock | Rule | Inactive cat, deadline, speed, pause, modal time | Open 15 checks and one spawn, closed 13 and two spawns in 590 steps each | Authored cooldown. Both threshold values and rolls agree across versions | Active time or simulation steps change attempts per second and per step |
| Bird sound and dog bark | Stream + rule | View, feeding/frame/proximity gates, bark deadline | Bark deadline updated three times in the open run and zero in the control | Authored rate/audibility gates. Win and Mac match these branches | Separate audio RNG/clock changes S and may change exact requests |
| Bird recheck clock | Rule | Absolute outer-pass deadline, step, patch, stock | Both lanes observed one new flight. First flight-height difference at step 105 | Architectural clock choice. Mac TickCount+180 at both sites. DOS/Win count passes with offsets 30/20 | Explicit cooldown preserves a specified rate. DOS loop replay preserves original expiry |
| Human utterances and mower sound | Stream + rule | Human action/frame, geographical view, mower redraw | Mixed transition and speech rolls. Extra redraws can repeat mower audio | Authored actions. Redraw-based audio is architectural. Mac outdoor branches agree | Keep movement rolls and schedule speech/audio separately |
| In-step sound rolls | Stream + rule | Rain/terrain, feeding, burp, antlion, Experimental tools | Affects S and burp admission. Some randomized arguments are unused by DOS audio | Architectural argument consumption. Mac retains the spider and rain coins | Move audio-only draws and counters to the audio timeline |
| Fight animation | Stream + rule | Cause, edit focus, music and clock | Writes Life and terrain during blocking frames. Range/reach verified statically | Undetermined for persistent tiles and indirect digs. Win and Mac retain the frame-side operations | Explicit Life/terrain transaction with passive animation |
| Insanity animation | Stream + rule | Edit focus, frame deadlines, position/path | R only on randomized destinations, S fallback, Life writes and optional dig | Undetermined for dig reach. All three retain both streams and Life calls. Mac uses QuickDraw Random for R | Separate path depiction while preserving any required terrain effects |
| Yellow birth | Stream + rule | Mode, plane, music/events, frame redraw | Writes egg/Life, health, nest-start and caste/population state | Authored birth and replacement. Win stops simulation and Mac uses different waits | Execute the state transaction independently of animation waits |
| Modal song and death text | Stream | Cause, event-dialog option, song availability and completion | Selection advances S during blocking modals | Mac retains S range-5 death-song variants. Other modal draws open | Cosmetic stream preserves the end/death transition |
| Victory payoff | Stream + rule | Full win, logical view, active weather/swarm and drawing | Forces yard view and can redraw before end dialog | Architectural view mutation. Win and Mac retain the yard transition and redraw | Passive payoff changes saved view and redraw history |
| Theme and audio completion | Rule | Nest transition, software ticks, IRQs, song completion | Updates theme deadline/index and can change modal frame counts | Architectural completion coupling. Mac retains song completion in the modal. Win uses native timing | Dedicated audio clock, with logical completions for replay |
| Input and controls | Rule | Actions, coordinate conversion, holds and pause | Changes goals, allocation, flight/placement, drag phase and step eligibility | Authored controls. Win host timing differs. Mac shares the pause exception. Its gesture gates are partly open | Semantic commands preserve effects with different gesture timing |
| Outer redraw and clocks | Rule | Speed, pause, focus, redraw phase, IRQ | 1,817 vs 1,770 software ticks in the matched 590-step windows | Architectural. Mac shares Ultra gating. Win uses timer credits | Independent refresh with optional logical DOS redraw events |
| Score dialog | Rule | User opens score. Score inputs at entry | 0 to 27,578 at step 29. Control stayed at 0 | Architectural UI-owned cache. Win retains the store. Mac stores before drawing. Its save correspondence is open | Explicit calculation timing or DOS command-triggered persistence |
| Result dialog commands | Rule | Explicit New Game, Load or Quit | Calls session operations with their ordinary RNG and SaveRec effects | Authored commands. Win changes dialog/file routing. Mac keeps a scenario-or-exit path | Invoke the same domain actions from semantic commands |

## Rule details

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

Ribbons expire inside viewport or yard updates, including a message-only update.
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
Mac retains the marker check for lesson 43, which Win16 skips.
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
Mac CODE 7:323E calls the same calculator as its result dialog, stores its
return at 3242, then draws from the score buffer. Its save representation is open.
The DOS Status run stored 27,578 by step 29 and retained it through step 80. The
control remained at zero. [Scoring dialog](../src/ui/scenario_dialogs.c) [Save table](../src/ui/save_load.c)

### Cat walking meow

Walking first runs the movement coin. Only a logical graphical yard/house
takes the following `SRand64` draw. Zero requests sound and skips both the
sit and chase tests. Mac CODE 12:2FD4 through 305A has the same gate and return. This is
evidence of shared code and leaves the early return's design intent open.

For every nonzero pre-gate S state with both downstream prerequisites held true,
the open-view branch gives 1,023 early returns, 3,584 sits and 60,928 chases out
of 65,535 states. The ungated path gives 4,095 sits and 61,440 chases. These
conditional counts use equal weight per nonzero state. [Cat implementation](../src/simulation/yard.c)

### Cat appearance clock

The spawn rule polls `MacTickCount()>CatDelay` while inactive, then schedules a
200-tick check and uses `SRand16()==0` or debug key `0x8d`. Chase expiry sets a
600-tick deadline. Mac CODE 12:30E4 through 311E uses Toolbox TickCount and the
same deadlines. In the live pair, S, swarm storage and software ticks first
differed at step 61. Cat movement first differed at step 67. The cohort had too few spawns to
infer an appearance-rate difference. [Cat implementation](../src/simulation/yard.c) [Capture results](../evidence/semantic/presentation/measurements.json)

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
that coin from RainOn alone. DOS also checks the terrain selector.
[Human state machine](../src/simulation/yard.c) · [RNG calls](../evidence/semantic/execution-model/rng.json)

### Fight animation

Fight frames vary by kind, edit focus and audio. Kind 10 flickers a terrain byte
and restores it after the loop. Kind 2 changes map tiles through `SetMap` and
has no analogous restore. A retained fight frame draws an S direction. Mac CODE
10:0714 retains both terrain writes, music completion and the same focus counts.
[Fight animation](../src/simulation/yellow_ant.c)

### Insanity animation

The animation uses two R draws at the origin before the last frame and takes an S
fallback when path selection fails. Both use temporary Life writes. Positive Life
writes through `SetLife` can excavate a diggable nest tile, which carries its own
RNG and exit/map effects. Static edges establish that conditional path. Normal
play reach for animation-caused digs is open. Mac CODE 10:0904 retains that
animation and draws the two offsets from QuickDraw Random. [Life and digging](../src/simulation/life_tiles.c)

### Birth transaction

Birth writes `MeNestStarted=1`, health 100, and mode-dependent queen/player
changes after its frame waits. Mac CODE 10:51EE retains the transaction and uses
Toolbox TickCount for frame deadlines. Its egg loop waits without a per-frame
event break, and the initial egg sound proceeds directly to the reset call.
[DOS birth](../src/ui/yellow_commands.c)

### Victory payoff

The win payoff can switch logical view and redraw before its timed animation.
Win16 retains these view calls. Mac CODE 5:361E foregrounds the yard, sets mode
and plane as needed, redraws, and runs its timed victory sequence. [Victory payoff](../src/ui/intro_credits.c)

### Theme and audio completion

Song completion can skip remaining fight frames and admits the first end-theme
draw. The DOS interrupt clock also runs during applicable waits. Win16's clock,
timer callbacks and paint admission differ. [Windows scheduling](dos-windows.md)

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

## Reproduction and limits

The DOS measurements use the original executable, controlled save inputs and
named oracle admissions. Block-level counts show the variation within the
590-step cohort. Individual steps share creature state and RNG history, so a
binomial confidence interval over them would overstate independence. The exhaustive
pre-gate count quantifies the isolated cat branch without that sampling assumption.
The trace counts S sites directly and observes selected state only after steps.
Other effects are static findings until a directed fixture or another observation
boundary supplies measurements. [Recipes](../evidence/semantic/presentation/recipes.md)

The verifier traverses resolved calls and tail calls from presentation categories,
checks RNG and SaveRec write endpoints, and attributes session-command descendants
through the explicit result-dialog boundaries. Runtime entry grouping in the
graph can make a stack-check call appear to reach program startup. Coverage
terminates at the stack-check entry and binds the shared `rand`/`srand` range as
one draw edge. The graph omits unresolved indirect callbacks, path feasibility and
some indexed writes. The registry records source checks for known cases outside
the graph and marks Mac correspondences still open. [Verifier](../evidence/semantic/presentation/verify.py)
