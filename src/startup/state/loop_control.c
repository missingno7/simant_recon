/*
 * Main-loop cadence, map redraw gate and pause state shared with game commands.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Simulation phase, wrapped to six bits by the main loop.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * map_background_redraw_phase: DOS main initializes to 0, alternates low bit via XOR 1 for
 *   background map drawing, resets after foreground redraw; GotoMapPoint also resets it.
 *   Negative values bypass throttling.
 * map_background_redraw_blocked: DOS main skips its alternating background-map DrawMap
 *   branch when this word is nonzero. No direct canonical writer found; no reason for
 *   inhibition or enum domain is claimed.
 */

/* Main-loop phase, initialized to 0 after NewGame and incremented modulo
 * 64 per outer iteration. main uses low bits to admit redraw work;
 * processExp also increments it during held-tool input, without masking.
 */
int far main_cycle_phase;
/*
 * Main-loop counter used as the bird animation timebase.
 */
long far main_iteration_count;
/* Main-loop background map redraw toggle; a negative value takes the full redraw path. */
int far map_background_redraw_phase;
/* Nonzero suppresses the background-map toggle path; no DOS writer is established. */
int far map_background_redraw_blocked;
int far GamePaused;
int far SaveGamePaused;
