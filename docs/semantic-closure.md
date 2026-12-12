# Semantic closure

Owner decision, 2026-12-04. The enhanced Windows UI is frozen and the SDL3 port is in
maintenance. This repository now prepares a later, separate modern reimplementation
(`simant_definitive`): its implementer should be able to work from our reconstructed
source, semantic contracts and behavioural tests without opening a disassembler, while
this repository keeps every historical byte-exact match.

Counts on this page are a dated baseline. The live numbers are generated on the
[status page](status.md) and in [progress](progress.md); nothing here is maintained by hand
beyond the baseline and the work queue.

## Simulation edge cases

Read `contracts.edge_cases` in the [semantic export](../tools/export.py). Each row
comes from its subject registry and gives the verdict, source anchors and portable
rule. Reachable rows include the original-image command and the boundary conditions
of the witness. Isolated updates and supplied clock samples establish what happens
at those inputs, without measuring their frequency in a complete playthrough.
Exclusions concern game-produced states, including built-in commands and game-written
saves. A direct function-vector call or an edited save can violate those bounds.

For migration, spider terrain, queen cheats and mode counts, `byte_windows` projects the exported
global declarations onto the full index domain. Look up a relative byte offset
`k` in the inclusive ranges and use `byte_index + k - first` in the named global.
Overlapping views are retained. A null name marks a gap in the declarations.

In particular, keep the patch seed word even when zero. A zero yard seed can stall
generation before the first playable frame. The fixed-index probability in the RNG
record assumes a uniform generator state. Actual clock and selection distributions
remain unknown.

## Current state (2026-12-05)

Live numbers are on the [status page](status.md); this table compares them with the baseline
below.

| Measure | Baseline (2026-12-04) | Now |
|---|---|---|
| Exact game functions | 1,638 of 1,644 | 1,638 of 1,644 (no regression) |
| Address-named functions / data | 68 / 186 | 22 / 7 |
| Aliases | 193 | 44 |
| Named constants (`include/*_ids.h`) | window, string, picture, event, audio, hardware ids | plus 322 ant, world, yard and game constants |
| Declaration views unified | - | 368 (390 incompatible views documented) |
| Functions with a purpose comment | few | all but 20 game functions (and the 90 runtime members) |
| Globals without a recorded meaning | 626 | 12 (every global has a size and owner; 7 type conflicts documented) |
| Behavioural classification | none | functions 1,734 reviewed (20 of them empty entries) / 0 unknown; data 975 / 3 |
| Storage in `src/unresolved/state` | 10 files, 150 objects | none (subsystem storage files) |
| Adjacency findings classified | 0 of 81 | 81 of 81 |
| Presentation effects | 3 known | 27 effect families classified, measured, specified as logical operations and compared on DOS, Win16 and Mac |
| Verification | raw DOS replays | semantic oracle with levels 1-6; original vs canonical DOS exact under the ideal clock; original vs SDL3 port exact under the portable scheduling profile |
| Checkpoint | save format only | exact long transfers into the original; every extent bound; machine-only state classified |
| SDL3 port | not building | builds; 10 native suites, 58 acceptance lanes (sound off 18, sound on 18, playback 22) and every source-pinned contract current |

## Baseline (2026-12-04, commit after `b251141`)

The README's "1,617 of 1,640 exact, 23 behaviour-reviewed" was stale. The generated pages
agree with each other and with the registries (`layout/manifest.json`, `src/program.json`,
`layout/symbols.json`):

**Historical binary debt** (matters for the byte-exact reconstruction, rarely for a
reimplementation):

| Measure | Value |
|---|---|
| Game functions exact | 1,638 of 1,644: 1,271 C (250,181 bytes) and 367 assembly (50,441 bytes) |
| Not exact | 6 functions, 2,421 bytes, all `BEHAVIOR_EXACT_CONFIRMED` (`DoCalcTile`, `DrawBalloons`, `DrawMapCursor`, `ui_prompt_save_discard_cancel`, `f_23E6_0000`, `snd_song_read_be16`); 5 code modules not yet whole TUs |
| Exact only with steering | 12 functions, 6,715 bytes |
| Relocation order pending | 2 functions (`DrawCurBalloons`, `DrawEditGraphs`) |
| Layout / link | not reproduced; RTLink/Plus not in hand; 30 unattributed bytes accepted as layout debt |
| Runtime | 90 MSC 6.00 library members (12,339 code bytes) linked from the pinned libraries |

**Semantic debt** (what makes a reimplementation hard):

| Measure | Value |
|---|---|
| Opaque function names | 69 (67 C, 1 assembly, 1 non-exact). Mostly small: debug stubs, font setup entries, dialog helpers, sound and resource helpers. Simulation entry points are named. |
| Opaque data names | 186 of 978 primary data symbols |
| Address-spelled references in source | 695 code references to 187 identifiers, 117 of which are aliases of already named functions (e.g. `surface_ants.c` calls `f_0AD9_03D3` = `DoAntLions`); 1,791 data references |
| Aliases | 193 in `src/program.json` (121 code, 72 data; 33 of the data aliases are representation views) |
| Storage without a proven owner | 73 units, 411 objects, 16,330 bytes; 10 `src/unresolved/state/remaining_*` style files |
| Uninitialised far data sizes unverified | 14,928 of 19,408 bytes |
| Exact bytes with no known meaning | 6,273 |
| Adjacency / residue findings | 81 in [data-adjacency.md](data-adjacency.md), 13 of them simulation (G01-G13), none classified by semantic effect yet |
| Identifier headers | window, picture, string, event, audio and hardware ids exist in `include/`; there is no header for castes, ant modes/tasks, tile and life values, directions, game modes or tools |
| Numeric literals other than 0/1 in function bodies | about 6,600 in `src/simulation`, 2,800 in `src/ui` (an indicator of where named constants are missing, not a debt count) |
| Execution model, RNG consumers, presentation side effects | known instances (`DrawSpider`, `DrawPalps`, `DrawCurBalloons`) but no complete inventory |
| Function classification by behaviour | none |
| Semantic oracle | the differential and replay tools compare DOS memory and raw input; no semantic snapshot or command interface yet |

## Scope of presentation findings (owner, 2026-12-04)

This repository investigates, measures and documents; it does not decide how the future
implementation handles any historical behaviour, and no work here waits for such a
decision. The canonical reconstruction keeps the original behaviour exactly.

