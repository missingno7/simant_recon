#include "world_ids.h"
/*
 * Defines the large colony maps, life and pheromone arrays and ant lists, along with a saved
 * game header string. The compiler emits two far data segments from this one file.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident data extension, section 27; segments 3E1D:0000, 4DA7:0000. Data contributions
 * are exact; original translation unit completeness is unproven.
 * Windows: unknown; this storage file has no functions to pair.
 *
 * The data-only file grouping is a hypothesis. MSC closes the first far data
 * segment at 0xF89F bytes and opens frame 4DA7 for PherMapRT (FARSEG-1).
 */

/*
 * World-generation seeds indexed by yard row and column.
 */
/* 192 DOS seed words stored as bytes. RandYard uses a stride-12 int view
 * and a flat cross-row initialization walk; see world-model/fields.json before reshaping.
 * Evidence: world-model/fields.json, GetMap/GetLife, RandWorld and SaveRec. */
unsigned char far YMapSeeds[384] = { 0 };
/* Surface terrain [x][y], x=0..127,y=0..63, byte offset x*64+y; SaveRec 0.
 * Evidence: world-model/fields.json, GetMap/GetLife, RandWorld and SaveRec. */
unsigned char far MapA[128][64] = { 0 };
/* Black nest terrain [x][y], both axes 0..63; SaveRec 1.
 * Evidence: world-model/fields.json, GetMap/GetLife, RandWorld and SaveRec. */
unsigned char far MapB[64][64] = { 0 };
/* Red nest terrain [x][y], both axes 0..63; SaveRec 2.
 * Evidence: world-model/fields.json, GetMap/GetLife, RandWorld and SaveRec. */
unsigned char far MapR[64][64] = { 0 };
/* Black nest exit potential [x][y], stride 64; local relaxation in FixExitMapB; saved.
 * Evidence: world-model/fields.json, GetMap/GetLife, RandWorld and SaveRec. */
unsigned char far ExitMapB[64][64] = { 0 };
/* Red nest exit potential [x][y], stride 64; local relaxation in FixExitMapR; saved.
 * Evidence: world-model/fields.json, GetMap/GetLife, RandWorld and SaveRec. */
unsigned char far ExitMapR[64][64] = { 0 };
/* Surface occupancy [x][y], stride 64. Empty=0; player markers=0xff/0xfe;
 * GetLife returns -1 for empty. Not saved: DoLoadInitializations rebuilds from lists.
 * Evidence: world-model/fields.json, GetMap/GetLife, RandWorld and SaveRec. */
/* Load rebuilds all life grids from ListIndex down through0 inclusive, including
 * the first inactive entry. At full list capacity that extra slot is not in SaveRec;
 * its zero/staleness invariant is not established by this world-model packet. */
unsigned char far LifeA[8192] = { 0 };
/* Black nest occupancy [x][y], stride 64; same markers as LifeA; rebuilt on load.
 * Evidence: world-model/fields.json, GetMap/GetLife, RandWorld and SaveRec. */
unsigned char far LifeB[64][64] = { 0 };
/* Red nest occupancy [x][y], stride 64; same markers as LifeA; rebuilt on load.
 * Evidence: world-model/fields.json, GetMap/GetLife, RandWorld and SaveRec. */
unsigned char far LifeR[64][64] = { 0 };
unsigned char far AlistX[1001] = { 0 };
unsigned char far AlistY[1001] = { 0 };
unsigned char far AlistM[1001] = { 0 };
unsigned char far AlistT[1001] = { 0 };
unsigned char far AlistS[1001] = { 0 };
unsigned char far BlistX[501] = { 0 };
unsigned char far BlistY[501] = { 0 };
unsigned char far BlistM[501] = { 0 };
unsigned char far BlistT[501] = { 0 };
unsigned char far BlistS[501] = { 0 };
unsigned char far RlistX[501] = { 0 };
unsigned char far RlistY[501] = { 0 };
unsigned char far RlistM[501] = { 0 };
unsigned char far RlistT[501] = { 0 };
unsigned char far RlistS[501] = { 0 };
/*
 * Snapshot of PherMapA used while averaging neighboring cells.
 */
unsigned char far pheromone_diffusion_snapshot[64][32] = { 0 };
/* Surface alarm intensity [x>>1][y>>1], stride 32; saved. AlarmHere caps
 * its addition at 200, but AlarmHere2/SetSM do not impose that universal cap.
 * Evidence: world-model/fields.json, GetMap/GetLife, RandWorld and SaveRec. */
unsigned char far PherMapA[2048] = { 0 };
/* 2048-byte grid with only zeroing writers and no direct C reader found.
 * Name alone does not establish a food-scent algorithm; not in SaveRec.
 * Evidence: world-model/fields.json, GetMap/GetLife, RandWorld and SaveRec. */
unsigned char far PherMapF[64][32] = { 0 };
/* Black nest/homing intensity [surfaceX>>1][surfaceY>>1], stride 32; saved.
 * Evidence: world-model/fields.json, GetMap/GetLife, RandWorld and SaveRec. */
unsigned char far PherMapBN[2048] = { 0 };
/* Black trail intensity [surfaceX>>1][surfaceY>>1], stride 32; saved.
 * Evidence: world-model/fields.json, GetMap/GetLife, RandWorld and SaveRec. */
unsigned char far PherMapBT[2048] = { 0 };
/* Red nest/homing intensity [surfaceX>>1][surfaceY>>1], stride 32; saved.
 * Evidence: world-model/fields.json, GetMap/GetLife, RandWorld and SaveRec. */
unsigned char far PherMapRN[2048] = { 0 };
/* Red trail intensity [surfaceX>>1][surfaceY>>1], stride 32; saved.
 * Evidence: world-model/fields.json, GetMap/GetLife, RandWorld and SaveRec. */
unsigned char far PherMapRT[0x800] = { 0 };
/* SaveRec0 preserves this entire 256-byte header; loading does not validate its text. */
char far SavedGameHeader[256] = "pSimAnt\252 Saved Game";
