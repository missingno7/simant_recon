/*
 * Executable descriptor and decoded introduction information block.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 */

typedef char far * far *Handle;

/*
 * Handle to the 256-byte executable block decoded by the introduction.
 */
Handle far startup_info_block_handle;
/*
 * Open executable descriptor used to read the startup information block.
 */
int far startup_executable_fd;