For each simulation effect of presentation code we establish the exact behaviour, its
dependencies (redraw cadence, window visibility, camera, logical window state, clocks), its
consequences, and the available alternatives, and we separate two kinds:

* **Stream effects**: drawing code consumes values from a simulation random stream and so
  shifts the sequence later simulation draws see, without changing any rule.
* **Rule effects**: view or window state changes a simulation rule, an event probability, a
  timing or a state transition (for example the cat's yard roll that only runs while the
  yard view is up).

Rule effects are compared with the Windows and Macintosh versions to tell intended game
mechanics from consequences of the original architecture; Windows retaining a behaviour is
weak evidence on its own, since it shares the DOS source. The guiding principle is to
preserve the game's logic, not the machine, without giving up reproducibility, determinism
or comparability where they can be kept naturally (owner clarification, 2026-12-04):

* **Original algorithms stay exact.** Both random generators are portable (16-bit S LFSR,
  feedback 0x1BF5; 32-bit R LCG, multiplier 214013, increment 2531011); replacing them would
  change correlations, periods and modulo distributions.
* **Logical updates are separated from drawing.** A presentation-coupled function is split
  into pixel drawing, logical presentation updates, animation state transitions, RNG
  consumption, gameplay effects and its scheduling/admission conditions; the meaningful
  operations can be expressed as explicit deterministic state updates with a passive
  renderer, without VGA, clipping or the window manager.
* **Clocks are separated:** physical host time, historical machine time, simulation time,
  logical presentation time and screen refresh. A renderer's frame rate must not change
  results, while the original logical schedule stays reproducible for verification through
  a portable reference scheduling profile (not another emulator).
* **Verification levels, strongest first and complementary:** (1) exact algorithm
  comparison from identical state with the original RNGs; (2) exact subsystem comparison
  including mutations, ordering and RNG consumption; (3) exact scenario comparison under
  equivalent logical scheduling and commands; (4) conditional differential comparison with
  controlled random inputs where schedules differ; (5) statistical equivalence only where
  trajectories genuinely cannot match; (6) gameplay invariants and integration tests.
  Independently executing recovered scheduling rules and supplying controlled external
  inputs are valid techniques; replaying the original's decisions or outputs is never
  presented as independent equivalence.
* **View-dependent rules are rules.** The cat's yard-view gate changes a decision; it is
  investigated as a possible logical game condition, never silently removed.
* **Reproducible checkpoints** (RNG states, timers, phase counters, pending logical
  operations) are documented separately from the historical save format.

## Work queue

Ordered by how much uncertainty each removes for the reimplementation. Each line is
one subsystem family with one owner; canonical changes are prepared as `rename.py`
batches or `promote.py` drafts and published on `main` by the supervising session.

1. **Execution model.** Startup, new game per mode, main loop order and frequencies,
   speed and pause, command processing, victory and defeat, save/load transitions,
   every RNG implementation and consumer, and every simulation effect of presentation
   code (redraw rate, visibility, camera, window state).
2. **Ant data model.** Ant lists and packed attributes, castes, modes and tasks, player
   ant, colony population and allocation, queen, eggs, reproduction, swarm; named
   constants and state machines in source.
3. **World data model.** Terrain, life and pheromone maps, tile values, directions,
   nests, yard and strategic simulation, spider and other creatures.
4. **Alias resolution.** Replace address-spelled references to named symbols with their
   names and retire the aliases that only existed for those spellings.
5. **Opaque names.** The 69 functions and 186 data objects, with Windows correspondence
   where it holds on the DOS code.
6. **Storage ownership.** Logical owners for the 73 storage units and the
   `src/unresolved/state` files; sizes of uninitialised far data.
7. **Adjacency semantics.** Classify every [data-adjacency.md](data-adjacency.md) finding
   (essential behaviour, serialization, presentation, historical artifact, original
   bug, unresolved, irrelevant), G-series first, with whether ordinary play reaches it.
8. **Program classification.** A machine-readable category and reimplementation
   disposition for every function, derived from behaviour and the call graph.
9. **Semantic oracle.** Semantic snapshots (state by subsystem, RNG stream, ticks,
   events) and semantic commands with adapters to the original executable, first
   divergence reporting, without weakening the historical acceptance tests.
10. **Historical gaps.** The six non-exact functions, steering constructs and partial
    TUs, simulation first.

Results and dated progress are recorded below as each family lands.

## Progress

### Program classification (2026-12-04)

`python tools/semantic.py` derives a category and reimplementation disposition for all
1,734 functions and 978 primary data objects from the registries, the canonical source and
the bound DOS fixups, and writes `build/current/semantic/program.json` (12,854 call,
address, read, write and save-record edges) and `category-boundaries.json` (408
cross-category groups). The only hand-written input is
[classification-overrides.json](../evidence/semantic/classification-overrides.json),
one reasoned entry per override; the generator fails on any unclassified object.
`tests/test_semantic_classification.py` checks coverage and the DOS-backed observations.
Open: 56 functions and 48 data objects are `unknown`, each with a stated route to
resolution; module-seeded categories are provisional until reviewed; indirect callbacks
and runtime path conditions are not yet in the graph. Notable boundary result: yard
drawing (`DrawRain`, `DrawSwarm`, `Draw_SimYard`, `DrawSimKid`) consumes the simulation
RNG and writes saved state, in addition to the known `DrawSpider`, `DrawPalps` and
`DrawCurBalloons`.

### Adjacency findings classified (2026-12-04)

