# DOS execution model

The DOS game advances one simulation step at a time. It also maintains an
outer-loop count, an interrupt-driven clock, and a view update phase. The clocks
are observable in different parts of play, including while simulation is paused.
For a passive renderer, take state snapshots after explicit simulation, command
and compatibility updates.

- [Schedule, transitions and clock owners](../evidence/semantic/execution-model/schedule.json)
- [RNG implementations, consumers and original call edges](../evidence/semantic/execution-model/rng.json)
- [Presentation effects and reimplementation decisions](../evidence/semantic/execution-model/presentation-effects.json)

The registries cite the current canonical source by path, line and anchor.
Original addresses identify a unit as well as an offset because overlays share
load addresses. The execution model describes the shipped DOS paths.

## Startup and session creation

1. The runtime enters `main`. It checks DOS file handles, installs the cache
   hook and probes disks. IBM initialization reads configuration and overrides,
   checks memory, selects resources and graphics, and initializes input.
2. The application loads menus, game tiles and strings, initializes simulation
   defaults and seeds the two RNG streams. It registers window draw, state,
   layout and close hooks. The startup logo wait is in input interrupt ticks.
3. Startup initializes sound, loads monochrome patterns when applicable, shows
   the intro and customer ID, and opens `NewGame(1)`. Cancel exits. Entering
   the outer loop initializes its redraw phase and sets speed to Normal.

The scenario chooser returns one of the game type choices, Load or Cancel.
`NewGame` clears the dirty flag on entry. On a fresh type it exits pending
transfer/target mode, requests default prompts, marks a transfer for census
purposes and calls `RandYard`. It opens the default windows, centers the
edit view on the player and redraws.

| Selection | Type | Initial world |
|---|---:|---|
| Tutorial | 0 | Both colony sizes 1, yellow worker in black nest, first lesson armed |
| Quick | 1 | Both colony sizes 1, yellow worker in black nest |
| Full | 2 | Black size 0 and red size 1, yellow reproductive on the surface |
| Experimental | 3 | Both colony sizes 1, player mode 2 at surface center, no automatic food |

`RandYard` clears terrain, Life, scent and ant-list fields and yard populations.
It resets session history/control data, yard entities, outcome state and
`GameTime`. It makes 192 patch seeds using the R stream. The starting patch is
(11, 8). `RandWorld` installs the patch's seed into S, builds the local maps,
entrances, lists and player, counts ants, and resets `Cycle`. The two resets
are distinct. A Full Game patch transfer regenerates the local world from its
stored seed/populations and resets its patch phase while retaining the yard
phase and elapsed simulation steps.

The Edit and Map tool menus also switch in place from Quick to Experimental
and back. They change game and player mode, player Life and spider state as
specified by the chosen direction. This keeps the current maps.

The recorded `GenerateTutorial` body builds a different authored yard and
switches into Full mode. The original direct call graph has zero callers for it.
The chooser's Tutorial path uses `RandYard` and `RunTutor`.

## Outer loop and input

The outer loop runs until a quit path exits the process.

1. Check window locks, service queued sound, increment the outer iteration
   count, then sample `MacTickCount`.
2. If unpaused, or if `MeMoveMe != 0 && CurGameTool < 10`, add the current
   speed delay to the sampled time and call `DoAntSim` once.
3. At Slow, Normal or Fast, enter the redraw block on every pass. At Ultra,
   enter only when `main_cycle_phase & 3` is zero. Within it process open Map,
   Yard and Edit in that order. Map can alternate background updates. Yard
   modes 0 through 2 draw every eligible pass. Mode 3 uses a 72-tick test for
   full redraws and refreshes the message area between them.
4. Inside the redraw block pump input and edge scroll at least once, then
   repeat while the sampled deadline is still ahead. Outside the block always
   pump once. Advance the redraw phase modulo 64 after the pumps.

| Speed | Value | Delay in Mac ticks |
|---|---:|---:|
| Slow | 0 | 21 |
| Normal | 1 | 7 |
| Fast | 2 | 0 |
| Ultra | 3 | -1 |

`MacTickCount` advances in increments of three, so the positive delays have
idle minimum waits of seven and three input ticks from the initial sample.
Rendering and input can already have used that time. Fast and Ultra are
workload-bound. The loop performs no accumulation or catch-up of missed steps.
The yard redraw stamp is an automatic slot with no explicit initialization
before its first use. Its first comparison depends on the slot's contents.

