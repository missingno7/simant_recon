# DOS file formats

This describes the oracle-locked DOS release, not arbitrary Maxis database variants.
Offsets and lengths are **bytes**; offsets in a payload table start at that payload.
`u8`, `i16`, `u16`, `i32`, `u32` denote exact widths. Integers are **little endian**
unless marked BE. Signed values use two's complement. Array dimensions below give
the physical index order, not a suggested host data model. Preserve unknown bytes
when round-tripping; a zero observed in the corpus is not proof of a reserved field.

The independent reader is [tools/formats.py](../tools/formats.py). It imports only
Python's standard library. Its SaveRec description is the table in this document;
it never reads the game's C. The table was derived from the canonical SaveRec and
the semantic registries, and the test checks every entry against them.

```
python tools/formats.py --out build/workers/formats/census.json
python -m unittest discover -s tests -p test_formats.py -v
```

The test visits **840 active index records**, all payload kinds, all four external
fonts and the configuration. It compares all recalled bytes with current canonical
`DBRecall`, all 57 expanded samples with `snd_decode_delta_nibbles`, all 36 deferred
picture streams with the controlled port translation of the DOS LZSS assembly, and
every header/image/location/width-table byte read by `font_ReadFont`. The whole C
translation units are mechanically lowered by the existing scalar/header converter;
test file I/O, index lookup and allocation are boundaries. This is a decoder test,
not an original-executable execution or a proof of arbitrary malformed input handling.
Additional comparisons reuse the previously independently controlled database,
menu/window and SMF evidence; those are not substituted for the C controls.

## Save stream

Authoritative DOS code: [save_load.c](../src/ui/save_load.c), `SaveGame`, `LoadGame`,
`DoPreLoadInits`, `DoLoadInitializations`. Semantic vocabulary and limitations:
[ant fields](../evidence/semantic/ant-model/fields.json),
[world fields](../evidence/semantic/world-model/fields.json),
[yard fields](../evidence/semantic/yard-model/fields.json),
[game domains](../evidence/semantic/game-model/fields.json), and
[oracle snapshot schema](../oracle/schema/snapshot-v1.json).

| Property | Contract |
| --- | --- |
| Extent | 48,386 bytes: concatenation of the 307 rows in the appendix |
| Framing | No magic, version, record headers, lengths, checksum, alignment padding or end marker in the file |
| Table terminator | The in-memory 308th descriptor has count zero; **not serialized** |
| Versioning | None read or written by DOS. Layout knowledge is required externally |
| Header trap | `g_2776[128]` is an unused MacBinary-style array. Neither save nor load transfers it, despite the old adjacent source comment |
| Validation | Load requires each requested read length; it does not validate field domains or reject trailing bytes |
| Overwrite | Opening an existing file uses no truncate, so a longer prior file can retain a tail |
| Failure | Save only tests write result `-1`, accepting short writes. Load can leave partial state after failure; it is not transactional |

The reader rejects a non-exact size by default; `save(..., allow_tail=True)` admits
the DOS overwrite-tail case. It returns raw bytes and unsigned wire elements; this
avoids presenting every four-byte point as a scalar long or every signed sentinel
as a positive semantic value. The registry links specify the semantic view.

| Saved family | Interpretation |
| --- | --- |
| Terrain/exit maps | `MapA[128][64]`, `MapB/R[64][64]`, `ExitMapB/R[64][64]`; `[x][y]`, y contiguous; tile IDs are plane/terrain dependent |
| Ant lists | Structure of arrays X/Y/M/T/S, 1000 surface slots, 500 per nest. X/Y are tile coordinates. T bits 0–2 direction/egg age, 3–6 caste, 7 colony; M is mode, S overloaded by mode/caste. T=0 is a tombstone; saved count bounds are not population counts |
| Pheromones | Five byte maps `[64][32]` indexed by half-resolution surface x/y. Do not treat them as nest-sized grids |
| Holes | 64 per-colony bytes; index and sentinels in world registry |
| Yard populations | 192-byte views `[12][16]`, x first, offset `16*x+y`. **Record 28** crosses the 32-byte `YMapPopR` owner into its 160-byte tail; do not shorten it to the declaration |
| Yard seeds | 192 u16 bit patterns, `[16][12]`, y first, offset `2*(12*y+x)`; different axis order from population views |
| Four-byte records | Some are long counters/deadlines, others two i16 point coordinates. See each row's registry, not its element size alone |
| History | Ten 64-element i16 rings, `HistStart`/`HistCnt`; the 20-byte span saved at `HistGraphColors+20` is **not** the first ten graph colors; its semantic purpose remains unresolved |
| Options | **Record 100**, 12 bytes, crosses five source owners: auto-center, music, effects, event dialogs, feedback, silly sounds (six i16 words). Music/effects also have a combined representation view |

Successful load performs these operations in order:

1. Before reading records, set `JustXfered=1`, `LastThemeTime=0`, `TimeTemp=300`,
   `EditMsgDelay=0`, then call `RandYard`. This consumes RNG and initializes state
   which the subsequent stream may overwrite. Live RNG states are not saved.
2. Read every record, update menu entries, and force pause.
3. Select terrain resource 1001 when `TERRAINset==1`, otherwise 1000, and call
   `OverlayTileSet`. Clear all three Life grids.
4. For each list A/B/R in that order, iterate **from ListIndex down through zero,
   inclusive**, writing `Life[X[i]][Y[i]]=T[i]`, including tombstones. Lower slots
   overwrite higher ones at duplicate positions. Storage has one extra unsaved
   slot per list; its state is inherited from unsaved runtime/initialization state. This differs from
   normal list iteration's exclusive bounds and must not be silently corrected.
5. If `MeMode==0`, call `SetMyLife(MePlane,MeLocX,MeLocY,MeType,MeDir,255)`.
   Call `FullCount` (ant recount and feedback), restore default windows, center
   the edit view on the player and reset the window prompt. Stop the song if the
   music/effects option view equals zero.

Life grids, pointer bindings, UI handles, loaded resources, live RNGs and outer-loop
clocks are not a serialized memory image. The stream cannot by itself reproduce an
arbitrary live execution checkpoint. See [execution model](execution-model.md) and
the oracle's save-versus-memory availability rules. No Mac/Win16 format compatibility
is inferred here beyond the separately recorded [comparison](dos-windows.md).

## Live checkpoint candidate v1, revision 2 (separate from SaveRec)

[checkpoint-v1.json](../oracle/schema/checkpoint-v1.json) describes an evidence-bearing
capture at `DoAntSim:before-retf`, before `main` resumes drawing/input. It is JSON,
versioned independently of the unframed 48,386-byte save stream. **V1 still has
`resumable: false`: it is an original-address transfer adapter, not an arbitrary
process restart or a portable object format.** Revision 2 closes the demonstrated
Full Game heap corruption and adds explicit clock/admission and device transfer
records. The measurements below delimit what was actually tested.

```powershell
python tools/semantic.py
python -m oracle.ideal --out build/workers/checkpoint-2/observer
python -m oracle capture --commands oracle/scenarios/statistics-quick.json --event-observer build/workers/checkpoint-2/observer/observer-build.json --full-every 16 --checkpoint-machine-step 16 --out build/workers/checkpoint-2/capture
python -m oracle checkpoint build/workers/checkpoint-2/capture --step 16 --out build/workers/checkpoint-2/state.json
```

The exporter requires a retained full frame and verifies its receipt digest,
original-executable binding, and any boundary-register receipt. `fields` contains
exact-width, little-endian raw memory views as hex; it preserves all 307 SaveRec
ranges, including crossing-owner spans. Each view records the physical SaveRec
intersections, including partial coverage. Overlapping views must agree. The
`unsaved:NAME:offset+length` views expose unsaved holes and extra ant-list slots
without allowing an omission to discard their saved prefix. The
derived `inventory` covers every semantic-graph global, retains category review
status and names unresolved extents; no nearest-symbol size is invented. Extents
come from canonical COMDEFs, source-pinned declaration/definition views, symbolic
MASM declarations, and the semantic export's existing measured and address-checked
views. The current public inventory has no unbound extents; allocation and liveness
closure remain separate. The extent registry distinguishes emitted tables from
overlapping or bounded access views: for example, the 80-byte sampled-channel table
has a status view starting two bytes in, spanning 78 bytes with a 20-byte access
stride, not four complete new records. Those views do not prove original storage ownership
or read-before-write liveness. Group assignment retains the graph's classification
review status; it is not a new liveness proof. Save membership is recorded by
`save_coverage`, separately from the semantic group. The few unclassified views
stay `unresolved`; the format does not invent purposes for them.

| State family | Candidate treatment |
| --- | --- |
| Simulation | Live world/Life and lists, colony/player/creature state, phases and both original RNG states. SaveRec supplies only part of this bank. |
| Logical presentation | View, plane, camera, open-window/control state, balloon/speech/ribbon state and animation objects. Their deadlines and RNG effects remain meaningful without pixels. Heap payloads can contain these objects; an allocator header is not their portable representation. |
| Scheduling | Software clock, outer/draw phases, delays, `main`'s deadline at BP-4 and yard stamp at BP-10. Semantic command admissions and pending gesture transitions belong to scheduling; see [scheduling.md](scheduling.md). |
| Historical machine | The original encoding of those operations: interrupt ring/BIOS keyboard queue, allocator/storage, resource cache, graphics/driver state, CPU boundary binding, and PIC/PIT/input components. A portable implementation needs the logical operations, not these encodings. |

`machine.heap.blocks` is a checked walk of the 32-byte Ralloc headers, not guessed
object sizes. The exporter checks physical extents and that every free block is
on the ordered doubly linked free list. It copies the complete conventional arena
(including free residue/alignment bytes), all master-pointer slots, private allocator
state at DS:2F2A..2F6F and 8C62..8C73, cache state at DS:3B86..3B97 and 8C7A..8C7B,
and the BIOS keyboard flags/queue. Private yard animation IDs/stamps at DS:2A2A..2A41
and cursor state at DS:2A52..2A55 are logical presentation records: the next yard
draw uses those IDs against the heap's AnimSet. Retaining recipient IDs can abort
with `anim_Remove objects not found`. This conservative capture does not establish
free residue as live state. The handle table deliberately uses wrapped **16-bit
offset** subtraction: in the measured fixture `5E23:0000 - 300*4` addresses
`6DD80`, not `5DD80`. The DOS `mem_init_movable_heap` operands and exact
[allocator source](../src/memory/ralloc.c) establish this convention.
The original window pointer/lock cache is retained as well. Sound Mode 6 needs
the private sample timer storage, instrument descriptors and MIDI track offsets/
based segment. In particular DS:74A3 controls old-INT08 chaining: restoring only
PIT phase leaves this private countdown different. Omitting just that word leaves
the tested semantic snapshots equal but first changes the nanosecond schedule at
step 102. It is scheduling state, even though its representation is DOS-specific.

| Historical element | Behaviour it can influence; portable boundary |
| --- | --- |
| Arena headers, free links/cursor, allocation totals, master slots, discarded-handle template, arena limits | Allocation success, movement, handle resolution and purge choice. Inconsistent roots/pointees corrupt unrelated objects. A different memory manager need not reproduce their addresses or free-list order. |
| Allocation/freshen age and lock/type/attribute bytes | Which unlocked type-3 block is discarded, and which blocks can move. Age is an allocation/access ordinal, not elapsed time. The logical lifetime/lock contract matters; the DOS ordinal and physical placement do not. |
| Heap payload | Mixed: mutable `WIN`/control/text/animation objects carry logical presentation state; cached immutable resources and generated pixel buffers are machine presentation data; free payload/padding is historical residue. Allocation tags alone do not prove every payload's logical type (`malloc`/`Malloc` remain ambiguous). Portable object serialization is still open. |
| Cache hash keys/handles/count, lookup slot, cleanup phase and hit/probe statistics | Cache hits, reload/eviction and allocation history. `s_8C7A` admits cleanup after 30 additions. Hit/probe statistics have no demonstrated gameplay consumer. Preserve selected resource identity/content and mutable object lifetime, not a particular hash table. |
| Resource/NDX/LZSS storage, database handles and file positions | Supplies bytes later interpreted by simulation, UI and sound. Discard/reload calls no RNG and does not directly write the registered simulation bank; this is **not** a proof that purging arbitrary mutable resources is semantically neutral. `WIN` resources are mutated and may be reloaded; each lifetime must be respected. Shipped LZSS tail independence is a corpus result (below). |
| Guest interrupt ring/descriptors, BIOS keyboard bytes, held scan/modifier and mouse state | Determines which actions are consumed next, their order, coordinates and held-tool behaviour. A semantic input queue must retain the corresponding pending operations; DOS indices and IRQ storage are adapter details. |
| Ideal elapsed epoch/grid latch, BIOS/private clock values and PIC/PIT state | Determines the next tick/IRQ, countdowns, song completion, timer admission and therefore clock-gated rules/RNG consumers. Copying counters without their phase is insufficient. Logical clocks remain necessary; PIT/PIC register and event-queue representations are historical. |
| Sample mixer/driver storage and instrument descriptors; private MIDI parser positions | Mixed encoding: waveform mixing and device addresses are machine state; playback position, completion and the old-INT08 chain countdown have logical presentation/scheduling consequences. A portable implementation needs the logical sequencer/completion contract, not the DOS mixer stack or pointer representation. |
| Observer future/due/delivery queues, admitted flags, occurrence/window tracking and repeat request | Drives the same externally supplied command recipe. A recipe digest alone is insufficient. These are input/scheduling continuation, never donor decisions or expected game outputs. |
| Graphics/cursor/clip/driver and runtime views, return binding and original pointers | Supports original drawing, hit tests, calls and pointer repair. Component v2 retains the original VGA state/framebuffer because animation save-under buffers later read it; those pixel bytes are machine presentation data, not game rules. Complete CPU/DOS continuation is not captured. Logical view/rules remain required independently of this machinery. |

The main frame offsets are established by original `root:15F8:01CF/020B/02F1`
and the `WaitedEnough` argument at `029D`. The exporter requires the far return to
`root:15F8:0216`, after `DoAntSim` has restored the caller's BP. A checkpoint inside
a modal/ISR or with active clock scopes is not a supported transfer boundary.

