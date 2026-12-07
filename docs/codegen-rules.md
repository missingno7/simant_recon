# MSC 6.00 code-generation rules (verified for this toolchain)

Each rule has a reproducer in `evidence/codegen/<ID>*.json` (source variants, pinned
profiles, expected disassembly), a recorded result, and at least one original function
that exhibits it. `python tools/probe.py SPEC.json` reruns one; `validate.py` reruns all.
Do not import rules from Stunts (MSC 5.10) or SimAntW (MSC 7.00) without re-testing:
REG-1 below is a case where the MSC 5.10 rule is false for 6.00.

Research paths beginning with `work/` are historical provenance, recoverable at
[the pre-consolidation commit](https://github.com/missingno7/simant_recon/tree/a1938e61452a63581718aee6659829528c3b8635/work).
Current runnable probes embed their inputs under `evidence/codegen/`; they do
not depend on that retired research tree.

Native ABI counterexample probes are also rerun by validation. They constrain
conversion claims and do not establish an original-function source spelling.
`INT16-1-signed-contraction.json` shows signed and unsigned `(word*9)/3`
contracting across word wrap under 6.00A/AX, including `/Od`; a volatile word
store is the positive barrier contrast. See
`evidence/canonical/native-integer-expressions/` for the expression domains
that remain open and the freshly compiled execution controls.

| ID | Status | Rule | Positive control | Negative contrast |
|---|---|---|---|---|
| FRAME-1 | VERIFIED | MSC 6.00/6.00A always emit `mov sp,bp` before `pop bp` in a stack-checked BP frame, even without locals. | `f_0093_008F` (SetSRandSeed) | MSC 5.10 and QuickC 2.50 omit it → excluded as compilers |
| OS-1 | VERIFIED | `/Os`: `if (v<0) return -v; return v;` compiles to one shared epilogue reached by `jmp`, with no alignment `90`. `?:` gives branch-free `cwd; xor; sub`. | `f_00F8_0459` exact only under `/Os` | `/Ot`, `/Olt`, default: duplicated epilogue + `90` pad |
| GS-1 | VERIFIED | Empty far function: `/Gs` → single `retf`; otherwise `xor ax,ax; call __aFchkstk; retf` (frameless). | module 277D (six 1-byte stubs) | same source without `/Gs` is 8 bytes |
| TU-1 | VERIFIED | A far call becomes `push cs; call near` (self-relative fixup) iff the callee is *defined* anywhere in the same file; a prototype alone gives a relocated `call far`. | `f_00DF_0112`, `f_0250_0CF6`, `o11_35F5_0088` | prototype-only variant: +1 byte, extra relocation |
| REG-1 | VERIFIED | Explicit `register` locals take SI then DI **in declaration order** and get **no** BP home in 6.00 (5.10 reserves one each). A register variable whose value is only returned is eliminated. Unused autos keep a home. | RNG helpers | MSC 5.10 `mov ax,2/4` frames |
| OE-1 | VERIFIED | `/Oe` enregisters plain autos (SI/DI) while keeping their now-unused BP homes: frame size > 0 with no `[bp-n]` use is the `/Oe` signature. | `f_0093_0054`, `SeedRRand`, `RRand` | without `/Oe` autos stay in memory; with `register` the homes disappear |
| ASM-1 | VERIFIED | An MSC function whose body is inline `_asm` always gets `mov sp,bp; pop bp`; C spellings of a byte swap never produce `xchg`. `mov ax,[bp+6]; xchg al,ah; pop bp; retf` is therefore not MSC output. | module 1959 reproduced with MASM 5.10 | inline-asm variant +2 bytes; C variants use two byte loads |
| DATA-1 | VERIFIED | `_DATA` order: a function's string literals are emitted when it is compiled; initialised data definitions are queued and flushed after the *next* function's literals. Globals at the top of a file therefore follow the first function's literals. | module 1A53: `"%s.dat"` (db_Exists) at 39EC, statics at 39F4, then later literals | globals defined after f1 land after f2's literals |
| VER-2 | VERIFIED | MSC 6.00 and 6.00A also differ under `/Oeg`: module 1A53 `db_LoadObject` is 218 bytes (original) only under 6.00A; 6.00 cross-jumps the `mov dx,[bp-8]` tail (210 bytes). Every accepted module is exact under 6.00A. | db_LoadObject, f_1A28_0224 | msc600: 210 bytes |
| VER-3 | VERIFIED | The build compiler is the DOS-extended **MSC 6.00AX** (`CL /EM`: C1L, C2L, C3L in protected mode). With the same source, module 0AD9 is a complete exact TU only under `msc600ax`. Real-mode 6.00A and the bound C2L both emit `DoAntLions` at 1001 bytes instead of 1002 (the global allocator is not applied); the other 18 functions are exact under all three. Every accepted C module is also exact under 6.00AX. | DoAntLions (root:0AD9) | msc600a / msc600a-c2l: 1001 bytes |
| ZI-1 | STRONGLY SUPPORTED | The game modules were compiled with **`/Zi`** (CodeView). `/Zi` does not change code bytes, but it starts a new LEDATA record at every function (and keeps the ~52-line-entry flush), so the FIXUPP order inside each RTLink target group matches the original *across function boundaries*. The complete-TU gate now checks that order over the whole segment (`modules.extent_reloc_order`). With `/Zi` and the same sources, 18 of 22 complete C modules have proven cross-function order. Without it, 14 failed: records that are too large (no debug flag) or too sparse (`/Zd`). /Zi also breaks a record at every C label, even an unreferenced one (worker rootD, work/rootD/p/z1.c vs z2.c). Counterexamples: modules 277E (sound device setup) and 0798 (caste/mode triangles) have proven cross-function order *without* /Zi and fail with it, so /Zi was a per-file option, not global. Decide it per module by the order evidence. | S22 (worker ovl22), 171C (worker mem), 18 complete TUs (supervisor re-verification 2026-09-30) | same sources without /Zi or with /Zd: 14 of 22 complete TUs fail cross-function order |
| ASM-2 | VERIFIED | MSC 6.00, 6.00A and 6.00AX always save DI before SI (`push di; push si` ... `pop si; pop di`), including around inline `_asm` and under /Gs, /Oeg and /Ox. A framed procedure that saves `push si; push di` is not MSC output. This, together with self-modifying raster-op templates, data in code segments and `retn` subroutines inside far procs, classifies display drivers S00–S03 as genuine assembly. | every S15/S16 C function (positive control) | driver procs S00–S03 (`push si; push di [push ds]`) |
| CODEALIGN-1 | VERIFIED | A code contribution starts at its SEGDEF alignment. MSC far code is WORD aligned; a symbolic MASM BYTE segment can start at an odd address. The three empty procedures at 19A95–97 end root:1986; root:19A9 starts at 19A98. | MSC WORD segment; corrected 19A9 complete TU; MS LINK 5.10 / RTLink 6.10 controls in work/align/exp.json | MASM BYTE segment; the former odd 19A95 placement is rejected despite individually exact claims (tests/test_codealign.py) |
| CSE-1 | VERIFIED | `/Oe /Og`: a folded unsigned-byte `>= 0` check before another condition retains a byte CSE temporary; an explicit byte local uses a different slot and removes the index spill. | `evidence/codegen/CSE-1-folded-byte-range.json`; snd_stop_assigned_voices (f_295C_0391) reproduces the 75-byte body; there the test reads as a check of the -1 'unassigned' sentinel that snd_reset_channel_tables stores into the unsigned byte field (`instrument >= 0`), so it is no longer counted as steering (`!= -1` and `!= 0xff` compile to a real byte compare, 79 bytes) | no range check: 69 bytes; explicit byte local: 72 bytes |
| ZERO-1 | VERIFIED (context-specific) | In RandWorld's declaration and live-variable context, folded unsigned `seed < 0` initializes the first loop counter through `sub ax,ax; mov di,ax`; literal zero uses its BP home and adds four bytes. This matches the body but does not recover the eliminated original expression. | `evidence/codegen/ZERO-1-folded-unsigned-loop-zero.json`; RandWorld (STEERED) | literal-zero initializer in the same context: +4 bytes |
| BYTE-1 | VERIFIED (context-specific) | In DoExpMenu, reading the low event byte through an unsigned-char lvalue produces `CMP CX,AX`; masking the unsigned word produces `CMP AX,CX`. The byte loads, value and total length are otherwise identical. | `evidence/codegen/BYTE-1-event-low-byte-compare.json`; DoExpMenu exact | word-mask control: one CMP operand byte differs |
| CONST-1 | VERIFIED (context-specific) | Splitting the earlier AdLib volume-word read, instrument-pointer acquisition and record-word read establishes the private far-segment-word order used by the later setter. Combining or reversing those reads gives the instrument pointer a different CONST word. | `evidence/codegen/CONST-1-far-word-first-use.json`; f_2815_0275 exact | pointer-first control: one segment-word operand differs; CONST size stays six bytes |
| USE-1 | VERIFIED (context-specific) | In DoAntMoveY, a folded unsigned attribute range read changes the stack-slot ranking of the address-taken attribute and x locals. The instruction stream and 1,990-byte length are unchanged. The eliminated original expression remains unknown. | `evidence/codegen/USE-1-folded-attribute-use-ranking.json`; DoAntMoveY (STEERED) | plain-mask-only control: the two homes are swapped at 13 operand bytes |
| LIFE-1 | VERIFIED (context-specific) | In the MPU polling function, a folded unsigned success-flag check in the retry-loop condition retains the flag's lifetime for BP allocation, preventing its home from sharing the retry counter's slot. The eliminated original expression remains unknown. With both flags declared `unsigned` the plain test `ok >= 0` gives the same bytes as the former `(unsigned)ok >= 0`; the two flags must share one type, otherwise the two zero stores are no longer one `sub ax,ax`. | `evidence/codegen/LIFE-1-folded-flag-lifetime.json`; f_293A_017F (STEERED) | plain retry-loop control: same 171-byte length, seven frame/home operand bytes differ |
| FWD-1 | VERIFIED | `/Oe /Og`: `v = *p++; v = (v << 8) + *p;` on a based-pointer *parameter* keeps the first byte as a zero-extended int (`mov al,mem; sub ah,ah`) and merges with `mov ch,al` after a `[bx+1]` load. The same statements on a local pointer copied from an int, or written as one expression, are substituted and fused into `mov ah,mem; sub al,al ... add/or ax,cx`; an int offset stepped between the reads keeps the merge but loads through `inc bx`. | `evidence/codegen/FWD-1-stepped-pointer-parameter.json`; snd_song_read_be16 (root:284A:0138), exact in the whole module | local pointer, single expression: fused shift; stepped int offset: `inc bx; mov cl,es:[bx]` |
| LIFE-2 | VERIFIED (context-specific) | In S17's preserved module, a real zero draw argument initialized before the pointer-fixup loops retains an extra frame word without adding instructions. The 18-byte frame and spill homes match; the original local's width, spelling and exact source placement remain unknown. | `evidence/codegen/LIFE-2-used-menu-draw-lifetime.json`; o17_384C_0039, complete 443-byte TU (layout-inferred) | same local initialized just before its call, or literal zero: 16-byte frame, 12 operand bytes differ |
| PTR-1 | VERIFIED (context-specific) | In the preserved cache-table module, `base + i` in both probing initializers reproduces ch_LookUpId's register/frame allocation; MSC does not give `&base[i]` the same code. The chained hash-index assignment stores start before i. | `evidence/codegen/PTR-1-cache-probe-pointer-add.json`; ch_LookUpId, complete 1,772-byte TU | changing only one pointer initializer: 359 vs 354 bytes; reversing the chained stores with both additions: two operand bytes differ |
| SCOPE-1 | VERIFIED (context-specific) | In the preserved S14 context, a distinct used history-loop index reproduces CalcScore's BP-4/BP-6 allocation. Its declaration count also affects later PictureDialog; an unnamed real prototype parameter restores the whole module. Identifier spelling and exact original block placement remain unknown. | `evidence/codegen/SCOPE-1-score-phase-index.json`; CalcScore, complete 4,653-byte S14 TU | shared index: 12 CalcScore operand bytes differ; scoped index without peer-context repair: PictureDialog fails and the module grows by one byte |
| USE-2 | VERIFIED (context-specific) | In FileSelect, combined folded unsigned path, save-mode and index reads reproduce array/pointer home order, retry-loop register choice and CMP operand order. The original eliminated expressions remain unknown. | `evidence/codegen/USE-2-folded-selector-use-order.json`; FileSelect (STEERED), complete 3,994-byte TU | remove path read: changed array home; remove index read: one CMP opcode byte; remove save read in the final combined context: six extra bytes |
| WIDTH-1 | VERIFIED (context-specific) | In the memory-manager source context, the second paragraph-address sum uses DX when the segment is explicitly an unsigned word and the paragraph count an unsigned long. The default long-segment expression uses CX. Both sums have the same unsigned value and produce the same shifted far address. | `evidence/codegen/WIDTH-1-paragraph-address-sum.json`; f_171C_0160 exact, 362 bytes | default NEXTBLK: same length, two register operand bytes differ |
| GOTO-1 | VERIFIED | `if (c) goto L; else if (d) { S; continue; } L: T;` is not compiled like the same statements without the `else`. With the `else`, the `||` test `d` jumps to `S` and falls through into `T` (L placed first); without it, and with the single condition `c \|\| !d` choosing between `T` and `S`, `S` is placed first and the last test jumps to `T`. | `evidence/codegen/GOTO-1-else-after-goto.json`; FindIndex (root:1986) exact, 267 bytes | no `else`, or one `if/else` condition: `S` first, 17 bytes differ in FindIndex |
| COMDEF-1 | VERIFIED | The COMDEF records of a file's tentative definitions (`int far x;`) are emitted sorted by (declaration ordinal + K) mod 64, then the sum of the upper-case name characters mod 256, then later declaration first. K is 36 when the variables start the file; every earlier identifier adds one. /Zi does not change it. | `evidence/codegen/COMDEF-1-communal-emission-order.json`: 140 random names, exact order; one more identifier rotates by one; reversed declarations | declaration order differs from every emitted order |
| ZI-2 | STRONGLY SUPPORTED | Under /Zi a *referenced* goto label starts a new LEDATA record (forward or backward); an unreferenced label, or the same code under /Zd or without debug info, does not. A label is therefore visible in the within-group relocation order, and relocation order can prove that a label is absent (21FA win_DrawObjectI). /Zi model: breaks at every function start and at the body start, at referenced labels, and a LINNUM/LEDATA flush every 52 counted line entries (entries merged at one offset usually count, but not always: splitting `if ((d = f()) < 0)` into two statements at the same offset moved the flush by only one entry for three splits; confirm with a real compile, worker resI). | work/zifix/lab1.c, lab3.c | lab2.c, lab4.c, lab5.c; lab1.c under /Zd |
| FARSEG-1 | VERIFIED | MSC 6.00AX `/AL`: a file's initialised and static far data go to one segment `<BASENAME><n>_DATA` (class FAR_DATA, combine public, paragraph aligned; n = SEGDEF index, 7 with /Zi, 5 without), static uninitialised arrays first; a public far variable without initialiser is a COMDEF far communal (no bytes, linker FAR_BSS); an item that no longer fits in 64K opens `<n+1>_DATA` (exactly 64K still fits: big bit, length 0). Probe `evidence/codegen/FARSEG-1-far-data-segments.json` (segment expectations). | data:3E1D reproduces the 3E1D (0xF89F) / 4DA7 (0x900) split byte for byte; S23 UNIT7_DATA at 4EE5 | tentative definition: communal, no segment; no /Zi: UNIT5_DATA; 0xF000+0x1001 moves the next array to UNIT8_DATA |
| FARSEG-2 | VERIFIED | Tentative public far COMDEF definitions retain external-symbol fixups and private CONST segment words in their own TU. Their live contributions can equal extern declarations; fixup grouping alone cannot locate a FAR_BSS allocator or prove capacity. | Generic extern/communal status and ticks arrays; all 18 accepted root:284A C peers unchanged for tentative bounds 1/18/19 | Initialized arrays use FAR_DATA/segment targets; root:284A scheduler changes 314 to 302 bytes |
| VER-1 | VERIFIED | MSC 6.00 and 6.00A differ in `/Ol` strength reduction of an array walk: 6.00 computes `shl ax,1; add ax,offset arr` from a zero counter, 6.00A stores `offset arr` directly. | — (no accepted `/Ol` function yet) | all other probed flags byte-identical |

## Observations not yet promoted to rules

* **NAME-1 RETRACTED (2026-09-30).** A supposed "identifier spelling changes codegen" effect was
  a bug in the retired renamer (Git 0eab5e5:tools/rename.py) (new names were not registered before re-proving). Worker "names"
  showed the object code of root:0F3F is byte-identical under original names and under random
  respellings of all 142 identifiers; what moves code is the identifier *count* (below).
* **Inline `_asm` without C return value** (SRand2..SRand256): the original bodies leave
  the result in AX with no `return` and no result local; SimAntW's reconstruction used a
  `result` variable (different compiler, different frame).
* **2-argument call before the epilogue keeps `pop bx; pop bx`; a 3-argument call relies
  on `mov sp,bp`** (`f_0250_0CF6` vs `f_00DF_0112`).
* **`_fastcall` (module 2505)**: first two int arguments in AX, DX; only arguments used
  after a call are spilled (`push dx` → `[bp-6]`); far pointers on the stack; `retf N`.
* **Switch tables under `/Os`** sit immediately after the `jmp cs:[bx+T]` (no pad).
* **Far data**: an `extern` far variable is addressed through a private `CONST` word that
  holds its segment (`mov es,[DS:xxxx]`). Under `/Og`, *hoisted* ES loads become an
  immediate `mov ax,SEG var; mov es,ax` (sometimes with `mov cx,DGROUP; mov ds,cx`) —
  natural C reproduces both (worker dig, modules 0BE8/14EE).
* **ZD-1 `/Zd` is used by the overlay modules S07/S08**: it does not change code bytes but
  moves OMF LEDATA record boundaries (CheatKeys 0x3B1 -> 0x2F5), which reorders fixups
  *within* a target group; the within-group relocation gate detects it.
* **C4203 limit and C2L**: pass 2's `/Oe` budget depends on the whole file so far (e.g. an
  earlier function referencing >= ~30 far variables pushes SimKidOutside over). The
  DOS-bound retail `C2L.EXE` (profile `msc600a-c2l`, `/B2 C2L.EXE`) raises it (synthetic
  if-chain: C2 fails at 80, C2L at 90) and makes S06 SimKidOutside exact, so the original
  build very likely used C2L. RandWorld (S08) and SimKidInside (S06) still exceed it.
