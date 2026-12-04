/*
 * Visible tile counts and scrolling limits used by the editor and map views.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Upper vertical scroll bound; no DOS writer is established.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 */

int far vScrollMax;
int far hScrollMax;
/* Used in invalidation, view centring and scroll limits; no DOS writer is established. */
int far EditColumns;
/* Used in invalidation and view centring; no DOS writer is established. */
int far EditRows;
/* Editor row span: pixel height divided by tile height, plus one. */
int far fd_50F6_10DE;
/* Editor column span: pixel width divided by tile width. */
int far fd_50F6_10E0;
