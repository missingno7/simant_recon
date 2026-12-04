/*
 * Defines the three counts decoded from the window resource header.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 */

int far win_numOfWindows;
int far win_numOfColors;
int far win_numOfGroups;