* **`/Zd` record flushing**: with `/Zd` the code record is flushed about every 52 line-number
  entries counted from the start of the file, and at each function introducing new CONST
  segment words; within-group relocation order therefore depends on statement-line counts
  of all earlier source (worker ovl06 reproducers: omfdump2.py, linnum.py, fixord.py).
* **`/Og` is used** by the simulation and database modules (`/AL /Os /Oe /Og`, sometimes
  `/Gs`): e.g. f_0BE8_0652 is exact only with `/Og` (the `(x<<6)+y` CSE survives an if/else).
* **C4203 is pass-2 near-heap exhaustion** (worker ovl25 patched a scratch C2 to print the
  bail reason: near-heap pool allocation fails). Repro: N copies of `if (g0==1) f(k);` on an
  extern far int: /Oe /Og warns at N=74 (73 fine); /Og alone 177 fine; near globals 106;
  bound C2L passes 100, warns by 150. Memory given to the DOS host does not matter.
  **Resolved by 6.00AX**: the DOS-extended passes (`CL /EM`, profile `msc600ax`) give no
  C4203 up to 900 statements. They fail with CL1319 at 1500.
* **Declaration-count sensitivity is periodic modulo 17** (workers ovl25 and mem
  independently): e.g. ExitNest's compare order is right for 2..7 (mod 17) declarations
  between two globals; call-argument evaluation order cycles with k unused externs. Likely
  the compiler's 17-bucket symbol hash; name length and statement counts do not matter.
