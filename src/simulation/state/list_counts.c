/*
 * Defines the current lengths of the surface, black nest and red nest ant lists. The simulation
 * and load initialization routines update these three counts.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

/* Exclusive upper iteration bound for surface list, including tombstones until compaction;
 * not a live population count. */
int far ListIndexA;
/* Exclusive upper iteration bound for black nest list, including tombstones until
 * compaction; not a live population count. */
int far ListIndexB;
/* Exclusive upper iteration bound for red nest list, including tombstones until compaction;
 * not a live population count. */
int far ListIndexR;