[classification.json](../evidence/semantic/adjacency/classification.json) assigns every
finding in [data-adjacency.md](data-adjacency.md) one primary category with its
ordinary-play reach, semantic effect and reimplementation need; `original_bug` rows carry
an owner recommendation and its trade-off. `python evidence/semantic/adjacency/verify.py`
checks coverage and citations (not the judgments). Result: 10 essential behaviour, 2
serialization, 1 presentation, 8 historical artifacts, 18 original bugs (most only on
constructed overflow or error paths), 24 irrelevant, 18 unresolved. Essential: G06
(startup consumes AX=0 to seed both RNGs), G07 (a yellow-ant wrapper returns its last
callee's direction). Serialization: save records 28 (192 bytes over two arrays) and 100
(12 bytes over five option owners). Open: G03/G11 lack the DOS monochrome resource
domain, G04 and G10 lack nominal traces, E01-E04 lack observer evidence. The proposed
source comments are queued for publication with the data-model drafts.

### Execution model (2026-12-04)

[execution-model.md](execution-model.md) specifies startup, session creation per game type,
the outer loop and input order, the simulation step and its phase counters, speeds,
pause, timers, save/load transitions and RNG, citing three registries in
`evidence/semantic/execution-model/`: `schedule.json`, `rng.json` (every generator and all
450 source call sites, reconciled with the 430 original call instructions) and
`presentation-effects.json`. `verify.py --oracle` checks every cited anchor and the call
census against the original; `tests/test_semantic_evidence.py` runs it in the gate, so a
source change that moves a cited line must refresh the registry. Findings beyond the
known draw-time RNG consumers: the cat's yard simulation is gated on the yard view
(confirmed by a bounded DOS probe), the outer loop does no catch-up of missed steps, and
`GetRRandSeed` reads physical 0x46C0, not the BIOS tick at 0x046C (the source comment and
its provenance need correcting). The `main.yard-stamp` edge record gives the startup
stack supplier for the reference environment and the effect on saved ColonyUpdateFlag. How a
future implementation treats redraw-dependent effects is not decided here (see "Scope of
presentation findings").

### Ant data model registries (2026-12-04)

`evidence/semantic/ant-model/` holds `fields.json` (232 records over 143 globals, packed
fields and enum values: meaning, units, ranges, sentinels, lifetime, SaveRec membership,
readers and writers) and `state-machines.json` (13 machines, 69 reviewed transitions);
`verify.py --original` checks 855 citation anchors and seven original-instruction facts.
Key facts: ant attribute byte `T` is direction/egg age (bits 0-2), caste (3-6) and
colony (7); `S` is overloaded (scent, preselected fight winner, egg phase); list counts
are exclusive slot bounds over tombstoned lists, not populations (storage 1001/501,
saved 1000/500). The 45 proposed constants (`include/ant_ids.h`) and module drafts await
the joint data-model publication. Open: the complete cross-module mode transition graph,
pointer-alias closure, producers of castes 10, 11, 15 and mode 18.

### Storage ownership (2026-12-04)

The ten `src/unresolved/state/` files are gone. Their 150 objects now live in subsystem
storage files (twelve new units, 85 in total; logical ownership only, no historical file
claimed), with all 411 storage contracts and 16,330 bytes unchanged.
[storage.json](../evidence/canonical/storage.json) records each object's meaning, DOS
type and count, direct readers and writers, and a size verdict; original capacities stay
unproven for 14,928 bytes of uninitialised far data
([review](../evidence/canonical/storage-ownership-review.md)). World and yard registries
are in `evidence/semantic/world-model/` (213 records, 14 transition contracts, 3,411
original-function checks in `oracle_checks.py`) and `evidence/semantic/yard-model/`
(476 records, 19 state machines). `tools/citations.py` re-points registry citations after
source moves and renames and refuses to guess between files.

### Semantic oracle, phase 1 (2026-12-04)

[oracle/](../oracle/README.md) defines a layout-independent
[snapshot schema](../oracle/schema/snapshot-v1.json) (ants decoded per list slot, maps by
plane with index order, colonies, player, creatures, yard, history, options, clocks, both
RNG states) and a [command schema](../oracle/schema/commands-v1.json) with adapters to the
original's input script. `python -m oracle` captures a snapshot at the end of every
`DoAntSim` step of an original or canonical DOS replay (DOSBox-X observer, no patched game
files), decodes SaveRec save files and memory dumps, and reports the first differing step,
subsystem, field and values. On `new-game-save` the original raw replay, the original
semantic-command replay and the canonical DOS build agree at all 78 steps and write
byte-identical saves. `tests/test_semantic_oracle.py` covers decoders and comparator
offline (12 checks); `SIMANT_ORACLE_E2E=1` adds the live replay. Open (phase 2): command
admission at named game events (pause, load, redraws), a native SDL3 lane, a directed
scenario that forces draw-time RNG consumers, smaller captures for long runs. Save files
lack Life grids, live RNG state and outer-loop clocks; memory captures supply them.

### First integration: constants, model drafts, names (2026-12-04)

Published through `promote.py` and `rename.py`, every exact function kept:
`include/ant_ids.h` (46), `include/world_ids.h` (43) and `include/yard_ids.h` (104)
descriptive constants with evidence comments, replacing literals in 40 ant, world and yard
modules (token streams proven equal after macro expansion); the eleven adjacency comments
and the `GetRRandSeed` correction (it reads physical 0x46C0, not the BIOS tick); 202
descriptive names for opaque functions and data plus `sine_quadrant_resource` and
`AdviceFeedbackEnabled`. Opaque identifiers fell from 68 functions and 186 data objects to
22 and 32; each remaining one is recorded with what would decide it
(`build/workers/names/unchanged.json` in the working tree that produced it, summarised on
the status page). Registry citations were carried over by token proof, never by guessing;
`tests/test_semantic_constants.py` checks that the verifiers still reject changed
literals.

### Alias cleanup (2026-12-04)

Callers now spell named functions and data by their names: 152 aliases retired through
`rename.py` (193 -> 44, all re-proven exact), address-spelled references in `src/` and
`include/` down from 695 to 26 (code) and from 1,791 to 944 (data, mostly the 32 still
opaque objects and representation views). The remaining aliases are representation views
(DOS far-pointer array elements, a far-pointer segment half, byte storage read as words,
an ASM queue descriptor, signed rectangle fields) and two address-to-address storage
aliases whose owner is unproven. `tools/citations.py --map BATCH` follows alias
retirements, which remove the alias instead of recording history.

### DOS versus Windows (2026-12-04)

[dos-windows.md](dos-windows.md) compares the shipped DOS and Win16 builds for a
reimplementer, backed by 93 records in
[differences.json](../evidence/semantic/windows/differences.json) (`verify.py`, with
`--win16 PATH` also checking the Win16 citations; gated). The simulation step, scent and
feeding phases, strategy, combat, world and yard generation, both RNG algorithms and all
307 save records (48,386 bytes) agree. Win16 keeps every presentation coupling DOS has:
the cat's yard-view gate and the RNG draws in `DrawSpider`, `DrawPalps`,
`DrawCurBalloons`, `DrawRain` and `DrawSwarm`, and draw-time expiry of the human speech
flag. What differs is the host schedule (timer callbacks with credited catch-up instead of
a polling outer loop, different speed credits, a different redraw cadence and clock
source) and the tutorial (Win16 skips DOS lesson 43). `tools/citations.py` now leaves
citations into other checkouts alone.

### Player-facing constants and game model (2026-12-04)

`include/game_ids.h` adds 129 descriptive constants (tools, edit/map/yard modes, map
planes, speeds, option and experiment selectors, menu, prompt and dialog results, balloon
kinds, save/load results), used in 23 modules re-proven exact; existing ids are reused.
`evidence/semantic/game-model/` records 36 value domains (producers, consumers, every
value) and 14 transition contracts, verified against the original with `--original`.
Behaviours worth knowing: entering one special tool from the other overwrites the saved
pause state; a paused game with a walking player runs the whole simulation step;
`SetMapPlane(0)` leaves `OldMapPlane` zero; a failed load can leave a partly reset state;
save accepts short writes. The Windows comparison registry was carried across the
constants by macro-expanded line equality (`build/workers/integrate-3/rebase_windows.py`).

### Ant mode graph and relocation order (2026-12-04)

[ant-modes.md](ant-modes.md) summarises the global ant transition graph now recorded in
`evidence/semantic/ant-model/state-machines.json`: 20 modes, 16 castes, 362 state write
sites and 429 transfer calls, with rooted call paths for 102 of 105 writer functions; the
verifier scans the source for every mode and packed-caste assignment, pointer escape and
list copy. A bounded DOS probe reproduces castes 10, 11 and 15: a nest exit stores scent
strength in an egg carrier's `S` byte, life exchange copies it into the player's carried
egg, and dropping the egg writes it back as caste bits; whether ordinary play reaches this
is open, as are a producer for mode 18 and static entry paths for `ForceModeA`,
`ForceModeB` and `LeaveNestB`. Writer-body pins now expand named constants, so naming a
literal does not count as a logic change. The relocation order of `DrawEditGraphs` and
`DrawCurBalloons` is proven (statement grouping, with positive and negative controls in
`evidence/codegen/edit_view_record_controls.py`), closing item 5's pending functions.
`tools/citations.py --since REV` carries citations across literal-to-constant respellings.

### Last opaque names (2026-12-04)

24 more descriptive data names (opaque data 32 -> 9), established from original code, bounded
original execution with memory watches and address-checked representation views; 22
functions and 9 data objects stay address-named, each with the specific missing evidence
recorded (`build/workers/names-2/RESULT.md` in the working tree that produced it). Example:
`red_yard_population_tail` is bytes 32-191 of the 192-byte red yard population view; its
477 runtime reads come from `SimColonies`. `tools/modules.py` now writes the manifest with LF
on Windows. Registry function pins are carried across identifier renames only after token
equality is shown (`build/workers/integrate-3/repin_renames.py`).

### Semantic oracle, phase 2 (2026-12-04)

Commands are now admitted at named game events (a simulation step, pause and resume, a
completed load, a window change) and each capture records both the admission step and the
DOS dispatch step (`oracle/schema/admission-v2.json`). Directed scenarios measure the
presentation couplings on the original and the canonical DOS build, which agree: with the
yard view open one scenario drew 896 rain and 84 swarm values from S and made 30 view-gated
cat rolls; spider palps and balloons change S only when visible. Long runs keep a full frame
every few hundred steps and only the simulation spans in between (89.8% smaller, every
checkpoint projection identical to the full-memory decode; 3,200 steps per lane). Ordinary
play did not reach castes 10, 11 and 15 within 3,200 steps (no eligible surface carrier
appeared). Original and canonical runs that start diverging do so first in wall-clock
fields: the BIOS and software tick counts, then tick-based deadlines (`CatDelay`, dog bark),
and only then S. The game's simulation reads real time (tick-based deadlines); the next oracle step binds both
lanes to the existing ideal clock to confirm that this explains every difference.

### Declaration and type consistency (2026-12-04)

`tools/declarations.py` generates a census of every C declaration and definition (7,179),
record definition and MASM declaration, and `tools/declaration_conflicts.py` classifies every
symbol whose declarations disagree (`evidence/semantic/declarations/`). 368 formerly
incompatible views were unified in 75 modules (signed tables following their DOS consumers,
typed word and grid storage, prototype repairs, shared point/event/bitmap/channel/song
records), each module's complete object contribution unchanged. Twelve modules were left
alone because the unified spelling changes their import or COMDEF order. Remaining: 390
incompatible views (221 array/pointer/record representation, 137 call/return conventions,
16 record layouts, 15 scalar width or sign, 1 segment distance) and 242 deliberate SaveRec
address-only declarations; none was forced together by inventing a capacity or owner.

#### Behaviour of the incompatible views

[The review](../evidence/semantic/declarations/behaviour.json) uses the physical declaration
IDs from the census. It retains every class c view of a symbol if any user or the callee
has a disposition other than `replace_modern` or `omit`. This includes address uses and
SaveRec transfers. Counts are declarations, so one symbol can contribute several rows.

| Verdict | Object views | Call views | Total |
|---|---:|---:|---:|
| `no_behaviour` | 208 | 118 | 326 |
| `behaviour` | 19 | 2 | 21 |
| `unresolved` | 2 | 0 | 2 |
| Reviewed | 229 | 120 | 349 |
| Skipped | 24 | 17 | 41 |

`python tools/declarations.py --verify-behaviour` rebuilds the scope, checks the source,
save and instruction citations and runs 13 original-image cases. Each behaviour verdict
requires an executed instruction in a cited consumer of that declaration. The cases
isolate substeps with callbacks. For example, a menu toggle changes both the spider's
draw count and the egg balloon gate. A negative swarm displacement survives saving as
an unsigned byte and must be sign-extended when drawing.

The export joins file definitions missing from the symbol table to the declaration
census and placed module contributions. Regenerate offsets and sizes with
`python tools/declaration_extents.py --write`. A private ID is `source::name`, with
the C spelling in `name`. The additional views carry `initial_bytes` before loader
relocation or after CRT zero fill. All globals have a `portable_state_class`. The
live checkpoint census and its historical omission experiments retain their scope.

`globals.json` keeps the declared `type` and adds `logical_type` for 108 reviewed objects
(null elsewhere). This is an element or packed storage unit. Consult the review before
choosing bounds or converting fields. `YMapPopR` uses 192 bytes across two objects and
`OptionStates` addresses six shared words. At surface capacity, `ExitHole` can write
unsaved slot 1000. The inclusive rebuild reads it on load. The list case generates
this state with game commands and demonstrates different `LifeA` values from identical
saved list prefixes. The two open views concern `GameTime`.
The original score dialog stores different results under signed and unsigned time
interpretations at bit 31. The case constructs that boundary. Whether a game can
complete that many steps remains open.

### Presentation effects and file formats (2026-12-04)

[presentation-effects.md](presentation-effects.md) records 27 simulation effects of
presentation code, each classified as a stream effect (shifts S or R), a rule effect
(changes a transition, timing, probability or saved value) or both, with its dependencies,
a measured consequence from original DOS captures, a DOS/Win16/Macintosh comparison with a
reasoned intent verdict, and the alternatives open to a future implementation (none is
chosen here). Examples: the spider palps and rain are stream effects; the cat's yard-gated
meow (5 early returns in 174 gated walking rolls with the yard open, none closed) has the
same gate in DOS, Win16 and Mac, so its intent stays undetermined; the score dialog writes the
saved `OverallScore` (0 to 27,578 when opened); the Mac draws 30 raindrops where DOS and
Win16 draw 14. `evidence/semantic/presentation/verify.py` (gated) checks that every RNG and
saved-state edge reachable from presentation code in the program graph is covered.
[formats.md](formats.md) specifies the save stream, the three resource databases, every
populated resource kind, the fonts and `SIMANT.CFG`; `tools/formats.py` is an independent
decoder written from it, and `tests/test_formats.py` decodes all 840 records and checks them
byte for byte against the canonical decoders.

### Verification methods and classification review (2026-12-04)

`oracle/` gains the three verification methods the owner prefers for an independent
implementation, each validated here: **ideal clock** binding, under which the original and
the canonical DOS build agree on every phase 2 scenario including a 3,200-step run (so all
earlier divergence was wall-clock timing, not reconstruction); **conditional differential
tests** (`oracle/conditional.py`): a decision function run from a semantic state with
controlled random draws supplied by role, range and order, 27 cases over six decisions
matching between original machine code and canonical source; **statistical equivalence**
(`oracle/statistics.py`, reference cohorts in `evidence/semantic/verification/`): the
canonical build passes all three 12-seed cohorts and a perturbed food stock fails all three;
**gameplay invariants** (`oracle/invariants.py`), which the original passes for save/load
while its cached caste counts lag the live lists between censuses (a finding, not a failure).
The behavioural classification is now reviewed for every function except 20 unknowns and
covers 529 callback edges; `docs/status.md` reports unknown, provisional and reviewed counts.

### SDL3 port restored as a reference (2026-12-04)

The port builds again from the current canonical source with no source change: pins
refreshed (`python portable/refresh_pins.py --check`), adapters updated for the storage
moves, renames and constant headers. Its database, RNG, simulation, VGA, save/load,
edge-scroll, audio, input-IRQ, desktop and virtual-clock suites pass. `.gitattributes` now
pins the line endings of the recorded scenario files so a fresh checkout reproduces their
recorded identities. Open: the three acceptance lanes and enhanced invariance stop before a
gameplay verdict because their immutable references predate the current inventory (1,032
retained observation views versus 1,013 now); a faithful address/extent migration is in
progress. Enhanced mode remains frozen.

### Presentation effects measured as rates (2026-12-04)

[presentation-effects.md](presentation-effects.md) now gives rates with 95% intervals from
paired original-DOS cohorts at all four speeds, yard view open and closed. Clock-driven rules
scale with speed, not simulation steps: cat spawn checks fall from 46.9 to 2.5 per 1,000 steps
between Slow and Ultra; dog bark requests exist only with the yard open (0.022/s at Slow to
0.329/s at Ultra). The view-gated cat meow took 102 early returns in 6,249 gated rolls, and
its per-step effect on cat outcomes was not distinguishable from zero. Directed probes show the
fight animation can leave a changed terrain tile and the insanity animation can excavate and
erase another occupant's Life byte. Scripted DOS combat, nest and founding replays now
measure entry and retained-write rates across 24 seeded runs. Their rates apply to those
prepared encounters. The Mac ribbon audit identifies a replacement-post deadline and
explicit clearing, with no automatic expiry in the resolved paths.

### Semantic export and port acceptance (2026-12-04)

`python tools/export.py` writes a derived semantic export (`build/current/semantic/export/`,
schema `evidence/semantic/export-schema.json`, tested by `tests/test_semantic_export.py`): ten
topics covering all 1,734 functions, 978 globals and 13,384 graph edges from 265 hashed
inputs. Facts the registries do not hold are listed as missing rather than filled in (2,898,
for example 691 functions without a recorded name kind and 331 without a signature), which is
now the closure worklist. The README has a short reading path for a reimplementer. The port's
acceptance references were migrated by original address and extent with all 40 references
unchanged (`portable/tests/acceptance/reference_migration.py`, 16 controls): sound off 18/18
and sound on 18/18 pass with no new gameplay divergence; the playback lane and the full
upper-layer gate wait for Windows to permit the private-desktop audit again.

### Reference scheduling profile (2026-12-04)

[scheduling.md](scheduling.md) classifies every clock the game reads (physical host time,
historical machine time, simulation time, logical presentation time, screen refresh) with what
game logic can observe of each, and states the original outer loop as a portable profile
(`evidence/semantic/scheduling/profile.json`): step admission per speed and pause, redraw
admission per speed and phase, presentation-update boundaries, command admission and logical
clock inputs. The SDL3 port running those rules on its virtual clock, without emulating
machine time, matched the original DOS executable on all 3,200 Quick Game snapshots at all four
speeds (sound mode 0, the same 38 timed inputs): an exact level-3 scenario comparison with both
lanes executing the scheduling rules independently. Removing the logical video-write boundary
changes the cat deadline at step 1 and S at step 86, so that boundary is part of the observable
schedule; physical refresh is not. Win16 keeps each step's internal order but admits steps and
redraws on a different timer. The oracle now labels every comparison with its verification
level and input provenance (`oracle/verification.py`). The directed comparisons also cover
pause with a walking player, clock wraparound and sound-on scheduling without an audio
device. One Full Game replay matches all 196 snapshots with simultaneous open Yard and
surface spider compositing at steps 164–196.

### Checkpoint state, first pass (2026-12-04)

`oracle/checkpoint.py` and `oracle/schema/checkpoint-v1.json` define a live checkpoint
separate from the save format (`docs/formats.md`, new section): all 307 SaveRec ranges plus
the live Life grids, both RNG states, other global views and main's scheduling locals (the
redraw/input deadline and the never-initialised yard redraw stamp, whose observed bytes are
kept). Restoring the candidate into an independent original run at step 16 made steps 17-64
match the uninterrupted run exactly; every one of the 650 non-SaveRec views has an omission
result (omitting surface Life or S diverges at step 17). The candidate is explicitly
**incomplete**: a Full Game transfer stalled at step 135 with the clip workspace and the
allocator free-list cursor already differing, so heap, pending input and clock state still
need closure.

### Logical operations behind presentation code (2026-12-04)

`evidence/semantic/logical-ops/operations.json` decomposes all 27 presentation-coupled effect
families into pixel drawing, logical presentation updates, animation transitions, RNG
consumption, gameplay effects and admission conditions, and states each meaningful part as an
explicit operation (inputs, admission condition, exact RNG calls in order and range, state
changes) that a passive renderer does not need. `verify.py` (run by
`tests/test_logical_operations.py`) evaluates the specifications independently and matches 256
directed DOS cases and 608 original RNG calls with no failure (verification levels 1 and 2).
The cat's gate is a logical game condition: `MapMode == 0 && YardMode < 2` reads two saved
words selecting the graphical yard or the cutaway house, and applies even when the Yard window
is closed; a zero meow roll skips both the sit and chase checks, and Win16 and Macintosh keep
that early return. Direct Mac instruction comparisons bind the body-exchange and
spider-target exits, red-queen placement and count writes in founding mode, and both
Experimental tool sound draws. A permitted Full Game transfer can carry active rain
into the Mac house water phase. Player reach of the red-queen placement branch
remains open.

### Meaning comments on globals (2026-12-04)

418 global definitions gained or expanded a short evidence comment (meaning, units, range,
sentinels, lifetime, readers and writers), every module re-proven exact; 151 existing comments
were kept and 57 globals stay uncommented, each listed with the evidence it lacks
(`build/workers/global-meaning/RESULT.md` in the working tree that produced it). Registry
citations were carried across the inserted comment lines; `tools/citations.py` now also
re-points hash-pinned line ranges.

### DOS, Win16 and Macintosh rules (2026-12-04)

[mac-comparison.md](mac-comparison.md) compares the game rules on all three platforms in 163
records (`evidence/semantic/mac/differences.json`, verified against 187 DOS citations, 668
Win16 and 1,848 Mac instructions): 120 identical within scope, 9 different in algorithm, 3 in
constants, 31 open. All mode slots have mapped handlers on each side. The Mac shares the S
LFSR but takes R from Toolbox `Random`, draws the first rain roll from S, scatters yard
features over wider coordinate ranges (S(127)/S(63) against DOS S(125)/S(61)), schedules the
bird retry on TickCount+180 rather than outer passes, and lacks the yard-terrain guard in
`DoWater`. Its 49,152-byte save stores both live RNG states, so the original platform treated
live RNG state as part of a saved game. Open: full movement and creature paths, the rest of
the Mac save block, whether the wider Mac scatter can write out of range in ordinary
generation.

### Checkpoint transfers closed; export gaps (2026-12-04)

Four long original-to-original checkpoint transfers now continue exactly to the end of their
scenarios (3,191 following steps: Quick Game through an Ultra transition, Full Game with planes
and balloons, the yard open with a pending key release, the yard at a different clock phase).
The step-135 stall was heap corruption from an inconsistent allocator transfer, not timing. An
exact transfer into the original also needs the relocatable-memory arena, private animation
IDs, the emulator's timer and interrupt-controller state and private sound/MIDI state; the
checkpoint classifies these as historical machine state that a portable implementation with
its own memory management would not need. The schema still forbids a general resumption claim
(four unresolved classifications, 48 unbound extents). The export now derives every function's
source location and signature, records the name kind of all 691 previously unannotated
functions, and reads meanings from definition comments: missing global meanings fell from 626
to 56. Function purposes are the next gap (1,350 functions without a leading comment).

### Scheduling cases closed (2026-12-05)

Ten more independent level-3 cases match the original exactly under the portable profile
(4,598 snapshots): pause with a walking player, the private 32-bit input count and signed
deadline boundaries, a save loaded into a fresh process, device-free Sound Mode 6 (also 160
samples of the old-INT08 chaining countdown and four MIDI timing fields), the Full Game views
in sequence, logical video-write boundaries issued without a framebuffer, and BIOS midnight
in both sound modes. The port's omitted sound-off BIOS day modulus is repaired in the platform
clock: both lanes now read tick 1 at step 91, with all 160 midnight-byte samples also equal in
each mode. Countdown and replay admission use elapsed delivered ticks independently of the
wrapping BDA value. Open: the yard and the spider visible at the same time.

### Purpose comments on functions (2026-12-05)

Every game function whose purpose the evidence establishes now has a leading comment in the
canonical source (what it decides or changes in game terms, the RNG it draws, the state it
writes, any presentation coupling): 261 in `src/ui` and `src/startup`, 319 in
`src/simulation` (all 374 simulation functions are now commented), 660 in the platform,
window, graphics, memory, resource and sound code, plus expansions; every module re-proven
exact. The export's missing-purpose count fell from 1,350 to 110: the 90 runtime-library
members and 20 game functions whose purpose is not established, each listed in the workers'
results. `tools/citations.py --since` now transports citations through a line diff (exact for
inserted lines, so repeated anchors cannot land on the wrong occurrence) and matches
hash-pinned ranges by their code lines; an audit found all 6,745 function-attributed
citations inside their functions. The SDL3 port's clock now wraps the BIOS tick count at
midnight, closing the last scheduling difference found so far.

### Data classification reviewed (2026-12-05)

Every data object now has a reviewed behavioural category except three unknowns: the 482
provisional objects were checked against their consumers, definition comments and the
registries (383 confirmed, 99 reclassified, 11 related reviews corrected for consistency).
The largest shift is data recognised as presentation state with simulation effects (9 to 41
objects, mostly from pure presentation, which fell from 226 to 156). Functions: 1,714 reviewed,
20 unknown.

### Macintosh comparison closed; historical gaps parked (2026-12-05)

All 31 open Mac comparisons are closed: 149 rules identical across DOS, Win16 and Macintosh,
11 differ in algorithm and 3 in constants (`docs/mac-comparison.md`). Static seed witnesses
show the Mac's wider yard-feature scatter (S(127)/S(63)) writes across a surface row into the
black nest and can read a byte past the surface map, which the DOS ranges (S(125)/S(61))
avoid, so the DOS constants look like a bounds fix rather than an arbitrary change. The Mac
save also stores a display toggle, and eight of its load copies overwrite a staging buffer
instead of restoring the saved values. A second attempt at the twelve steering constructs and
six non-exact functions against the reworked source (19 variants) produced no exact
improvement; they remain recorded historical debt with the reasons in each case.

### Empty entries; playback lane restored (2026-12-05)

The last 20 functions with an `unknown` category have empty DOS bodies and no caller or
registered address use. Their behaviour is therefore fully known (none), so they now have a
reviewed category of their own, `empty_entry`, with reimplementation disposition `omit`
(`tools/semantic.py`). Their original roles are still unknown: they keep address names, and
their purpose stays listed as missing in the export. The SDL3 port's playback lane runs again
and passes 22/22 within the 1 ns timestamp bound, with references unchanged. The historical
canonical build its references pin was recovered byte-exact and archived under
`build/reference/provenance/`, and new captures are archived automatically
(`portable/tests/acceptance/reference_provenance.py`, controls in `test_playback_provenance.py`).

### Presentation effects in ordinary play (2026-12-05)

All 27 effect families were measured in ordinary play on the original executable: 36 runs,
six scripted play policies, sound off and on, 55,452 steps, no prepared encounters
(`evidence/semantic/presentation/incidence-results.json`, summary in
`docs/presentation-effects.md`). The largest stream effects are the human text and audio
draws (1.2% of all S draws), yard rain (0.6%) and the cat's view-gated roll (0.2%). No R draw
comes from a presentation site. The fight and insanity animations never fired, and two natural
births changed Life. Tutorial, score, house and victory paths and free human play were not
exercised.

### Last globals without a meaning (2026-12-05)

The 12 globals without a recorded meaning now each have a recorded consumer analysis against
the DOS code, Win16 and the Mac evidence (`evidence/semantic/unknowns/findings.json`, checked
by its verifier). It reuses a static census of every reachable DOS instruction (122,945
decoded) and bounds every indexed access near these objects. None has a gameplay reader in
ordinary valid state. `ShowPercentCaste`, `casteButtonState`, `modeButtonState` and part of
`HistGraphColors` are read only by the save routine. Their values persist but nothing uses
them. `EditMsgDelay`, `g_1CE8`, `g_5FF8` and `g_7572` are written only. The ant-action gate
`fd_3D57_0798` has no ordinary producer. An arithmetic alias from an unchecked experiment-menu index was initially
reported as a conditional producer. The later gated `game-model/experiment.py`
whole-function controls and coupled-state audit supersede that reading: initial
`openSub=-1` fails the signed comparison, and opening a submenu first bounds later
`cur` assignments away from the gate. There is no established feasible menu producer. With the gate
nonzero, `AddSomeAnts` fills to 1,000, and `DoLifeExchange` skips its caste checks.
`g_5752` and `g_575A` are slots 40 and 44 of the window z-order array. Window walks reach
them only when the end marker is missing, which the reviewed writers never allow.
`fd_3D57_049E` has no access at all. Its stale `layout/symbols.json` grounding described `modeLevels` in another
segment and is corrected. No descriptive name was
justified, so all keep their recovered or address names.

### Matching lane: one more exact function, one steering removed (2026-12-07)

Five Opus agents took the 18 historical matching blockers in subsystem groups (Fable 5.2 was
unavailable because of API overload). `snd_song_read_be16` is now exact with natural C: a
based-pointer parameter stepped between the two reads (new rule FWD-1), so 1,639 of 1,644
game functions are exact. `snd_stop_assigned_voices` is unsteered: its always-true `>= 0`
test reads as the assigned-instrument check against the 0xFF sentinel in an unsigned byte
(the sentinel reading is marked as a hypothesis). `FindIndex` and `edit_redraw_changed_tile`
keep a narrower steering construct (`FindIndex` now uses an ordinary forward goto, explained
by the new rule GOTO-1; the redraw point is now a full point). `snd_probe_mpu_reset` lost its
cast but stays steered. The other targets have sharper diagnoses, recorded in each agent's
`build/workers/opus-*/RESULT.md`: `DrawMapCursor`'s 9-instruction residue survives 1,500
declaration layouts and every pinned compiler; `InvertPatch`'s construct stands for a
conditional adjustment of `h` that the Windows build has as a real test; the dialog prompt's
two bytes are the frame order of `text` and one never-used slot. The declaration parser now
reads MSC `_based(...)` pointers.

### Coverage matrix; game-level reference profile (2026-12-12)

First results of the joint campaign with `simant_definitive` (two Codex workers, reviewed
and integrated by the supervising session).

`tools/coverage.py` derives a coverage matrix from the registries and joins it with executed
evidence: 2,080 rows (673 transitions, 537 simulation functions, 430 original RNG call
instructions, 307 save records, 106 schedule rules, 27 logical operations). 581 rows are
covered by an exact scenario, 18 by an exact function comparison, 3 are executed without
verification and 1,478 are not executed by any test. The matrix is a topic of the semantic
export (`coverage.json`); `summary.json` ranks the largest uncovered rows per gameplay area.
`python portable/build.py --coverage` builds the port with GCC line coverage, and
`tools/coverage_runs.py` measures the ten reference scenarios (each still equal to its
original snapshot digest). Line coverage does not prove both outcomes of a guard; the
matrix says so per row.

`logical-v2` ([docs/scheduling.md](scheduling.md), `evidence/semantic/scheduling/profile-v2.json`)
is a clock and command profile at the level of the game instead of the DOS program's
hardware reads: one logical tick, work and reads cost nothing, the tick advances once per
recurring event pump, waits have listed rules, seeds are explicit, and commands are admitted
at pass boundaries through the game's own handlers. Imposed on the original it gives 7, 3
and 1 ticks per pass at Slow, Normal and Fast and one tick per four passes at Ultra. Eight
Quick Game scenarios (speeds, speed and pause changes, Yard open, walking and digging, view
changes) give 3,700 snapshots that are identical on the original, a repeat run and the
canonical DOS build; the v1 profile's 3,200 snapshots keep their digest. An implementation
that draws nothing can follow this profile; `oracle/scenarios/logical-v2/` holds the inputs
and `build/current/handoff/scenarios-v2/` the generated captures. Limits: sound off, fresh
Quick Game, the modal waits beyond startup and the Edit double-click lookahead have rules
bound to their DOS sites but no directed run. The separate hypothesis that the live caste
counts equal the census fails in 6,205 of 7,400 colony samples and stays a hypothesis.

### Player commands; event queue, Experimental tools, yard tables, two drawing functions (2026-12-12)

`evidence/semantic/commands/catalogue.json` lists what a player can do as 132 semantic
operations (not keys or pixels): parameters, availability, effects, handlers, feedback,
random draws at routine level, and admission. Each of the 107 parameters carries the
source condition that bounds it and what the handler does outside it; where the source has
no guard (tile coordinates, scroll deltas) the catalogue says so. `verify.py` checks the
catalogue against 373 input-related constants, the 96 input-reachable player-control
functions and the 31 shipped menu items, with negative controls. It is a topic of the
semantic export, and `oracle/schema/commands-v3-draft.json` is a draft command vocabulary
derived from it. Open: per-command write and RNG sets are routine envelopes, not
path-sensitive; nine operations have an attributed original replay.

Four named uncertainties now have registries with checks against the original code.
The event queue (`evidence/semantic/events/queue.json`): a 16-byte record, six usable slots
of seven, a new event dropped silently when the queue is full, FIFO without merging, slot
reuse, and the order in which `DoEvent` dispatches. Adjacency findings E01-E04 stay
unresolved: no original input history shows a consumer reading the inherited fields.
Experimental tools (`game-model/experiment.py`): menu transitions, stored selections and
the held-tool repeat; the earlier reading that an unchecked menu index can set the
ant-action gate `fd_3D57_0798` is withdrawn, since the signed comparison and the submenu
order exclude it, so the gate has no established producer. Whether ordinary input can store
a tool value outside 0..7 stays open. Yard animation tables
(`yard-model/boundaries.py`): the index ranges the loops produce fit the working
capacities, which closes adjacency finding G10 as an irrelevant condition. `DoCalcTile`
and `DrawBalloons` (`game-model/render_review.py`): 2,700 paired cases against the
original with both outcomes of all 38 conditional jumps; `DrawBalloons` makes no random
draw (the speech draws are in `DrawCurBalloons`, `PreDrawBalloons` and `DrawSpider`). A
stale balloon-queue condition that makes both the original and the canonical code acquire
a resource a second time is recorded as an original bug; whether ordinary play reaches it
is unresolved.

Portable state, content and audio now have registries checked against the original code.
Portable state (`evidence/semantic/state/portable-state.json`): every snapshot element and
checkpoint extent is classified as gameplay, pending work, schedule, RNG, input,
presentation or machine state, with the reason; `oracle/portable_state.py` and
`oracle/schema/checkpoint-v2-draft.json` describe a checkpoint that is deliberately not
resumable yet; `state/transfer.py` shows at six boundaries which named writes carry state
across. Open: independent reconstruction of the non-portable objects and a clock restart at
an arbitrary phase. Content (`evidence/semantic/content/catalogue.json`, export topic
`content`): 552 logical items account for all 840 resource records (812 assigned, 28
unassigned with a reason), with the value-to-tile and value-to-sprite tables checked by
running the original drawing routines; 178 window controls and menu entries join the
command catalogue; nothing in the DOS game loads `SHARED` 9/1001 or 11/0-1. Audio
(`evidence/semantic/audio/model.json`, export topic `audio`, `tools/audio.py`): 181
request sites, 56 effects, 33 songs and 30 MIDI streams with their logical parameters; the
seven remaining `SONG` words are never read. The audio state the simulation depends on is
explicit: the yellow ant's fight loop runs until the song query reports completion or an
iteration limit that differs between music disabled, driver 0 and an active song, and each
iteration draws from S. Open: IRQ overlap under load on the physical machine.

Function vectors (`python -m oracle vectors`, schema
`oracle/schema/function-vectors-v1.json`, described in `oracle/README.md`): single calls of
the original at simulation boundaries, recorded by canonical name with inputs, state
before and after, the ordered random draws, external calls with their replies, jump-table
dispatches and platform inputs. Generator 1.1 produces 2,593 portable cases for 361
functions that execute 6,871 of their 6,909 original basic blocks; every case replays on
the canonical source and two generations are byte-identical. The 38 blocks not reached
are listed with the condition that excludes each; three of them (`YellowDeath`'s transfer
to another colony) need a window event the harness has no contract for.

### Directed logical-v2 scenarios (2026-12-12)

The [game-level reference](scheduling.md#directed-runs) now has 31 recipes across
all four modes. The original, repeat and canonical DOS runs agreed on 20,115
step snapshots per lane. All eight earlier Quick receipts retained their
previous results. Six recipes save and reload within the same process.
The Full house run follows four mating flights through to the kitchen.
Terminal cases observe Full defeat and Quick victory at the chooser.
Full victory, relocation after losing the active colony and several player
inputs remain open.

The 581 exact rows above came from the native measurements. Adding repeated
original DOS hits from the eight Quick controls brings that to 752. With
the 23 directed recipes the matrix has 1,286 exact scenario rows and 788
without execution evidence. Of those 788, 539 are transition rules and 55
are schedule rules. A run can enter a function without establishing which
rule fired. Run `python tools/coverage.py` with the measurements and handoff
present for the per-subsystem comparison and ranked remaining rows in
`build/current/semantic/coverage/scenario-gaps.{md,json}`.
