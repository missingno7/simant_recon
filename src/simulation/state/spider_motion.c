/*
 * Spider activation, position and direction storage.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 */

int far SpidOn;
int far SpidX;
int far SpidY;
int far SpidDir;
