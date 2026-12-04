/*
 * Defines yard creature coordinates, animation counters and timing shared by initialization, movement and drawing. GlobalKey has no established DOS writer.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

long far CatDelay;
long far BirdDelay;
long far BoyMsgCnt;
int far BoyIsMowing;
int far CatCycle;
int far BoyPy;
int far CatFrame;
int far BoyPx;
int far LastColonyPopB;
int far LastColonyPopR;
int far FootY;
int far MowX;
int far MowY;
int far DogX;
int far DogY;
int far DogFrame;
int far DogDir;
int far DogTurnCnt;
int far YardCycle;
int far SwarmDelayB;
int far SwarmDelayR;
int far BirdFrame;
int far BirdOn;
int far BoyMessOn;
int far BoyMsgOffset;


int far DogPx;
int far DogPy;
long far DogBarkDelay;
int far BirdX;
int far BirdY;
int far BirdGoalX;
int far BirdGoalY;
int far LastMowX;
int far LastMowY;
/* Yard movement tests this word against 0xa8 and 0x8d; no DOS writer is established. */
int far GlobalKey;
