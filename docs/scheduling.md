# DOS reference scheduling

The reference profile advances the original game in program order. A profile
pass may admit a simulation step, logical presentation work and commands. The
same execution can run headless. Physical scanout and audio consumption are
outputs. [Machine-readable profile](../evidence/semantic/scheduling/profile.json)

## Clocks the game observes

| Domain | What can affect execution |
|---|---|
| Physical host time | SDL pacing and wake opportunities in live play. A deterministic run uses an independent virtual epoch. DOS civil time also reaches the allocator's diagnostic dump. |
| Historical machine time | BIOS events read the day count or its low word. The private input interrupt count wraps at 32 bits and has its own enable. Input feedback reads a saturating countdown and keyboard emulation reads an IRQ phase. Sound reprograms the PIT and changes when it chains the old IRQ. Normal DOSBox cycle budgets affect when IRQs arrive. |
| Simulation time | `GameTime` counts steps, `Cycle` wraps after 4096 and `YardCycle` modulo 1024. Per-entity, tutorial, history and colony phases advance at their own eligible calls. Bird and cat poll during steps but compare deadlines against outer passes and Mac ticks respectively. |
| Logical presentation time | Outer phase, map flip, absolute software/Mac tick deadlines, modal waits, and the song sequencer. Speech, balloons, ribbons, barks and themes have distinct polling and visibility predicates. Some reads advance gameplay or consume S even with sound disabled or without physical drawing. |
| Screen refresh | Ideal-v1 uses a virtual mode-12h grid and a qualifying video-write latch. The next admitted read can sample a later tick after a write. Physical refresh and SDL uploads are outside that calculation. |

`MacTickCount` multiplies the private count by three with DOS long width.
Absolute deadlines generally use signed comparisons and can observe wrap.
`WaitedEnough` specifically accepts a backwards sample and re-stamps with
another read. BIOS wraps at its day boundary, independently of the private
counter. Saved absolute deadlines can be loaded against the current process's
counters. Both DOS dword helpers read low and high words separately, so a
hardware IRQ at a word carry can interrupt the read. Ideal-v1 advances time
before the helper runs. The [clock classification](../evidence/semantic/scheduling/clocks.json)
covers every timer row in the [execution registry](../evidence/semantic/execution-model/schedule.json),
including sentinel and mixed-use fields.

## Outer pass

1. Check window locks, service pending sound, increment the outer iteration
   count and take a Mac tick sample. If running or walking with `MeMoveMe != 0
   && CurGameTool < 10`, add the speed delay and call `DoAntSim` once. The
   pause exception runs the full step.
2. Admit redraw on every Slow, Normal or Fast pass and on Ultra phases where
   `phase & 3 == 0`. Use the live speed and window state. Process open Map,
   Yard and Edit in that order. The unblocked background Map can alternate
   updates at non-Ultra speeds. The Yard calls `WaitedEnough(stamp,72)` in
   software ticks, even in modes 0–2 where it draws regardless. In mode 3 it
   refreshes the message between full redraws. The first stamp comes from the CRT handle query on
   the reference host. See the `main.yard-stamp` contract for the launch
   conditions and saved flag difference. Edit prepares spider and current balloons before
   visible spider/palp/speech work and final balloon drawing.
3. If redraw was admitted, pump events and edge scrolling at least once, then
   repeat while the current Mac tick sample is below the deadline. The running
   offsets are 21, 7, 0 and −1 for Slow through Ultra. On a paused pass without
   walking the deadline remains the initial sample. Always run the final
   pump, including on an Ultra pass with no redraw. Finish by advancing phase
   modulo 64. Held experimental tools can increment it within a pump.

The pump can handle deferred file/quit actions, a window event, held Ctrl
cursor keys and BIOS keys. Accelerators may enqueue a menu command for
another pump. Synchronous animation, modal tracking, feedback, scroll and
expose can perform more input and logical draws inside these operations.
The outer loop carries no missed-step credit. [DOS loop](../src/startup/main.c) ·
[Execution model](execution-model.md)

## Logical clock inputs

