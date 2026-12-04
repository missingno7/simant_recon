# Native window/object database

The enhanced asset catalog exposes 34 window definitions and 285 object definitions from the English HCEGANT database. Codes run from window `0x0000` through `0x2100`. The catalog has no window records for slots `0x22` through `0x2c`. Definitions, inline DOS text and payloads are const to consumers and valid through `enhanced_assets_free`. The decoder shares the asset loader's independently decompressed storage and uses no canonical cache, pointers or calls. [Native decoder](../../../portable/whole_program/enhanced/objects.c)

## Wire format and geometry

| Record or field | Evidence and decoding |
|---|---|
| Win header | `Win.count` is the word at `+0x0c` and window flags are at `+0x1c`. The object code has the slot in its high byte and the object index in its low byte. Window width and height in the native API come from object zero's stored bounds. `RepointObjects` starts at `0x2c + count * 4`, uses the word at object `+0x22` to advance and writes each live pointer to the table. `include/win.h`, `src/window/object_geometry.c:42,160`, `src/window/lifecycle.c:45`. |
| Obj bounds | Signed LE left, top, right, bottom at `+0x00`. Bounds are half-open. The native `x,y,w,h` subtract object zero's stored L/T for position and each object's own L/T from R/B for extent. `stored_bounds` retains all four absolute words. `include/rect.h`, `src/window/object_geometry.c:158,309`. |
| Obj layout references | Object `+0x08` is a four-word layout base tuple, `+0x10` has the four operands and `+0x18` has the four modes. For each axis `_win_CalcObjElement` adds the corresponding base to zero (mode 0), the operand object's L/T/R/B (1–4), or the operand-indexed argument word from the window (5). `win_Recalc` starts with all four output edges unresolved at `0x8000`, iterates references and autosize to a fixed point, sorts each rectangle's edges and updates the cached Win rectangle. The only shipped autosize flag is on the bitmap at `0x1A01`. `src/window/object_geometry.c:118,213,250,276,309`. |
| Obj attributes | Group byte at `+0x20`, type byte at `+0x21`, flags word at `+0x24`, primary palette at `+0x26` and selected palette at `+0x27`. Group 0 participates in source group operations because they compare the byte directly. Both palette indices are preserved raw. `include/obj.h`, `src/window/object_attributes.c:253,274`, `src/window/drawing.c:113`. |
| Obj payload | The raw view spans `+0x28` through `record_bytes - 1`. Draw-time consumers read bitmap IDs and inline strings at their record offsets. `win_LoadWindow` initializes runtime formatting handles (16–18) and list state (4). The native definitions preserve the wire bytes. `src/window/object_geometry.c:78`, `src/window/lifecycle.c:64`, `src/window/drawing.c:220`. |
| Kind 0, ID `0x80` | First three LE words are the preload loop limit (34), number of colours (16) and number of groups (6). The remaining bytes have no established meaning for this loader. `src/window/lifecycle.c:119`. |
| Kind 0, ID `0x81` | Six bytes per colour entry. `win_SetColorFromObj` uses byte 0 for foreground and byte 2 or 3 for the background in colour or monochrome. `win_RectFill` can combine 2 and 3, and `win_DrawButtonBorder` also uses byte 1 in the selected colour-mode bevel. The role of bytes 4–5 is unestablished for generic object drawing. `src/window/drawing.c:105,113,132,183`. |
| Kind 0, ID `0x83` | Forty purge bytes. A zero preloads the window and unhooks its database cache entry, a nonzero byte leaves it for on-demand loading. Five preload IDs are `0x0000`, `0x0100`, `0x1200`, `0x1300`, `0x1900`. `src/window/lifecycle.c:132`. |
| Kind 9, ID = display mode | The source initializes 45 slots to the `0x8000` sentinel and copies 40 four-word tuples (320 bytes) if the record exists. On load a tuple whose first word differs from `0x8000` replaces **only object zero's +0x08 layout tuple**. Otherwise the source saves object zero's stored layout into that slot. It copies object zero's unchanged `+0x00` bounds into the Win header. Children and their layout tuples retain their stored values. `win_Recalc` later incorporates the override through the reference rules above. `src/window/lifecycle.c:55–64,110–116`, `src/window/object_geometry.c:309`. |

