# DOS and Win16 SimAnt

This comparison uses the shipped DOS and Win16 executables. The DOS source
and its oracle define the DOS target. The Win16 reconstruction shows which
rules Maxis carried across and where the host changed their execution.
The original Win16 instruction citations use NE segment:offset coordinates.
Findings link to record IDs in the [comparison registry](../evidence/semantic/windows/differences.json).

## Simulation and world rules

The shared step is recognizable in Win16 at `6:0000`. It increments
`Cycle`, wraps above 4096, increments `GameTime`, and evaluates the feeding
and scent phases at the same 64- and 32-cycle boundaries. Win16 inlines
feeding, scent dispatch, and mode-count operations. Both advance the yard,
water, antlions, spider and odd-cycle pillar/sow before choosing strategy.
Both dispatch surface, black nest, red nest and player in that order, then
tally activity, move the player, run feedback, process an outcome and mark
the game dirty. See `DoAntSim` in the registry.

| Function | Compared behavior |
|---|---|
| `DoAntSimA` | Same named surface dispatch including forage, food return, recruit, attack, alarm, nest and reproductive/initiator paths. The review establishes dispatch correspondence. |
| `DoAntSimB`, `DoAntSimR` | Descending shared index, three byte-plane reads, skip empty attributes, dispatch nest behavior. Win16's explicit unsigned conversion for Y preserves the byte value. |
| `DoNestAntB`, `DoNestAntR` | Same starvation rolls, mode-9 exemption, clearing and expired counter on the home-colony branch. |
| `DoAntSimY` | Same player marker and health maintenance, periodic queen egg roll, and death countdown. Explicit signed direction-vector casts in Win16 preserve the DOS offsets. |
| `EnterNest` | Same clear, plane split at X > 64, queen depth, direction, dig and new Life marker. Win16 merges the equivalent black and red call tails. |
| `DoSmells`, `FeedAnts`, `TallyModePop` | Same local rule bodies. The Win16 tick includes their inline expansions. |
| `GetForageDir`, `Bounce` | Same edge/steering rolls and forage scent-selection logic. |
| `GetWinner` | Same invincibility, packed-caste indexing, `RRand(10)` comparison and updates to loss counters. Both combat tables match. |
| `GetStrategy` | Same player/spider targeting, including the S draws before overwriting the fuzzed X. Win16 inlines the black strategy priority tree. |
| `SetCasteProd`, `DecEatR` | Same local caste demand and red food/health arithmetic. |
| `RandYard` | Both start at (11,8), build 192 R-stream patch seeds and pass the same initial populations to `RandWorld`. |
| `RandWorld` | Same seed handoff, terrain and exit initialization, random population placement and patch reset. Win16 clears the hole arrays separately and inlines initial red queen placement. |
| `MakeMap` | Both dispatch using `(x << 4) + y > 37`. The branch bodies and the resource sets are separate dependencies. |
| `PlaceRedQueen`, `MakeBlkQueen`, `MakeRedQueen` | Same shaft jitter and red facing-2 start, with head/tail attributes 0xe2 and 0xea. The individual queen construction bodies share their respective updates. |
| `GenerateTutorial`, `InitYelloAnt` | Same generation and starting-player bodies. Windows has an additional way to reach `GenerateTutorial`. |
| `RunTutor`, `GiveLesson` | Same polling and reissue rules. Win16 skips DOS's lesson-43 help interaction by incrementing the lesson and entering the lesson-44 dialog. |
| `DoWater`, `DropWater` | Matched wet/dry phase triggers and drain rule. Executing one original drain iteration at a time gives the same black and red tiles in both versions, including through the Win16 inline path. |

A local body comparison gives a reimplementation a concrete rule to reuse.
Results for the remaining water paths, spider, underlying map builders, nest dispatch
handlers and other unreviewed bodies still require individual comparisons.
The two releases also ship different `SHARED.DAT` and `SHARED.NDX` files.
Map generation comparisons here stop short of equality for resource-derived
maps from a common seed.

## Yard and scoring

- `DoSimYard` wraps `YardCycle` at 1024. It runs the human, bird, cat,
  dog if the house is occupied, rain and then colonies. Win16 inlines
  `SimRain` and its message scheduling. Terrain set 1 skips rain.
  Otherwise the start checks R with limits 32 and 128, then draws a
  duration from S and adds 150. The debug key bypasses the R checks.
- `SimColonies` runs every 32 yard steps. Both decay airborne swarms,
  limit them by stored queens and 50, copy home population through mask
  0x3ff and cap 250, and scan the yard x-major with in-place updates.
  Both retain the red-loss relocation at x == 11, including the y = 8
  loop-index assignment. Win16 inlines three DOS helpers.
