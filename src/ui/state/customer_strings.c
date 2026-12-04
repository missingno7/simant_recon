/*
 * Three allocated strings decoded from the introduction block and displayed by scenario dialogs.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 */

typedef char far * far *Handle;

/* Handle to 40 allocated bytes; the intro decodes the first 30 bytes. */
Handle far fd_50F6_3836;
/* Handle to 30 allocated bytes; the intro produces eight digits and a terminator. */
Handle far fd_50F6_3934;
/* Handle to 50 allocated bytes; the intro decodes the first 30 bytes. */
Handle far fd_50F6_3938;
