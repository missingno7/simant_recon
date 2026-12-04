/*
 * Startup directory and memory observations retained for file dialogs and diagnostics.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Allocated startup working-directory string used to restore the path.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 */

char far * far startup_working_directory;
/*
 * First character of the startup working-directory pathname.
 */
int far startup_drive_letter;
/*
 * Free-memory byte count captured during configuration.
 */
long far startup_free_memory_bytes;
