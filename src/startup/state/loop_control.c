/*
 * Main-loop cadence, map redraw gate and pause state shared with game commands.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Simulation phase, wrapped to six bits by the main loop.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 */

int far main_cycle_phase;
/*
 * Main-loop counter used as the bird animation timebase.
 */
long far main_iteration_count;
/* Main-loop background map redraw toggle; a negative value takes the full redraw path. */
int far fd_50F6_0AA6;
/* Nonzero suppresses the background-map toggle path; no DOS writer is established. */
int far fd_50F6_04C0;
int far GamePaused;
int far SaveGamePaused;
