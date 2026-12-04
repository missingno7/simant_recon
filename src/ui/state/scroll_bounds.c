/*
 * Visible tile counts and scrolling limits used by the editor and map views.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Upper vertical scroll bound; no DOS writer is established.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * edit_view_rows_tiles: DOS win_EditChanged computes (editTileRect.bottom-
 *   top)/tile_height+1; edit rendering, clamping, TileIsVisible and minimap cursor use it as
 *   the viewport row count in tiles.
 * edit_view_columns_tiles: DOS win_EditChanged computes (editTileRect.right-
 *   left)/tile_width; edit rendering, clamping, TileIsVisible and minimap cursor use it as
 *   the viewport column count in tiles.
 */

/* Maximum editor top-left y in map tiles, used by down/diagonal step
 * routines to clamp MapPnt.y. No DOS initializer or writer is established;
 * no intended numeric bound is inferred from this source allocation.
 */
int far vScrollMax;
/* Maximum editor top-left x in map tiles. SetMapPlane and
 * SetMapPlaneLocation store 128-EditColumns for the surface, otherwise
 * 64-EditColumns; horizontal/diagonal step routines clamp MapPnt.x to it.
 */
int far hScrollMax;
/* Used in invalidation, view centring and scroll limits; no DOS writer is established. */
int far EditColumns;
/* Used in invalidation and view centring; no DOS writer is established. */
int far EditRows;
/* Editor row span: pixel height divided by tile height, plus one. */
int far edit_view_rows_tiles;
/* Editor column span: pixel width divided by tile width. */
int far edit_view_columns_tiles;