`DoEvent` prevents recursive entry. It handles a deferred file or quit action,
then one window event, then held Ctrl cursor keys and any pending BIOS key.
Accelerators may enqueue a menu command. A click may set a player destination,
apply a tool immediately, or enter a modal submenu. An experimental held tool
increments the outer redraw phase as it processes tool actions.

Normal movement begins on the next permitted simulation step after the command
sets its goal. The pause exception runs the entire step, so an accepted walk
can continue ant and yard updates while the Pause control is set. Transfer and
target tools use their own event paths. Rendering, input IRQs, and audio continue
while paused. Some draw routines also run during scroll, expose, window changes
or synchronous animations between the top-level redraws.

## Simulation step

1. Increment `Cycle`. Wrap to zero when it exceeds 4096. Increment
   `GameTime` once. When the balloon option word equals one, reset the four
   current-pass balloon candidate counters and last candidate points.
2. At `Cycle & 63 == 0`, feed colonies and test automatic food spawning. At
   `Cycle & 31 == 0`, run the applicable scent/list/count/history phase.
3. Tick the yard. Advance `YardCycle` modulo 1024, then run human, bird, cat,
   dog if the house is occupied, rain, then colony growth when
   `YardCycle & 31 == 0`. Its initial value -1 makes the first step a growth
   step.
4. Update water, antlions and spider, then caterpillar/sowbugs on odd `Cycle`.
   Select colony strategy before clearing the previous activity counts.
5. Clear temporary counts and decrement nonzero flight counters. Process
   surface, black nest, red nest and yellow player, in that order. Ant list
   passes descend through indices. Tally activity and then move the player.
6. Run feedback, enter the end dialog if the outcome flag is set, then set the
   dirty flag if control returns.

The four scent phases select surface compaction and census, black nest
compaction and decay, census, or red nest compaction and decay. Census phases
also record history and smooth alarm scent. Phase zero occurs at both 4096
and the following zero. The history window's open state controls its draw,
while history sampling itself follows the simulation phase.

Feedback also runs through `FullCount`, so it may run twice in one step and
can run during load. The tutorial divides those calls by its own counter and
waits on player, camera, selected window and control state. Lessons can modify
health and ant populations. Lesson 56 displays the tutorial ending. The next
lesson has no handler, and the game remains under the type-0 outcome rules.

## Outcome, persistence and clocks

Quick and Tutorial end when the census finds that a previously counted queen
is gone, outside the transfer suppression case. Black queen loss marks defeat.
red queen loss marks victory. Their checks are ordered black then red.
Full Game needs both the house threshold and zero red colonies for victory.
The yard check can mark defeat when black has fewer than two colonies and no
local queens, eggs or reproductives.

Player death has a separate replacement search. It tries a black-nest egg,
then suitable living ants in black nest, surface and red nest. If it finds no
replacement, Quick/Tutorial lose. Full either loses for insufficient remaining
colonies or opens a modal choice of another black patch. Experimental lacks those
type-specific defeat branches. The end dialog offers the new-game chooser
before a possible quit. Normal quit may prompt to save and then restores
sound, input and video services.

Save is an ordered list of 307 byte ranges. Load runs a world reset first,
then copies the records into live state. Short reads can leave a partly
modified world with an invalid game type. Successful load forces pause,
selects the terrain overlay, rebuilds three Life grids from saved ant lists
and the player marker, then recounts and rebuilds view state. Neither live
RNG state is serialized. The loaded counters and patch seeds therefore do
not by themselves reproduce the simulation trajectory from the save point.

The software clock increments on the game's chained input interrupt.
`MacTickCount = 3 * TickCount`. BIOS input-event timestamps come from a
separate BIOS tick dword. `GameTime` counts simulation steps and
`main_iteration_count` includes paused passes. `BirdDelay` uses that outer
clock. Cat checks and dog barking use absolute Mac ticks. Rain duration,
flight windows and creature phases follow eligible simulation calls. Some
absolute deadlines are saved and restored unchanged against the current
process's clocks. The schedule registry identifies each owner, unit and
counter/threshold.

Modal dialogs and animations can advance interrupt time while their caller
is suspended. Audio IRQs have their own countdowns and chain the input IRQ.
Music completion is an explicit input to some animation loops. Preserve
those distinctions when recording a deterministic compatibility replay.

