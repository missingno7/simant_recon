/*
 * Previous terrain and life tiles for the editor redraw cache.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Previous terrain tile byte for each visible cache slot.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 */

/* DrawEditTiles compares this byte with g_94E4 to detect changes and updates
 * it after drawing; original array extent remains a separate obligation. DOS:
 * root:0250:129E edit_redraw_changed_tile.
 */
unsigned char far edit_cached_terrain_tiles[1200];
/*
 * Previous life tile words; negative sentinels force redraw.
 */
int far edit_cached_life_tiles[30][40];