* **Symbol-table count (worker win)**: the number of identifiers entered before a function
  (externs, typedef names, struct tags, *named* prototype parameters, locals/parameters of
  earlier functions — not unnamed parameters, struct members, macros or comments) changes
  its operand order, register choice and CSE placement, in non-monotonic windows
  (f_2505_02D7 exact at +0..4 and +8..11, not +5..7). Renames have no effect. Keep drafts as
  whole files in original order; placing `struct Win` at the top fixed 2505 naturally.
* **LEDATA records**: code records hold at most 0x3B1 bytes and are flushed at the first
  reference to a new CONST far-segment word; FIXUPPs are descending inside a record, so the
  within-group relocation order reveals record breaks (21FA:0413/08E2 need breaks the
  current build does not make).
* **Commutative operand order** of far-memory sums ignores source order but depends on the
  number of earlier `extern` declarations (compiler symbol-table state): the declaration
  set of a module is part of its fingerprint. Renames did not change it.
* **`register` has no visible effect under `/Oe /Og`** (REG-1 is for builds without `/Og`).
* Copying parameters into locals (`x = a; y = b;`) changes allocation (DI/SI plus kept
  homes); separate early returns (`if (x==0) return 0; if (x>0x3e) return 0;`) are not
  equivalent to a combined condition.
