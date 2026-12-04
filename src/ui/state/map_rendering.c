/*
 * Map image buffer, map and minimap geometry, scale and row-conversion callbacks.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * map_generated_buffer_handle: DOS InitMapFunctions allocates 2000h bytes tagged Generated
 *   buffer window; map drawing locks/copies that buffer and compares/updates its map values.
 *   Movable handle, allocated at map initialization.
 * minimap_side_margin_pixels: DOS Mini_DrawMapI sets 0 or minimap_x_scale<<5, adds it to
 *   map/cursor left edge and uses it to fill equal side margins. Screen pixels.
 */

#include "rect.h"

/* Handle to the 0x2000-byte generated-window image buffer. */
char far * far * far map_generated_buffer_handle;
/* Minimap viewport screen-pixel rectangle refreshed by Mini_DrawMapI
 * from OBJ_MINIMAP_VIEWPORT. Drawing, hit testing and mouse-to-tile
 * conversion in OpenMiniMapWin share these bounds.
 */
struct Rect far miniMapRect;
/* Last minimap viewport outline in screen pixels, computed and drawn
 * by DrawMiniMapCursor from MapPnt and minimap scales; retained for
 * EraseMiniMapCursor to invert the same rectangle.
 */
struct Rect far miniMapCursorRect;
/* Minimap horizontal margin: zero or minimap_x_scale times 32. */
int far minimap_side_margin_pixels;
/* Map-image row width in bytes/cells: drawing sets 128 for the surface
 * or 64 for nest data. It is the row stride and selects the narrow versus
 * wide conversion callback; shared with minimap drawing and input conversion.
 */
int far multiplier;
/* Main-map pixels per map cell on the horizontal axis. InitMapFunctions
 * sets 2 or 4 for supported display modes; drawing, cursor geometry and
 * mouse-to-map conversion use it. It is not the editor tile size.
 */
int far mapXsize;
/* Main-map pixels per map cell on the vertical axis. InitMapFunctions
 * sets 2 or 4 for supported display modes; drawing, cursor geometry and
 * mouse-to-map conversion use it. It is not the editor tile size.
 */
int far mapYsize;
/* map_window selects the planar128, Tandy duplicate-row or mono4x4a routine
 * and dispatches through this cell when multiplier is not 0x40. DOS:
 * S12:384C:0008 InitMapFunctions, S12:384C:03D0 map_dispatch_scaled_bitmap.
 */
void (far * far map_wide_row_converter)();
/* map_window selects planar64, Tandy duplicate-row or mono4x4b and dispatches
 * through this cell when multiplier equals 0x40. DOS: S12:384C:0008
 * InitMapFunctions, S12:384C:03D0 map_dispatch_scaled_bitmap.
 */
void (far * far map_narrow_row_converter)();
/*
 * Horizontal pixel margin added to main-map drawing and cursor positions.
 */
int far map_side_margin_pixels;
/* Last main-map viewport outline in screen pixels, computed by
 * DrawMapCursor from MapPnt, editor tile counts and map cell sizes,
 * then inverted on screen; retained for EraseMapCursor.
 */
struct Rect far mapCursorRect;
