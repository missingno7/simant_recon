# Semantic closure

Owner decision, 2026-12-04. The enhanced Windows UI is frozen and the SDL3 port is in
maintenance. This repository now prepares a later, separate modern reimplementation
(`simant_definitive`): its implementer should be able to work from our reconstructed
source, semantic contracts and behavioural tests without opening a disassembler, while
this repository keeps every historical byte-exact match.

Counts on this page are a dated baseline. The live numbers are generated on the
[status page](status.md) and in [progress](progress.md); nothing here is maintained by hand
beyond the baseline and the work queue.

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