* **Local stack slots follow first use, not declaration order** (worker mem, module 171C);
  `char` locals are never enregistered under `/Oe /Og`.
* **Module 171C (`/AL /Oeg /Gs`, no `/Os`) needs record breaks between almost every pair of
  functions**: `/Zd` flushes too rarely, whereas `/Zi` (CodeView: a record per function)
  satisfies all cross-function constraints. Settled 2026-11-12 (worker layout-171c): the file
  is exact as a complete translation unit under `/Zi` with an inferred statement layout;
  `/Zd` violates 24 constraints and no debug option 26. Declaration-sensitive functions
  there: 07BE, 2086, 0EEA.
* **Private `_BSS` arrays are laid out in reverse declaration order** (worker win2, 23AE:
  declaring `g_8DA6[45]` before `g_8CF2[45]` puts `g_8CF2` at the lower address, 8CF2).
* **A BP-slot value while SI/DI are free is usually an /Og CSE temporary, not a named local**:
  repeating the expression (`ev.code`, `g_5702[0]`) instead of caching it in a local made
  218D:02D5 and 218D:000C exact; with a local the value goes to SI.
* **Chained assignment order matters**: `cur = start = f()` vs `start = cur = f()` allocate
  differently (218D:0656).
* **Dead but incremented locals keep a frame word** and a dead load (22BF:04A7 `objNum`).
* **Flag-field width**: testing a flag through a word (`*(unsigned far *)(o+0x24) & 4`) gives
  `mov al,[..]; and ax,4`; an `unsigned char` field gives `and al,4 ... sub ah,ah`. Both occur
  in one module (22BF:02AF word; 011F/01A9 byte).