`capture --experimental-restore state.json` writes the candidate's coalesced guest
spans into a second **original**, at the same step and load base under ideal-v1.
Its receipt marks the intervention and hashes its payload. `SCP1` retains the old
unguarded guest-span experiment. `SCP2` additionally compares the captured
`ideal-phase-1` clock/admission state with the recipient and refuses a mismatch
before guest writes. With `--checkpoint-machine-step N`, the retained full frame
also carries the existing emulator's PIC (including ideal fractional phase), PIT,
keyboard and mouse component serialization (component v2 also includes VGA and
video RAM). `SCP3` restores these and the explicit
ideal/admission continuation, then verifies that its phase equals the donor's.
The device bytes require the **identical observer executable**. This uses the
existing emulator's components; it adds no emulator or game implementation.
Neither mode relocates pointers, restores the CPU/DOS file system, or promises
cold-process restart. `--omit-checkpoint-field ID`
leaves that non-SaveRec field's recipient bytes intact, removing all overlapping
alias writes. Equality where the omitted bytes were already equal establishes
only an identical intervention in that fixture, not general redundancy.
The [first-pass measurements](../evidence/semantic/verification/checkpoint-v1.json)
remain historical evidence. The [revision-2 measurements](../evidence/semantic/verification/checkpoint-2.json)
record the longer transfers, causal heap controls and remaining omissions. The
legacy transfer stalls at step 135 in original `mem_compact_region`, root
`171C:0DAC`: ES=7902 points at a zero-paragraph header, so the scan never advances.
Restoring only allocator globals left donor pointers referring to the recipient's
different blocks. This was heap corruption, not an ideal-clock timeout.

The revision-2 campaign uses original Sound Mode 6, S/R=1/1 for the uninterrupted
donor and S/R=2/2 for the independent recipient prefix. It compares every following
semantic snapshot, every exported byte view (including the full heap), and the
explicit clock/admission phase. Quick Game continues from 16 to 1600; Full Game
with plane/balloon and window changes from 46 to 600; the open Yard from 47 to 600
with a queued Ctrl-release transition, and from 100 to 600 after a genuine clock
phase difference. The exact final results and intervening failed controls are in
the measurement receipt; no outputs or decisions are fed back after the one state
transfer. This proves these original continuations, not an independent portable
implementation or arbitrary checkpoint completeness.

Still open: cold CPU/DOS-file/EMS restart, pointer relocation, typed portable
serialization of mutable heap objects, a full private-static/alias liveness proof,
and the explicitly unresolved extent/classification views. Device serialization
is a historical transfer aid and does not settle any future implementation design.

## Portable checkpoint v2 draft

`python -m oracle checkpoint CAPTURE --step N --portable --out build/state.json`
projects an original ideal-clock full frame with a phase guard into the
[v2 draft](../oracle/schema/checkpoint-v2-draft.json). It is separate from the
observation snapshot and the SaveRec file. The [state registry](../evidence/semantic/state/portable-state.json)
describes logical objects and what to rebuild. In [six guarded transfers](../evidence/semantic/state/transfers.json)
the original recreated matching objects by ordinary commands and all 644 following
snapshots matched. Independent object reconstruction and clock restart remain
unproved, so the draft keeps `resumable: false`.

## Resource database container

DOS sources: [database_index.c](../src/resources/database_index.c),
[database_records.c](../src/resources/database_records.c),
[database_files.c](../src/resources/database_files.c),
[database_objects.c](../src/resources/database_objects.c).
Prior exhaustive work: [shipped-resource-domain](../evidence/canonical/shipped-resource-domain/review.md),
[database-domain](../evidence/canonical/database-domain/review.md),
[audio corpus](../evidence/canonical/audio-track-owner/shipped-domain.md),
[LZSS framing](../evidence/canonical/lzss-data-frame/review.md).

| File/prefix | Offset | Type | Meaning |
| --- | --- | --- | --- |
| NDX header (20 bytes) | 0 | u16 | Active index entry count N |
| | 2 | u16 | Uninterpreted spare; shipped zero |
| | 4,8,12 | 3 u32 | Uninterpreted statistics; shipped zero |
| | 16,18 | 2 u16 | Uninterpreted words; shipped zero |
| NDX entry, at `20+8*i` | 0 | u32 | Record offset relative to DAT byte 14 |
| | 4 | i16 | Resource ID; signed comparison in FindIndex |
| | 6 | u8 | Kind |
| | 7 | u8 | Flags, described below |
| DAT header (14 bytes) | 0 | u32 | `0x12345678` in shipped inputs and creation path |
| | 4 | u16 | Record count (equals N in shipped corpus) |
| | 6 | u32 | Source calls this `freeBytes`; corpus value equals all record headers/payloads, excluding 14-byte prefix and 256-byte tail. Meaning for editable databases unresolved |
| | 10 | u32 | Source calls this `wastedBytes`; shipped zero |
| Record header at `14+entry.offset` (10 bytes) | 0 | u32 | Shipped `0x12345678`; not an ID/kind pair |
| | 4 | u16 | Uninterpreted; shipped zero |
| | 6 | u16 | Stored payload length L, including any compressed-size word |
| | 8 | u16 | Uninterpreted; shipped zero |
| | 10 | u8[L] | Stored bytes |

`DBRecordHeader`'s old C names `id/type/flags/size/extra` are access views: its first
two words actually contain the signature in these files. Identity comes from NDX.
FindIndex searches N active rows, ordered by **(kind, signed ID)**. Each shipped NDX
has **32 additional inactive rows**; they are not more resources or a required search
sentinel. DOS has a known one-past lookup on a missing high key. Each shipped DAT's
active extents tile its record area without gaps/overlaps, followed by **256 unindexed
bytes**. Preserve/report that tail; the read-only game does not interpret it. The
reader enumerates all active records rather than guessing records from the tail.

| Pair | Active | Flag counts | Kinds/counts |
| --- | --- | --- | --- |
| HCEGANT | 271 | 235×8, 36×5 | 0:37, 2:212, 4:6, 7:1, 8:2, 9:11, 15:2 |
| SHARED | 449 | 244×0, 205×1 | 2:40, 4:113, 6:1, 7:1, 9:2, 10:94, 11:4, 17:53, 19:53, 21:88 |
| SOUND | 120 | 120×8 | 5:57, 18:33, 20:30 |

`DBRecall` searches opened databases in acquisition order (optional LANGUAGE,
SHARED, optional LRSHARE, selected graphics database, SOUND); the first matching
(ID,kind) wins. It has a post-recall hook; sample expansion below is **after** the
container decode. Flags other than bits 0/2 do not alter DBRecall's byte decoding.

| Condition | DBRecall bytes before hook |
| --- | --- |
| L=0 | Empty logical record (allocation is two bytes, contents not specified) |
| bit 0 clear | L stored bytes unchanged |
| bit 0 set, bit 2 clear | Read u16 LE decoded length U, then L−2 compressed bytes; LZSS produces U bytes |
| bits 0 and 2 set | **Defer** expansion: prepend LE `0xffff` to the L stored bytes. Shipped instances are 36 HCEGANT bitmaps |

### LZSS

Ring size 4096; initial write index 4078 (`0xfee`). `UnpackInit` fills **only
0..4077** with spaces (`0x20`); bytes 4078..4095 retain prior state (initially zero
in the canonical static storage). The exhaustive poison-tail contrast establishes
that the shipped streams do not require those initial tail contents. Filling the
entire ring with spaces is therefore corpus-equivalent, not the general DOS reset.

Read a flag byte, process its bits least significant first: 1 emits one literal;
0 reads `(a,b)`, starting ring index `a | ((b & 0xf0)<<4)`, length `(b & 15)+3`.
For each emitted byte, read the current ring source, write the output and ring at
the write index, then advance source/write modulo 4096. Overlapping copies propagate.
Stop at the requested output length; a call can suspend partway through a match and
the next call resumes it. No end marker is required. Input truncation is an error
in the reference reader. DOS's signed input-length quirks and zero-output underflow
are malformed/out-of-domain behavior, not alternate compression formats.

### Kind names and ID domains

Kind names are the DOS diagnostic labels, not evidence that every label has a live
decoder. IDs are local to kind and database. Named picture/string/audio/window IDs
are in [include/](../include/): `pictures_ids.h`, `strings_ids.h`, `audio_ids.h`,
`windows_ids.h`.
The metadata census gives every individual (database,kind,ID), including opaque ones,
without duplicating a maintained resource inventory or reproducing resource contents.

| Kind | DOS label | Shipped IDs / payload |
| --- | --- | --- |
| 0 | WIN | HCEGANT 0–33 windows; 128 counts, 129 UI colors, 131 purge flags |
| 1 | WINLABEL | Absent; no payload contract claimed |
| 2 | BITMAP | 252 pictures, IDs enumerated by census; layout below |
| 3 | STR | Absent; no payload contract claimed |
| 4 | STRS | 119 Pascal string lists; IDs in census/string interface |
| 5 | PCM | SOUND 0–56, nibble-delta samples |
| 6 | MENU | SHARED 0, offset tree |
| 7/8 | CSRMASK/CSRPIC | Masks: SHARED 0, HCEGANT 1; pictures HCEGANT 0,1 |
| 9 | HEXA | Generic typed-by-ID binary tables; table below |
| 10 | TEXT | 94 SHARED text byte streams, no length prefix |
| 11 | FONT | SHARED 0–3; unused by DOS kind-11 callers. 0/1 unresolved, 2/3 match the Macintosh-style external font prefix/tables |
| 12/13/14 | ANIM/ANIMDLT/SCREEN | Absent; runtime animations use bitmap IDs, not a shipped kind-12 format |
| 15 | PALETTE | HCEGANT 0,1, hardware palette records |
| 16 | INST | Absent. DOS instrument mappings, FM patches and sample playback descriptors are compiled data, not SOUND kind-16 records |
| 17/19 | CARD/CARDTITLE | SHARED 127–179; card layout and NUL-terminated title |
| 18 | SONG | 33 SOUND song metadata records, 18 bytes each |
| 20 | MIDI | 30 SOUND SMF streams; multiple SONGs can reference the same MIDI ID |
| 21 | STYLE | 88 SHARED BE style-run tables, associated with TEXT of same ID |
| 22 | PATS | Absent. IDs10000,10010 are read by LoadMonoPats; source-level contracts below, no corpus proof |

## Payload layouts

### Pictures (kind 2), cursor rasters (7/8), and display modes

Sources: [pictures.c](../src/window/pictures.c),
[screen_rects.c](../src/graphics/screen_rects.c) (`GPutPacked`),
[picture.h](../include/picture.h), and the raster drivers under
[platform/video](../src/platform/video/). All 252 shipped kind-2 images, including
the 36 deferred LZSS records, satisfy the following planar raster extent exactly.

| Offset | Type | Picture field |
| --- | --- | --- |
| 0 | i16 | 0 opaque, 3 masked; −1 deferred LZSS wrapper (handled before this header) |
| 2 | u8 | Depth/mode: shipped planar images use 1 or 4 |
| 3..7 | 5 bytes | Uninterpreted format fields, preserved |
| 8 | u16 | Width W in pixels |
| 10 | u16 | Height H in pixels |
| 12 | bytes | Raster |

Planar scanlines are top to bottom. Let B=`ceil(W/8)`. An opaque scanline has
`depth*B` bytes; a masked one `(depth+1)*B`: **mask first**, then color planes 0
(least significant color bit) through depth−1. In each plane the leftmost pixel is
bit 7 of the first byte. Mask 1 replaces the background. Depth 1 is a logical
monochrome image; its actual foreground/background colors depend on the draw path,
so the reference reader returns 0/1, not a universal black/white mapping. Row-end
padding bits are storage, not pixels.

For a deferred resource, the recalled prefix is `i16(-1), u16(Q), LZSS...`.
The **stored** record begins with Q (the −1 was inserted by DBRecall). `GPutPacked`
passes Q to `UnpackInit` as an input bound, decodes a 12-byte picture header, then
streams batches of eight raster rows and a remainder. In all 36 shipped instances
Q also equals the complete decoded picture extent; the reference reader checks
that corpus fact. General authoring meaning/units of Q are not established. The
0x8000 selector is also dispatched as packed by DOS, but is absent from these images.

| Mode | Resource root (suffix `ant`) | Raster contract / verification boundary |
| --- | --- | --- |
| 0/8 high EGA/VGA | hcega | Four-plane row format above; shipped and exhaustively decoded |
| 1/3/5/7 monochrome | mono | One bit per pixel, B bytes per row; the mono driver can invert according to draw attributes. No MONOANT corpus is present |
| 4 low EGA | lcega | Four-plane pixels; no LCEGANT corpus present |
| 2 Tandy | tdyga | Packed 4-bit pixels, high nibble first, ceil(W/2) bytes per row. Type3 uses **color13 (Dh) as transparent**, without a separate mask plane (`tandy_sprites.asm`); absent from shipped corpus |
| 6 VGA 256 | l256 | Opaque 8-bit indexed pixels, W bytes per row. Masked alternate-mode payload details are not certified by this corpus |

Alternate modes also select different tile sizes/fonts and sometimes LRSHARE.
`formats.picture(display=...)` implements the two opaque packed cases and Tandy's
source-established color key as explicit options; it refuses the unverified masked
VGA8 case. It does not claim that
HCEGANT.DAT supplies every display mode. See [driver_select.c](../src/platform/video/driver_select.c).

Cursor records have **only** `u16 W,u16 H` then raster, no 12-byte picture header.
For kind 7 use one MSB-first mask plane per row. Kind 8 uses four color planes per
row in this corpus. Dimensions: SHARED mask 0 and HCEGANT picture 0 are 16×16;
HCEGANT mask/picture 1 are 24×32. Full extent is `4+B*H*planes`.
Cursor drawing uses **`(background & expanded_mask) XOR color`**, so mask1 preserves
the background before XOR, unlike the kind2 masked-picture replacement mask.
Cursor hotspot/selection state is external to these four-byte raster prefixes.
The DOS order is explicit in `_mouse_draw_default_cursor` in
[input_timer.asm](../src/platform/input_timer.asm): AND image pass, then XOR picture.