VGA (mode 8) has no kind-9 placement record. EGA (mode 0) has 31 non-sentinel tuples, of which 10 differ from the authored layout. For example, Game's tuple changes from `(14,22,404,357)` to `(14,22,404,325)`, Map's stays `(118,24,516,324)`, and Yard's changes from `(62,62,516,324)` to `(62,18,516,324)`. Both runtime probes saw the same load-time screen rectangles. The native relative geometry represents the authored template. Use `enhanced_window_layout_override` for the replacement tuple when resolving another profile, and live snapshots for rectangles or state changed by open arguments, dragging, resizing or game hooks. [Override and geometry APIs](../../../portable/whole_program/enhanced/objects.h)

## Object types and renderer behavior

`win_DrawWindow` traverses the list in record order, draws the frame controls and invokes window hooks. `win_DrawObject` gates drawing on flag `0x0001`. `win_DrawObjectI` pushes clipping on `0x0200` and uses bits 7–8 for text justification. `win_activate_pointer_regions` registers flag `0x0002` rectangles with their object codes and installs proximity tracking if it sees flag `0x0010`. `win_translate_pending_event` dispatches object events for the front window. Game, Map and Yard consume those codes in `ProcEditEvent`, `ProcMapEvent` and `ProcYardEvent`. [Draw traversal](../../../src/window/drawing.c#L374) · [Hit registration](../../../src/window/object_geometry.c#L409) · [Event translation](../../../src/window/events.c#L152) · [Game dispatch](../../../src/ui/game_events.c#L96)

“Generic” in the table means `win_dispatch_object_event` has no special branch for the type. With `0x0800` it flashes visible momentary objects or toggles persistent selection when `0x0008` is set. `0x0020` clears the group before a new selection and `0x0400` prevents toggling off the already-selected exclusive control. Selection changes redraw types 5/17, choose the bitmap for type 13, and invert other visible objects on an open window. [Click feedback](../../../src/window/events.c#L39) · [Selection and group changes](../../../src/window/object_attributes.c#L231)

Offsets in the table are relative to each Obj record. The selected palette byte affects ordinary drawing through `win_SetColorFromObj`. A picture field holds the object's own kind-2 resource ID, while hard-coded frame artwork and multi-picture controls are listed separately below.

| Type (count) | Draw path and attached data | Click path |
|---|---|---|
| 0 (21) | `win_RectFillOutline` fills and outlines using `+0x28` width. `drawing.c:150,234`. | Generic. |
| 1 (167) | No main switch drawing branch. The selected tail inverts the rectangle. Many rectangles carry hit regions or anchor custom painting done by the window hook. No payload bytes. `drawing.c:232–308`, `edit_view.c:668`, `map_window.c:590`. | Generic. The object code determines any game action. |
| 2 (6) | `win_RectFill` uses the resolved colour entry. A `+0x28` byte ships with these records with no established type-2 drawing role. `drawing.c:132,237`, `object_geometry.c:84`. | Generic. |
| 4 (1) | `list_draw_visible_rows` uses font byte `+0x28` and the normal/selected palettes for individual rows. The live List at `+0x2a` has visible count, row count, top row, top byte offset and end byte offset (five words), followed by the row-string Handle at `+0x34`. The loader clears the 14 bytes of List state. No inline row text. `drawing.c:240`, `lists_sliders.c:14,184`, `lifecycle.c:66`. | `list_process_click` maps Y to a row, applies exclusive/sticky selection and redraws. `events.c:46`, `lists_sliders.c:411`. |
| 5 (12) | Fills and calls `win_DrawButtonBorder`, then justifies inline text at `+0x2a` with font byte `+0x28`. The border reads the primary palette. `drawing.c:183,243,278`. | Generic. Feedback redraws the button with the new selection state. |
| 6 (38) | `win_DrawBitMapAtObj` uses the LE picture ID at `+0x28`, anchored at L/T. Failed kind-2 lookup fills the rectangle using the active attributes. Selected drawing inverts the rectangle. `drawing.c:251,308`, `pictures.c:42,107`. | Generic. |
| 8 (1) | `win_draw_vertical_slider` draws arrows `0x6d` and `0x6f`, fills the track and calls `win_DrawElevator`. The word at `+0x28` links to the list object (`0x1609` for slider `0x1608`). Elevator dimensions use live List state. `drawing.c:254`, `lists_sliders.c:244,286`. | `win_ProcSliderEvent` follows the link and scrolls the list on upper/lower arrow clicks. Modifiers can jump to an end. `events.c:49`, `lists_sliders.c:439`. |
| 9 (3) | Justifies inline text at `+0x2a` using font byte `+0x28`. `drawing.c:248,278`. | Generic. |
| 12 (1) | Fills the caption, paints a one-pixel foreground bottom edge, then draws inline text at `+0x2a` using font byte `+0x28`. `drawing.c:258,278`. | `win_track_move` when Win.flags has `0x0002`, then generic feedback. `events.c:53`. |
| 15 (15) | `win_RectOutline` draws an outline of width `+0x28`. `drawing.c:156,265`. | Generic. |
| 16 (9) | Formatted text. Font at `+0x28`, result Handle at `+0x2a`, inline format at `+0x2e`. When the Handle is null, the source draws the literal if it contains no percent sign or `g_6300` is set. `drawing.c:272–287`, `object_attributes.c:369,407`. | Generic. |
| 17 (1) | Button fill and bevel, then the type-16 formatting path and offsets. `drawing.c:268–287`. | Generic. Feedback redraws the formatted button. |
| 18 (8) | Caption fill and one-pixel foreground bottom edge, then the type-16 formatting path and offsets. `drawing.c:290`. | Title drag when Win.flags has `0x0002`, then generic feedback. `events.c:53`. |
| 19 (1) | `win_RectHOutline` paints **left and right** edges using width `+0x28`. `drawing.c:172,294`. | Generic. |
| 21 (1) | Fill followed by the same left/right outline using width `+0x28`. `drawing.c:300`. | Generic. |

Object zero's `+0x28` also supplies the frame artwork inset. `win_draw_frame_controls` draws close `0x64`, resize `0x70`, zoom `0x66/0x67`, the Win.flags `0x10` control `0x65`, and lower `0x69`. `win_set_frame_hit_rects` registers the corresponding bitmap-size regions. The panel hooks also draw dynamic content, such as the Game and Map tool icon. [Frame art](../../../src/window/drawing.c#L334) · [Frame click regions](../../../src/window/object_geometry.c#L365) · [Game hook](../../../src/ui/edit_view.c#L668) · [Map hook](../../../src/ui/map_window.c#L590) · [Yard hook](../../../src/ui/yard_window.c#L192)

### Remaining unknowns

- The second byte of the font payload (`+0x29`), bytes after an inline string's NUL, the type-2 byte at `+0x28`, and the unused portions of the metadata retain their wire values without assigned meanings.
- The decoded picture IDs are proven from the drawing dispatch. Of 38 type-6 IDs, 36 resolve in the shipped catalog. `0x1902` carries ID 7002 (also named `PIC_YARD_DRAW_BACKGROUND`), and `0x1A01` carries ID 2100. Both IDs are absent from shipped HCEGANT and SHARED kind 2. `win_DrawBitMapAtObj` has a missing-picture fill path. The decoder preserves both IDs so callers can observe the missing art explicitly. [Picture fallback](../../../src/window/pictures.c#L107) · [Yard picture ID](../../../include/pictures_ids.h#L82)
- `0x1203` stores selected palette index 63 with the selected bit clear. The meaning of 63 is unestablished. It remains visible in `selected_color`, and the colour lookup returns NULL for indices outside 0–15.
- Type 13 has an evidenced two-picture layout, selected LE ID at `+0x28` and normal LE ID at `+0x2a`. No shipped object exercises this branch. `src/window/drawing.c:262`, `src/window/object_attributes.c:240`.

## Verification

- `python portable/build.py --sdk D:/Prog/simant_recon/build/deps/sdl3-sdk/SDL3-3.4.16/x86_64-w64-mingw32 --out build/workers/panels-objdb/build` passed. The build linked 94 native services with zero undefined symbols. It used the worktree's ignored `assets` junction targeting the supplied runtime assets and `PYTHONPATH` pointing to the scratch copy of pinned pycparser 3.0. The services/header entries in `portable/platform.json` automatically became build input pins. Build receipt (worker scratch, not retained)
- `python -B portable/tests/hidden_desktop.py portable/tests/enhanced/objects.py --build build/workers/panels-objdb/build --out build/workers/panels-objdb/proof-windows` passed. Both canonical profiles ran on the private desktop with SDL dummy video. VGA used the normal `--windows` asset entry point. The probe compared the five resident windows after `win_LoadAllWindows` and the 29 on-demand windows at `win_LoadWindow`'s final unlock, after its initialization and before the unlock can discard the source handle. Every object matched in stored bounds, live load-time layout tuple, type, flags, group, palettes, stride and inline text. Both runs also checked the counts and colour-table rows. Runtime and static receipt (worker scratch, not retained)
- `python -B evidence/enhanced-mode/panels-objects/dump_objects.py --assets build/workers/panels-objdb/build/runtime-assets --native build/workers/panels-objdb/proof-windows/vga/native.txt --inventory D:/Prog/simant_recon/build/workers/enhanced-design --out build/workers/panels-objdb/static-proof` passed. The prior resource inventory, generated by `enhanced-design/inspect_sources.py`, agrees for all 34 windows and 285 objects on stride, type, flags, bounds, layout and text. The 285-row control ledger agrees on code/type/flags. Independent decoded catalog (worker scratch, not retained) · [Dumper](dump_objects.py)
- `python tools/validate.py` and `python tools/repository.py --write-status` passed in the isolated scratch checkout. The reconstruction test suite reported three skips. The generated progress and status pages remain in the scratch checkout. Validation log (worker scratch, not retained) · Generated status (worker scratch, not retained)

## Game, Map and Yard objects

Rectangles use relative `(x, y, w, h)` in pixels. Picture IDs are decimal and labels are stored text or formats. A dash indicates no attached field.


### Game · `0x0000`

| Code | Type | Rect (x, y, w, h) | Picture | Text or format | Group |
|---|---:|---|---:|---|---:|
| `0x0000` | 15 | (0, 0, 404, 357) | — | — | 0 |
| `0x0001` | 18 | (2, 2, 400, 18) | — | `%s` | 0 |
| `0x0002` | 6 | (12, 18, 174, 237) | 15001 | — | 0 |
| `0x0003` | 6 | (2, 19, 48, 335) | 15000 | — | 0 |
| `0x0004` | 1 | (50, 19, 352, 321) | — | — | 0 |
| `0x0005` | 1 | (5, 22, 41, 11) | — | — | 0 |
| `0x0006` | 1 | (5, 40, 19, 19) | — | — | 0 |
| `0x0007` | 1 | (28, 41, 18, 18) | — | — | 0 |
| `0x0008` | 1 | (5, 66, 41, 19) | — | — | 1 |
| `0x0009` | 1 | (5, 88, 19, 19) | — | — | 1 |
| `0x000A` | 1 | (27, 88, 19, 19) | — | — | 1 |
| `0x000B` | 1 | (5, 110, 19, 14) | — | — | 0 |
| `0x000C` | 1 | (27, 110, 19, 14) | — | — | 0 |
| `0x000D` | 1 | (5, 127, 19, 14) | — | — | 0 |
| `0x000E` | 1 | (27, 127, 19, 14) | — | — | 0 |
| `0x000F` | 1 | (5, 148, 41, 11) | — | — | 0 |
| `0x0010` | 1 | (5, 166, 41, 11) | — | — | 0 |
| `0x0011` | 1 | (10, 195, 5, 63) | — | — | 0 |
| `0x0012` | 1 | (23, 195, 5, 63) | — | — | 0 |
| `0x0013` | 1 | (36, 195, 5, 63) | — | — | 0 |
| `0x0014` | 2 | (2, 271, 48, 84) | — | — | 0 |
| `0x0015` | 1 | (50, 340, 336, 15) | — | — | 0 |
| `0x0016` | 2 | (49, 266, 1, 89) | — | — | 0 |

### Map · `0x0100`

| Code | Type | Rect (x, y, w, h) | Picture | Text or format | Group |
|---|---:|---|---:|---|---:|
| `0x0100` | 15 | (0, 0, 516, 324) | — | — | 0 |
| `0x0101` | 18 | (1, 2, 513, 18) | — | `%s` | 0 |
| `0x0102` | 1 | (2, 20, 512, 256) | — | — | 0 |
| `0x0103` | 6 | (2, 187, 514, 135) | 14001 | — | 0 |
| `0x0104` | 6 | (2, 276, 513, 46) | 14000 | — | 0 |
| `0x0105` | 1 | (7, 281, 37, 26) | — | — | 1 |
| `0x0106` | 1 | (49, 281, 37, 26) | — | — | 1 |
| `0x0107` | 1 | (91, 281, 25, 26) | — | — | 1 |
| `0x0108` | 1 | (121, 281, 25, 26) | — | — | 1 |
| `0x0109` | 1 | (157, 279, 34, 18) | — | — | 2 |
| `0x010A` | 1 | (157, 301, 34, 18) | — | — | 2 |
| `0x010B` | 1 | (197, 279, 18, 40) | — | — | 2 |
| `0x010C` | 1 | (221, 279, 34, 18) | — | — | 2 |
| `0x010D` | 1 | (221, 301, 34, 18) | — | — | 2 |
| `0x010E` | 1 | (266, 279, 23, 18) | — | — | 0 |
| `0x010F` | 1 | (266, 301, 23, 18) | — | — | 0 |
| `0x0110` | 1 | (292, 279, 23, 19) | — | — | 0 |
| `0x0111` | 1 | (292, 301, 23, 18) | — | — | 0 |
| `0x0112` | 1 | (318, 279, 23, 18) | — | — | 0 |
| `0x0113` | 1 | (318, 301, 23, 18) | — | — | 0 |
| `0x0114` | 1 | (344, 279, 23, 19) | — | — | 0 |
| `0x0115` | 1 | (344, 301, 23, 18) | — | — | 0 |
| `0x0116` | 1 | (370, 301, 23, 18) | — | — | 0 |
| `0x0117` | 1 | (371, 280, 22, 17) | — | — | 0 |
| `0x0118` | 1 | (397, 277, 115, 44) | — | — | 0 |
| `0x0119` | 1 | (400, 279, 34, 8) | — | — | 0 |
| `0x011A` | 1 | (400, 302, 34, 8) | — | — | 0 |
| `0x011B` | 1 | (447, 291, 64, 5) | — | — | 0 |
| `0x011C` | 1 | (447, 314, 64, 5) | — | — | 0 |
| `0x011D` | 1 | (447, 279, 64, 8) | — | — | 0 |
| `0x011E` | 1 | (447, 302, 64, 8) | — | — | 0 |

### Yard · `0x1900`

| Code | Type | Rect (x, y, w, h) | Picture | Text or format | Group |
|---|---:|---|---:|---|---:|
| `0x1900` | 15 | (0, 0, 516, 324) | — | — | 0 |
| `0x1901` | 18 | (1, 2, 513, 19) | — | `%s` | 0 |
| `0x1902` | 6 | (2, 21, 513, 256) | 7002 | — | 0 |
| `0x1903` | 6 | (1, 21, 280, 256) | 7000 | — | 0 |
| `0x1904` | 6 | (2, 277, 512, 45) | 7010 | — | 0 |
| `0x1905` | 21 | (1, 247, 514, 30) | — | — | 0 |
| `0x1906` | 6 | (0, 234, 514, 51) | 7011 | — | 0 |
| `0x1907` | 1 | (9, 282, 33, 26) | — | — | 0 |
| `0x1908` | 1 | (49, 282, 33, 26) | — | — | 3 |
| `0x1909` | 1 | (89, 282, 33, 26) | — | — | 3 |
| `0x190A` | 1 | (128, 282, 33, 26) | — | — | 3 |
| `0x190B` | 1 | (175, 282, 34, 27) | — | — | 0 |
| `0x190C` | 16 | (217, 298, 34, 10) | — | `%d` | 0 |
| `0x190D` | 1 | (259, 283, 60, 11) | — | — | 2 |
| `0x190E` | 1 | (259, 297, 60, 11) | — | — | 2 |
| `0x190F` | 6 | (282, 21, 232, 256) | 7003 | — | 0 |
| `0x1910` | 1 | (326, 282, 33, 27) | — | — | 0 |
| `0x1911` | 1 | (369, 302, 23, 18) | — | — | 0 |
| `0x1912` | 16 | (475, 284, 34, 10) | — | `%d` | 0 |
| `0x1913` | 16 | (475, 304, 34, 10) | — | `%d` | 0 |
| `0x1914` | 2 | (2, 21, 512, 65) | — | — | 0 |
| `0x1915` | 19 | (1, 22, 514, 256) | — | — | 0 |