* **Index type**: a `char` field used directly as a far-array index gives a byte `imul`; via an
  `int` local it gives `cbw; mov cx,6; imul cx` (22BF:0C38, 0CDD).
* **The window library (218D, 22BF, and 20E8/23AE compatibly) needs `/Zd`**: some within-group
  relocation orders require its record breaks (22BF:0D81, 218D:052F).
* **A repeated far-memory char expression gets a byte CSE temporary** (worker simB):
  `if (BlistT[i]==0) continue; caste=(BlistT[i]&0x78)>>3;` stores `mov [bp-2],al`;
  an explicit `t = BlistT[i];` does not.
* **One plain auto removes dead far-address temporary spills**: `if (map[x>>1][y>>1] < s)
  map[x>>1][y>>1] = s;` alone spills `[bp-4]/[bp-2]`; with `v = map[..][..]` (or any unused
  `int`) the frame is 4 with no spills (JamScent*, AlarmHere2).
* **An assignment inside a call argument is evaluated first**: `f(nx, ny = y+Dy8[i])` computes
  and pushes `ny` first and allocates the Dy8 CONST word first; separate statements
  compute `nx` first regardless of order (ExitHole, DoSow, AddAntLion, GetNestDir).
* **Early returns**: separate `if (a) return 0; if (b) return 0;` place the return block first,
  `||` places it last; `if (f()==0) return 0; return X;` reuses AX from the call.
* **Materialised boolean**: `if ((a==0x51) == 0)` gives `mov ax,1 / sub ax,ax / or ax,ax`.
* **Switch**: case blocks are laid out by value, not source order; per-case calls with
  different constants are cross-jumped into `mov ax,K; jmp` tails.
* **Frameless /Og functions**: no parameters and no stack locals means no BP frame, only
  `__aFchkstk` and `push si/di`.
* **NAME-2: identifier spelling can matter in functions with `_asm`** (worker rootD, probe
  `evidence/codegen/NAME-2-local-slot-order.json`): there the stack-slot order of locals follows
  the names (f_277E_01FA exact only with i/base/bios-like names). No effect was seen in /Og
  functions without `_asm`, so NAME-1 stays retracted for ordinary code.
* **/Og overlays declared locals with disjoint lifetimes** (a `char` shared a slot with a
  `long`) but never overlays CSE temporaries. Separate char slots in the original mean repeated
  expressions, not variables (f_284A_05C5, 067F).
* **Chained assignments store the rightmost variable first** (`s = base = ...`).
* **Cross-jumping never merges `mov cx,SEG x` for different symbols**, so identical-looking
  segment loads identify separate externs (voice tables of 277E).
