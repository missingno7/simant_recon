/*
 * Previous terrain and life tiles for the editor redraw cache.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Previous terrain tile byte for each visible cache slot.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 */

unsigned char far edit_cached_terrain_tiles[1200];
/*
 * Previous life tile words; negative sentinels force redraw.
 */
int far edit_cached_life_tiles[30][40];
