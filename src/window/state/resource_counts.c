/*
 * Defines the three counts decoded from the window resource header.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 */

/* Window count read from word 0 of resource 0x80/kind 0 by
 * win_LoadAllWindows. Bounds the window loading loop and window-ID validation.
 */
int far win_numOfWindows;
/* Colour-record count read from word 1 of resource 0x80/kind 0 by
 * win_LoadAllWindows. Sizes the six-byte palette copy from resource 0x81.
 */
int far win_numOfColors;
/* Group count read from word 2 of resource 0x80/kind 0 by
 * win_LoadAllWindows. No independent DOS reader beyond retaining this header
 * count is established.
 */
int far win_numOfGroups;
