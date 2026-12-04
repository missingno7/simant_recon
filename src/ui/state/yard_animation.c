/*
 * Defines yard animation indices, the animation-set handle and swarm drawing offsets.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

int far GrassMap[12];
/*
 * Rain animation object indices; minus one means no object.
 */
int far yard_rain_anim_indices[15];
/*
 * Black swarm animation indices; minus one means no object.
 */
int far yard_black_swarm_anim_indices[17];
/*
 * Red swarm animation indices; minus one means no object.
 */
int far yard_red_swarm_anim_indices[17];

typedef char far * far *Handle;

int far SwarmCentX;
int far SwarmCentY;
/* Yard animation-set handle, lazily created by Draw_SimYard for modes
 * 0/1. Creature, rain, swarm and message draw routines add/update objects
 * in it; win_YardClosed removes the set and clears the handle.
 */
Handle far yardAnimHandle;
