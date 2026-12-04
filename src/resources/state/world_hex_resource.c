/*
 * Pointer to resource 1000 of kind 9, word-flipped at startup and indexed by world generation.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Resource 1000/kind 9 pointer; fracSIN reads it as int[64]. The loader uses a char-pointer view.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 */

char far * far sine_quadrant_resource;
