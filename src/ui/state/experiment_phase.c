/*
 * Byte toggled during continuous experiment-tool application; its read-modify-write is the only established use.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * No independent DOS reader is established.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * experiment_repeat_phase: DOS processExp XORs this byte with 1 after DoTool in the held-
 *   button loop for tools >=5. No direct canonical reader is found, so no effect on tool
 *   semantics is claimed.
 */

/* processExp XORs this byte with 1 after DoTool in the held-button loop
 * for tools >=5. This read-modify-write is the only established use; no
 * independent consumer or effect on tool semantics is established.
 */
unsigned char far experiment_repeat_phase;
