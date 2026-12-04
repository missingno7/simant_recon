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
struct Rect far miniMapRect;
struct Rect far miniMapCursorRect;
/* Minimap horizontal margin: zero or minimap_x_scale times 32. */
int far minimap_side_margin_pixels;
int far multiplier;
int far mapXsize;
int far mapYsize;
void (far * far map_wide_row_converter)();
void (far * far map_narrow_row_converter)();
/*
 * Horizontal pixel margin added to main-map drawing and cursor positions.
 */
int far map_side_margin_pixels;
struct Rect far mapCursorRect;