### Windows and objects (kind 0)

Sources: [win.h](../include/win.h), [obj.h](../include/obj.h),
[object_geometry.c](../src/window/object_geometry.c),
[lifecycle.c](../src/window/lifecycle.c), [drawing.c](../src/window/drawing.c).
Window ID is `record_id<<8`; object ID adds the object index in its low byte.
Rectangles use i16 pixels `[left,top,right,bottom]` (right/bottom are edges).

| Window offset | Type | Meaning |
| --- | --- | --- |
| 00 | 4 i16 | Cached outer rectangle |
| 08 | 4 bytes | Uninterpreted |
| 0C | u16 N | Object count |
| 0E..17 | 10 bytes | Uninterpreted/header argument storage; `win_GetArg` reads words at 10+2*i |
| 18,1A | 2 i16 | Minimum width/height |
| 1C | u16 | Window flags |
| 1E | u16 | Uninterpreted |
| 20,22 | 2 i16 | Move/resize grid X/Y |
| 24 | 4 i16 | Saved zoom x,y,width,height tuple |
| 2C | 4*N bytes | Serialized far-pointer slots; **ignored and overwritten**, not file offsets |
| 2C+4*N | variable | N sequential object records, stepped by their own +22 stride |

| Object offset | Type | Meaning |
| --- | --- | --- |
| 00 | 4 i16 | Cached screen bounds |
| 08 | 4 i16 | Layout x,y,width,height base terms |
| 10 | 4 i16 | Per-axis reference/argument operands |
| 18 | 4 i16 | Per-axis mode: 0 base only; 1..4 add referenced object's bounds component 0..3; 5 add window argument. Invalid mode is an error route |
| 20 | u8 | Group number |
| 21 | u8 | Type dispatch |
| 22 | u16 | Total record byte stride, including header and inline payload |
| 24 | u16 | Object flags |
| 26,27 | 2 u8 | Normal/selected index into kind-0 resource 129's six-byte color rows |
| 28 | variable | Type-dependent payload below |

Layout results of −32768 are sentinels; see `_win_CalcObjElement` rather than
substituting unsigned coordinates. Object modes are independent per axis. The first
object establishes the window frame; stored pointer slots never locate the objects.
Record strides exactly tile every shipped window, including odd strides (no padding
between records). Recalculation changes cached bounds from layout terms and references.

| Types | Payload / minimum or calculated size | Rendering purpose |
| --- | --- | --- |
| 0/2/15/19/20/21/22 | Byte +28, total 29h | Fill/outline variants; +28 is line width where used |
| 1/3/10/11/14 | Default record-size helper returns 28h; do not invent a common payload | Some are event/control-only; type 10 also has list access views, so default size helper alone is not a storage proof |
| 4 | Total 38h; list visible/count/top/topOff/endOff and handle occupy +2A..37; loader clears that 14-byte range | List |
| 5/9/12 | Font byte at +28; inline NUL text at +2A; helper size `strlen+2Dh` | Button/plain/title text |
| 6 | i16 bitmap ID at +28, total 2Ah | Bitmap |
| 7/8 | Linked object code at +28, total 2Ah | Slider components |
| 13 | i16 selected bitmap ID +28, normal bitmap ID +2A, total 2Ch | Two-state bitmap |
| 16/17/18 | Font byte +28; runtime handle slot +2A..2D, NUL format text +2E; helper size `strlen+31h` | Formatted plain/button/title text; loader zeros handle |

Bytes after inline text's NUL remain in the stride; their role is not established.
Do not treat serialized handle bits as native pointers. Flag meanings are established
in [flags_ids.h](../include/flags_ids.h): object 1 visible, 2 selectable, 4 selected,
8 toggle, 10h proximity, 20h exclusive group, 40h auto-size, 180h justification,
200h clip, 400h sticky selection, 800h click feedback. Window 1 auto-dismiss,
2 title drag, 4 close control, 8 resize control, 40h inhibit dismissal, 80h zoomed,
100h zoom control, 200h open, 400h lower control, 800h discard closed,
1000h keep on screen. Other bits remain unassigned here.

| Special ID | Layout |
| --- | --- |
| 128 | First three i16: window count 34, color-row count 16, group count 6; 14 remaining bytes uninterpreted |
| 129 | 16 rows ×6 bytes. Drawing uses bytes 0 foreground, 2/3 background/shading; byte 1 participates in selected-button pattern. Bytes 4/5 unassigned here. **Not RGB** |
| 131 | 40 purge bytes; zero means preload/unhook. Preloaded IDs 0,1,18,19,25 |

Window 18 object 3 has selected color **63** outside the 16-row palette. Keep this
observed value; nominal nonselection is proved separately in shipped-resource-domain.
A reader must not silently clamp it and claim original behavior.

### Strings, menus, cards and styles

| Kind | Exact framing / interpretation |
| --- | --- |
| 4 STRS | BE u16 count followed by count entries `u8 length, bytes[length]`; no NUL/padding. DOS `LoadStringAnt` actually uses the low count byte and converts strings in place to NUL form. Shipped high count bytes are zero |
| 6 MENU | A zero-terminated array of u32 LE **relative offsets**. First target is the zero-terminated title-pointer array; remaining targets are one zero-terminated item-pointer array per title. All leaf targets are NUL-terminated byte strings. Tables and strings tile the sole 514-byte resource, with five titles and 8/7/8/6/6 items |
| 10 TEXT | Raw bytes, including CR/control bytes and possible embedded NUL. Record length is authoritative. DOS DisplayCard removes interior NUL/control runs and adjusts style positions; raw decoding must retain them |
| 19 CARDTITLE | One NUL-terminated byte string, exactly to record end in shipped corpus. Display replaces `_` with space |
| 21 STYLE | BE u16 run count, then 20-byte runs below; exact extent `2+20*N` |

Strings are byte strings interpreted by the selected fonts; there is no UTF-8
contract. Menu byte0 bit80h disables a title/item; drawing clears that bit in its
temporary copy. Low byte values10h/20h select the checked/space prefix. Item byte1
`-` marks a separator and excludes selection; it also supplies the initial-letter
keyboard match for ordinary entries. These prefix bytes are mutated in memory and
must not be stripped as if they were decorative whitespace. Runtime
pointer fixup does not make the serialized 32-bit menu offsets DOS far pointers.

| STYLE run offset | Type BE | Field |
| --- | --- | --- |
| 0 | u32 | Position in raw text, bytes, zero based |
| 4,6 | 2 u16 | Height, ascent |
| 8 | u16 | Font ID |
| 10 | u16 | Face flags; 0100h is the DOS highlighted-link branch |
| 12 | u16 | Size |
| 14,16,18 | 3 u16 | Red/green/blue components |

CARD starts with two BE words (shipped 200,320, consistent with nominal height/width;
DOS skips them, so use as metadata, not a layout constraint). Then repeat a four-byte
tag and one variant until record end. DOS dispatches on the **first tag byte**;
shipped tags are `PICT` and `TEXT`.

| Tag | Body (BE signed i16 fields unless noted) |
| --- | --- |
| PICT | `bitmap_id, top,left,bottom,right, nLinks` (12 bytes), then nLinks entries `top,left,bottom,right, target` (10 bytes each) |
| TEXT | `top,left,bottom,right,nFrames` (10 bytes), then nFrames text resource IDs (u16). TEXT/STYLE share that ID |

Picture placement adds card content origin. Link rectangles are relative to that
content. DOS swaps top/left and bottom/right when converting to its Rect view.
Link target **1 means back** in the 16-entry card history; targets >1 navigate
to that CARD ID; targets <=0 open popup TEXT ID `-target`. The shipped corpus
contains positive target **2** with no CARD2, and references 18 absent bitmap IDs:
151,161–169,171,211,212,430,570,860,875,877. These are unresolved/missing resource
references, not a reason to reinterpret the grammar; `win_DrawBitMap` returns0
on a missing bitmap. All referenced text frames, negative popup targets and SONG
MIDI targets exist. The executable test checks these closures and exceptions.
The card renderer has separate offset-reuse and nested-loop variable hazards;
the wire grammar does not assert that every multi-frame record renders sensibly.

### HEXA tables: tiles, sprites, sine and layout

Sources: [edit_view.c](../src/ui/edit_view.c), [game_strings.c](../src/resources/game_strings.c),
[world_generation.c](../src/simulation/world_generation.c) (`fracSIN`),
[graphics_tile_upload.h](../portable/whole_program/platform/graphics_tile_upload.h).

| Database / ID (kind 9) | Layout and meaning |
| --- | --- |
| HCEGANT / 0 | 40 tuples of four i16 LE layout terms, 320 bytes. Display-mode-0 overrides; first term −32768 means no override. Only this display-override record is shipped; mode 8 falls back to stored layout |
| HCEGANT / 9,10 | House/yard terrain respectively; 256×128-byte 16×16 tiles. Each row has four consecutive 2-byte color planes, plane 0 least significant, MSB-first pixels |
| HCEGANT / 13,14 | Two 128×192-byte 16×16 life/sprite banks. Each row: 2-byte replacement mask, 2-byte prefix/recolor mask, four 2-byte color planes. These are byte-pair rasters: bit 7 of the first byte is the leftmost pixel, irrespective of word arithmetic endianness |
| HCEGANT / 15..20 | Six EMS chunks, 128×160 bytes each; row is replacement mask then four color planes (10 bytes). Chunks 15..17 are concatenated for surface, 18..20 for nests, at chunk offsets 0,5000h,A000h. Sprite index stride A0h |
| SHARED / 1000 | 64 BE signed words for sine quadrant samples. Angle is 256 units/turn; `fracSIN` mirrors quadrants, synthesizes index 64 as 32767 and negates lower half. Values are signed Q15-scale fractions; `fracCOS(a)=fracSIN(a+64)` |
| SHARED / 1001 | 336-byte opaque table, no established DOS consumer/semantic contract in this task |

Planar life compositing first computes each word `bg ^ ((fg ^ bg) & mask)`.
The 192-byte form additionally XORs its prefix into planes chosen by mask mode:
high-resolution path mode 0 all planes, mode 3 plane 1; 320-planar path mode 0
planes 1/2, mode 3 planes 1/3; other modes add no prefix. EMS 160-byte records
have no prefix word. Their precise correspondence/order relative to the 192-byte
banks is unestablished here (direct same-index prefix-folding does not reproduce
the shipped EMS chunks). Do not mistake every sprite's extra word for alpha.
Terrain bank numbering and life-bank selection/recoloring are independent.

Other display-mode resource packages are absent: Tandy uses 12×12 tiles with
48h-byte records (two packed pixels per byte), colorDh transparent and colorEh
mapped by the three recolor tables. Monochrome terrain is a 16×16, 32-byte raster;
its life path indexes 32-byte records and a separate mask at relative offset
`3000h−((sprite_index>>7)<<12)`. Its word result is
`fg ^ ((bg ^ fg) & mask)` (opposite mask polarity to the planar path). The absent
corpus prevents exhaustive verification of these complete banks. Their contracts
are not inferred from the port's supported VGA path.

`LoadMonoPats` also defines a source-only contract for absent **PATS kind22**:
ID10000 must begin with LE word0300h (bytes00,03), then the loader copies/inverts
exactly24 bytes, three eight-byte patterns. ID10010 skips two header bytes and
copies/inverts `8*signed_i8(header[1])` bytes when positive; a negative count causes
no loop stores. It does not interpret header[0] there. Pattern bitmaps are stored
as byte rows, eight bytes per pattern. `formats.patterns` exposes these exact
consumer prefixes and retains any unconsumed tail, without claiming an absent
package's complete schema. Font setup also loads raw HEXA19/20 (and21 in some
monochrome modes) from the selected graphics database; these are **not** the
HCEGANT15..20 EMS banks just because the IDs overlap. No alternate raw-font corpus
is present to settle their total extents.

### Hardware palettes (kind 15)

`u8 count, u8 type`, followed by values. Type 0: count RGB triples in **8-bit
component units** (0..255); the DAC setter shifts each right twice to 0..63.
Type 1: BIOS EGA register block, **16 entries plus border byte**, regardless of
the count parameter (the assembly setter ignores it). HCEGANT 0 is type0/count16,
50 bytes; HCEGANT 1 is type1/count16, **21 bytes**, with **two uninterpreted bytes**
after the 19-byte prefix/block consumed by BIOS. Do not discard the tail when
preserving the resource.
For the DAC setter only, count0 means256 entries; it is absent from the shipped palettes.
`win_SetPalette` converts type-0 stored RGB component bits 4/5 to EGA registers in mode 0;
mode 8 sends the triples to the DAC. These differ from the six-byte window colors.

### Sound

Sources: [resource_loading.c](../src/sound/resource_loading.c),
[sample_voices.c](../src/sound/sample_voices.c),
[midi_player.c](../src/sound/midi_player.c),
[instruments.c](../src/sound/instruments.c).

| Kind | Wire contract |
| --- | --- |
| PCM 5 | First 16 bytes are a delta lookup table (signed i8 equivalent modulo256). Each following byte gives **high nibble then low nibble** indices. Start accumulator at 128; add delta modulo256 and emit after **each** nibble. Expanded length `2*(payload_length−16)` bytes |
| SONG 18 | Nine BE words, 18 bytes. Word0 MIDI resource ID; word3 signed semitone transpose. Other seven words are uninterpreted metadata in this DOS loader. No embedded samples or channel-pointer structure |
| MIDI 20 | Standard MIDI File framing, BE chunk lengths/words; details below |
| INST 16 | Not shipped. Runtime `struct Instr`, `Sample`, FM register patches and per-channel instrument/priority maps are compiled into the executable; their memory layouts are not file formats |

PCM has **no sample rate, loop metadata or volume field** in these resources. Playback
pitch/step, loop behavior, offsets and device-specific volume come from compiled
descriptors and sound drivers. A reference PCM expansion is unsigned 8-bit centered
at 128; choosing a WAV sample rate would require the playback context.

