# SDL3 port repair method

**Maintenance state (2026-12-04).** Port repair is no longer the active mission; the
method below applies when a port defect is investigated for diagnosis or validation.
See [semantic-closure.md](semantic-closure.md).

**Architecture:** readable native canonical C is the shipped source, in the spirit of
stunts_recon. No static recompilation. The closed canonical DOS build
(`functional-source-oracle-v1`) is the oracle; original machine code and the
differential tools are debugging aids, not a proof obligation.

## Layers and oracles

```
original SIMANT.EXE            primary oracle: historical behavior, machine semantics
  -> matching canonical DOS     secondary oracle: readable source of game logic/state
  -> mechanical projection      representation only: widths, ABI, pointers, ASM-to-C
  -> SDL3 platform layer        host services replacing DOS/BIOS/hardware
  -> native presentation        future native windows/UI over the same game core
```

* **Ownership.** Canonical source owns game behavior, the projection owns
  representation conversion, the platform layer owns host services, presentation
  owns presentation. Higher layers never reimplement game logic; they consume
  generated projections, thin adapters and explicit interfaces, so a fix below
  propagates upward by rebuilding, never by repeating it by hand.
* **Diagnose downward.** From a symptom, compare each layer with the one below:
  presentation -> platform -> projection -> canonical DOS -> original EXE. Stop at
  the first layer that differs from the correct output of the layer beneath it,
  fix it there and rebuild upward. Never patch the visible symptom first and never
  compensate in a higher layer for a defect below it.
* **Matched source is historical.** If the original and canonical DOS agree and
  native differs, the defect is above the matching layer (projection, ABI,
  compiler-semantic preservation, platform, presentation). Do not modify matched
  canonical source to suit the native compiler or to clean up awkward, undefined
  or MSC/x86-dependent behavior; encode the needed preservation (overflow, AX
  results, adjacency, folding) in the projection. Canonical source changes only on
  original-binary evidence that the reconstruction is wrong (incomplete or
  misscoped match, misattributed fixups/data, a disproved source hypothesis, or
  canonical DOS disagreeing with the original in the supported domain). Historical
  bugs stay historical; exposing, normalizing or excluding them on the modern
  platform is a separate, explicit platform decision.
* **Keep interfaces corrigible.** Contracts expose semantics, not our temporary
  mistakes; when a lower assumption proves wrong, fix the contract and its
  consumers instead of keeping a compatibility shim. Each layer stays independently
  buildable and checkable. Published oracle checkpoints stay immutable.

## Modern Windows presentation (`--windows`)

The single-window SDL3 build is the accepted baseline (`sdl3-baseline-v1`). The
modern presentation runs the same executable and game with its logical windows
as native SDL windows; without `--windows` nothing changes.

* **Boundary.** DOS composites all logical windows into one VGA screen: m1E57
  computes each window's visible region from the stack `g_5702`, and
  `clip_SetWin` selects it. Win16 SimAnt replaces exactly this with native windows
  (its `clip_SetWin` is empty; each window draws through its own DC). Here
  `platform/window_hosting.c` observes cross-module calls into the m1E57 clip
  entry points (`-Wl,--wrap`, bodies unchanged), gives each hosted window its own
  VGA plane set (`graphics_vga.c` routes each aperture byte per pixel) and an
  unoccluded clip list; shared windows keep the canonical occlusion, computed by
  `f_1E57_038E` over their sub-stack. Window records, the stack, hit testing,
  event dispatch and draw hooks stay canonical.
* **Hosting** (`platform/sdl3/native_windows.c`, Win16 contracts from
  simantw_recon `docs/portable-windows-reference.md` §0 and
  `evidence/port/sections/ANSWERS.md` §1/§3/§7). Every logical window, dialogs
  included, is an owned top-level window (owner: the main window) at one global
  `--scale`, created on the first `win_Open`, hidden on `win_Close`, reused, and
  brought to the front when it opens or becomes the logical top (Win16
  `BringWindowToTop`). Hidden windows reappear where the user left them unless
  object 0 is anchored (`+0x18..+0x1E`), as Win16 re-places them. The title object
  (object 1, type 0x0c/0x12) becomes the native caption and leaves the client
  area; without one the window has no caption (Win16 `WS_DLGFRAME`). Flag 4 gives
  the close button, flag 8 a sizing frame.
* **Native actions in the game's pump.** `f_218D_02D5` (behind `win_Events` and
  `win_GetEvent`) first calls the empty canonical stub `f_1B28_0069`; its wrapper
  runs native actions there, where Win16 dispatched window messages: close
  -> `win_Close` (WM_CLOSE), raise -> `f_20E8_0725` (WM_MOUSEACTIVATE; a background
  click only raises, and with a modal top window (+0x1C & 0x40) the modal window is
  brought forward), resize -> the Win16 WM_SIZE record update followed by DOS's own
  geometry tail (`win_Recalc`, `f_1E57_038E`, `g_62EC`, exposed redraw, hot boxes),
  menu -> the `0xFDxx` command event the DOS pull-down posts.
* **Popups.** A save-under box (`GSaveRect` .. `f_1CE2_056C`: information and choice
  boxes, pull-downs) gets its own planes and is a native popup over the window it
  appears on (Win16 `PopUpInfoWindow`). A held drag maps through the native window
  under the pointer (`WindowFromPoint`), so prox menus opened at the mouse work.
* **Menu bar** (`platform/sdl3/native_menu.c`): a native Windows menu built from the
  game's menu resource (`g_6054`), states mirrored on `WM_INITMENUPOPUP`, selection
  posted from the pump; the main window starts below the game-drawn menu bar rows.
