# SimAnt across editions

The [DOS and Win16 registry](../evidence/semantic/windows/differences.json)
records **31 local rule differences**. Ten are in the simulation. The other
21 concern setup, commands, editing and persistence. Several functions
implement parts of a single change, such as enabling surface tools on
plane 0. All 374 DOS simulation functions have a same-named Win16 target
with a byte-matched reconstruction. A pair of matching names establishes
coverage only. A shared caller can still reach a changed operation.

| Question | Evidence |
|---|---|
| Which local rules differ? | [Rule differences](#rule-differences) and [draw order](#draw-order) |
| Where does the third edition agree? | [Macintosh comparison](mac-comparison.md) |
| What advances time or admits a step? | [Clocks, focus and modal loops](cross-version-timing.md) |
| How can drawing and input change game state? | [Presentation effects](presentation-effects.md) |
| Which results depend on adjacent storage? | [Memory layout across editions](data-adjacency.md#edition-comparison) |
| Which resources or features differ? | [Content comparison](../evidence/semantic/content/cross-edition.json) |

## Reading the semantic export

`python tools/export.py` projects the comparisons into the existing topics.
In `contracts.json`, `cross_edition.windows` and `cross_edition.mac` hold
the rule records and provenance. The `adjacency`, `world_model` and
`unknowns` sections under the same key cover 157 cases. Read each
trigger and its evidence alongside the Windows status. A matching
expression alone cannot establish that the same state is reachable.

`presentation-effects.json` combines the two cohorts under
`cross_version_registry.effects`. Only the original 27 families have
incidence measurements. `state-machines.json` exposes the clock records
under `execution_schedule.cross_edition`.

In `content.json`, `cross_edition` includes the feature records, 57 tutorial
lists and the WinHelp index. Of 339 titled topics, 337 have numeric context
mappings. A title alone does not establish a path from the interface.
The `other_differences` entry for kind 10, ID 802 explains the text
difference on Info card 169. The Win16 payload ends at 44 bytes. The DOS
payload is 692 bytes, including controls. This static resource comparison
does not establish what fits on screen.

## Evidence and scope

**VERIFIED, static.** The original executables carry these stamps at
zero-based hexadecimal file offsets. The source revisions are the DOS
and Win16 checkouts used for the rule comparison.

| Edition | File and offset | Embedded stamp | Source revision |
|---|---|---|---|
| DOS | `SIMANT.EXE + 72E32` | `Ver 1.00 Fri Dec 06 14:51:14 1991` | `c7c0c211` |
| Win16 | `SIMANTW.EXE + 216AE` | `Ver 1.34 Sep 16 1992 13:01:13` | `d2bf055d` |

Win16 has the later stamp. **INFERRED.** The shared phase order,
unusual yard rules and save descriptors suggest common ancestry. The
dates do not establish which individual modules descended from which
release. No cross-edition playthrough, save transfer or network session
was run for this comparison. The DOS executable remains the DOS oracle.

## Rule differences

Function names are registry IDs. Filter `records` by
`classification == "DIFFERENT-RULE"`. Each row gives the local finding,
`dos_ref` and `win_ref` with checkout-relative file and line ranges, and
the supporting `dos` and `win16` citations. Win16 addresses use the decimal
NE segment and hexadecimal offset. `mac.refs` points into the
[Mac registry](../evidence/semantic/mac/differences.json). An empty list
means the Mac rule was not compared. The `inferred` object separates
possible consequences and assessments of intent from the observed code.

### Setup and player state

| Function | DOS | Win16 |
|---|---|---|
| `NewGame` | Retains the saved queen placement mode, initially 0 (manual). | Sets mode 1 (automatic) before fresh generation. Resets the Experimental tool when the ribbon exists. |
| `SpiderScan` | No dying-state guard before the two sweeps. | Returns −1 for state 5 before any radius or kill draw. |
| `DoLifeExchange` | Re-enters transfer when the spider is reselected. Shift+Alt permits a red target. Restricted castes additionally need a nonzero command word. | Reselecting the controlled spider succeeds without reinsertion. A constant-zero Option test disables both overrides. |
| `DropMyFood`, `DropMyRock`, `DropMyEgg` | Shift+Alt skips clearing the carried item after placement. | The same disabled modifier makes the ordinary clear unavoidable for eligible carriers. |
| `YellowCommand` | Rejects an inactive player. | Also rejects commands when `IsGameOver` is set. |
| `YellowDeath` | No explicit tool cancellation at entry. | Stops simulation and ends pending body transfer or targeting, restoring the saved pause setting. |
| `GiveLesson` | Clears the marker for the lesson 43 help task and waits for completion. | Advances directly to the lesson 44 dialog. The old completion test remains. |

The `NewGame` distinction is specific to fresh generation. Save record 177
(zero-based) carries the mode. In both editions `SimColonies` tests mode 1
before incrementing the black delay and comparing it with S(8) + 10.
Only then does it inspect stored queens. The Full-only outcome check comes
later. A fresh yard starts at cycle −1 and first enters this pass at zero.
Mac initializes the placement mode to 1 but has no direct reset before
the checked `RandYard` call.

**INFERRED.** Even an empty queen store can leave Win16 one S draw ahead
at this point, given equal prior inputs and DOS mode 0. Several Win16
guards look corrective because they exclude actions on a dying attacker,
a completed game or a previous body. Whether retail input can deliver every
exceptional combination is open.

### Draw order

Two expressions agree in the reconstructed C while the original instructions
evaluate their operands in opposite orders. Here S(n) takes one updated
16-bit S word modulo n. Start each example independently at S = 4097,
immediately before a trial. The four words are 8194, 16388, 32776 and 7141.
These are arithmetic witnesses. No generated map or accepted site is assumed.

| Function | DOS instructions and result | Win16 instructions and result |
|---|---|---|
| `InitYelloAnt` | `S08:35F5:0A94–0ABB` uses 32 + second − first for each pair, giving **(34,37)**. | `7:6509–652E` uses 32 + first − second, giving **(30,27)**. |
| `AddRandAntLion` | `0AD9:029B–02CA` sums successive draws bounded by 65, 64, 33, 32, giving **(8,12)**. | `7:422A–4259` uses 64, 65, 32, 33, giving **(10,21)**. |

The unstarted Full player search draws twice with bound 16 for X and
twice with bound 8 for Y. It accepts a tile below 16 in at most 100 tries
and falls back to (64,32). The antlion loop allows 200 tries and accepts a
clear centre alone from trial index 100. The DOS-order comment above the
Win16 antlion source applies only to DOS. All three Win16 inline copies
use the Win16 order at `7:4100`, `7:4439` and `7:4980`. Mac agrees with
Win16 on both coordinate calculations.

**INFERRED.** Unspecified operand order in C can explain both changes.
The positions alone can differ with exactly four draws. Unequal retries
can also move every later consumer along the shared S stream.

### Yard clocks, editing and input

| Function | DOS | Win16 |
|---|---|---|
| `SimBird` | Exit +30 and retry +20 count outer-loop passes. | Same delays count timer callback passes. |
| `MakeBark` | Samples the new deadline clock before S(30). | Samples after the draw. Both add 60. |
| `EditToolsMenu`, `MapToolsMenu` | Quick to Experimental clears the player marker and sets mode 2. | Also calls `InitYelloAnt`, resetting health, position, carried egg, alarm and movement. |
| `processExp` | Rejects plane 0. | Admits plane 0 with surface bounds. |
| `DoTool`, `ExpDig`, `ExpAddAnt`, `ExpIncSmell`, `ExpKillAnts` | Surface branches require plane 1. | Also admit plane 0 for walls, entrances, workers, scent and creature removal. |
| `IncFoodHere` | Surface removal with zero surface food leaves red food alone. | Adds plane 0 as surface. If surface food is nonpositive the removal can decrement red food. |
| `MapAreaEvent` | Forwards right-button events without nest centering. | Shift forwards. Nest X loses 32 columns and must then be in 0..63. |
| `processEdit` | Polls for a matching double click for up to six ticks. | Waits without polling, uses supplied bits and suppresses held-button menus with Shift. |
| `MapToYellowAnt` | Ctrl+Alt removes food, Ctrl+Shift+Alt removes ants. | No Alt branch here. These control paths add food or ants. |
| `AntMenu` | Alt changes spider hunt to laser. | Uses the mapped command directly. |
| `YellowCommandKey` | Spider laser on code 0x824. A separate Alt scan-code branch requests 1000 recruits. | Keypad 0..4, Ctrl+2 in the ordinary ant branch and Tab+J in spider mode. |
| `CheatKeys` | Tests complemented prefixes and resets on mismatch. | `DoKeyDown` checks a rolling four-letter buffer. Cases 23–25 add DDE and NetBIOS server/client paths. |
| `DoScenario` | Returns a chooser event or cancel. | Also accepts asynchronous Enter as Full (0x203) while waiting. |

Planes 0 and 1 address the same local surface in the tile accessors.
The strategic colony grid is separate. Both versions skip normal nest
decrements in the food removal branch. **INFERRED.** The Win16 fallback
looks like a regression. With plane 1, tile 0x48, removal active,
`FoodA = 0` and `FoodR = 1`, both replace the tile with S(8) ground.
Only Win16 would take `FoodR` to zero. The frequency of this inconsistent
input is unknown.

See [LoadGame and SaveGame](#representation-and-persistence) for the file checks and load order.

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
| `GenerateTutorial`, `InitYelloAnt` | Win16 adds an entry route to tutorial generation. The player setup shares the scenario branches but differs in [draw order](#draw-order). |
| `StartAttack` | Both pass one advice string, `AdviceStrs[5]`, with duration argument 120. If admitted, `EditMessage` sets deadlines at `TickCount() + 180`. The pushes at `7:053F` and `7:0543` supply the two words of the same far pointer. |
| `RunTutor`, `GiveLesson` | Same polling and reissue rules. Win16 skips DOS's lesson-43 help interaction by incrementing the lesson and entering the lesson-44 dialog. |
| `DoWater`, `DropWater` | Matched wet/dry phase triggers and drain rule. Executing one original drain iteration at a time gives the same black and red tiles in both versions, including through the Win16 inline path. |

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

**INFERRED.** Changing the signedness of the neighbour table or delaying
writes until the end of the scan would change yard growth.

## Scheduling, clocks and random streams

[Pacing and pass order](cross-version-timing.md#pacing) compare the
DOS outer loop with the Win16 timer callback and Macintosh event loop.
The Win16 callback can run inside custom dialog loops, subject to pause,
the stop count and its reentry guard. System move, resize, menu handling
and file or quit actions have their own timer suspension paths.

Both S generators shift 16-bit state and conditionally XOR 0x1bf5.
Both R wrappers use the CRT LCG with multiplier 214013 and addend
2531011, then reduce its 15-bit result by the requested range.
`SeedRRand` calls through the same clock-based seed and warm-up
sequence. The source of time and entry path can change the initial seeds.

### Presentation still changes state

In both PC editions `SimCat` tests `MapMode == 0 && YardMode < 2` while walking
before S(64). Zero requests sound and returns before testing whether to
sit or chase. The logical view matters even when no redraw occurs.
[`DoAntMoveY`](presentation-effects.md#crossing-a-nest-entrance) also tests
the displayed plane after crossing a nest entrance. Other draws depend
on whether a view gets regenerated. Win16 can copy
a retained buffer without regenerating it. See [the draw sequence](cross-version-timing.md#random-draws-at-presentation-boundaries)
and [the measured DOS cases](presentation-effects.md).

**INFERRED.** Equal simulation seeds and input clicks alone cannot ensure
matching traces when the hosts schedule different views or drawing work.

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
  1002 or 502. These strides differ from the disk record lengths.
- The save fields include word counts and 32-bit clocks/totals. The
  live S/R state and Life grids are absent. Both initialize then
  restore ranges and regenerate Life. Both pause on an ordinary successful
  `LoadGame`. DOS sets menus and pauses before `DoLoadInitializations`,
  Win16 afterwards. Win16 also checks a special tutorial basename before
  opening a file. Cross-loading remains untested.
- DOS `SaveGame` prompts before overwriting an existing file. Win16
  tests free space before opening the target. At `3:A31D–A338` the low
  word of 48,386 × 125 is 18,938. Integer division by 100 gives 189.
  A computed space of 190 bytes passes this strict comparison. Both
  writers treat −1 as failure and can accept a positive short write.
- DOS's input ring uses a 16-byte record with BIOS flags/time, screen
  coordinates and an object code at +0x0C. Win16's scenario event
  buffer retains the 16-byte envelope and the object code at that
  offset. Native messages and client points supply the event. The
  comparison covers the fields checked by consumers.

## Platform boundary and commands

| DOS function or concern | Win16 treatment and consequence |
|---|---|
| Startup `main`, timer/input IRQ, sound service | Replaced by `WINMAIN`, `MAINWNDPROC`, `MYTIMERFUNC` and Windows sound events. |
| `win_Open`, `win_Close`, Z-order and clipping | Preserves logical records/IDs and layout hooks. Windows creates each logical child HWND once and hides it on close. Native properties and order provide its identity and focus. Map and yard ribbon contexts share one HWND. |
| `win_dispatch_desktop_click` | DOS auto-close requires an outside hit. Win16 closes on any delivered left down on the flagged top child. Outside delivery requires capture. Win16 eats the first activation click on a background child when the modal bit permits raising. |
| `win_GetEvent`, input flushing, popup tracking | USER message pumps, accelerators, client coordinates and capture replace the DOS ring. Right-down toggles context help in Win16. A logical popup can still use the original object IDs. |
| `UpdateEdit`, raster dispatch, screen save/restore | Retained viewport buffer, scroll and invalidation, GDI draw calls and native clipped repaint replace direct screen operations. |
| File chooser, dirty-game prompt | Win16 uses COMMDLG with a native dialog fallback and MessageBox. DOS uses its window/event system. |
| `GenerateTutorial` and `LoadGame` | Win16 treats a selected basename matching `MiscStrs[0]` as a request to generate a tutorial world, initializes the simulation and reseeds S. DOS loads a selected file and starts its regular Tutorial via a type-0 session. |
| `DoScenario` | DOS returns a chooser object or cancel. Win16 adds native capture and an asynchronous Enter path returning 0x203, with 0x205 for abort. |
| `DoWinHelp` | DOS enters a logical-window help display. Win16 requests a native help topic with the logical window ID masked to its high byte. |
| Menu commands | Win16's `WM_COMMAND` path routes 0xFDxx items and shell accelerators, and captures 0xF9xx popup choices. |
| NetBIOS and DDE | Win16 adds receive/send dispatch and DDE client/window functions. Its receive branch can bypass the local step. The DOS step has no corresponding branch. |

The Windows inventory labels 975 functions shared, 61 required, 61
optional and 40 obsolete for its host-reference mission. Use those
labels to find interfaces and host dependencies. This comparison
provides narrower evidence about behavior at the individual call sites.

## Windows Help routing

W addresses below identify a Win16 NE segment and hexadecimal offset.

**VERIFIED.** Right-down in client or nonclient area toggles bHelp and
switches between help and class cursors, without sending a right-down
game command (W1:2940–2945,2A24–2A37,330E–3335). Shift+F1 and Delete
also toggle. Escape cancels. Plain F1 asks WinHelp for its index
(W1:0DE6–0E8B). Hit testing admits window backgrounds in help mode
(W1:1478–1492). `DoEvent` clears the flag and routes the hit before
normal dispatch. `DoMenuEntry` instead consumes it with the menu ID
(W1:0BC2–0DE5,187C–1897,4FA6–4FBF).

**VERIFIED** context routing, hex IDs (W1:0BD6–0D3F, ordinary handlers
0D42–0DDE). Edit maps to 4, Map and Yard to 102. Info, Mode and Caste use
0500, 1200 and 1300. History and the two ribbons default to their window
IDs. History 1503–150D and selected ribbon objects pass specific IDs.
220E–220F subtract three. Configurable 2210–2217 and 230B–2312 index
the Map/Yard assignments and then the DWORD help table (W10:0012,0022,
W8:8AE6). 2218–221E and 2313–2319 share FD48. Unsupported classes can
consume the request without opening help. Ordinary help buttons use a
separate `DoWinHelp` masking the low byte (W1:5AAC–5AC9).

**VERIFIED.** W2:0688–0719 and 0000–00C8 build the path from the current
directory and filename pointer W8:8B3A → W10:012B, `simant.hlp`. In the
shipped `assets/SIMANT.HLP` (SHA-256
`0c4e04f1898dfe060806c1c8117e9e124c63e8fb5fff977b6162be8d4b915ad3`),
all 337 context records resolve to titles with matching embedded IDs.
Join the little-endian DWORD ID/offset pairs after the count at file
28C70 (`|CTXOMAP`) to the offset/string entries in `|TTLBTREE` at 2B262
(38-byte header, 2048-byte pages, leaves 0,1,3–9, eight-byte leaf header).

* **VERIFIED** Map and Yard both request the Map article. History can
  explain each side's population, food and health, surface supply and
  mortality counters (title entries 2F495,2BD13–2BE56). Edit has a
  single window context (2BE6B).
* **VERIFIED** The ribbons cover view changes, nest and spider shortcuts,
  trail and alarm markers, status, strategy, charts, assigned actions and
  bookmarks (2FAAC–2FEDD). Yellow command zero separately selects yellow
  ant, spider or new queen help (10100, 20100, 30100 at W1:880E–8846,
  8A2C–8A64, titles 2FF3C–300EF). Menu contexts include the four speed
  settings (2D2D6–2D317).

See the [cross-edition content inventory](../evidence/semantic/content/cross-edition.json).
**UNKNOWN.** The file's topic count does not establish that every
article is reachable by right-click.

## Reproduce the checks

```powershell
python -B evidence/semantic/windows/verify.py --negative-controls
python -B evidence/semantic/windows/verify.py --original --win16 D:/Prog/simantw_recon
```

The first command checks the DOS citations, coverage counts, cross-references,
draw examples and save arithmetic, then challenges those checks with altered
records in memory. `--original` decodes selected DOS instruction
intervals and reads the DOS stamp. `--win16` checks the other stamp, selected C
ranges against `src/recovery.json`, NE instructions against the original image,
the simulation counterparts and the ordered save table. Older citations that
use the source recorded on a disassembly card retain that card's proof level.
The [Mac verifier](../evidence/semantic/mac/verify.py) checks Mac citations.
These checks do not prove semantic equivalence of uncited paths or the
INFERRED judgments.
