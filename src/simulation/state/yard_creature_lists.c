#include "yard_ids.h"
/*
 * Defines ant lion list fields, pill bug map state and moving surface creature positions. The
 * corresponding creature initialization and movement routines share these arrays and scalars.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

/* Ant-lion execution state per list slot.
 * byte 0 waiting,1 active animation,2 retracting; valid updated slots [0,LionIndex). */
unsigned char far LionListM[LION_STORAGE_SLOTS];
/* Ant-lion active animation hold countdown.
 * byte; 50 after catching life,25 after dislodging food/pebble. */
unsigned char far LionListS[LION_STORAGE_SLOTS];
/* Ant-lion centre-tile animation offset added to 0x38.
 * byte; initialized0, active starts1, grows to4 then random3..6; retraction starts4 and falls to0. */
unsigned char far LionListT[LION_STORAGE_SLOTS];
/* Ant-lion pit centre surface tile coordinates.
 * byte; x=0..127,y=0..63 nominal; neighbours read without local bounds checks. */
unsigned char far LionListX[LION_STORAGE_SLOTS];
/* Ant-lion pit centre surface tile coordinates.
 * byte; x=0..127,y=0..63 nominal; neighbours read without local bounds checks. */
unsigned char far LionListY[LION_STORAGE_SLOTS];
/* Segmented creature straight travel direction.
 * 0 north (y--),1 east (x++),2 south(y++),3 west(x--). */
int far PillDir;
/* Reverse phase index of body tile updated on each unblocked creature call.
 * Spawn4; predecrement through3..0; after head advance reload5; next decrement to4 restores tail. */
int far PillarSeg;
/* Six-slot ring retaining underlying terrain along creature path.
 * six int words; indexed by x%6 for horizontal travel, y%6 for vertical, only after IsValidA. */
int far PillarMap[PILL_TERRAIN_RING_SIZE];
/* Small surface creature eight-way heading.
 * 3 words, each0..7; turns by random[-1,1] &7. */
int far SowDir[3];
/* Terrain tile saved beneath each small moving creature.
 * 3 words holding MapA byte values, accepted terrain<16. */
int far SowSave[3];
/* Positions of small moving surface creatures rendered through SowTab.
 * 3 int slots; x0..127,y0..63. */
int far SowX[3];
/* Positions of small moving surface creatures rendered through SowTab.
 * 3 int slots; x0..127,y0..63. */
int far SowY[3];
