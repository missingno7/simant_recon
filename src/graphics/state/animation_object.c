/*
 * Last animation object retained so its identifier can be assigned.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 */

struct AnimObj;

/*
 * Pointer retained for setting the last added animation object's id.
 */
struct AnimObj far * far anim_last_added_object;