At main entry ideal-v1 starts elapsed time at zero, BIOS at `0xC0058`,
the private count at zero, and civil time at noon on 1992-01-01. Each eligible
foreground read charges 1 ms. The set includes clock and countdown reads,
input queue counts, keyboard/mouse polls, modifier reads and foreground BIOS
stamps. Nested/internal, IRQ-origin and IF-disabled reads cost zero. After a
qualifying VGA aperture or palette write, the next eligible read advances to
the next rational grid edge (period 16,800,000,000/1007 ns, endpoint rounded
up). Qualifying writes include every store to A0000h–AFFFFh, even when the
pixel value stays the same, DAC data and attribute palette/overscan data.
Writes already retired by an edge have no effect. Advance devices to the
endpoint, then admit eligible script inputs by elapsed BIOS ticks in file order.
The timed recipe rounds each gesture threshold up to the next BIOS tick.

With sound off, take the difference of the fixed-rate tick counts at the
previous and current endpoint, using `floor(elapsed_ns * 14318180 /
(786432 * 1000000000))`. The amount per pass follows its reads and grid edges.
Within a signed deadline interval, Slow and Normal wait for seven and three
private ticks respectively, and the final pump can add more. Fast and Ultra
have no positive minimum. Mode 6 processes the actual old-INT08 chain. Fast
PIT reload starts at divisor 214 with chain reload 306 and first count 1. The
inactive-sample branch changes to divisor 3424 with reload 19 and first count
`(old_remaining >> 4) + 1`. The branch returns before decrementing the old
chain. The slow ISR decrements the MIDI countdown on every IRQ, and the fast
ISR does so every 16 IRQs. Zero calls the source MIDI parser, which returns
the next delay. Advance the source timer and parser using virtual time, even
when no audio device is open. [Ideal clock contract](../portable/tests/acceptance/ideal/README.md)

S starts from zero-initialized storage and the CRT R state starts at 1.
The DOS startup stub leaves AX zero and enters both seed calls. S takes the
low TickCount word XOR `0x3751`. `SeedRRand` repeats the S seed, uses the
low seven bits of one advanced S state for the warm-up length, seeds R from
a fresh low TickCount word and advances R that many times. S keeps its 16-bit `0x1bf5` feedback;
R keeps its 32-bit `214013 * state + 2531011` recurrence and bits 16–30
output. `RandYard` generates patch seeds with R and `RandWorld` installs
the selected patch seed in S. The ideal RAM word at 046C:0000 is at a separate
address. The save format omits both live RNG states.
[RNG source](../src/simulation/random.c) · [Scheduling data](../evidence/semantic/scheduling/profile.json)

A restartable checkpoint also needs both live RNG states, the clock and grid
phases, enable/countdown state, the pass and draw phases, pending input and
logical work, and the view state that gates it. A checkpoint inside a modal
operation needs that operation's continuation. The level-3 test starts at
process entry and observes completed simulation steps.

The cat's inactive checks are clock-admitted and run only on a step. Changing
speed changed measured closed-view spawn checks from 46.9 per 1,000 Slow
steps to 2.5 at Ultra. Bird checks are instead due after outer passes.
Dog barks and walking-cat meows observe the logical yard view even on a
pass that skips redraw. Draw-time speech and ribbons test their deadlines
at the relevant draw; advancing the clock alone does not make them expire.
[Presentation experiments](presentation-effects.md)

## Win16 boundary