* **6.00A and 6.00AX can differ below the C4203 limit** (worker ovl12): S12 DrawMapCursor
  compiles to different code under the two profiles, so an existing module must be re-verified
  when its profile changes (promote.py does this).
* **Symbol-table count is global to the file**: padding directly before a function had no effect,
  while identifiers at the top of the file (a natural `#include <string.h>`, unnamed-prototype
  blocks) did (S12 0B76, S13 01E5, S14 PictureDialog). A function's own locals affect only later
  functions (worker rootC, 0798/2662).
* **Duplicate declarations are not neutral** (2026-11-11): a block of repeated `extern`
  declarations inserted before the first behaviour-reviewed function of five modules entered
  those identifiers earlier and made nine exact functions inexact (commuted additions,
  reversed comparisons: PopUpInfoWindow, DrawCurBalloons, DrawSpider, PrevListLine,
  f_23E6_0392, win_Recalc, f_2505_0831, f_2505_08EA, f_1E57_0F8E). Removing the block
  restored all nine (`evidence/canonical/declaration-context/publication.json`). Keep each
  declaration where the file first needs it; a draft tuned inside a hoisted block is tuned
  to the wrong context (f_1C62_0415 goes from 1 differing byte to +4 bytes without its block).
* **Pointer walks**: the /Og strength-reduced shape comes from explicit pointer increments in the
  `for` header (`y++, p += 64`), not from `/Ol` (S12 0432/080E).
* **Block layout**: `if (c) goto L;` pulls L's chain inline and moves the fall-through after it;
  the compiler places a goto target after its last jumping predecessor (workers rootC, big).
* **Boolean assignment**: `if (x) a=1; else a=0;` (cmp/sbb/inc) keeps earlier zero stores, while
  `a = x != 0` lets them sink (InitSpider).
* **REG-2** (probe `evidence/codegen/REG-2-eliminated-result-local.json`): a local that only
  carries the return value is eliminated but still takes SI during allocation, pushing a
  parameter into DI.
* **Address-taken locals** get stack slots ordered by use count after copy propagation, with ties
  broken by push order. A dead store is removed only if its slot is never read (worker big,
  work/big/sl5.c, t4.c, u2.c).
* **Static `_BSS` layout depends on identifier spelling** (probe
  `evidence/codegen/BSS-1-static-bss-name-order.json`, worker m0250): statics are ordered by a
  hash of their names, and ties go to the later declaration. Private static names are unknown,
  so names that reproduce the layout are *layout-consistent hypotheses*, not recovered names.
  Record them as such.
* **Genuine-assembly sources are symbolic transcriptions.** For modules classified as assembly
  (ASM-1/ASM-2), the source is a readable MASM rendering of the original instructions (labels,
  named procs, named data and far targets; generator work/ovlA/d2a.py). It is the only
  form an assembly reconstruction can take, so it is counted separately from C
  (`exact_asm_bytes`) and never as recovered C.
* **MASM 5.10 encoding details** (worker ovlA): a forward `jmp` becomes `EB xx 90` (write
  `jmp short` when the original has no pad, `jmp near ptr` for an in-range `E9`); `xchg r,r` puts
  the first operand in the reg field; a forward code label in a memory operand needs an explicit
  `cs:`.
* **RTLink groups own-segment far references by target offset** (per called label), e.g. the
  S00:31AD / S01 call runs; the relocation key of an own-segment pointer includes the target
  offset.
* **/Zi line entries** (worker resA): an entry goes on the last line of each statement; a `for`
  header gets two; a braced `while` adds one on its closing `}` line; `else`, braces, labels, dead
  statements and a final `return;` add none. The LINNUM buffer flushes every 52 entries counted
  across the whole file, so line layout anywhere earlier in the file moves later record breaks.
* **Byte-equivalent unknowns.** Some exact sources contain choices the bytes cannot decide: which
  far variable of the same segment a dead expression names (only its CONST segment word
  survives, e.g. S05 AntMenu), the spelling of private statics beyond their BSS hash (BSS-1/2),
  and local names outside `_asm` or `/Od` functions. These are hypotheses consistent with the
  bytes. They are marked in source comments and never counted as recovered names.
* **Per-file debug options**: S05:35F5, 277E and 0798 are proven *without* /Zi. Choose /Zi,
  /Zd or neither per module by the relocation-order evidence.
  Root:295C is now a complete TU with proven cross-function order under `/Zi`: its earlier
  partial source placed f_295C_0391 last, so it could not settle the whole-file debug option.
* **Identifier spelling can change code in the `_fastcall` module 2505**: renaming
  win_WinRectAddr (2505:025F) to its address name changes the code of win_WinAddr and win_ObjAddr,
  so the historical renamer kept the old name (supervisor, 2026-09-30). This is a third instance of
  name-dependent code generation, after NAME-3 (/Od) and NAME-4 (`_asm`).
* **Relocation order** inside a module is target-grouped by RTLink (open, see
  `docs/exe-format.md`).
* **Frame words are shared by lifetime** (supervisor, 2026-11-12; GetMyRandDirs, S25:3BA4). With
  `/Oe` two locals whose lifetimes do not overlap get the same frame word, whatever the
  declaration order. A local that keeps a word of its own is therefore live at the same time as
  its neighbours: in GetMyRandDirs the unshared flag word showed that `right` is also the index
  of the earlier scan loop. Positive control: the promoted source; negative contrast: the same
  source with a separate scan index (frame 16 instead of 18).