- `GetNearbyPatches` still uses the six slots with unsigned 255 offsets.
  The two 255 candidates fail normal range checks. Interior candidates
  therefore count east and south once and self twice. Each occupied slot
  contributes +3 black or -3 red.
- `Reproduce` still consumes two `SGSRand(4)` draws, clamps to the yard,
  skips the origin, updates started-count on a newly occupied cell and
  increments its population byte. Later cells see writes from earlier ones.
- `CalcScore` preserves eight 16-bit components, the 64-slot history
  ring, the signed long arithmetic, weights 13/17/19/23/29/31/37/41
  times 51, and the 4100/8100 tick thresholds. The yard percentages use
  denominators 155 and 37. The house footprint in scoring uses x == 2,
  y < 5 on its narrow edge, while `SimColonies` tests x == 3 there.
  Both use the same distinction and the same eviction threshold above 24.
- `ScoreDialog` invokes that calculation in both builds. DOS paints
  the values in the dialog body. Win16 captures the score child window
  and delegates display to its draw hook.

For a new engine, keep the in-place update order and the two different
house footprints with the DOS rules. A signed neighbour table or a
next-generation buffer would change yard growth.

## Scheduling, clocks and random streams

| Concern | DOS | Win16 |
|---|---|---|
| Step source | Outer loop, at most one step per pass, no catch-up | Root-window timer ID 0, callback via `DispatchMessage` |
| Input admission | Polls logical events around update work | Message loop with accelerators, translation and dispatch, including nested pumps |
| Speed values | 21, 7, 0, -1 Mac ticks | 6, 2, 0, -1 callback credits |
| Background | Software windows managed inside the process | Timer changes from 17 ms to 170 ms on app deactivation |
| Pause | Skips the step unless player movement is pending and tool < 10 | Same walking exception, plus nested timer stop/restart for selected modal operations |
| Catch-up | Deadline bounds the event-pump wait | Removes queued timer messages, credits them, and bounds repeated callback passes |
| Clock backing | Chained DOS input interrupt | `GetTickCount() / 55` |
| Scheduled drawing | Every pass for Slow/Normal/Fast, every fourth Ultra phase | Every second Fast phase, every fourth Ultra phase, plus active/iconic and child-window tests |

Both multiply `TickCount` by three for `MacTickCount`. The identical
conversion and threshold literals are evaluated against platform clocks.
`SimBird` keeps delays of 30 and 20 but uses the outer iteration count
in DOS and `gameCycles` counted inside the timer callback in Win16.
The Windows timer starts after the initial intro/new-game
pumps. Its callback can run inside custom dialog loops, subject to pause,
the stop count and its re-entrancy guard. System move/size/menu handling
and file/quit actions have timer suspension paths.

Both S generators shift 16-bit state and conditionally XOR 0x1bf5.
Both R wrappers use the CRT LCG with multiplier 214013 and addend
2531011, then reduce its 15-bit result by the requested range.
`SeedRRand` calls through the same clock-based seed and warm-up
sequence. The source of time and entry path can change the initial seeds.

### Presentation still changes state

| Routine | Win16 result |
|---|---|
| `SimCat` | Yard step always calls it. The walking branch tests `MapMode == 0 && YardMode < 2` before `SRand64`. A zero asks for sound and returns ahead of the sit and dog-proximity decisions. DOS has the same short-circuit and return. |
| `MakeBark` | Keeps the yard view and deadline gates and `SRand1(30)`. The new deadline samples the clock after the draw in Win16 and before it in DOS. |
| `DrawSpider` | Keeps the three conditional S call sites for balloon timing/selection, including the same 180- and 30-tick biases. |
| `DrawPalps` | Keeps the S call reached from spider drawing. |
| `DrawCurBalloons` | Keeps ten direct S call sites. Edit-buffer generation still prepares current balloons before drawing the spider. |
| `DrawRain` | Keeps 14 paired S draws. The yard draw incorporates the rain loop directly; native placement uses local pixels. |
| `DrawSwarm` | Keeps the logical yard gate and the S-driven changes to the serialized offset arrays for visible swarms. |
| `DrawSimKid` | Keeps draw-time expiry of the saved human speech flag, subject to pause and the deadline. |
| `MYTIMERFUNC` | Can consume `SRand1(7)` while choosing the iconic window's animated icon. |

The cat coupling is about logical view, even when no redraw occurs.
The other consumers depend on whether a view gets regenerated. Win16
paint can blit the retained edit buffer without rebuilding it, and
inactive, minimized, background or obscured windows alter update cadence.
DOS and Win16 therefore provide two schedules for demonstrably shared
random generators and view-dependent rules.

A DOS-compatible replay needs the DOS schedule, including logical view
and draw-admission inputs where they affect the trace. An owner choice
to make presentation passive must specify what replaces the cat's
conditional roll/early return and how cosmetic random draws are supplied.
Win16 retains both couplings.