Win16 keeps the admitted step's relative ordering, phase masks, pause-walk
exception, RNG recurrences and many local view/deadline rules. Its root
timer ID 0 requests 17 ms when active and 170 ms when deactivated. The
callback drains queued timer messages into credits. With fewer than two
extra credits there is [no fixed pass limit](cross-version-timing.md#pacing).
It exits on two extra credits with at least three passes, three or more extra
credits, a left press or loss of the root window.
Modal pumps may dispatch timers unless suspended. Its speed
thresholds are callback credits (6, 2, 0, −1); Fast schedules every second
redraw phase, Ultra every fourth, subject to window and activation gates.

Win16 passes `GetTickCount()/55` through the same factor-of-three conversion.
`SimBird` still uses +30/+20 but counts callback passes. Paint can reuse
the edit buffer without generating it, and iconic updates can draw from S.
The clocks and admission rules therefore diverge even where the operation
body matches. A portable contract can preserve the shared step and view-rule
semantics across both hosts. Comparing complete trajectories requires picking
the corresponding scheduling profile. [DOS and Win16 evidence](dos-windows.md)

## Portable level-3 verification

The original under ideal-v1 and the fresh SDL3 build agreed on all 3,200
complete semantic snapshots across Normal, Slow, Fast and Ultra, including both
RNGs, both clocks and absolute deadlines. A fixed-rate tick accumulator and
the native logical read rule suffice for this Sound Mode 0 scenario. The
original capture recorded zero sound ISR entries and zero direct PIT or VGA
status reads. Both runs started independently and received the same 38 timed
gestures. The final step boundary stopped observation in each run.

| Speed | Steps | Private-tick deltas between consecutive passes at that speed |
|---|---:|---|
| Slow | 22 | 7 |
| Normal | 62 | 3, 29 |
| Fast | 236 | 0, 1, 28 |
| Ultra | 2,880 | 0, 1 |

With the same native code and flat 1 ms charges, the control first differed
at step 1 (software tick 226 vs 227, cat deadline 878 vs 881), and S first
diverged at step 86. [Four-speed comparison](../evidence/semantic/scheduling/results.json)

The directed cases below execute the same timed gestures independently in
each lane. The clock probes set the same counter values before step 90 after
the timed gestures, keeping the PIT phase, deadlines and RNGs already reached
by each lane. Each verdict covers the complete level-3 after-step projection.
[Directed comparison receipts](../evidence/semantic/scheduling/cases-results.json)

| Case | Verdict | Observed boundary |
|---|---|---|
| Paused walking | EQUAL, 72 steps | Idle paused passes pumped input. Steps 39–60 ran while paused and the last of those steps cleared the moving flag. |
| BIOS day, sound off and Mode 6 | EQUAL, 160 steps each | The platform clock now applies the BIOS day modulus 1,573,040 to bulk refresh and actual sound old-INT08 chains. At step 91 both lanes read BIOS tick 1 and midnight byte 1; all 160 midnight-byte samples also agree in each mode. Private TickCount retains its dword wrap. |
| Private count wrap | EQUAL, 160 steps | The private count moved from `0xfffffffe` at step 90 to 523 at step 91. The already sampled Normal deadline kept the redraw/input wait active across the wrap. |
| Signed private and Mac tick boundaries | EQUAL, 160 steps each | The DOS dword products and deadline additions wrap. In the Mac probe, the main deadline becomes negative while the current Mac tick is still positive, admitting several steps at the same private tick. The cat's signed deadline changes are game-observable. |
| Save loaded into a fresh process | EQUAL, 170 steps | Load succeeded after step 59 and restored the saved cat deadline 2,003. At step 60 the recipient's private count was 638 and the deadline was still 2,003. The next eligible cat update after the deadline rearmed it against the recipient clock. |
| Sound Mode 6 | EQUAL, 160 steps | All 160 additional samples of the old-INT08 countdown and four MIDI timing/state words matched. Native observed 19 fast and 19 slow reloads, 657 old-INT08 chains and 562 MIDI parser calls, with audio-device opening guarded. |
| Full Game views | EQUAL, 196 steps | Both lanes had 54,332 unclipped Yard pixels and an active surface spider composite at steps 164–196. All 196 paired visibility samples also agree. |
| Logical video writes | EQUAL, 3,200 steps | A test link issued the video boundaries from aperture and palette requests and dropped aperture pixel stores. It matched the original at all four speeds, including both RNG streams. |

The logical video case exercises the native graphics request paths and their
admissions. It leaves the graphics geometry and palette state in place and
compares gameplay snapshots. The mode-3 yard stamp, input crossing midnight
and IRQs between the two DOS word reads remain separate cases.

The Full Game case observes the window order, Yard clip area and surface
spider composite sentinel at each completed step. Edit is in front during the
overlap and the logical Map mode is surface. The DOS trace records 11 spider
speech draws across the run and zero between the overlapping boundaries.

Run from the root with a local SDL3 SDK, the pinned DOS tools and Visual
Studio's `vswhere.exe` on PATH. The verifier builds a test observer around
the native step, projects complete snapshot fields through the existing
DOS and native bindings, and runs an independent negative control.

```powershell
python dos/build.py --link --jobs 8
python portable/build.py --out build/workers/sched-profile/native
python -m oracle.ideal --out build/workers/sched-profile/observer
python evidence/semantic/scheduling/verify.py --build build/workers/sched-profile/native --dos-observer build/workers/sched-profile/observer/observer-build.json --out build/workers/sched-profile/comparison
```

For directed cases, refresh the native source pins before building if needed.
Pick a case from the evidence file and use a fresh output directory. Both
lanes run under the private-desktop test runner.

```powershell
python portable/refresh_pins.py
python portable/build.py --out build/workers/sched-2/native
python -m oracle.ideal --out build/workers/sched-2/observer
python evidence/semantic/scheduling/cases.py mode-6 --build build/workers/sched-2/native --dos-observer build/workers/sched-2/observer/observer-build.json --out build/workers/sched-2/mode-6
```

For `load-deadline`, add `--saved-game` pointing to a local copy of `A.ANT`
from the original Sound Mode 0 `new-game-save` ideal-v1 capture. The retained
fixture is under `build/reference/sound-off-identity/new-game-save/original/capture/`,
with SHA-256 `58656a5476d61b7cf92b268d79209e713c982d1c74824e3f14e7f3d14aa3409d`.

## Game-level reference (logical-v2)

[Rules and DOS sites](../evidence/semantic/scheduling/profile-v2.json) ·
[Scenario inputs](../oracle/scenarios/logical-v2) ·
[Expected digests](../evidence/semantic/scheduling/logical-results.json) ·
[Observer](../oracle/logical_observer.inc)

Use Sound Mode 0. Start private tick T at zero and BIOS at `0xc0058`.
Each tick increments both counters, with 32-bit private wrap and BIOS day
modulus `0x1800b0`, and subtracts five countdown units down to zero.
Mac time is signed low32(3T). Work and ordinary reads are free. The observer
freezes hardware time at main and rejects a timer interrupt or clock drift.

1. Supply the three startup seed samples in order and retain the RNG warm-up.
   The logo, intro and customer panel time out after 72, 720 and 270 ticks
   respectively. Select the requested game at T = 1,062 and run its own
   world generation and setup. The eight Quick controls start on black nest
   with a 22 by 21 viewport at (23, 0) and Edit, Map, Behavior and Caste
   open in that order. Install the scenario's
   S and R once, on entry to the first step.
2. Before each pass, apply commands in order at the named completed step
   count. `idle_passes` selects a later pass at that same count. Dispatch
   synchronously, including view changes and redraw effects. A front Edit
   walk spends six ticks checking for a double click. Dig arrives as an
   already classified double selection. Neither consumes another pass.
3. Follow [Outer pass](#outer-pass) above. Take the snapshot just after
   simulation, before redraw. Use logical z-order, modes, plane, camera and
   live positions for view tests. Preserve draw-time RNG and state changes
   even with no renderer. A paused walker can still take a full step.
4. Spend one T entering each recurring pump. Repeat against the original
   signed deadline. The final pump is always free. In uninterrupted play
   this gives 7, 3 and 1 ticks at Slow, Normal and Fast. Ultra spends one
   on phase 0 modulo 4 and zero otherwise. Idle passes still advance phase.
   Synchronous waits can consume an outstanding deadline. Use the registry's
   wait rules, including the zero quotient of `myDelay(1)`. An unhandled
   stall stops the capture with its PC and last poll.

The last snapshot normally ends capture before the return from DoAntSim.
A terminal `quit` instead completes the ordinary redraw and pumps, then
dispatches MenuQuit at the next pass head. The guest must reach the cleanup
call to exit with status zero. The `J` record contains the completed step
count, next pass number, tick and status. No simulation step follows it.
The [profile](../evidence/semantic/scheduling/profile-v2.json) specifies the
front windows, coordinates, menu objects and release checks for held inputs.

Statement probes use only unambiguous interior LINNUM offsets in functions
that match the original with their fixups. For modules without line records,
the diagnostic compile adds /Zi and repeats the same proof. A registry
citation marked `statement_probe` requests an additional line. Previously
bound locations keep their labels. The receipt separates the ordered
`line_hits` and `extra_line_hits` tapes so new probes preserve the old
digests. A hit establishes arrival at the statement, leaving branch outcomes
and completed writes to the snapshot and encounter checks.

Run on the private desktop with the same prerequisites as above and fresh
output directories. Each case must match its original repeat and canonical
run before export to `build/current/handoff/scenarios-v2/`. Read the scenario
as input. The schedule, visibility trace and snapshots are comparison outputs.
For a single capture use `python -m oracle.logical_v2 SCENARIO --observer
RECEIPT --out FRESH_WORKER_DIRECTORY`, adding `--build-report` for canonical DOS.

The eight Quick controls agreed on 3,700 complete snapshots per run.
The ordinary-play checks and invariants passed. The separate live caste
census hypothesis differed in 6,205 of 7,400 colony samples. The suite
exercised startup, recurring pumps and Edit lookahead. As a separate
diagnostic, raising the Ultra limit to 3,072 on both executables yielded
48 fight-wait ticks, four further picture timeouts and 1,800 end-dialog
ticks. Both stopped at the unscripted second chooser at T = 4,758, before
step 3,072 returned. A second chooser still stops a run unless the recipe
explicitly arms the terminal choice below.

```powershell
python dos/build.py --link --jobs 8
python -m oracle.ideal --logical-v2 --out build/workers/logical/observer
python -m oracle.logical_suite --observer build/workers/logical/observer/observer-build.json --work build/workers/logical/runs
python tools/coverage.py
```

### Directed runs

The recipes select a game once. Their descriptions explain the intended
encounters. A command names a completed step count. For example, an event
after step 70 precedes the snapshot for step 71. A first hit recorded at
zero can also come from startup. The profile spells out each supported
selection and its checks against the [command catalogue](../evidence/semantic/commands/catalogue.json).
Tile commands use the live Edit viewport. Experimental tools supply a
selection to the open tools menu and single clicks to Edit. An explicit
`subtype` uses guest proximity events to open the corresponding submenu
and accepts an object there. Check both the current tool and its stored
choice. Scent has five choices, magnify has none, the other tools have two.
The game sets the tile and ant state. The replay has no world editor of its own.

After exchanging lives with the spider, keys 1 and 2 control targeting
and hunting. The laser key uses the extended-key path (push back 0x24,
then zero). Check target tool and pause or the requested mode toggle.
Walking must set the spider goal. Targeting requires a visible surface
ant in target mode and must resolve a slot, start pursuit and leave the
tool. `spider-commands` exercises cancel, hunt, walk, target and laser.

Behavior and Caste weights are triples of unsigned words summing to
65535. Search the foreground triangle for a pixel producing exactly the
requested weights. Check manual mode, the three levels and, for Caste,
the four converted targets. Player and colony warning percentages must
be attainable rows of the corresponding live Edit bar. Check the actual
threshold on return. Unrepresentable values stop the run.

`cheat` takes the suffix of a catalogue `cheat.*` id. Keyboard sequences
start with empty input and prefix state, use four ordinary key pumps at
one boundary and keep normal shortcut effects. Require each prefix length,
the recognised table row and a cleared queue. Map commands need foreground
Map. Use Mystery or the yellow-ant object with temporary BIOS modifiers
(Ctrl, Alt to remove, Shift for ants). Require the guest handler call
and check the requested colour for ants. Restore the modifiers on return.

Full games can spend stored queens via the Yard placement dialog and move
between eligible patches. Place and drop must set the corresponding
mode. A single Yard click must change the viewed patch to the requested
one, a double click must reach it as the active patch. The guest applies
the placement radius, checks populations and regenerates the active patch.

`relocate_after_death` adds only a patch (x 0..11, y 0..15) as the last
command at a running Full boundary. It arms one selection. Only the
guest's own `SpecialXfer+ab` event poll with strategic Yard in front and
map plane zero can consume it. Require a different, populated black patch,
send its viewport centre and record **X** with step, pass, tick and patch.
The same step must return on that patch. `full-relocation` spends a queen
from the black queen stock cheat to establish the surviving colony.

For a terminal step,
`EndGameDialog` computes the score and calls `NewGame` inside `DoAntSim`.
The final command can arm a single Quick choice with `on_game_over`.
The observer requires the real game-over flag at the chooser and records
`BlackWon` at **W** in the trace and `outcome` on that schedule command.
The step snapshot sees the newly generated world. Ending a recipe one
step earlier would miss the outcome.
On Full victory, **G** reads the signed long score argument at the
dialog's print call, house count, sale state and red colony count. Require
eviction and zero red colonies before the winning **W**. `full-victory`
uses four mating flights without cheats. Red reaches zero at snapshot
4673 with five house colonies. Snapshot 8384 has 24, still below the
eviction requirement. During step 8385 the count reaches 25 and the
displayed score is 3,712,990. Snapshot 8385 already sees Quick.

The file path is limited to one fresh `A.ANT` per isolated guest drive.
Only that file can be reloaded, with explicit discard of intervening edits.
In each case `ProcMenu` queues the action and a second pump runs it.
The translated file inputs retain the guest text editor, sorted file list,
I/O and modal waits. The recipe explicitly unpauses after load. The snapshot
ordinal continues across reload even when saved game time goes backwards.
For example, after loading a carried egg in `brood-carry`, observation 367
has game time 354 and the player is carrying the egg again.

### Directed edge conditions

The [adjacency registry](../evidence/semantic/adjacency/classification.json)
gives the byte mappings and the original-machine checks for these cases.

* `cheat-black-queen-edge` and `cheat-red-queen-edge` start in Experimental.
  At step 1 each new pair occupies list columns 66 and 65. Save after 2,
  reload after 4 and observe game time 3 at step 5. The black spills appear
  in red occupancy. The red spills affect inactive surface X slots 160 and
  96 in the guest save, outside the live snapshot projection.
* `cheat-queen-crossing` creates heads at 64 and 65 while yellow crosses
  the surface. Both pairs survive reload. At step 188 the black head turns
  west onto the old tail at (63,32). Clearing the old tail leaves that
  cell empty until step 189. The list still has the head, so the partner
  check succeeds and the head writes its byte back.
* `walk-across-planes` selects Surface at startup. `walk-from-red-nest`
  selects it after step 111 of an attack. Both leave yellow inside a nest
  and set the surface goal (66,32) six ticks later.
* `load-yard-over-map` saves Yard with the red queen missing from the list
  but still counted. Map is in front at load entry (T=1873). The first
  census picture closes over Map and the content hook redirects to Yard.
  Both `SetYardMode` and `MapToYard` swap and draw Yard before
  `SetDefaultWindows` restores Map. The load returns paused at T=2413
  with Edit, Map, Behavior and Caste in front-to-back order. After unpause
  the winning chooser runs at T=4213. Snapshot 2 sees the next Quick game.

The ordinary first-hit log records `MapToYard` at step 1. Several draw
hooks already ran at startup. To check their order again during the load,
run `python evidence/semantic/scheduling/load_yard.py --observer RECEIPT
--out FRESH_WORKER_DIRECTORY`. This original-only diagnostic queues
successive visits at the same guest entries and checks the standard
snapshot, schedule, trace and invariant digests.

### Suite verification

The suite discovers every JSON recipe. It compares the complete original,
repeat and canonical streams, then checks the tracked digests. Use
`--write-expected` when adding cases. It writes only after the whole suite
passes and every prior digest still agrees. A snapshot difference stops the run and leaves the first tick,
field and values in `CASE/LANE-difference.json` in the work directory.
Keep the captures and their original-only hit logs under ignored `build/`.

The [DOS probes](../oracle/logical_hits.py) check reconstructed entry
addresses and registered RNG call sites against relocated original code in
guest memory. A shared overlay address needs a distinguishing signature.
Only the first hit per label is retained, and the original repeat must
reproduce the file. The canonical run compares the same semantic state and
schedule independently of those addresses. An entry cannot cover every
transition inside that function.

The suite also recompiles modules with directly cited single lines for
transition and schedule rows. It reverses include expansion and takes
unambiguous interior statement offsets from MSC LINNUM records in
whole-module exact functions of equal extent. These PCs pass the same
overlay signature check. Original and repeat must agree on this separate
tape, stored as `line_hits` in the original receipt with its own tracked
digest. This preserves existing first-hit logs. A hit proves execution at
the cited statement, leaving branch direction and completion of its effects
open. Inherited references, missing line records, shared offsets and
function entries supply no such witness.

Save and load witnesses run at S09 offsets 031F and 0109 respectively,
immediately after the CRT far calls and before argument cleanup. The probe
compares each stacked buffer and length with the next canonical SaveRec
binding and requires AX to return the full length. Coverage checks the
complete ordered log for each direction and command boundary. This proves
transfer of those records. It makes no claim that every possible value of
each record has been exercised.

`python tools/coverage.py` combines the existing ideal-v1 native measurements
with current, verified DOS hit logs. In `build/current/semantic/coverage/`,
`scenario-gaps.md` compares the native baseline, the eight `quick-*` controls
and the full suite by subsystem. `scenario-gaps.json` groups the baseline
gaps by situation, links them to catalogue handlers and lists the remaining
row IDs. Use `matrix.json` for the individual witnesses. A missing witness
can mean that a transition lacks a usable execution site. The planning
groups describe what to try next, without claiming reachability.
