/*
 * Defines the functional window colour records. Window loading and drawing select colours from
 * the sixteen record palette.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 *
 * Shipped window palette: sixteen six-byte color records.
 * Functional footprint only; no historical allocation or placement claim.
 */

/* Six-byte window colour records loaded by win_LoadAllWindows from
 * resource 0x81/kind 0 (count win_numOfColors). Drawing selects record
 * components for foreground/background attributes; sixteen supported slots.
 */
char far win_colors[16][6];