SMF: `MThd`, BE u32 length6, BE u16 format/track_count/division; then track_count
`MTrk`, BE u32 length, that many event bytes. Delta times and meta/sysex lengths
use 1–4 byte VLQs, high bit continuation, seven payload bits per byte. Channel
events 8n/9n/An/Bn/En use two data bytes, Cn/Dn one; data bytes <128. Running status
reuses the previous channel status when a data byte appears without status. FF
meta events carry type/VLQ length/data; 2F length0 ends each shipped track. F0/F7
sysex carry VLQ length/data. The reference reader rejects unverified other system
statuses; they do not occur in the shipped streams. Tempo meta51 is microseconds
per quarter note; metrical division is ticks per quarter note (high bit clear).
All 30 shipped streams are format1, division240 or480, with complete chunks and terminating tracks; song
metadata references a closed set of those 30 IDs. DOS sound-device scheduling and
unsupported MIDI behavior are separate from decoding the files.

## External FONT1..FONT4

These are Macintosh-style bitmap font bodies, BE words, read by `font_ReadFont`;
**not** the DOS hardware raw-glyph font records or every kind-11 FONT resource.

| Offset | BE word | Consumer meaning |
| --- | --- | --- |
| 0 | fontType | Bit2000h clear means proportional; preserve other bits |
| 2,4 | firstChar,lastChar | Character range; table count C=`last−first+3` |
| 6 | widMax | Fixed-width advance/max width in pixels |
| 8 | kernMax i16 | Negative selects the special no-bearing/+1 advance branch |
| 10 | nDescent i16 | Read, not used by the text-image loop |
| 12,14 | fRectWidth,fRectHeight | Raster bounds in pixels |
| 16 | owTLoc | Read; DOS locates tables sequentially instead of seeking here |
| 18,20,22 | ascent,descent,leading | Pixel metrics; line height is leading+fRectHeight−1 |
| 24 | rowWords | Raster row stride is 2*rowWords bytes |
| 26 | bytes | Image: `2*rowWords*fRectHeight` bytes, MSB-first 1-bit rows |
| after image | C BE u16 | Bit-column locations; glyph i is `[loc[i],loc[i+1])` |
| after locations | C BE u16 | Offset/width words; FFFF missing, high byte bearing, low byte advance |
| remainder | bytes | Unread tail; preserve as uninterpreted data |

DOS glyph lookup indexes table by character byte (firstChar is zero in these files),
with missing-glyph index `last−first+1`. The font image builder **skips its first
raster row** and draws fRectHeight−1 rows. When kernMax<0, use x bearing0 and add1
to advance; otherwise bearing is kernMax+offset's unsigned high byte. Fixed fonts
use widMax for advance. Loader rejects fRectHeight>16; the reader exposes the header
without pretending that arbitrary large fonts are accepted by DOS.
There is no character-range check before the original width-table index; FONT3
bytes above its declared range must not be assumed to receive a safe fallback.

| File | Total bytes | lastChar | rowWords | fRectHeight | Unread bytes |
| --- | --- | --- | --- | --- | --- |
| FONT1 | 2950 | 255 | 56 | 10 | 772 |
| FONT2 | 2930 | 255 | 55 | 10 | 772 |
| FONT3 | 3198 | **216** | 68 | 15 | 256 |
| FONT4 | 3326 | 255 | 68 | 11 | 772 |

SHARED kind11 IDs2/3 have the same decoded header/image/tables as FONT1/FONT2,
respectively, with 516-byte unread tails. IDs0/1 use a different unestablished
font encoding; no DOS consumer is claimed. They remain raw payloads with an explicit
unresolved marker, not falsely parsed as FONT1-format bodies.

## Configuration and other filesystem traffic

Source: [dos_config.c](../src/startup/dos_config.c), `ReadWord`, `SkipWords`,
`ReadConfig`. SIMANT.CFG is a text byte stream. The shipped 32 bytes are the two
lines `Display Mode: V` and `Sound Mode: 6`, each CRLF terminated. The labels are
**skipped tokens**, not parsed keys. Skip two whitespace-delimited tokens, consume
one following display byte; skip two more tokens and consume one sound byte.
ReadWord consumes exactly **one** terminating whitespace byte. Thus multiple spaces
before the display byte are not generally interchangeable with one; the raw mode
read does not skip whitespace. Trailing input is ignored by DOS.

| Display byte | Internal mode |
| --- | --- |
| ? | −1 auto-detect |
| E | 0 high EGA |
| T | 2 Tandy |
| H | 3 Hercules |
| e | 4 low EGA |
| M | 5 monochrome EGA |
| m | 7 VGA monochrome |
| V | 8 VGA planar |

A sound ASCII digit selects driver0..9; any nondigit leaves −1 (auto selection).
ReadConfig does not write the file. Command-line `/d2` can select mode6 but `2`
is **not** accepted in the configuration display byte. Device availability and
the `/s9` out-of-domain issue are separate from syntax.

| File/category | DOS use / format scope |
| --- | --- |
| LANGUAGE.DAT/.NDX | Optional language override; same container. Absent in shipped corpus |
| LRSHARE and graphics-prefix pairs | Same container; selected by display mode, mostly absent. No invented alternate payload proof |
| INSTALL.EXE | Opened five times and closed to check DOS file-handle availability. **No content is read by this startup check**; installer executable format is not a game data contract |
| SIMANT.EXE | Runtime overlay loading, DOS MZ/RTLink image, covered by [exe-format.md](exe-format.md), not a portable resource database |
| RALLOC.DMP | Append/create diagnostic text from `mem_dump_heap` in [ralloc.c](../src/memory/ralloc.c): timestamp, free/used space, handles, and per-handle/per-location records; no game reader/save semantics |
| User-chosen save names | FileSelect normalizes the basename to at most eight characters, replaces spaces/commas with `_`, truncates at first dot, and appends `.ant`. Same headerless stream; no extension/version dispatch |
| INFO.EXE, READ.ME | No canonical game content-reader found. They are ancillary shipped files, not undocumented game payload formats |
| `.adp` strings in compiled sample descriptors | Diagnostic sample names; loading uses SOUND kind5 IDs, not separate ADP filesystem reads |
| UnpackFileOpen/Read/Close | Generic raw LZSS file-stream API in lzss.asm, no magic/size prefix in that API. No canonical game caller/shipped filename identified; not evidence for another packaged format |

RALLOC.DMP consists of appended text dumps. Each begins `Ralloc dump at ` plus
free-form location/diagnostic text and an asctime timestamp, followed by summary
lines for space and handle counts, `By handles:`, rows, then `By location:`, rows.
CRLF versus LF is text-mode transport, not a binary record boundary. A handle row
has `SSSS:OOOO->SSSS:OOOO: size=DECIMAL, type=LOCKTYPE age=DECIMAL name=TEXT`.
A location row has the same prefix (or `----:----` before the arrow), then
`size=HEX_PARAGRAPHS, DECIMAL_BYTES, type=LOCKTYPE age=DECIMAL name=TEXT`.
LOCK is space or `*`; TYPE is the allocator's textual type name. Sizes in summary
and handle rows are bytes; location bytes must equal paragraphs*16. Age is the
allocator age counter difference, **not wall-clock seconds**. The reader parses
every allocation row, retains header text, and rejects unexplained section lines.
The oracle-locked diagnostic is a historical artifact, not proof of current
runtime resource extents.

## Explicit remaining format uncertainty

The census labels every wholly unestablished active payload: **SHARED (9,1001),
(11,0), (11,1)**. Partial uncertainties are retained as bytes/words: NDX spare
statistics, DAT non-length header fields and 256-byte tails, window unknown spans
and text tails, SONG's unused seven words, palette1's two trailing bytes,
external-font unread tails (and kind11 2/3 tails), picture header bytes3..7,
packed-picture Q's general authoring meaning, SaveRec99's interior table span,
`casteButtonState`/`modeButtonState` (only initialization and save transfers found),
the 160/192-byte sprite banks' precise correspondence.
Missing MONOANT/TDYGANT/LCEGANT/L256ANT
and LRSHARE packages block exhaustive alternate-mode verification. Absent resource
kinds have no invented wire spec. These are precise limits of this deliverable;
successfully recalling a blob is not evidence that its purpose is understood.

## SaveRec appendix

Generated from the current canonical table and existing semantic registries. Indices
are zero based. Offset is cumulative from byte0. `size` and `count` are the original
descriptor's transfer shape, **not** universal semantic types. Meanings are short
registry summaries; follow the linked registry entry (identified by symbol) for
units, sentinels, overloads and outstanding hypotheses. Source links cover the small
set of UI/control fields not represented as global records in those registries.
The test enforces exact agreement with all 307 canonical descriptors.