## Representation and persistence

- Both ordinary save payloads have 307 records and total 48,386 bytes.
  The writer walks 8-byte descriptors containing two 16-bit words and
  a 16:16 address, and writes the pointed-to bytes in record order.
  Win16's original descriptor table is at `8:9570`. All 307 element
  sizes, counts and target identities agree. DOS record 99 points into
  `HistGraphColors + 20`, the Win16 public `HistButtStates`.
- Surface terrain is 128x64 bytes, the two nest and exit maps 64x64
  each, and each strategic population grid 12x16. The save image keeps
  byte planes for X/Y/mode/type/step, 1000 bytes per surface plane and
  500 per nest plane. Win16 groups the ant planes with start strides
  1002 or 502. Use the record extents for disk data and the runtime
  indexing contract for live storage.
- The save fields include word counts and 32-bit clocks/totals. The
  live S/R state and Life grids are absent. Both initialize then
  restore ranges and regenerate Life; Win16 updates the native menus
  and explicitly pauses afterwards. The on-disk alignment alone
  leaves cross-load behavior untested.
- DOS's input ring uses a 16-byte record with BIOS flags/time, screen
  coordinates and an object code at +0x0C. Win16's scenario event
  buffer retains the 16-byte envelope and the object code at that
  offset. Native messages and client points supply the event; a
  shared envelope establishes only the fields checked by consumers.

## Platform boundary and commands

| DOS function or concern | Win16 treatment and consequence |
|---|---|
| Startup `main`, timer/input IRQ, sound service | Replaced by `WINMAIN`, `MAINWNDPROC`, `MYTIMERFUNC` and Windows sound events. Expose clock, event and audio services to the model. |
| `win_Open`, `win_Close`, Z-order and clipping | Preserves logical records/IDs and layout hooks. Windows creates each logical child HWND once and hides it on close; native properties and order provide its identity and focus. Map and yard ribbon contexts share one HWND. |
| `win_dispatch_desktop_click` | DOS auto-close requires an outside hit. Win16 closes on any delivered left down on the flagged top child. Outside delivery requires capture. Win16 eats the first activation click on a background child when the modal bit permits raising. |
| `win_GetEvent`, input flushing, popup tracking | USER message pumps, accelerators, client coordinates and capture replace the DOS ring. Right-down toggles context help in Win16. A logical popup can still use the original object IDs. |
| `UpdateEdit`, raster dispatch, screen save/restore | Retained viewport buffer, scroll and invalidation, GDI draw calls and native clipped repaint replace direct screen operations. Keep view redrawing separate from model changes caused by buffer generation. |
| File chooser, dirty-game prompt | Win16 uses COMMDLG with a native dialog fallback and MessageBox; DOS uses its window/event system. The save payload survives the host replacement. |
| `GenerateTutorial` and `LoadGame` | Win16 treats a selected basename matching `MiscStrs[0]` as a request to generate a tutorial world, then titles it “Tutorial Game,” initializes the simulation, and reseeds S. DOS loads a selected file and starts its regular Tutorial via a type-0 session. |
| `DoScenario` | DOS returns a chooser object or cancel. Win16 adds native capture and an asynchronous Enter path returning 0x203, with 0x205 for abort. |
| `DoWinHelp` | DOS enters a logical-window help display. Win16 requests a native help topic with the logical window ID masked to its high byte. |
| Menu commands | Win16's `WM_COMMAND` path routes 0xFDxx items and shell accelerators, and captures 0xF9xx popup choices. Preserve game actions behind their UI bindings. |
| NetBIOS and DDE | Win16 adds receive/send dispatch and DDE client/window functions. Its receive branch can bypass the local step. The DOS step has no corresponding branch. |

The Windows inventory labels 975 functions shared, 61 required, 61
optional and 40 obsolete for its host-reference mission. Use those
labels to find interfaces and host dependencies. This comparison
provides narrower evidence about behavior at the individual call sites.

## Evidence and remaining comparisons

Run `python evidence/semantic/windows/verify.py` for DOS citation and
save-table checks. With the Win16 reference checkout available, pass
`--win16 D:/Prog/simantw_recon` to check the Win16 cards, original data and
save table. The verifier checks the cited sites and the wire-layout
claim. Behavioral judgments come from the cited paths.

Naming candidates cover the spider tile origins, leg-offset table and
CommandKey word view, plus existing array interiors. Exact original
spellings and outstanding evidence are in the worker handoff. The
unreferenced empty DOS functions still lack a second identity anchor.

The registry covers the compared functions and branches. A full core
comparison still needs the remaining dispatch handlers, resource
content, and a cross-version trace that controls redraws, modal entry
and time. Those are the highest-value checks before expecting equal
tick-by-tick outcomes across versions.
