/*
 * Four loaded font pointers selected by font number minus two.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 */

/* Four retained font buffers loaded by font_InitFonts from font1..font4.
 * font_SetFont selects entry font-number minus two as curFontPtr;
 * the view does not prove a larger original pointer-array allocation.
 */
void far * far font_loaded_font_pointers[4];
