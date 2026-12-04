# Logical storage ownership and extent limits

This review places the 150 objects formerly in the ten `src/unresolved/state/`
files with their DOS consumers. Definitions now live in 37 coherent storage
files, including existing subsystem files. The historical allocating translation
unit remains unknown. Stable `source-owned:remaining-*` inventory keys are
identities retained by the publication mechanism, not recovered filenames.

The active per-object record is **storage.json**, not a separate census:
`providers[].owners[]` contains the current declaration, logical subsystem,
element count, direct readers/writers, address users, source expressions and size
limits. Simulation meanings are deliberately left to the ant, world and yard
model reviews. Historical source references remain provenance; the active shape
is synchronized with `src/program.json`, including intervening symbol renames.

All 411 source-owned objects retain precisely their previous COMDEF/public
contracts and total allocation of 16,330 bytes. No object was resized, initialized,
renamed, duplicated or removed. The regrouping publication freshly checked every
game module, and the path/header publications compared complete runtime
contributions and storage contracts before and after each change. No game TU or
accepted function was edited. `storage-ownership-publication.json` records that
publication; `evidence/promotions.jsonl` records the moves and header proofs.

## Sizes: view evidence is not an allocation boundary

The 52 FAR_BSS spans reported as unverified total 14,928 bytes. Their existing
registry entries now distinguish the canonical view from the distance to the
next registered address. `DOS_extent_bytes` continues to mean the functional
source allocation, not the original allocation size. `views` and `size_verdict`
record the limits, also for the existing H_FoodA and MeSteps definitions in game
modules. There is no input `far_bss_sizes_verified` flag: `tools/farbss.py` derives
those counters from fresh historical-module COMDEFs, size-sensitive compilation
probes, declarations and the original save table. This review does not change
that acceptance rule or credit its source-owned definitions as historical proof.

Examples of independent DOS evidence, retained in the per-object registry:

| View | DOS constraint | What remains unknown |
| --- | --- | --- |
| Life-tile cache | `edit_invalidate_life_cache` fills 0x960 bytes; 30 by 40 words; redraw also uses flattened `[0][i]` | Two bytes before the next registration are not a proven extra word |
| Font pointers | `font_InitFonts` stores entries 0..3; `font_SetFont` selects font number minus two | The remaining 24 bytes of the 40-byte gap are unattributed |
| MIDI instrument/priority views | `snd_load_and_start_song` initializes fourteen words in each | Channels outside the supported resource domain and original spare capacity; ten trailing priority bytes are unattributed |
| Database records | `GetFreeHandle` scans four slots; record stride is 124 bytes | Original allocating TU and any spare capacity |
| Cheat prefix | `CheatKeys` clears four bytes and completes matching at four keys | Four more bytes in the registration gap |
| Spider image | Four-byte dimensions plus 6,272 pixel bytes in the supported composition view | Forty more bytes in the registration gap |
| Fractional sine resource pointer | `initStuff` stores the resource pointer; `fracSIN` reads its int-pointer view at indices 0..63 | The 260-byte FAR_BSS gap is not the pointed-to resource or a proven inline table |
| Last filename | Canonical allocation is 100 bytes; the next registration is only 80 bytes away | Original allocation capacity and input/history-dependent copy length |

The 100-byte filename view, projected onto the original addresses, reaches
`50F6:38C6`. It intersects the startup directory pointer, startup drive word,
both map row-converter pointers, map margin and the first four bytes of
`mapCursorRect`. This is a declared-view overlap, not a claim that the original
allocated a 100-byte array or that all those victims are reached in normal play.
See `docs/data-adjacency.md` and the existing filename-domain evidence.

Resource-dependent capacities remain explicitly conditional: five menu title
slots, sixteen palette records, ten MIDI tracks, the clip workspace and per-window
arrays are supported-domain allocations, not recovered historical COMDEF sizes.
Loop bounds establish accesses and required views; they cannot exclude unused
elements beyond the largest observed index.

Win16 independently declares six balloon pointers and four database records.
Its `fonts[10]` uses the font number directly, whereas DOS subtracts two, so that
Windows declaration is **not** evidence for ten DOS pointers. These comparisons
were checked against the DOS consumers listed above; no Windows initializer or
owning file was imported.

## Remaining unknowns

No DOS writer is established for `EditRows`, `EditColumns`, `vScrollMax`,
`fd_50F6_04C0` or `GlobalKey`. The experiment byte `fd_50F6_106C` has only its
read-modify-write use, with no independent reader. The registry records source
address uses separately: taking an address in SaveRec is not a direct assignment,
and a passed pointer may allow indirect effects not classified by the lexical
reader/writer lists. Absence of a direct writer is not a proof about arbitrary
memory corruption or unreviewed aliasing.

Reproduce the historical size classification with
`python tools/farbss.py --list --probe`, and re-prove the source, runtime and
storage contracts with `python tools/validate.py`. No reduction of the historical
14,928-byte unverified total is claimed by this logical ownership review.
