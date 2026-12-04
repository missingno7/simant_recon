/*
 * Four complemented keystrokes used to match the cheat table.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Up to four complemented keys being matched against cheat entries.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 */

/* CheatKeys stores bitwise-complemented key values here, compares a prefix
 * with the four-byte table rows and clears all four cells on reset. DOS:
 * S07:35F5:0000 CheatKeys.
 */
char far cheat_key_prefix[4];
