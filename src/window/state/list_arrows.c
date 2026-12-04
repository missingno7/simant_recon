/*
 * Bitmap 0x6f dimensions used for list scrollbar layout and hit testing.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 */

struct Pt { int x; int y; };

/*
 * Dimensions of bitmap 0x6f used for list scroll arrows.
 */
struct Pt far window_scroll_arrow_size;