## Random streams

- **S** is a private 16-bit left-shift register with feedback mask
  `0x1bf5`. It advances before every modulus or masked result. Its state
  cycles have lengths 1 (zero), 7, 8191 and 57337. The two-draw helpers
  select min/max. The signed variant takes a third draw for the sign.
- **R** is the MSC 32-bit LCG state, initially 1. Its update is
  `state = state * 214013 + 2531011` modulo 2³². `rand` exposes bits
  16–30, and `RRand` applies a remainder. The state period is 2³² and the
  raw output sequence period is 2³¹.

Startup seeds S from the low TickCount word XOR `0x3751`. The R seed routine
seeds S again, takes one S draw for the number of R warm-up draws, then uses a
new TickCount sample to seed R. World generation later overwrites S with the
selected patch seed. `GetRRandSeed` reads RAM at 046C:0000 (physical 0x46c0).
The BIOS tick reader uses 0000:046C (physical 0x046c). The original direct
edges show no caller of either R accessor.

The census includes all direct S/R entry points, the source alias in
`SimEggB`, and the delegations through `RandTurn`, `Bounce` and
`GetRandDir`. Count a delegated draw once. The DOS compiler sometimes merged
separate source call expressions into a common instruction. For calls in one expression,
use the original evaluation order recorded in the RNG registry. For example,
placement can draw the y component before x. An equivalent distribution
with a different draw order still changes a seeded trajectory.

## Drawing and sound boundaries

Two independent changes are available to the reimplementer.

1. **Passive rendering with DOS scheduling.** Preserve logical DOS update
   operations, including clocks, option bits, viewport tests and the original
   RNG consumption. Drive actual screen refresh from snapshots. This retains
   dependence on logical DOS view actions and redraw scheduling.
2. **View-independent gameplay.** Use explicit game commands and a separate
   cosmetic stream. Choose stable behavior for gameplay branches that read
   view or sound state. This changes original RNG trajectories and can
   change individual transitions.

The main differences that need a policy are listed below. The presentation
registry supplies the complete predicates and source anchors.

| Effects | Boundary |
|---|---|
| Palp jitter and spider/ant speech | Run the eligible redraw decisions on a logical schedule for DOS replay. For detached visuals, keep deadlines, targets and random variants in presentation. |
| Yard rain and swarm particles | They draw from S, even on some paused redraws. Simulation rain, swarm stock and bird predation have their own updates. |
| Cat view gate | One meow branch consumes S and returns before later cat decisions. Preserve the branch in the cat step for DOS behavior. Choosing when to take it changes both state and RNG. |
| Bird, dog, human and spider sounds | Some requests consume S or advance a clock even when audio is disabled or the callee does nothing. Keep those rolls in the host step for trace compatibility. |
| Death/fight/insanity/birth animation | These routines also move or replace Life and sometimes change terrain. Keep the durable state changes as simulation operations. Animation length, view focus and song status influence the original RNG sequence. |
| End dialog and payoff | Music/text variants consume S. The payoff changes logical view and can indirectly draw yard effects. |
| Tutorial and view controls | Keep explicit observations for tutorial actions and view state used by movement or yard behavior. Use these observations to drive lesson transitions. |
| Terrain asset selection | Patch generation and load set terrain rules through an asset loader. Publish terrain kind and movement barrier as simulation state, then select matching assets. |
| Ribbons, human balloon expiry and redraw flags | These can live in presentation. Preserve their saved representation or draw-gated expiry only where DOS UI/save parity requires it. |

Within an edit redraw the order is `PreDrawSpider`, `PreDrawBalloons`
(including `DrawCurBalloons`), then visible `DrawSpider` and its palp/speech
work, followed by `DrawBalloons`. Extra redraws inside steps and input matter
to compatibility. On the yard path rain is drawn before swarms. Nested
operations are in their original positions relative to world and input
updates, even when the rendering backend never uses their pixels.

## Verification

`python evidence/semantic/execution-model/verify.py` checks source anchors,
scans the source tree for C/assembly RNG calls and checks all call counts.
`--oracle` adds a direct-call census of the hash-locked executable using the
repository's inventory walker. The source and DOS caller/callee sets agree.
This proves the recorded direct-edge inventory. It leaves absolute host timing,
renderer-dependent paths across an arbitrary session and the contents of
unowned legacy storage as separate questions.
