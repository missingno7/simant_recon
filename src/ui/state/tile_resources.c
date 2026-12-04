/*
 * Tile resource handles and renderer dispatch selector maintained by edit_view.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 */

typedef char far * far *Handle;

/*
 * Primary life-tile resource handle, with an EMS upload path.
 */
Handle far edit_life_tiles_handle;
/*
 * Alternate life-tile resource handle selected for the other flip phase.
 */
Handle far edit_life_alt_tiles_handle;
/*
 * Terrain tile bitmap handle used by direct and composed tile drawing.
 */
Handle far edit_terrain_tiles_handle;
/*
 * Tile resource handle used when uploading planar graphics to video memory.
 */
Handle far edit_uploaded_tiles_handle;
/*
 * Tile renderer selector: planar 1, Tandy 2, monochrome 3.
 */
int far edit_tile_renderer_kind;