* **Duplicated branches share their common tail** (GetMyRandDirs): two branches that each contain the same call and test, differing only in the
  index variable, compile to two argument prefixes that join in the middle of the argument
  evaluation. A shared block reached by `goto`, or branches that end in different jumps, do not.
* **`(x & m) ^ m` in one expression folds to `~x & m`; through an `int` local it does not**
  (f_2815_0165, root:2815). `level = p[2] & 0x3f;` followed by a use of `level ^ 0x3f` keeps the
  byte `AND`/`XOR` pair; an `unsigned char` local or a single expression folds.
* **An always-true unsigned comparison is folded late** (f_2815_0165): `if (u >= 0) v += a;`
  emits no test, but `v` is not merged with a later `v += b` into one sum, which every other
  spelling tried (`if (1)`, `do {} while (0)`, a block, `sizeof`) allows. In the source the test
  is written on an unsigned parameter; that reading is a hypothesis.
* **Switch bodies are not laid out in source order** (LessonDone, root:0E2E, not yet exact):
  moving or stacking `case` labels in the source changes nothing. Bodies appear in the order
  the jump table first reaches them; of two bodies with identical code one survives, and which
  one depends on how each is written. `build/workers/claude/settle/lesson/swdis.py` (scratch)
  lists such a function with the table decoded.
* **Unused scalar stores vanish, stores to an array element stay** (InvertPatch, S13:384C):
  `h = a; h = b;` keeps only the second assignment, also when a label, a block or a test lies
  between them. A store through an array element or a structure member is always emitted, even
  when nothing reads it. Stores that survive without a reader are therefore not plain locals.
* **A value used again in a later basic block is kept in a frame word** (InvertPatch): inside
  one block a repeated product stays in a register (copied to BX if needed); when its next use
  is in another block it is stored to a frame word at once and reloaded there. A test whose
  body is an unused scalar assignment leaves no code but still ends the block; an empty test,
  `if (1)`, an unused label and `do {} while (0)` do not. Positive control: the promoted source;
  negative contrast: the same source without the test (256 bytes instead of 261, frame 26
  instead of 30).
* **Declaration numbers that coincide modulo 17 change code** (DrawMapCursor S12:384C and
  f_20E8_0903 root:20E8, neither exact yet). Putting N unused file-level identifiers before one
  declaration changes the function only for isolated values of N, and N and N+17 always agree.
  The affected code is whether a repeated far global is read once and kept in a register, and
  which operand of a commutative operation is loaded first; the spelling of the expression has
  no effect. Reading: a 17-entry table indexed by declaration number in the code generator, most
  likely for repeated subexpressions. This is the mechanism behind the "identifier count"
  entries on the status page. The scan scripts are in `build/workers/claude/settle/map/` (scratch).
* **Symbol-table volume and the source file name are not inputs** (DoCalcTile, root:0250, not
  yet exact; tested because MSC 5.10 showed pressure bands in another project). A synthetic
  header of 50 to 5,000 unrelated declarations (extern ints, prototypes with named parameters,
  40-character names, structures, string literals) before the module changes nothing except the
  modulo-17 flip above, under 6.00AX and under real-mode 6.00A, up to the compiler's own limit
  (C1055, C1027). Seven base names from one to eight characters give identical code records.
  `#pragma optimize` for each letter and common combinations, on and off, does not give the
  original shape either. Scripts: `build/workers/claude/settle/pressure.py`, `envtest.py`,
  `pragma_scan.py` (scratch).
* **Writing the same call in both branches changes register allocation** (mem_resize_in_place,
  root:171C; worker open10-ralloc). With the free-and-carve call and `return 1` written in
  each branch the compiler merges the tails and keeps the size parameter in DI; the same
  call written once after the `if` puts the zero offset in DI instead (148 bytes for 144).
* **A newline after a case label is an input** (LessonDone, root:0E2E; worker open10-lesson,
  probe `build/workers/open10-lesson/CASELINE-1.json`, also without `/Zi`). Of two case
  bodies with identical code, which one survives depends on whether the first statement
  shares the line of its `case` label.
* **A nested `if` takes a declaration number** (yellow ant file, S25:3BA4, 2026-11-12).
  Writing `if (a && b)` as `if (a) if (b)` compiles to the same instructions and adds one /Zi
  line entry, but it shifts the modulo-17 declaration numbers of everything declared later
  like one more identifier would. Control: nesting the `kind == 0 && SRand2()` test of
  AnimYellowFight alone changes GetMyDis from 470 to 487 bytes; with one parameter name
  removed from a prototype the file is exact again. Three different layouts with every
  nested `if` offset one for one by an unnamed parameter directly after it are exact as a
  complete file. Splitting a condition over several lines adds no line entry and no number;
  splitting `a = b = v` into two statements adds one line entry and no number.
* **Record breaks of a complete file are solved with `tools/records.py --plan`.** It gives, per
  52-entry flush, how many line entries must be added or removed before it. The yellow ant
  file needed four more before AnimYellowFight's second SRand2 call and eight in total before
  GetMyDis' last return; the result is recorded as layout inferred because the layout is not
  unique.
  `python evidence/codegen/edit_view_record_controls.py` checks the same mechanism in
  DrawEditGraphs and DrawCurBalloons: two negatives retain their complete instruction streams
  but fail the original relocation order. This proves grouping constraints, not original spelling.