* **Presentation.** Hosted content is drawn 1:1 at the scale, never stretched;
  the OS cursor replaces the software cursor (Win16 class cursor IDC_ARROW).
* **Drawing without a clip list** (text and animation that dialogs draw after
  clearing `g_5AAC`) goes to the logical window under each pixel, like full-screen
  lists; only the desktop list draws on the main window. A hosted window's planes
  are erased white when it opens or is resized (Win16 class brush, WM_ERASEBKGND).
* **Edge scrolling.** `f_00F8_01BE` scrolls the map while the pointer is at a
  screen edge; the edit view's own window is that screen (its client edges map to
  the logical screen edges), leaving it puts the pointer back inside, and the main
  window has no edge zone. The canonical edit view cannot exceed the 640x480
  logical screen: the S00 drawing projections address VGA with 16-bit offsets at
  80 bytes per row, and its cell cache is 40x30.
* **Modern Game Window** (`docs/modern-frontend.md`). Window 0's map area is a
  world-space renderer (`platform/sdl3/modern_game_view.c`) over read-only views
  of canonical state (`portable/whole_program/modern/`): any native size, wheel
  zoom about the cursor, middle-button pan, smooth camera following, optional
  linear filtering (`--smooth-zoom`). The canonical edit view keeps drawing at
  game cadence (its draw path consumes the RNG) and remains the game's camera;
  the overview's indicator shows the modern visible area.
* **Tests.** `portable/tests/runtime/run_windows.py` and `run_modern.py`; replay
  lines `op@ID` address hosted windows in client-local coordinates, `close@ID`,
  `resize@ID W H` and `menu FDxx` the native frame and menu, `size@ID W H` the
  native client size and `wheel@ID X Y STEPS` the mouse wheel; `--debug` records
  window input.

## Closure target: the normal shipped game

Shipped assets and configuration, normal VGA gameplay, keyboard/mouse input, the
supported Sound Blaster configuration, menus and dialogs, starting a game and real
gameplay, sustained simulation, Save/Load, ordinary successful execution on a modern
host. The SDL3 port is done when it launches normally, plays normally, matches the
DOS oracle's game/simulation behavior over meaningful scenarios, saves and reloads
correctly, runs sustained gameplay without divergence or crash, keeps video, input
and audio working, and has no known observable discrepancy in this domain.

## Loop

1. Build and run the real SDL3 executable through the normal game flow into play.
2. Compare observable behavior with the DOS oracle (`portable/tests/acceptance/`
   deterministic replay: logical game state, SaveRec, RNG, audio command stream).
3. Take the first observable divergence; check original vs canonical DOS vs native
   only as far as needed to know which side is wrong.
4. Fix it at its root cause, preferring mechanical ABI/type conversion,
   ASM-to-readable-C projection, platform boundaries and SDL adapters. Canonical
   game algorithms change only with evidence that the canonical source is wrong.
   If a general converter fix cleanly covers the bug's class, apply it; otherwise
   fix what supported gameplay observes and move on.
5. Add a focused regression; rerun the scenario; repeat.

## Verification matrix

`evidence/port/verification-matrix.json` is the port's progress record: per subsystem the
supported domain, coverage level (1 compiles, 2 unit/differential tests, 3 integration,
4 verified against the original DOS executable, 5 unverified or known to differ), the
original-DOS, canonical-DOS and native evidence, the known divergence, the first open
question and the next useful test or fix. Progress is verified behavioural coverage and
removed observable divergences, not test counts or source metrics. A subsystem is faithfully
ported only inside its stated domain and only with differential or end-to-end evidence;
compiling, isolated tests or a plausible screen are not equivalence.

## Not blockers

A difference does not block SDL3 closure merely because pointer representations,
heap layout or stack/register residue differ without an observable consumer, a
DOS BIOS/device quirk is irrelevant to the SDL3 platform, malformed or custom
resources reach an old out-of-bounds case, or an expression is unproven over its
full theoretical type range with no supported gameplay difference. Record such
findings briefly as unsupported-domain notes; do not open proof campaigns for them.

## Frozen Map reference layout (2026-11-18)

Normal Full/Experimental input to Map object 010E preserves DrawMapSpider's FF
cache marks. The faithful 640 S00 converter now admits that wrapped-AL lookup
through an explicit virtual DOS layout/load binding: raster segment 31AD, next
callback offset 166A and reference load 0824. Video mode installation binds it;
reset/unbind clears it. Original rotate/mask/duplicate operations remain. Other
unsupported colours and 320 FF still fail before writing output.

[Evidence, commands and scope](../evidence/enhanced-mode/map-frozen-dirty-cells.md)
link the original replays and the focused runner
`portable/whole_program/platform/tests/run_map_frozen_cache_tests.py`. Coverage
includes complete locked-instruction buffers for loads 0824/082C/0924, every
FF position and ordinary neighbour, all six ordinary transforms, both miniature
profiles, source/cache/RNG controls, and bare/enhanced freeze/move/unfreeze in
Full/Experimental. Enhanced sweep row 010E passes in both modes. Isolated
original spider/foot instructions also produce clipped-edge cache fixtures;
those controlled positions are not normal-play foot reachability evidence.

The working canonical DOS link's raster segment 3075 produces a different
30-pixel band at the retained Full checkpoint. A canonical-layout converter
control matches its captures separately. That remains layout debt
([T09](data-adjacency.md#t09--frozen-map-ff-reads-relocated-dispatch-data));
this scenario has no three-way FRAME_EQUAL claim. New GUI claims concern complete
native conversion buffers and interaction, not synchronized whole-game scanout.
