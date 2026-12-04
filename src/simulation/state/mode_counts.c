/*
 * Defines black and red colony mode population vectors and additional mode work counts. The
 * simulation clears and tallies these arrays before strategy and control drawing use them.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

/* [0]=modes2+3 (forage/return-food);[1]=4+5 (dig);[2]=1 (nest);[3]=7 (attack);[4]=12
 * (defend);[5]=6 (recruited). These are six summary buckets, not indexed by raw ant mode. */
int far ModePopB[6];
/* [0]=modes2+3 (forage/return-food);[1]=4+5 (dig);[2]=1 (nest);[3]=7 (attack);[4]=12
 * (defend);[5]=6 (recruited). These are six summary buckets, not indexed by raw ant mode. */
int far ModePopR[6];
/* Per-raw-mode counter across all three lists, selected by ant colony bit rather than nest.
 * Nest simulation tallies before its starvation check; surface tallies after it. */
int far TemBModePop[20];
/* Per-raw-mode counter across all three lists, selected by ant colony bit rather than nest.
 * Nest simulation tallies before its starvation check; surface tallies after it. */
int far TemRModePop[20];
