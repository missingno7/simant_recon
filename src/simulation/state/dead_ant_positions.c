/*
 * Defines the dead-ant coordinate ring and its current index.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

/* Surface corpse eviction ring coordinate indexed by shared DdPtr. Values remain registered
 * even when terrain prevented a corpse from being drawn. */
unsigned char far DeadX[100];
/* Surface corpse eviction ring coordinate indexed by shared DdPtr. Values remain registered
 * even when terrain prevented a corpse from being drawn. */
unsigned char far DeadY[100];


int far DdPtr;
