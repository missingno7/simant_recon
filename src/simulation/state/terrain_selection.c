/*
 * Defines the selected barrier and terrain set words. Tile loading, terrain generation and
 * editing read these values.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 *
 * Both definitions are uninitialized; no initial value is inferred.
 */

/* Movement tile threshold: OverlayTileSet sets yard 0x50 or house 0x90;
 * some movement predicates have separate thresholds. DOS int; saved as 2 bytes. */
int far Barrier;
/* Surface tile encoding/resource selector: 0 yard, 1 house (OverlayTileSet).
 * Source has no initializer; saved as 2 bytes. Nonzero tests do not validate arbitrary values. */
int far TERRAINset;