| Index | Offset | Size | Count | Symbol / view | Meaning and evidence |
| --- | --- | --- | --- | --- | --- |
| 0 | 0 | 1 | 8192 | `MapA` | Terrain tile ID for surface, plane 0 or 1. [world: MapA](../evidence/semantic/world-model/fields.json) |
| 1 | 8192 | 1 | 4096 | `MapB` | Terrain tile ID for black nest, plane 2. [world: MapB](../evidence/semantic/world-model/fields.json) |
| 2 | 12288 | 1 | 4096 | `MapR` | Terrain tile ID for red nest, plane 3. [world: MapR](../evidence/semantic/world-model/fields.json) |
| 3 | 16384 | 1 | 4096 | `ExitMapB` | Nest exit potential: movement chooses larger neighboring values for outward travel and nonzero lower/equal values for inward travel. [world: ExitMapB](../evidence/semantic/world-model/fields.json) |
| 4 | 20480 | 1 | 4096 | `ExitMapR` | Nest exit potential: movement chooses larger neighboring values for outward travel and nonzero lower/equal values for inward travel. [world: ExitMapR](../evidence/semantic/world-model/fields.json) |
| 5 | 24576 | 1 | 1000 | `AlistX` | surface list horizontal tile coordinate, indexed by list slot; not an ant identity. [ant: AlistX](../evidence/semantic/ant-model/fields.json) |
| 6 | 25576 | 1 | 1000 | `AlistY` | surface list vertical tile coordinate, indexed by list slot. [ant: AlistY](../evidence/semantic/ant-model/fields.json) |
| 7 | 26576 | 1 | 1000 | `AlistM` | surface list behaviour mode, indexed by the same slot as T/X/Y/S; dispatch is plane- and colony-dependent. [ant: AlistM](../evidence/semantic/ant-model/fields.json) |
| 8 | 27576 | 1 | 1000 | `AlistT` | surface list packed type/direction byte; zero marks removed slot. [ant: AlistT](../evidence/semantic/ant-model/fields.json) |
| 9 | 28576 | 1 | 1000 | `AlistS` | surface list mode-dependent scratch byte, not a direction: surface scent countdown or fight winner; black nesting also packs egg age and a phase bit. [ant: AlistS](../evidence/semantic/ant-model/fields.json) |
| 10 | 29576 | 1 | 500 | `BlistX` | black nest list horizontal tile coordinate, indexed by list slot; not an ant identity. [ant: BlistX](../evidence/semantic/ant-model/fields.json) |
| 11 | 30076 | 1 | 500 | `BlistY` | black nest list vertical tile coordinate, indexed by list slot. [ant: BlistY](../evidence/semantic/ant-model/fields.json) |
| 12 | 30576 | 1 | 500 | `BlistM` | black nest list behaviour mode, indexed by the same slot as T/X/Y/S; dispatch is plane- and colony-dependent. [ant: BlistM](../evidence/semantic/ant-model/fields.json) |
| 13 | 31076 | 1 | 500 | `BlistT` | black nest list packed type/direction byte; zero marks removed slot. [ant: BlistT](../evidence/semantic/ant-model/fields.json) |
| 14 | 31576 | 1 | 500 | `BlistS` | black nest list mode-dependent scratch byte, not a direction: surface scent countdown or fight winner; black nesting also packs egg age and a phase bit. [ant: BlistS](../evidence/semantic/ant-model/fields.json) |
| 15 | 32076 | 1 | 500 | `RlistX` | red nest list horizontal tile coordinate, indexed by list slot; not an ant identity. [ant: RlistX](../evidence/semantic/ant-model/fields.json) |
| 16 | 32576 | 1 | 500 | `RlistY` | red nest list vertical tile coordinate, indexed by list slot. [ant: RlistY](../evidence/semantic/ant-model/fields.json) |
| 17 | 33076 | 1 | 500 | `RlistM` | red nest list behaviour mode, indexed by the same slot as T/X/Y/S; dispatch is plane- and colony-dependent. [ant: RlistM](../evidence/semantic/ant-model/fields.json) |
| 18 | 33576 | 1 | 500 | `RlistT` | red nest list packed type/direction byte; zero marks removed slot. [ant: RlistT](../evidence/semantic/ant-model/fields.json) |
| 19 | 34076 | 1 | 500 | `RlistS` | red nest list mode-dependent scratch byte, not a direction: surface scent countdown or fight winner; black nesting also packs egg age and a phase bit. [ant: RlistS](../evidence/semantic/ant-model/fields.json) |
| 20 | 34576 | 1 | 2048 | `PherMapA` | surface alarm. [world: PherMapA](../evidence/semantic/world-model/fields.json) |
| 21 | 36624 | 1 | 2048 | `PherMapBN` | black nest/homing scent. [world: PherMapBN](../evidence/semantic/world-model/fields.json) |
| 22 | 38672 | 1 | 2048 | `PherMapBT` | black trail/foraging scent. [world: PherMapBT](../evidence/semantic/world-model/fields.json) |
| 23 | 40720 | 1 | 2048 | `PherMapRN` | red nest/homing scent. [world: PherMapRN](../evidence/semantic/world-model/fields.json) |
| 24 | 42768 | 1 | 2048 | `PherMapRT` | red trail/foraging scent. [world: PherMapRT](../evidence/semantic/world-model/fields.json) |
| 25 | 44816 | 1 | 64 | `HoleMapB` | Entrance correspondence for black nest. [world: HoleMapB](../evidence/semantic/world-model/fields.json) |
| 26 | 44880 | 1 | 64 | `HoleMapR` | Entrance correspondence for red nest. [world: HoleMapR](../evidence/semantic/world-model/fields.json) |
| 27 | 44944 | 1 | 192 | `YMapPopB` | Yard patch population/intensity byte for black/red colonies. [yard: YMapPopB](../evidence/semantic/yard-model/fields.json) |
| 28 | 45136 | 1 | 192 | `YMapPopR` | Yard patch population/intensity byte for black/red colonies. [yard: YMapPopR](../evidence/semantic/yard-model/fields.json) |
| 29 | 45328 | 2 | 192 | `YMapSeeds` | Per-yard-patch seed passed into RandWorld. [world: YMapSeeds](../evidence/semantic/world-model/fields.json) |
| 30 | 45712 | 4 | 1 | `BAntsEaten` | Ant losses attributed to creature feeding in current source; full attribution/lifetime not reviewed. [ant: BAntsEaten](../evidence/semantic/ant-model/fields.json) |
| 31 | 45716 | 4 | 1 | `BAntsExpired` | Expiration counter; red nest increments by colony, surface DoAntSimA increments BAntsExpired for either colour (preserved asymmetry). [ant: BAntsExpired](../evidence/semantic/ant-model/fields.json) |
| 32 | 45720 | 4 | 1 | `BAntsKilled` | Combat loss count for colony; GetWinner increments losing side, Invincible special path increments red directly. [ant: BAntsKilled](../evidence/semantic/ant-model/fields.json) |
| 33 | 45724 | 4 | 1 | `BirdDelay` | Earliest bird spawn/retry iteration. [yard: BirdDelay](../evidence/semantic/yard-model/fields.json) |
| 34 | 45728 | 4 | 1 | `BoyMsgCnt` | Expiry time of boy speech balloon. [yard: BoyMsgCnt](../evidence/semantic/yard-model/fields.json) |
| 35 | 45732 | 4 | 1 | `CatDelay` | Absolute earliest cat retry/respawn time. [yard: CatDelay](../evidence/semantic/yard-model/fields.json) |
| 36 | 45736 | 4 | 1 | `DogBarkDelay` | Earliest next bark timestamp. [yard: DogBarkDelay](../evidence/semantic/yard-model/fields.json) |
| 37 | 45740 | 4 | 1 | `GameTime` | Elapsed count of DoAntSim calls, incremented once even on a call that sets game-over. [ant: GameTime](../evidence/semantic/ant-model/fields.json) |
| 38 | 45744 | 4 | 1 | `OverallScore` | Cached score returned by CalcScore for dialogs. [yard: OverallScore](../evidence/semantic/yard-model/fields.json) |
| 39 | 45748 | 4 | 1 | `RAntsEaten` | Ant losses attributed to creature feeding in current source; full attribution/lifetime not reviewed. [ant: RAntsEaten](../evidence/semantic/ant-model/fields.json) |
| 40 | 45752 | 4 | 1 | `RAntsExpired` | Expiration counter; red nest increments by colony, surface DoAntSimA increments BAntsExpired for either colour (preserved asymmetry). [ant: RAntsExpired](../evidence/semantic/ant-model/fields.json) |
| 41 | 45756 | 4 | 1 | `RAntsKilled` | Combat loss count for colony; GetWinner increments losing side, Invincible special path increments red directly. [ant: RAntsKilled](../evidence/semantic/ant-model/fields.json) |
| 42 | 45760 | 4 | 1 | `TileTotXB` | Accumulated x coordinate sum associated with counted dug cells in B nest; When count>1, FillDirt subtracts coordinates with a zero floor and decrements count. [world: TileTotXB](../evidence/semantic/world-model/fields.json) |
| 43 | 45764 | 4 | 1 | `TileTotXR` | Accumulated x coordinate sum associated with counted dug cells in R nest; When count>1, FillDirt subtracts coordinates with a zero floor and decrements count. [world: TileTotXR](../evidence/semantic/world-model/fields.json) |
| 44 | 45768 | 4 | 1 | `TileTotYB` | Accumulated y coordinate sum associated with counted dug cells in B nest; When count>1, FillDirt subtracts coordinates with a zero floor and decrements count. [world: TileTotYB](../evidence/semantic/world-model/fields.json) |
| 45 | 45772 | 4 | 1 | `TileTotYR` | Accumulated y coordinate sum associated with counted dug cells in R nest; When count>1, FillDirt subtracts coordinates with a zero floor and decrements count. [world: TileTotYR](../evidence/semantic/world-model/fields.json) |
| 46 | 45776 | 4 | 1 | `TotalEggsDiedB` | Black egg losses counted by selected hatching-failure and theft paths; not every deletion has been proven accounted. [ant: TotalEggsDiedB](../evidence/semantic/ant-model/fields.json) |
| 47 | 45780 | 4 | 1 | `TotalEggsLaidB` | Black egg-laying attempts counted after PlaceEggB call, not necessarily successfully inserted eggs when list full. [ant: TotalEggsLaidB](../evidence/semantic/ant-model/fields.json) |
| 48 | 45784 | 4 | 1 | `AMapPnt` | Remembered surface view center, two i16 tile coordinates x,y. [DOS source](../src/ui/map_scrolling.c) |
| 49 | 45788 | 4 | 1 | `BMapPnt` | Remembered black-nest view center, two i16 tile coordinates x,y. [DOS source](../src/ui/map_scrolling.c) |
| 50 | 45792 | 4 | 1 | `CurYardPnt` | Current fully simulated yard patch, independent of viewed YMapPnt. [yard: CurYardPnt](../evidence/semantic/yard-model/fields.json) |
| 51 | 45796 | 4 | 1 | `LastBlackEgg` | Most recent candidate egg-laying tile [0]=x,[1]=y; updated when queen-tail candidate is in bounds, before random laying test. [ant: LastBlackEgg](../evidence/semantic/ant-model/fields.json) |
| 52 | 45800 | 4 | 1 | `LastFoodDrop` | Most recent requested center for AddFood placement; may have placed no food because attempts are rejected. [world: LastFoodDrop](../evidence/semantic/world-model/fields.json) |
| 53 | 45804 | 4 | 1 | `LastNewExitB` | Most recently created nest exit (nest x,0) for B. [world: LastNewExitB](../evidence/semantic/world-model/fields.json) |
| 54 | 45808 | 4 | 1 | `LastNewExitR` | Most recently created nest exit (nest x,0) for R. [world: LastNewExitR](../evidence/semantic/world-model/fields.json) |
| 55 | 45812 | 4 | 1 | `LastNewHoleB` | Most recently created surface hole (surface x,y) for B. [world: LastNewHoleB](../evidence/semantic/world-model/fields.json) |
| 56 | 45816 | 4 | 1 | `LastNewHoleR` | Most recently created surface hole (surface x,y) for R. [world: LastNewHoleR](../evidence/semantic/world-model/fields.json) |
| 57 | 45820 | 4 | 1 | `LastRedEgg` | Most recent candidate egg-laying tile [0]=x,[1]=y; updated when queen-tail candidate is in bounds, before random laying test. [ant: LastRedEgg](../evidence/semantic/ant-model/fields.json) |
| 58 | 45824 | 4 | 1 | `MapPnt` | Current edit viewport origin, two i16 tile coordinates x,y. [DOS source](../src/ui/map_scrolling.c) |
| 59 | 45828 | 4 | 1 | `RMapPnt` | Remembered red-nest view center, two i16 tile coordinates x,y. [DOS source](../src/ui/map_scrolling.c) |
| 60 | 45832 | 4 | 1 | `YMapPnt` | Selected yard patch, two i16 coordinates x,y; distinct from current simulated patch. [DOS source](../src/ui/view_commands.c) |
| 61 | 45836 | 1 | 50 | `SwarmXB` | Signed pixel displacement of a drawn swarm sprite from SwarmCentX. [ant: SwarmXB](../evidence/semantic/ant-model/fields.json) |
| 62 | 45886 | 1 | 50 | `SwarmXR` | Signed pixel displacement of a drawn swarm sprite from SwarmCentX. [ant: SwarmXR](../evidence/semantic/ant-model/fields.json) |
| 63 | 45936 | 1 | 50 | `SwarmYB` | Signed pixel displacement of a drawn swarm sprite from SwarmCentY. [ant: SwarmYB](../evidence/semantic/ant-model/fields.json) |
| 64 | 45986 | 1 | 50 | `SwarmYR` | Signed pixel displacement of a drawn swarm sprite from SwarmCentY. [ant: SwarmYR](../evidence/semantic/ant-model/fields.json) |
| 65 | 46036 | 1 | 100 | `DeadX` | Surface corpse eviction ring coordinate indexed by shared DdPtr. [ant: DeadX](../evidence/semantic/ant-model/fields.json) |
| 66 | 46136 | 1 | 100 | `DeadY` | Surface corpse eviction ring coordinate indexed by shared DdPtr. [ant: DeadY](../evidence/semantic/ant-model/fields.json) |
| 67 | 46236 | 1 | 10 | `LionListM` | Ant-lion execution state per list slot. [yard: LionListM](../evidence/semantic/yard-model/fields.json) |
| 68 | 46246 | 1 | 10 | `LionListS` | Ant-lion active animation hold countdown. [yard: LionListS](../evidence/semantic/yard-model/fields.json) |
| 69 | 46256 | 1 | 10 | `LionListT` | Ant-lion centre-tile animation offset added to 0x38. [yard: LionListT](../evidence/semantic/yard-model/fields.json) |
| 70 | 46266 | 1 | 10 | `LionListX` | Ant-lion pit centre surface tile coordinates. [yard: LionListX](../evidence/semantic/yard-model/fields.json) |
| 71 | 46276 | 1 | 10 | `LionListY` | Ant-lion pit centre surface tile coordinates. [yard: LionListY](../evidence/semantic/yard-model/fields.json) |
| 72 | 46286 | 1 | 100 | `RxTab` | Tracked rain-drop x tile coordinate for each of 100 droplet slots. [world: RxTab](../evidence/semantic/world-model/fields.json) |
| 73 | 46386 | 1 | 100 | `RyTab` | Tracked rain-drop y tile coordinate for each of 100 droplet slots. [world: RyTab](../evidence/semantic/world-model/fields.json) |
| 74 | 46486 | 2 | 3 | `casteLevels` | Three u16 triangular-control fractions (denominator65535); converted to IdealCaste. [DOS source](../src/ui/colony_controls.c) |
| 75 | 46492 | 2 | 12 | `casteSetLevels` | Four sets of three u16 caste triangular-control fractions (denominator65535). [DOS source](../src/ui/colony_controls.c) |
| 76 | 46516 | 2 | 3 | `modeLevels` | Three unsigned16 fractional targets: forage,dig,nest. [ant: modeLevels](../evidence/semantic/ant-model/fields.json) |
| 77 | 46522 | 2 | 12 | `modeSetLevels` | Four sets of three u16 activity triangular-control fractions (denominator65535). [DOS source](../src/ui/colony_controls.c) |
| 78 | 46546 | 2 | 6 | `CastePopB` | Census groups: [0] eggs, [1] worker forms1/2/3/5, [2] soldier forms6/7/9, [3] caste4, [4] caste8, [5] queen heads12; excludes queen tails13 and fight14. [ant: CastePopB](../evidence/semantic/ant-model/fields.json) |
| 79 | 46558 | 2 | 6 | `CastePopR` | Census groups: [0] eggs, [1] worker forms1/2/3/5, [2] soldier forms6/7/9, [3] caste4, [4] caste8, [5] queen heads12; excludes queen tails13 and fight14. [ant: CastePopR](../evidence/semantic/ant-model/fields.json) |
| 80 | 46570 | 2 | 12 | `GrassMap` | Unvisited mowing cells packed as 12 column words. [yard: GrassMap](../evidence/semantic/yard-model/fields.json) |
| 81 | 46594 | 2 | 64 | `H_ADead` | History snapshots of black cumulative expiry/predation/fight counters, respectively. [yard: H_ADead](../evidence/semantic/yard-model/fields.json) |
| 82 | 46722 | 2 | 64 | `H_BFood` | History samples of stored black/red nest food. [yard: H_BFood](../evidence/semantic/yard-model/fields.json) |
| 83 | 46850 | 2 | 64 | `H_BHeal` | History samples of black/red colony health. [yard: H_BHeal](../evidence/semantic/yard-model/fields.json) |
| 84 | 46978 | 2 | 64 | `H_BPop` | History samples of total black/red colony population. [yard: H_BPop](../evidence/semantic/yard-model/fields.json) |
| 85 | 47106 | 2 | 64 | `H_FDead` | History snapshots of black cumulative expiry/predation/fight counters, respectively. [yard: H_FDead](../evidence/semantic/yard-model/fields.json) |
| 86 | 47234 | 2 | 64 | `H_FoodA` | History of surface food count. [yard: H_FoodA](../evidence/semantic/yard-model/fields.json) |
| 87 | 47362 | 2 | 64 | `H_PDead` | History snapshots of black cumulative expiry/predation/fight counters, respectively. [yard: H_PDead](../evidence/semantic/yard-model/fields.json) |
| 88 | 47490 | 2 | 64 | `H_RFood` | History samples of stored black/red nest food. [yard: H_RFood](../evidence/semantic/yard-model/fields.json) |
| 89 | 47618 | 2 | 64 | `H_RHeal` | History samples of black/red colony health. [yard: H_RHeal](../evidence/semantic/yard-model/fields.json) |
| 90 | 47746 | 2 | 64 | `H_RPop` | History samples of total black/red colony population. [yard: H_RPop](../evidence/semantic/yard-model/fields.json) |
| 91 | 47874 | 2 | 4 | `IdealCaste` | Relative desired population weights for worker,soldier,caste4,caste8 in that order. [ant: IdealCaste](../evidence/semantic/ant-model/fields.json) |
| 92 | 47882 | 2 | 6 | `ModePopB` | [0]=modes2+3 (forage/return-food);[1]=4+5 (dig);[2]=1 (nest);[3]=7 (attack);[4]=12 (defend);[5]=6 (recruited). [ant: ModePopB](../evidence/semantic/ant-model/fields.json) |
| 93 | 47894 | 2 | 6 | `ModePopR` | [0]=modes2+3 (forage/return-food);[1]=4+5 (dig);[2]=1 (nest);[3]=7 (attack);[4]=12 (defend);[5]=6 (recruited). [ant: ModePopR](../evidence/semantic/ant-model/fields.json) |
| 94 | 47906 | 2 | 6 | `PillarMap` | Six-slot ring retaining underlying terrain along creature path. [yard: PillarMap](../evidence/semantic/yard-model/fields.json) |
| 95 | 47918 | 2 | 3 | `SowDir` | Small surface creature eight-way heading. [yard: SowDir](../evidence/semantic/yard-model/fields.json) |
| 96 | 47924 | 2 | 3 | `SowSave` | Terrain tile saved beneath each small moving creature. [yard: SowSave](../evidence/semantic/yard-model/fields.json) |
| 97 | 47930 | 2 | 3 | `SowX` | Positions of small moving surface creatures rendered through SowTab. [yard: SowX](../evidence/semantic/yard-model/fields.json) |
| 98 | 47936 | 2 | 3 | `SowY` | Positions of small moving surface creatures rendered through SowTab. [yard: SowY](../evidence/semantic/yard-model/fields.json) |
| 99 | 47942 | 2 | 10 | `(HistGraphColors + 20)` | 20-byte interior table span; semantic purpose unresolved, retain raw words. [DOS source](../src/simulation/tables.c) |
| 100 | 47962 | 2 | 6 | `OptionStates` | Six adjacent option words, beginning at object whose declared byte extent is two. [yard: OptionStates](../evidence/semantic/yard-model/fields.json) |
| 101 | 47974 | 2 | 1 | `AntsEatenByLions` | Completed ant-lion activity cycles, including cycles triggered by food/pebble displacement. [yard: AntsEatenByLions](../evidence/semantic/yard-model/fields.json) |
| 102 | 47976 | 2 | 1 | `BColoniesKilled` | Yard colony loss tally; ant family records storage/save membership, yard family owns all ecological conditions. [ant: BColoniesKilled](../evidence/semantic/ant-model/fields.json) |
| 103 | 47978 | 2 | 1 | `BColoniesStarted` | Yard colony creation tally; ant family records storage/save membership, yard family owns all ecological conditions. [ant: BColoniesStarted](../evidence/semantic/ant-model/fields.json) |
| 104 | 47980 | 2 | 1 | `Barrier` | Largest surface tile value accepted by ordinary ant movement comparison; set with the loaded terrain set. [world: Barrier](../evidence/semantic/world-model/fields.json) |
| 105 | 47982 | 2 | 1 | `BirdFrame` | Alternating bird wing animation frame. [yard: BirdFrame](../evidence/semantic/yard-model/fields.json) |
| 106 | 47984 | 2 | 1 | `BirdGoalX` | Bird position or target in yard picture pixels. [yard: BirdGoalX](../evidence/semantic/yard-model/fields.json) |
| 107 | 47986 | 2 | 1 | `BirdGoalY` | Bird position or target in yard picture pixels. [yard: BirdGoalY](../evidence/semantic/yard-model/fields.json) |
| 108 | 47988 | 2 | 1 | `BirdOn` | Bird state. [yard: BirdOn](../evidence/semantic/yard-model/fields.json) |
| 109 | 47990 | 2 | 1 | `BirdX` | Bird position or target in yard picture pixels. [yard: BirdX](../evidence/semantic/yard-model/fields.json) |
| 110 | 47992 | 2 | 1 | `BirdY` | Bird position or target in yard picture pixels. [yard: BirdY](../evidence/semantic/yard-model/fields.json) |
| 111 | 47994 | 2 | 1 | `BlackLost` | Short-term black combat-loss counter incremented by GetWinner; distinct from long BAntsKilled. [ant: BlackLost](../evidence/semantic/ant-model/fields.json) |
| 112 | 47996 | 2 | 1 | `BlkQueens` | Working count of nest queen heads/tails maintained by construction and adjacency-loss paths; separate from census slot5. [ant: BlkQueens](../evidence/semantic/ant-model/fields.json) |
| 113 | 47998 | 2 | 1 | `BlkWarnHealth` | Black colony low-health warning threshold, percent (default30). [DOS source](../src/simulation/tutorial.c) |
| 114 | 48000 | 2 | 1 | `BoyDir` | Boy four-way heading. [yard: BoyDir](../evidence/semantic/yard-model/fields.json) |
| 115 | 48002 | 2 | 1 | `BoyFrame` | Boy sprite selector shared by indoor scripts/outdoor movement. [yard: BoyFrame](../evidence/semantic/yard-model/fields.json) |
| 116 | 48004 | 2 | 1 | `BoyHere` | Boy outside activity phase, also short-lived visibility at house doorway. [yard: BoyHere](../evidence/semantic/yard-model/fields.json) |
| 117 | 48006 | 2 | 1 | `BoyMessOn` | Boy speech balloon visible flag. [yard: BoyMessOn](../evidence/semantic/yard-model/fields.json) |
| 118 | 48008 | 2 | 1 | `BoyMsgOffset` | Boy speech string index. [yard: BoyMsgOffset](../evidence/semantic/yard-model/fields.json) |
| 119 | 48010 | 2 | 1 | `BoyPx` | Boy yard-patch location derived from pixel position. [yard: BoyPx](../evidence/semantic/yard-model/fields.json) |
| 120 | 48012 | 2 | 1 | `BoyPy` | Boy yard-patch location derived from pixel position. [yard: BoyPy](../evidence/semantic/yard-model/fields.json) |
| 121 | 48014 | 2 | 1 | `BoyStandCnt` | Remaining outdoor standing frames. [yard: BoyStandCnt](../evidence/semantic/yard-model/fields.json) |
| 122 | 48016 | 2 | 1 | `BoyTurnCnt` | Outside-boy random heading-change countdown. [yard: BoyTurnCnt](../evidence/semantic/yard-model/fields.json) |
| 123 | 48018 | 2 | 1 | `BoyWait` | Stored boy-associated word with no simulation read in current canonical C. [yard: BoyWait](../evidence/semantic/yard-model/fields.json) |
| 124 | 48020 | 2 | 1 | `BoyX` | Boy anchor position in yard picture pixels. [yard: BoyX](../evidence/semantic/yard-model/fields.json) |
| 125 | 48022 | 2 | 1 | `BoyY` | Boy anchor position in yard picture pixels. [yard: BoyY](../evidence/semantic/yard-model/fields.json) |
| 126 | 48024 | 2 | 1 | `BpopT` | Sum of census groups1..5, excludes eggs, tails and fights; active yellow ant enters CountAnts only when MeMode==0. [ant: BpopT](../evidence/semantic/ant-model/fields.json) |
| 127 | 48026 | 2 | 1 | `CatCycle` | Cat update/animation age. [yard: CatCycle](../evidence/semantic/yard-model/fields.json) |
| 128 | 48028 | 2 | 1 | `CatDir` | Cat eight-way heading constrained to east/west by SimCat. [yard: CatDir](../evidence/semantic/yard-model/fields.json) |
| 129 | 48030 | 2 | 1 | `CatFrame` | Cat sprite/frame selector. [yard: CatFrame](../evidence/semantic/yard-model/fields.json) |
| 130 | 48032 | 2 | 1 | `CatOn` | Cat presence/animation state. [yard: CatOn](../evidence/semantic/yard-model/fields.json) |
| 131 | 48034 | 2 | 1 | `CatX` | Cat position in yard picture coordinates. [yard: CatX](../evidence/semantic/yard-model/fields.json) |
| 132 | 48036 | 2 | 1 | `CatY` | Cat position in yard picture coordinates. [yard: CatY](../evidence/semantic/yard-model/fields.json) |
| 133 | 48038 | 2 | 1 | `ChaseSpid` | Black defenders steer toward spider rather than the fuzzy player location. [yard: ChaseSpid](../evidence/semantic/yard-model/fields.json) |
| 134 | 48040 | 2 | 1 | `ClearRainFlag` | One-shot rain-drop cleanup latch; DoWater sets during rain, clears when rain stops. [DOS source](../src/simulation/food_water_counts.c) |
| 135 | 48042 | 2 | 1 | `ColonyTotalBlack` | Count of occupied yard colonies, including current patch only when adult census>0. [ant: ColonyTotalBlack](../evidence/semantic/ant-model/fields.json) |
| 136 | 48044 | 2 | 1 | `ColonyTotalRed` | Count of occupied yard colonies, including current patch only when adult census>0. [ant: ColonyTotalRed](../evidence/semantic/ant-model/fields.json) |
| 137 | 48046 | 2 | 1 | `ColonyUpdateFlag` | Dirty flag for yard colony rendering. [yard: ColonyUpdateFlag](../evidence/semantic/yard-model/fields.json) |
| 138 | 48048 | 2 | 1 | `CurEditMode` | Edit selector (edit-mode domain); tool IDs are separate. [game domains](../evidence/semantic/game-model/fields.json) |
| 139 | 48050 | 2 | 1 | `CurExpTool` | Experimental tool id. [yard: CurExpTool](../evidence/semantic/yard-model/fields.json) |
| 140 | 48052 | 2 | 1 | `CurGameTool` | Normal play interaction tool. [yard: CurGameTool](../evidence/semantic/yard-model/fields.json) |
| 141 | 48054 | 2 | 1 | `CurGameType` | Current scenario selector. [yard: CurGameType](../evidence/semantic/yard-model/fields.json) |
| 142 | 48056 | 2 | 1 | `Cycle` | Simulation phase; DoAntSim increments and wraps after0x1000, not at0x1000. [ant: Cycle](../evidence/semantic/ant-model/fields.json) |
| 143 | 48058 | 2 | 1 | `DdPtr` | Current index of paired corpse-coordinate ring; incremented before new corpse placement. [ant: DdPtr](../evidence/semantic/ant-model/fields.json) |
| 144 | 48060 | 2 | 1 | `DeathCnt` | Spider dying-state countdown; expiry disables spider and drops three foods. [yard: DeathCnt](../evidence/semantic/yard-model/fields.json) |
| 145 | 48062 | 2 | 1 | `DogDir` | Dog motion/animation table index. [yard: DogDir](../evidence/semantic/yard-model/fields.json) |
| 146 | 48064 | 2 | 1 | `DogFrame` | Dog sprite selector. [yard: DogFrame](../evidence/semantic/yard-model/fields.json) |
| 147 | 48066 | 2 | 1 | `DogPx` | Dog yard patch coordinates. [yard: DogPx](../evidence/semantic/yard-model/fields.json) |
| 148 | 48068 | 2 | 1 | `DogPy` | Dog yard patch coordinates. [yard: DogPy](../evidence/semantic/yard-model/fields.json) |
| 149 | 48070 | 2 | 1 | `DogTurnCnt` | Dog heading-change countdown. [yard: DogTurnCnt](../evidence/semantic/yard-model/fields.json) |
| 150 | 48072 | 2 | 1 | `DogX` | Dog anchor in yard picture pixels. [yard: DogX](../evidence/semantic/yard-model/fields.json) |
| 151 | 48074 | 2 | 1 | `DogY` | Dog anchor in yard picture pixels. [yard: DogY](../evidence/semantic/yard-model/fields.json) |
| 152 | 48076 | 2 | 1 | `EatCnt` | Spider feeding delay after consuming a target. [yard: EatCnt](../evidence/semantic/yard-model/fields.json) |
| 153 | 48078 | 2 | 1 | `EatCountB` | Shared fractional food/egg budget. [ant: EatCountB](../evidence/semantic/ant-model/fields.json) |
| 154 | 48080 | 2 | 1 | `EatCountR` | Shared fractional food/egg budget. [ant: EatCountR](../evidence/semantic/ant-model/fields.json) |
| 155 | 48082 | 2 | 1 | `FlyAwayB` | Countdown controlling reproductive modes14->15->16. [ant: FlyAwayB](../evidence/semantic/ant-model/fields.json) |
| 156 | 48084 | 2 | 1 | `FlyAwayR` | Countdown controlling reproductive modes14->15->16. [ant: FlyAwayR](../evidence/semantic/ant-model/fields.json) |
| 157 | 48086 | 2 | 1 | `FoodA` | Incremental food-unit counter for surface. [world: FoodA](../evidence/semantic/world-model/fields.json) |
| 158 | 48088 | 2 | 1 | `FoodB` | Incremental food-unit counter for B nest. [world: FoodB](../evidence/semantic/world-model/fields.json) |
| 159 | 48090 | 2 | 1 | `FoodR` | Incremental food-unit counter for R nest. [world: FoodR](../evidence/semantic/world-model/fields.json) |
| 160 | 48092 | 2 | 1 | `FootHere` | Boy foot present in current surface patch and outdoor movement throttling flag. [yard: FootHere](../evidence/semantic/yard-model/fields.json) |
| 161 | 48094 | 2 | 1 | `FootX` | Surface foot origin derived from boy pixel remainder and alternating offset. [yard: FootX](../evidence/semantic/yard-model/fields.json) |
| 162 | 48096 | 2 | 1 | `FootY` | Surface foot origin derived from boy pixel remainder and alternating offset. [yard: FootY](../evidence/semantic/yard-model/fields.json) |
| 163 | 48098 | 2 | 1 | `FuzLocX` | Player target for strategic reactions; while on surface initially perturbed by random -2..2 and clamped. [ant: FuzLocX](../evidence/semantic/ant-model/fields.json) |
| 164 | 48100 | 2 | 1 | `FuzLocY` | Player target for strategic reactions; while on surface initially perturbed by random -2..2 and clamped. [ant: FuzLocY](../evidence/semantic/ant-model/fields.json) |
| 165 | 48102 | 2 | 1 | `GamePaused` | Simulation pause flag with movement exception. [yard: GamePaused](../evidence/semantic/yard-model/fields.json) |
| 166 | 48104 | 2 | 1 | `GameSpeed` | User simulation pacing selector. [yard: GameSpeed](../evidence/semantic/yard-model/fields.json) |
| 167 | 48106 | 2 | 1 | `HealthB` | Shared colony nutrition/health level. [ant: HealthB](../evidence/semantic/ant-model/fields.json) |
| 168 | 48108 | 2 | 1 | `HealthR` | Shared colony nutrition/health level. [ant: HealthR](../evidence/semantic/ant-model/fields.json) |
| 169 | 48110 | 2 | 1 | `HistCnt` | Number of counted history samples. [yard: HistCnt](../evidence/semantic/yard-model/fields.json) |
| 170 | 48112 | 2 | 1 | `HistStart` | Next history ring write index. [yard: HistStart](../evidence/semantic/yard-model/fields.json) |
| 171 | 48114 | 2 | 1 | `HouseColonies` | Count of non-current occupied patches satisfying house predicate during colony sweep. [yard: HouseColonies](../evidence/semantic/yard-model/fields.json) |
| 172 | 48116 | 2 | 1 | `InitialLions` | Requested initial ant-lion count after upper clamp; enables random replenishment. [yard: InitialLions](../evidence/semantic/yard-model/fields.json) |
| 173 | 48118 | 2 | 1 | `JustToBeMean` | Remaining red-strategy calls forced to attack. [yard: JustToBeMean](../evidence/semantic/yard-model/fields.json) |
| 174 | 48120 | 2 | 1 | `LastMowX` | Last boy patch coordinates recorded by mowing/return-mower phases. [yard: LastMowX](../evidence/semantic/yard-model/fields.json) |
| 175 | 48122 | 2 | 1 | `LastMowY` | Last boy patch coordinates recorded by mowing/return-mower phases. [yard: LastMowY](../evidence/semantic/yard-model/fields.json) |
| 176 | 48124 | 2 | 1 | `LastThemeSong` | Rotating index of automatic ant theme song. [yard: LastThemeSong](../evidence/semantic/yard-model/fields.json) |
| 177 | 48126 | 2 | 1 | `LayDownQueenMode` | Stored black queens released automatically when1; manual placement mode when0. [ant: LayDownQueenMode](../evidence/semantic/ant-model/fields.json) |
| 178 | 48128 | 2 | 1 | `LessonTemp` | Lesson-dependent snapshot or UI-completion marker. [yard: LessonTemp](../evidence/semantic/yard-model/fields.json) |
| 179 | 48130 | 2 | 1 | `LionIndex` | Ant-lion list traversal bound and insertion index. [yard: LionIndex](../evidence/semantic/yard-model/fields.json) |
| 180 | 48132 | 2 | 1 | `ListIndexA` | Exclusive upper iteration bound for surface list, including tombstones until compaction; not a live population count. [ant: ListIndexA](../evidence/semantic/ant-model/fields.json) |
| 181 | 48134 | 2 | 1 | `ListIndexB` | Exclusive upper iteration bound for black nest list, including tombstones until compaction; not a live population count. [ant: ListIndexB](../evidence/semantic/ant-model/fields.json) |
| 182 | 48136 | 2 | 1 | `ListIndexR` | Exclusive upper iteration bound for red nest list, including tombstones until compaction; not a live population count. [ant: ListIndexR](../evidence/semantic/ant-model/fields.json) |
| 183 | 48138 | 2 | 1 | `MakeMe` | Next black hatchling caste selected as most underrepresented of four normalized caste proportions; fallback slot0 worker when no negative deficit. [ant: MakeMe](../evidence/semantic/ant-model/fields.json) |
| 184 | 48140 | 2 | 1 | `MapMode` | Map content selector used also to gate yard animation/sounds. [yard: MapMode](../evidence/semantic/yard-model/fields.json) |
| 185 | 48142 | 2 | 1 | `MapPlane` | Selected map view plane, distinct from MePlane. [yard: MapPlane](../evidence/semantic/yard-model/fields.json) |
| 186 | 48144 | 2 | 1 | `MeBase` | Player sprite-index addend in DrawEditTile alongside MeType/MeDir/MeEgg. [ant: MeBase](../evidence/semantic/ant-model/fields.json) |
| 187 | 48146 | 2 | 1 | `MeCmd` | Movement command:0 move,1 adjacent object action,2 allow digging,3 target enemy fight,4 target friendly feeding. [ant: MeCmd](../evidence/semantic/ant-model/fields.json) |
| 188 | 48148 | 2 | 1 | `MeColor` | Player colony bit, not display palette index; separates active yellow marker from colony membership. [ant: MeColor](../evidence/semantic/ant-model/fields.json) |
| 189 | 48150 | 2 | 1 | `MeCrazyCnt` | Player obstacle-detour state: -2 initial best-path attempt, -1 best-path-only, nonnegative detour countdown. [ant: MeCrazyCnt](../evidence/semantic/ant-model/fields.json) |
| 190 | 48152 | 2 | 1 | `MeCrazyDir` | Player obstacle-detour direction, passed by address to GetMyRandDirs. [ant: MeCrazyDir](../evidence/semantic/ant-model/fields.json) |
| 191 | 48154 | 2 | 1 | `MeCrazyRot` | Player detour side:0 initial bidirectional search,1 turns clockwise first,-1 turns counterclockwise first. [ant: MeCrazyRot](../evidence/semantic/ant-model/fields.json) |
| 192 | 48156 | 2 | 1 | `MeDir` | Player adult facing direction, separate from MeType; egg age uses MeEgg instead. [ant: MeDir](../evidence/semantic/ant-model/fields.json) |
| 193 | 48158 | 2 | 1 | `MeDis` | Player scent-return distance bookkeeping set from food to last black entrance. [ant: MeDis](../evidence/semantic/ant-model/fields.json) |
| 194 | 48160 | 2 | 1 | `MeEgg` | Player egg maturation/display stage, separate from adult direction. [ant: MeEgg](../evidence/semantic/ant-model/fields.json) |
| 195 | 48162 | 2 | 1 | `MeEggCarried` | Packed egg byte retained after PickupMyEgg removes its list entry; DropMyEgg passes it to AddAntToList. [ant: MeEggCarried](../evidence/semantic/ant-model/fields.json) |
| 196 | 48164 | 2 | 1 | `MeFoodInType` | Pending feeding notification: -1 none,0 picked-up food to eat,3 egg eaten because health<10. [ant: MeFoodInType](../evidence/semantic/ant-model/fields.json) |
| 197 | 48166 | 2 | 1 | `MeGoalPlane` | Destination plane, distinct from present and target plane; SetGoalsY maps plane0 to1. [ant: MeGoalPlane](../evidence/semantic/ant-model/fields.json) |
| 198 | 48168 | 2 | 1 | `MeGoalX` | Requested destination x; updated to moving target for commands>=3. [ant: MeGoalX](../evidence/semantic/ant-model/fields.json) |
| 199 | 48170 | 2 | 1 | `MeGoalY` | Requested destination y; updated to moving target for commands>=3. [ant: MeGoalY](../evidence/semantic/ant-model/fields.json) |
| 200 | 48172 | 2 | 1 | `MeHealth` | Player health/nutrition, independent of colony health. [ant: MeHealth](../evidence/semantic/ant-model/fields.json) |
| 201 | 48174 | 2 | 1 | `MeHealthCntDwn` | Consecutive active-player simulation passes at zero health before death; positive health resets0. [ant: MeHealthCntDwn](../evidence/semantic/ant-model/fields.json) |
| 202 | 48176 | 2 | 1 | `MeLastX` | Player x immediately before a successful movement; reset to current on ResetYellowVars. [ant: MeLastX](../evidence/semantic/ant-model/fields.json) |
| 203 | 48178 | 2 | 1 | `MeLastY` | Player y immediately before a successful movement; reset to current on ResetYellowVars. [ant: MeLastY](../evidence/semantic/ant-model/fields.json) |
| 204 | 48180 | 2 | 1 | `MeLocX` | Player yellow ant map location. [ant: MeLocX](../evidence/semantic/ant-model/fields.json) |
| 205 | 48182 | 2 | 1 | `MeLocY` | Player yellow ant map location. [ant: MeLocY](../evidence/semantic/ant-model/fields.json) |
| 206 | 48184 | 2 | 1 | `MeMode` | Player control embodiment, separate from ant behaviour M and command MeCmd:0 ant,1 spider,2 no active ant in experimental setup. [ant: MeMode](../evidence/semantic/ant-model/fields.json) |
| 207 | 48186 | 2 | 1 | `MeMoveMe` | Boolean movement-command active latch, distinct from command0 which is itself a valid move command. [ant: MeMoveMe](../evidence/semantic/ant-model/fields.json) |
| 208 | 48188 | 2 | 1 | `MeNestStarted` | Player established-nest latch; new-queen surface movement consumes black colony health while0; YellowBirth sets1. [ant: MeNestStarted](../evidence/semantic/ant-model/fields.json) |
| 209 | 48190 | 2 | 1 | `MePlane` | Map/list selector:1 surface,2 black nest,3 red nest. [ant: MePlane](../evidence/semantic/ant-model/fields.json) |
| 210 | 48192 | 2 | 1 | `MePrevDis` | Previous player distance bookkeeping; food pickup sets MeDis+1. [ant: MePrevDis](../evidence/semantic/ant-model/fields.json) |
| 211 | 48194 | 2 | 1 | `MeSMode` | Spider/player command modifier:0 ordinary,6 explicit selected-ant target,7 additionally calls SFoundAnt in manual movement,8 enables SpiderScan. [ant: MeSMode](../evidence/semantic/ant-model/fields.json) |
| 212 | 48196 | 2 | 1 | `MeScent` | Player surface trail level when carrying food as type0x18/0x38; JamScentBT/RT consumes it. [ant: MeScent](../evidence/semantic/ant-model/fields.json) |
| 213 | 48198 | 2 | 1 | `MeSteps` | Successful player movement count since ResetYellowVars; odd steps spend one health point. [ant: MeSteps](../evidence/semantic/ant-model/fields.json) |
| 214 | 48200 | 2 | 1 | `MeTargIndex` | Target list slot for commands3/4, invalidated by bounds or class/colony change; compaction can retarget slots. [ant: MeTargIndex](../evidence/semantic/ant-model/fields.json) |
| 215 | 48202 | 2 | 1 | `MeTargLife` | Snapshot target packed type; movement compares (snapshot^current)&0xf0, not full byte. [ant: MeTargLife](../evidence/semantic/ant-model/fields.json) |
| 216 | 48204 | 2 | 1 | `MeTargLifePlane` | Target list/plane selector for GetAntIndex. [ant: MeTargLifePlane](../evidence/semantic/ant-model/fields.json) |
| 217 | 48206 | 2 | 1 | `MeTargLifeX` | Last successfully observed target x copied into goal. [ant: MeTargLifeX](../evidence/semantic/ant-model/fields.json) |
| 218 | 48208 | 2 | 1 | `MeTargLifeY` | Last successfully observed target y copied into goal. [ant: MeTargLifeY](../evidence/semantic/ant-model/fields.json) |
| 219 | 48210 | 2 | 1 | `MeType` | Player caste bits only (packed type&0x78), separate from MeDir/MeColor. [ant: MeType](../evidence/semantic/ant-model/fields.json) |
| 220 | 48212 | 2 | 1 | `MeWarnHealth` | Player hunger threshold initialized30; used with fixed10-point threshold by SetMyHealth. [ant: MeWarnHealth](../evidence/semantic/ant-model/fields.json) |
| 221 | 48214 | 2 | 1 | `ModeMe` | Next manual worker/soldier behaviour: selected from first three ModeTabB entries2,4,1 by greatest positive population deficit. [ant: ModeMe](../evidence/semantic/ant-model/fields.json) |
| 222 | 48216 | 2 | 1 | `MowX` | Mower surface origin, before alternating foot offset. [yard: MowX](../evidence/semantic/yard-model/fields.json) |
| 223 | 48218 | 2 | 1 | `MowY` | Mower surface origin, before alternating foot offset. [yard: MowY](../evidence/semantic/yard-model/fields.json) |
| 224 | 48220 | 2 | 1 | `NextFeed` | Low signed-word view of a four-byte initialized storage object: next surface-food replenishment threshold. [ant: NextFeed](../evidence/semantic/ant-model/fields.json) |
| 225 | 48222 | 2 | 1 | `NodeCnt` | Boy script sample index. [yard: NodeCnt](../evidence/semantic/yard-model/fields.json) |
| 226 | 48224 | 2 | 1 | `NodeNum` | Boy indoor path node or outdoor dispatch state. [yard: NodeNum](../evidence/semantic/yard-model/fields.json) |
| 227 | 48226 | 2 | 1 | `OldMapPlane` | Previous plane used by SetMapPlane; entering0 leaves this0. [DOS source](../src/ui/view_commands.c) |
| 228 | 48228 | 2 | 1 | `PillDir` | Segmented creature straight travel direction. [yard: PillDir](../evidence/semantic/yard-model/fields.json) |
| 229 | 48230 | 2 | 1 | `PillarSeg` | Reverse phase index of body tile updated on each unblocked creature call. [yard: PillarSeg](../evidence/semantic/yard-model/fields.json) |
| 230 | 48232 | 2 | 1 | `PillarState` | Presence of the segmented straight-moving surface creature called Pillar in source. [yard: PillarState](../evidence/semantic/yard-model/fields.json) |
| 231 | 48234 | 2 | 1 | `PillarX` | Segmented creature head tile coordinate. [yard: PillarX](../evidence/semantic/yard-model/fields.json) |
| 232 | 48236 | 2 | 1 | `PillarY` | Segmented creature head tile coordinate. [yard: PillarY](../evidence/semantic/yard-model/fields.json) |
| 233 | 48238 | 2 | 1 | `QueenStorageB` | Stored queens available for colony placement/reproduction; incremented on 1-in-16 successful full-game departures. [ant: QueenStorageB](../evidence/semantic/ant-model/fields.json) |
| 234 | 48240 | 2 | 1 | `QueenStorageR` | Stored queens available for colony placement/reproduction; incremented on 1-in-16 successful full-game departures. [ant: QueenStorageR](../evidence/semantic/ant-model/fields.json) |
| 235 | 48242 | 2 | 1 | `RColoniesKilled` | Yard colony loss tally; ant family records storage/save membership, yard family owns all ecological conditions. [ant: RColoniesKilled](../evidence/semantic/ant-model/fields.json) |
| 236 | 48244 | 2 | 1 | `RColoniesStarted` | Yard colony creation tally; ant family records storage/save membership, yard family owns all ecological conditions. [ant: RColoniesStarted](../evidence/semantic/ant-model/fields.json) |
| 237 | 48246 | 2 | 1 | `RainCnt` | Remaining rain duration. [yard: RainCnt](../evidence/semantic/yard-model/fields.json) |
| 238 | 48248 | 2 | 1 | `RainOn` | Rain active flag; simulation terrain set1 inhibits rain updates. [yard: RainOn](../evidence/semantic/yard-model/fields.json) |
| 239 | 48250 | 2 | 1 | `RebornX` | Player replacement x selected by YellowDeath while removing a black egg or suitable adult from nest/surface lists. [ant: RebornX](../evidence/semantic/ant-model/fields.json) |
| 240 | 48252 | 2 | 1 | `RebornY` | Player replacement y selected by YellowDeath while removing replacement entry. [ant: RebornY](../evidence/semantic/ant-model/fields.json) |
| 241 | 48254 | 2 | 1 | `RedDestX` | Red initiator destination: fuzzy player coordinate for task2, adjusted LastFoodDrop for task1. [ant: RedDestX](../evidence/semantic/ant-model/fields.json) |
| 242 | 48256 | 2 | 1 | `RedDestY` | Red initiator destination: fuzzy player coordinate for task2, adjusted LastFoodDrop for task1. [ant: RedDestY](../evidence/semantic/ant-model/fields.json) |
| 243 | 48258 | 2 | 1 | `RedLocX` | Red initiator map location. [ant: RedLocX](../evidence/semantic/ant-model/fields.json) |
| 244 | 48260 | 2 | 1 | `RedLocY` | Red initiator map location. [ant: RedLocY](../evidence/semantic/ant-model/fields.json) |
| 245 | 48262 | 2 | 1 | `RedLost` | Short-term red combat-loss counter incremented by GetWinner; distinct from long RAntsKilled. [ant: RedLost](../evidence/semantic/ant-model/fields.json) |
| 246 | 48264 | 2 | 1 | `RedPlane` | Map/list selector:1 surface,2 black nest,3 red nest. [ant: RedPlane](../evidence/semantic/ant-model/fields.json) |
| 247 | 48266 | 2 | 1 | `RedQueens` | Working count of nest queen heads/tails maintained by construction and adjacency-loss paths; separate from census slot5. [ant: RedQueens](../evidence/semantic/ant-model/fields.json) |
| 248 | 48268 | 2 | 1 | `RedTask` | Red initiator task:0 choose new,1 seek adjusted LastFoodDrop,2 pursue fuzzy player while on surface. [ant: RedTask](../evidence/semantic/ant-model/fields.json) |
| 249 | 48270 | 2 | 1 | `RpopT` | Sum of census groups1..5, excludes eggs, tails and fights; active yellow ant enters CountAnts only when MeMode==0. [ant: RpopT](../evidence/semantic/ant-model/fields.json) |
| 250 | 48272 | 2 | 1 | `SCorpseBase` | Offset selecting corpse tile colour, also passed to DeadAntHere. [yard: SCorpseBase](../evidence/semantic/yard-model/fields.json) |
| 251 | 48274 | 2 | 1 | `SMode` | Spider autonomous execution state; see spider state machine. [yard: SMode](../evidence/semantic/yard-model/fields.json) |
| 252 | 48276 | 2 | 1 | `Scycle2` | Spider update phase used to scan surrounding life once in four calls. [yard: Scycle2](../evidence/semantic/yard-model/fields.json) |
| 253 | 48278 | 2 | 1 | `Scycle` | Spider animation accumulator; reverse motion subtracts, drawing selects low phase bits. [yard: Scycle](../evidence/semantic/yard-model/fields.json) |
| 254 | 48280 | 2 | 1 | `SpidBurpCnt` | Counts completed feeding sequences between optional burp sounds. [yard: SpidBurpCnt](../evidence/semantic/yard-model/fields.json) |
| 255 | 48282 | 2 | 1 | `SpidDir` | Spider eight-way direction table index. [yard: SpidDir](../evidence/semantic/yard-model/fields.json) |
| 256 | 48284 | 2 | 1 | `SpidOn` | Spider present/enabled flag. [yard: SpidOn](../evidence/semantic/yard-model/fields.json) |
| 257 | 48286 | 2 | 1 | `SpidRevenge` | Escalation counter after a non-controlled spider is killed by surrounding ants. [yard: SpidRevenge](../evidence/semantic/yard-model/fields.json) |
| 258 | 48288 | 2 | 1 | `SpidX` | Spider surface position in sixteenth-tile units. [yard: SpidX](../evidence/semantic/yard-model/fields.json) |
| 259 | 48290 | 2 | 1 | `SpidY` | Spider surface position in sixteenth-tile units. [yard: SpidY](../evidence/semantic/yard-model/fields.json) |
| 260 | 48292 | 2 | 1 | `Starg` | Spider prey selector. [yard: Starg](../evidence/semantic/yard-model/fields.json) |
| 261 | 48294 | 2 | 1 | `StargLife` | Snapshot of prey attribute byte used to detect changed target identity. [yard: StargLife](../evidence/semantic/yard-model/fields.json) |
| 262 | 48296 | 2 | 1 | `StrategicModeB` | Strategy table row:0 attack opportunity,1 default,2 nest area<2*population,3 area<population,4 health<50,5 health<30; first matching Gstr branch wins. [ant: StrategicModeB](../evidence/semantic/ant-model/fields.json) |
| 263 | 48298 | 2 | 1 | `StrategicModeR` | Strategy table row:0 attack opportunity,1 default,2 nest area<2*population,3 area<population,4 health<50,5 health<30; first matching Gstr branch wins. [ant: StrategicModeR](../evidence/semantic/ant-model/fields.json) |
| 264 | 48300 | 2 | 1 | `SuserX` | Spider user movement destination, also reused by FootFall as its hit-test position. [yard: SuserX](../evidence/semantic/yard-model/fields.json) |
| 265 | 48302 | 2 | 1 | `SuserY` | Spider user movement destination, also reused by FootFall as its hit-test position. [yard: SuserY](../evidence/semantic/yard-model/fields.json) |
| 266 | 48304 | 2 | 1 | `SwarmCentX` | Current-patch isometric swarm display origin x, before viewport/scaling adjustment. [ant: SwarmCentX](../evidence/semantic/ant-model/fields.json) |
| 267 | 48306 | 2 | 1 | `SwarmCentY` | Current-patch isometric swarm display origin y, before viewport/scaling adjustment. [ant: SwarmCentY](../evidence/semantic/ant-model/fields.json) |
| 268 | 48308 | 2 | 1 | `SwarmCntB` | Count of departed reproductives contributing to current-patch swarm. [ant: SwarmCntB](../evidence/semantic/ant-model/fields.json) |
| 269 | 48310 | 2 | 1 | `SwarmCntR` | Count of departed reproductives contributing to current-patch swarm. [ant: SwarmCntR](../evidence/semantic/ant-model/fields.json) |
| 270 | 48312 | 2 | 1 | `SwarmDelayB` | Automatic black stored-queen release accumulator, active only when LayDownQueenMode==1; threshold is freshly drawn SRand8()+10. [ant: SwarmDelayB](../evidence/semantic/ant-model/fields.json) |
| 271 | 48314 | 2 | 1 | `SwarmDelayR` | Automatic red stored-queen release accumulator; threshold freshly drawn SRand8()+10. [ant: SwarmDelayR](../evidence/semantic/ant-model/fields.json) |
| 272 | 48316 | 2 | 1 | `TERRAINset` | Active surface terrain encoding and loaded resource set: 0 yard/outdoors, 1 house/indoors. [world: TERRAINset](../evidence/semantic/world-model/fields.json) |
| 273 | 48318 | 2 | 1 | `TileMassXB` | Cached arithmetic mean x coordinate for B dig counters, used by queen movement. [world: TileMassXB](../evidence/semantic/world-model/fields.json) |
| 274 | 48320 | 2 | 1 | `TileMassXR` | Cached arithmetic mean x coordinate for R dig counters, used by queen movement. [world: TileMassXR](../evidence/semantic/world-model/fields.json) |
| 275 | 48322 | 2 | 1 | `TileMassYB` | Cached arithmetic mean y coordinate for B dig counters, used by queen movement. [world: TileMassYB](../evidence/semantic/world-model/fields.json) |
| 276 | 48324 | 2 | 1 | `TileMassYR` | Cached arithmetic mean y coordinate for R dig counters, used by queen movement. [world: TileMassYR](../evidence/semantic/world-model/fields.json) |
| 277 | 48326 | 2 | 1 | `TilesDugB` | Signed counter incremented by DigTile on dirt and by each accepted DigTileThem; decremented by FillDirt only while count>1. [world: TilesDugB](../evidence/semantic/world-model/fields.json) |
| 278 | 48328 | 2 | 1 | `TilesDugR` | Red nest excavated-tile counter; strategy compares it to adult population for allocation. [ant: TilesDugR](../evidence/semantic/ant-model/fields.json) |
| 279 | 48330 | 2 | 1 | `TutGiven` | Whether current tutorial instruction has been issued. [yard: TutGiven](../evidence/semantic/yard-model/fields.json) |
| 280 | 48332 | 2 | 1 | `TutHowLong` | Number of tutorial polls since lesson last delivered. [yard: TutHowLong](../evidence/semantic/yard-model/fields.json) |
| 281 | 48334 | 2 | 1 | `TutLesson` | Current numbered tutorial instruction. [yard: TutLesson](../evidence/semantic/yard-model/fields.json) |
| 282 | 48336 | 2 | 1 | `TutorCnt` | Tutorial polling phase. [yard: TutorCnt](../evidence/semantic/yard-model/fields.json) |
| 283 | 48338 | 2 | 1 | `WaterTable` | Next/current rain-water boundary row. [world: WaterTable](../evidence/semantic/world-model/fields.json) |
| 284 | 48340 | 2 | 1 | `YardCycle` | Yard update phase. [yard: YardCycle](../evidence/semantic/yard-model/fields.json) |
| 285 | 48342 | 2 | 1 | `YardMode` | Yard rendering/interaction selector. [yard: YardMode](../evidence/semantic/yard-model/fields.json) |
| 286 | 48344 | 2 | 1 | `YellowDied` | Saved flag that processEdit tests and clears. [ant: YellowDied](../evidence/semantic/ant-model/fields.json) |
| 287 | 48346 | 2 | 1 | `casteButtonState` | Saved UI word initialized to -1 by initControls; no further canonical code consumer established. [DOS source](../src/ui/colony_controls.c) |
| 288 | 48348 | 2 | 1 | `modeButtonState` | Saved UI word initialized to -1 by initControls; no further canonical code consumer established. [DOS source](../src/ui/colony_controls.c) |
| 289 | 48350 | 2 | 1 | `AlwaysHealthy` | Cheat latch suppressing FeedAnts and DecEatB black-health decay, not all other HealthB writers. [ant: AlwaysHealthy](../evidence/semantic/ant-model/fields.json) |
| 290 | 48352 | 2 | 1 | `BoyIsMowing` | Boy mowing mode flag. [yard: BoyIsMowing](../evidence/semantic/yard-model/fields.json) |
| 291 | 48354 | 2 | 1 | `BlackWon` | Outcome of terminal game. [yard: BlackWon](../evidence/semantic/yard-model/fields.json) |
| 292 | 48356 | 2 | 1 | `CasteAuto` | Caste distribution automatic-control flag. [DOS source](../src/ui/colony_controls.c) |
| 293 | 48358 | 2 | 1 | `FootTog` | Alternating left/right footprint offset. [yard: FootTog](../evidence/semantic/yard-model/fields.json) |
| 294 | 48360 | 2 | 1 | `ForSaleState` | Humans have been driven out. [yard: ForSaleState](../evidence/semantic/yard-model/fields.json) |
| 295 | 48362 | 2 | 1 | `IsGameOver` | Terminal-game marker. [yard: IsGameOver](../evidence/semantic/yard-model/fields.json) |
| 296 | 48364 | 2 | 1 | `Invincible` | Cheat latch: GetWinner selects whichever input is not red and increments RAntsKilled without ordinary loss-counter updates. [ant: Invincible](../evidence/semantic/ant-model/fields.json) |
| 297 | 48366 | 2 | 1 | `JustXfered` | One-census suppression latch for queen-death notification after patch transfer. [ant: JustXfered](../evidence/semantic/ant-model/fields.json) |
| 298 | 48368 | 2 | 1 | `MeDropAlarm` | Player alarm-deposit enabled state; movement deposits level50, entering nest disables via SetAlarmDropState. [ant: MeDropAlarm](../evidence/semantic/ant-model/fields.json) |
| 299 | 48370 | 2 | 1 | `MeStartedFight` | Transient flag distinguishing command-initiated player fight from collision fight. [ant: MeStartedFight](../evidence/semantic/ant-model/fields.json) |
| 300 | 48372 | 2 | 1 | `MeWantFood` | Hunger latch: SetMyHealth clears only if health>MeWarnHealth AND health>=10; otherwise sets1. [ant: MeWantFood](../evidence/semantic/ant-model/fields.json) |
| 301 | 48374 | 2 | 1 | `ModeAuto` | Black-colony allocation selector:1 automatic strategy tables,0/manual chooses ModeMe for workers/soldiers. [ant: ModeAuto](../evidence/semantic/ant-model/fields.json) |
| 302 | 48376 | 2 | 1 | `NeverHungry` | Cheat latch: SetMyHealth forces100 on every call when nonzero. [ant: NeverHungry](../evidence/semantic/ant-model/fields.json) |
| 303 | 48378 | 2 | 1 | `RedInitOn` | Latch indicating MakeRedInitiator found a red surface entry after black adult population reached30. [ant: RedInitOn](../evidence/semantic/ant-model/fields.json) |
| 304 | 48380 | 2 | 1 | `RevSpider` | Reverse spider movement toggle. [yard: RevSpider](../evidence/semantic/yard-model/fields.json) |
| 305 | 48382 | 2 | 1 | `ShowPercentCaste` | Caste control display toggle: percentages versus counts. [DOS source](../src/ui/colony_controls.c) |
| 306 | 48384 | 2 | 1 | `ShowPercentMode` | Activity control display toggle: percentages versus counts. [DOS source](../src/ui/colony_controls.c) |