* **The far uninitialised data at 50F6:01FE..10C1 is one emission run** (2026-11-13, worker
  communal-order, checked independently; `python tools/research/communal_runs.py`,
  `tests/test_far_communal_run.py`). Along the original addresses the name checksums of the
  268 objects with an original name form exactly 64 rising runs, as rule COMDEF-1 predicts
  for one object file; a shuffled order gives about 134. Declarations that belong together
  advance one bucket each (MeTargIndex..MeTargLifeY, DogX..DogBarkDelay, the ten H_ arrays).
  Supported: these 313 objects were emitted by one object file, or first referenced by one in
  that order, and each one's declaration ordinal modulo 64. Not given: which file, the
  ordinals, the order between turns of 64. RTLink/Plus 4.14 and 6.10 allocate communal
  variables in first-encounter order; the release that linked the game is not in hand, so the
  linker half is a hypothesis. The 45 objects without a name get a bucket and a checksum
  interval that a proposed name must satisfy. Applied 2026-11-13: 35 of the 37 Tier B data-alignment
  proposals fit the run and the Win16 object size and are recorded as CONFIRMED; FracSineTab
  and EggBalloonIndex fit the run but not the size and stay address-named. The other far communal data at 50F6 shows
  no further emission run (10 checksum runs where a shuffle gives 11.5; worker communal-rest,
  `build/workers/communal-rest/`); five names there were applied on usage plus a size match
  above 2 bytes, six 2-byte proposals stay open because equal spacing does not discriminate
  (editHeight and editWidth could also be swapped). The order is unrelated to the relocation
  target order and to the Windows build's order. The other 107 far objects and the 18 near
  ones are outside this fit.
* **A function definition takes a declaration number too, and unowned bytes can be whole
  functions** (alerts and clip files, root:1C62 and root:1E57, 2026-11-12). The 18 bytes no
  claim covered in these two files are three unreferenced functions. Adding the one in the
  alerts file changed its neighbour `f_1C62_06A6` (operand order of `err > sys_nerr`); the
  file's duplicated runtime declarations had been compensating for the missing function.
  A forward prototype does not move the effect; where `sys_nerr` is first declared does.
* **A label on a `break` inside a loop starts no /Zi record at the loop exit** (alerts file,
  worker layout-1c62). `goto done` to a label after the loop and to `done: break;` at the end
  of the loop body compile to the same bytes, but only the first starts a record at the exit
  address. Recorded as steering for `f_1C62_00D5`; forty label-free spellings change bytes.
* **A folded test can stand for a variable that holds a constant** (RandWorld, S08:35F5,
  2026-11-12; rule ZERO-1 no longer needed there). The Macintosh build zeroes a register
  before the first loop, stores that register into six maps and later reuses it for the
  random roll. `roll = 0;` before the loop with `= roll;` in the six stores is exact in DOS;
  literal zero stores give 1,359 bytes for 1,355, and the same construct with any other local
  gives 1,358. Check the other builds for a variable where our source has a literal.
* **A folded test can stand for a different sharing of locals** (DoAntMoveY, S25:3BA4,
  2026-11-12, worker witness-moveY; rule USE-1 no longer needed there). The Macintosh build
  keeps the direction in one register throughout and the plane saved before EnterNest or
  ExitNest in another. One direction local `d` and a separate `oldplane` are exact in DOS
  without the folded attribute test. Negative: the file selector `o09_35F5_03C6` has no
  witness (the Macintosh uses the system file dialog, Windows lacks the affected regions).
* **Which names count toward declaration numbers** (2026-11-13,
  `python tools/research/declaration_kinds.py`). In the declaration-sensitive intro file
  (S16:384C), inserting 1..17 names before the sensitive code: `extern` variables, struct
  tags and `typedef` names give the same pattern of changed code (exact again at 17);
  `#define` constants, `enum` constants and struct member names never change code. So named
  constants and struct field names are free; a shared header may hold one struct tag and
  must be included where the file defines that struct today; headers of function and data
  declarations move where declarations first appear and change code.
* **Repeated declarations were mostly inert** (2026-11-13). 134 repeated file-scope declarations
  in 14 files, mostly hoisted blocks copying later declarations (67 in map_window.c, 29 in
  game_session.c). Removing the later copies left every claim exact in 13 files; they are gone.
  Removing the earlier copy instead changed code in five of them (yard.c, scenario_dialogs.c,
  lifecycle.c, locking.c, edit_view.c): where a declaration first appears is an input, how
  often it repeats is not. In tutorial.c both copies of three prototypes are needed (recorded
  as layout inferred). Script: build/workers/claude/dups/dups.py (scratch).
* **White space alone moves line entries** (yard file, S06:35F5, worker yard-layout,
  2026-11-12). An `if` on the line after its `else` usually adds one line entry (21 of 23
  sites; none where the entries merge at one offset), and a single-statement `if` written on
  one line with its statement usually saves one. Neither takes a declaration number, so no
  later function changes. Prefer these to nested `if`s when solving record breaks.
