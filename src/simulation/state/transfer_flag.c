/*
 * Defines the persistent patch transfer flag. Patch transfer, new game and load initialization
 * code update this state.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

/* One-census suppression latch for queen-death notification after patch transfer. It is not
 * a permanent invulnerability or movement flag. */
int far JustXfered;
