/*
 * Defines cat, rain and foot state together with the two colony totals. Yard simulation, drawing and save loading share these eight scalar objects.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 *
 * Consumers use signed 16-bit scalars; SaveRec stores one two-byte view
 * at each registered base. Original owner, order and values remain unproven.
 */

/* Cat presence/animation state.
 * 0 absent,1 walking,2 stationary animation,3 departure animation. */
int far CatOn;
/* Cat position in yard picture coordinates.
 * Yard pixels; spawn(252,25); walking x accepted252..495, y unchanged when walking. */
int far CatX;
/* Cat position in yard picture coordinates.
 * Yard pixels; spawn(252,25); walking x accepted252..495, y unchanged when walking. */
int far CatY;
/* Rain active flag; simulation terrain set1 inhibits rain updates.
 * Boolean; RainCnt controls duration. */
int far RainOn;
/* Remaining rain duration.
 * SimRain calls; SRand1(150)+150 gives150..299; decreases to0. */
int far RainCnt;
/* Surface foot origin derived from boy pixel remainder and alternating offset.
 * Nominal x=((pixel remainder*4)+6)&127 plus optional +/-6; y=((remainder+1)*6)&63 plus optional +/-6; can exceed nominal bounds. */
int far FootX;
/* Occupied colony-patch count for each colour at latest colony sweep.
 * 0..192 nominal, counts occupied patch BEFORE same-sweep extinction and ignores newly reproduced patches already passed. */
int far ColonyTotalBlack;
/* Occupied colony-patch count for each colour at latest colony sweep.
 * 0..192 nominal, counts occupied patch BEFORE same-sweep extinction and ignores newly reproduced patches already passed. */
int far ColonyTotalRed;


int far CatDir;
