#include "game_ids.h"
#include "yard_ids.h"
#include "world_ids.h"
/*
 * Initializes simulation variables and generates the yard, maps, nests and starting ants. It
 * also constructs the tutorial starting world.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: overlay section 8 (S08); segment 35F5; complete original translation unit.
 * Windows: SIMTWO, from recorded function pairs in the Windows symbol inventory.
 * Statement layout is inferred from /Zi record order, not recovered or unique.
 */

#include "audio_ids.h"

extern int far GameSpeed;
int far MeWarnHealth;
/* Saved black-colony health warning threshold in percent. InitSimVars
 * sets 30; DoWarnSetB derives it from the health-bar mouse height.
 * Feedback warns when HealthB is below it; DrawEditBars draws the marker.
 */
int far BlkWarnHealth;
int far CurExpTool;
int far SwarmCntR;
int far SwarmCntB;
int far QueenStorageR;
int far QueenStorageB;

extern unsigned char far MapA[WORLD_SURFACE_WIDTH][WORLD_MAP_HEIGHT];
extern unsigned char far MapB[WORLD_NEST_WIDTH][WORLD_MAP_HEIGHT];
extern unsigned char far MapR[WORLD_NEST_WIDTH][WORLD_MAP_HEIGHT];
extern unsigned char far ExitMapB[WORLD_NEST_WIDTH][WORLD_MAP_HEIGHT];
extern unsigned char far ExitMapR[WORLD_NEST_WIDTH][WORLD_MAP_HEIGHT];
extern unsigned char far LifeA[WORLD_SURFACE_WIDTH][WORLD_MAP_HEIGHT];
extern unsigned char far LifeB[WORLD_NEST_WIDTH][WORLD_MAP_HEIGHT];
extern unsigned char far LifeR[WORLD_NEST_WIDTH][WORLD_MAP_HEIGHT];
extern unsigned char far PherMapA[WORLD_SCENT_WIDTH][WORLD_SCENT_HEIGHT];
extern unsigned char far PherMapF[WORLD_SCENT_WIDTH][WORLD_SCENT_HEIGHT];
extern unsigned char far PherMapBN[WORLD_SCENT_WIDTH][WORLD_SCENT_HEIGHT];
extern unsigned char far PherMapBT[WORLD_SCENT_WIDTH][WORLD_SCENT_HEIGHT];
extern unsigned char far PherMapRN[WORLD_SCENT_WIDTH][WORLD_SCENT_HEIGHT];
extern unsigned char far PherMapRT[WORLD_SCENT_WIDTH][WORLD_SCENT_HEIGHT];
extern unsigned char far HoleMapB[64];
extern unsigned char far HoleMapR[64];
extern int far TERRAINset;
extern int far CurGameType;
extern long far TileTotYR;
extern long far TileTotXR;
extern long far TileTotYB;
extern long far TileTotXB;
extern int far TilesDugB;
extern int far TilesDugR;
extern int far TileMassYR;
extern int far TileMassXR;
extern int far TileMassYB;
extern int far TileMassXB;
extern int far WaterTable;
extern int far BlkQueens;
extern int far RedQueens;
extern int far LastBlackEgg[2];
extern int far LastRedEgg[2];
/* Incremental black-nest food-unit count, not food-cell count. RandWorld
 * zeroes it; nest pickup/eating/drop paths update it; SaveRec stores one DOS word. */
int far FoodB;
/* Incremental red-nest food-unit count; same units/lifetime as FoodB.
 * No global no-overflow or exact tile-census invariant is claimed. */
int far FoodR;
extern int far FoodA;
int far HealthB;
int far HealthR;
extern unsigned long far EditMsgDelay;
extern int far BlackLost;
extern int far RedLost;
int far Cycle;
extern int far EditRows;
extern int far EditColumns;
extern int far MapPnt[2];
extern int far AMapPnt[2];
extern int far BMapPnt[2];
extern int far RMapPnt[2];

extern void far SetSRandSeed(unsigned long seed);
extern void far InitSpider(void);
extern void far MakeMap(int width, int kind);
extern int far SRand1(unsigned range);
extern int far SRand2(void);
extern int far SRand4(void);
extern int far SRand8(void);
extern int far SRand16(void);
extern int far SRand64(void);
extern int far SGRand(int range);
extern void far MakeNewHoleB(int x);
extern void far MakeNewHoleR(int x);
extern void far BuildAntListA(void);
extern void far ClearListB(void);
extern void far ClearListR(void);
extern void far ClearHistory(int a);
extern void far CountAnts(void);
extern void far InvalEuMap(int a, int b, int columns, int rows);

extern int far CurYardPnt[2];
extern int far YMapPnt[2];
extern int far CurGameTool;
extern long far LastThemeTime;
extern long far TimeTemp;
extern int far LastThemeSong;
extern int far HouseColonies;
extern int far JustToBeMean;
extern int far BlackWon;
extern int far IsGameOver;
extern int far ForSaleState;
extern int far AlwaysHealthy;
extern int far NeverHungry;
extern int far Invincible;
extern unsigned long far GameTime;
extern int far MapPlane;
extern int far MapMode;
extern int far YardMode;
extern int far YMapSeeds[16][12];
extern int far MeNestStarted;
extern int far MePlane;
extern int far MeLocX;
extern int far MeLocY;

extern void far InitSimYard(void);
extern void far initControls(void);
extern int far RRand(int range);
extern unsigned char far YMapPopB[12][16];
extern unsigned char far YMapPopR[12][16];
void far AddBlackAnts(int count);
void far AddRedAnts(int count);
extern void far FullCount(void);
extern void far SetMapPlane(int plane);

static char tutorialX[30] = {
    0, 1, 2, 5, 7, 2, 2, 7, 8, 6, 3, 7, 7, 10, 11,
    6, 8, 10, 11, 9, 10, 11, 9, 10, 11, 9, 10, 10, 10, 11
};
static char tutorialY[30] = {
    0, 0, 0, 0, 0, 1, 2, 2, 2, 3, 4, 4, 5, 5, 5,
    6, 6, 6, 6, 7, 7, 7, 8, 8, 8, 9, 9, 10, 11, 11
};
static char tutorialBlack[30] = {
    2, 4, 6, 5, 7, 4, 2, 2, 3, 6, 1, 7, 4, 5, 3,
    1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 5, 0, 0, 0, 0
};
static char tutorialRed[30] = {
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 4, 6, 3, 4, 6, 5, 6, 3, 0, 4, 3, 2, 5
};
extern signed char far Dx8[];
extern signed char far Dy8[];
extern int far DigTileThemB(int x, int y);
extern void far DigTileB(int x, int y);
extern int far DigTileThemR(int x, int y);
extern int far MeBase;
extern int far MeEggCarried;
extern int far MeDropAlarm;
extern int far ELayerMode;
extern int far MeColor;
extern int far MeMode;
extern int far RebornY;
extern int far RebornX;
extern int far MeType;
extern void far SetMyHealth(int health);
/* Startup resource 1000/kind9 after FlipHandleWords (initStuff). fracSIN reads
 * signed sample words0..63; it synthesizes endpoint32767. Resource extent/lifetime
 * beyond that observed use remain unproven; proposed name: sine_quadrant_resource. */
extern int far * far sine_quadrant_resource;
extern int far LastFoodDrop[2];
extern int far ListIndexA;
extern unsigned char far AlistT[1000];
extern unsigned char far AlistM[1000];
extern unsigned char far AlistS[1000];
extern unsigned char far BlistT[500];
extern unsigned char far BlistM[500];
extern unsigned char far BlistS[500];
extern unsigned char far RlistT[500];
extern unsigned char far RlistM[500];
extern unsigned char far RlistS[500];
extern void far AddAntToAList(int x, int y, int type, int kind, int a);
extern int far SRand128(void);
extern int far SRand256(void);
extern void far myBeginSound(int sound, int a, int b);
extern void far AddAntToBList(int x, int y, int type, int a, int b);
extern void far AddAntToRList(int x, int y, int type, int a, int b);
extern void far SetMyLife(int plane, int x, int y, int type, int dir, int code);
extern void far ResetYellowVars(int plane, int x, int y);
extern void far DigTileR(int x, int y);

void far DigOutBNest(int count);
void far ClrArrays(void);
void far DigOutRNest(int count);
void far InitYelloAnt(void);
void far PlaceBlackQueen(void);
void far MakeBlkQueen(int x, int y, int dir);
void far MakeRedQueen(int x, int y, int dir);
void far PlaceRedQueen(void);
void far AddFood(int count, int sound);

/* Set Normal speed, 30-point player/colony health warning thresholds and magnify tool,
 * clearing both colony swarm and stored-queen counts. No RNG. */
void far InitSimVars(void)
{
    GameSpeed = GAME_SPEED_NORMAL;
    MeWarnHealth = 30;
    BlkWarnHealth = 30;
    CurExpTool = EXP_TOOL_MAGNIFY;
    SwarmCntR = 0;
    SwarmCntB = 0;
    QueenStorageR = 0;
    QueenStorageB = 0;
}

/* The six cleared maps are filled from roll, which holds zero until the first random
 * roll; the Macintosh build keeps that zero in the register it later uses for the roll
 * (C08:36BC).  A literal zero in the stores compiles to different code.  y is never
 * used here, but the frame has its word; what the original kept in it is unknown. */
/* Build surface first, clear life/scents, create entrances, then reset dig accounting
 * before expanding nests. Initial entrance digs therefore precede the counted generation.
 * Seed and dimensions are DOS values; exact order is part of the world contract. */
void far RandWorld(unsigned seed, int blackSize, int redSize, int mapWidth, int mapKind)
{
    int count, roll, tries, lim1, lim2, x, n;
    int y;

    SetSRandSeed(seed);
    InitSpider();
    MakeMap(mapWidth, mapKind);

    blackSize += blackSize >> 2;
    redSize += redSize >> 2;

    roll = 0;
    for (count = 0; count < 64; count++) {
        for (x = 0; x < 64; x++) {
            MapB[count][x] = WORLD_NEST_DIRT_LAST;
            MapR[count][x] = WORLD_NEST_DIRT_LAST;
            ExitMapB[count][x] = roll;
            ExitMapR[count][x] = roll;
            LifeB[count][x] = roll;
            LifeR[count][x] = roll;
            LifeA[count][x] = roll;
            LifeA[count + 64][x] = roll;
        }
    }

    for (count = 0; count < 64; count++) {
        if (TERRAINset == 0) {
            MapB[count][0] = SRand4() + 0x1c;
            MapR[count][0] = SRand4() + 0x1c;
        } else {
            if (mapKind > 3) MapB[count][0] = SRand1(2) + 0x1c;
            else MapB[count][0] = 0x1e;
            if (mapKind > 3) MapR[count][0] = SRand1(2) + 0x1c;
            else MapR[count][0] = 0x1e;
        }
        ExitMapB[count][0] = 0xff;
        ExitMapR[count][0] = 0xff;
    }

    for (count = 0; count < 64; count++) {
        for (x = 0; x < 32; x++) {
            PherMapF[count][x] = 0;
            PherMapA[count][x] = 0;
            PherMapBN[count][x] = 0;
            PherMapBT[count][x] = 0;
            PherMapRN[count][x] = 0;
            PherMapRT[count][x] = 0;
        }
    }

    tries = 0;
    lim1 = SRand1(6) + 7;
    lim2 = 15 - SRand2();
    n = blackSize;
    while (n > 0) {
        n--;
        count = SGRand(0x80);
        x = SRand64();
        if (MapA[count][x] < 0x50) {
            if (LifeA[count][x] != 0) {
                tries++;
                if (tries < 50) n++;
            } else {
                roll = SRand16();
                if (roll < lim1) LifeA[count][x] = SRand8() + 0x10;
                else if (roll < lim2) LifeA[count][x] = SRand8() + 0x30;
                else if (SRand2()) LifeA[count][x] = SRand8() + 0x20;
                else LifeA[count][x] = SRand8() + 0x40;
            }
        }
    }

    tries = 0;
    lim1 = SRand1(6) + 7;
    lim2 = 15 - SRand2();
    n = redSize;
    while (n > 0) {
        n--;
        count = 0x7f - SGRand(0x80);
        x = SRand64();
        if (MapA[count][x] < 0x50) {
            if (LifeA[count][x] != 0) {
                tries++;
                if (tries < 50) n++;
            } else {
                roll = SRand16();
                if (roll < lim1) LifeA[count][x] = SRand8() - 0x70;
                else if (roll < lim2) LifeA[count][x] = SRand8() - 0x50;
                else if (SRand2()) LifeA[count][x] = SRand8() - 0x60;
                else LifeA[count][x] = SRand8() - 0x40;
            }
        }
    }

    for (x = 0; x < 64; x++) {
        HoleMapB[x] = 0;
        HoleMapR[x] = 0;
    }

    if (CurGameType != GAME_TYPE_FULL || blackSize >= 1) MakeNewHoleB(0x20);
    if (redSize >= 1) MakeNewHoleR(0x20);

    TileTotYR = 0;
    TileTotXR = 0;
    TileTotYB = 0;
    TileTotXB = 0;
    TilesDugB = 0;
    TilesDugR = 0;
    TileMassYR = 0;
    TileMassXR = 0;
    TileMassYB = 0;
    TileMassXB = 0;
    WaterTable = 0x40;

    if (blackSize > 1) DigOutBNest(blackSize << 4);
    if (redSize > 1) DigOutRNest(redSize << 4);

    BuildAntListA();
    ClearListB();
    ClearListR();

    BlkQueens = 0;
    RedQueens = 0;
    LastBlackEgg[0] = -1;
    LastBlackEgg[1] = -1;
    LastRedEgg[0] = -1;
    LastRedEgg[1] = -1;

    if (redSize > 0) PlaceRedQueen();
    if (blackSize > 0) PlaceBlackQueen();
    InitYelloAnt();

    FoodB = 0;
    FoodR = 0;
    FoodA = 0;
    if (CurGameType != GAME_TYPE_EXPERIMENT) AddFood(-1, 0);

    HealthB = 100;
    HealthR = 100;

    EditMsgDelay = 0;
    BlackLost = 0;
    RedLost = 0;
    Cycle = 0;

    ClearHistory(0);
    CountAnts();
    InvalEuMap(0, 0, EditColumns, EditRows);

    MapPnt[0] = 0x40;
    AMapPnt[0] = 0x40;
    MapPnt[1] = 0x20;
    AMapPnt[1] = 0x20;
    BMapPnt[0] = 0x20;
    RMapPnt[0] = 0x20;
    BMapPnt[1] = 1;
    RMapPnt[1] = 1;
}

/* Reset new-game arrays, controls, history, yard/player/game flags and views at patch
 * (11,8). Draw 192 R(32767) patch seeds, then RandWorld reseeds S from the selected seed
 * and generates the starting world; update the appropriate camera centre. */
void far RandYard(void)
{
    int i;

    ClrArrays();
    ClearHistory(1);
    initControls();

    *CurYardPnt = 11;
    *YMapPnt = 11;
    *(CurYardPnt + 1) = 8;
    *(YMapPnt + 1) = 8;

    InitSimYard();

    CurGameTool = GAME_TOOL_NORMAL;
    LastThemeTime = 0;
    TimeTemp = 0;
    LastThemeSong = THEME_VARIANT_FIRST;
    HouseColonies = 0;
    JustToBeMean = 0;
    BlackWon = 0;
    IsGameOver = 0;
    ForSaleState = 0;
    AlwaysHealthy = 0;
    NeverHungry = 0;
    Invincible = 0;
    GameTime = 0L;

    if (CurGameType <= GAME_TYPE_QUICK)
        MapPlane = MAP_PLANE_BLACK_NEST;
    else
        MapPlane = MAP_PLANE_SURFACE;
    MapMode = MapPlane;
    YardMode = YARD_VIEW_YARD;

    for (i = 0; i < 192; i++)
        YMapSeeds[0][i] = (RRand(0x7fff) - 0xc000) & 0x7fff;

    if (CurGameType == GAME_TYPE_FULL)
        RandWorld(YMapSeeds[*(CurYardPnt + 1)][*CurYardPnt], MeNestStarted = 0, 1, *YMapPnt, *(YMapPnt + 1));
    else
        RandWorld(YMapSeeds[*(CurYardPnt + 1)][*CurYardPnt], MeNestStarted = 1, 1, *YMapPnt, *(YMapPnt + 1));

    if (MePlane <= 1) {
        AMapPnt[0] = MeLocX;
        AMapPnt[1] = MeLocY;
    } else if (MePlane == 2) {
        BMapPnt[0] = MeLocX;
        BMapPnt[1] = MeLocY;
    } else {
        RMapPnt[0] = MeLocX;
        RMapPnt[1] = MeLocY;
    }
}

/* Generate a Quick Game world, add 32 ants per colony and recount, then switch to Full
 * Game and write 30 fixed yard population entries. Generation consumes R/S; added sites
 * take two S draws each and feedback/redraw descendants retain their effects. */
void far GenerateTutorial(void)
{
    int i;

    CurGameType = GAME_TYPE_QUICK;
    RandYard();
    AddBlackAnts(32);
    AddRedAnts(32);
    FullCount();
    CurGameType = GAME_TYPE_FULL;
    SetMapPlane(MePlane);
    for (i = 0; i < 30; i++) {
        YMapPopB[tutorialX[i]][tutorialY[i]] = tutorialBlack[i] << 5;
        YMapPopR[tutorialX[i]][tutorialY[i]] = tutorialRed[i] << 5;
    }
}

/* Expand black tunnels by count random-walk attempts from (32,1). Each attempt takes
 * S(5), clamps inward at boundaries, and advances only on accepted excavation;
 * excavation/smoothing and new surface holes consume further S and update dig/exit
 * accounting. */
void far DigOutBNest(int count)
{
    int dir, y, x, newX, newY;

    dir = WORLD_DIR_S;
    y = 1;
    x = 0x20;
    DigTileB(x, y);
    for (; count != 0; count--) {
        dir = (SRand1(5) + dir - 3) & 7;
        newX = x + Dx8[dir];
        newY = y + Dy8[dir];
        if (newX < 1) {
            newX = 1;
            dir = WORLD_DIR_E;
        } else if (newX > 0x3e) {
            newX = 0x3e;
            dir = WORLD_DIR_W;
        }
        if (newY < 2) {
            newY = 1;
            dir = WORLD_DIR_S;
        } else if (newY > 0x3e) {
            newY = 0x3e;
            dir = WORLD_DIR_N;
        }
        if (DigTileThemB(newX, newY) == 1) {
            x = newX;
            y = newY;
            if (y == 1 && HoleMapB[x] == 0)
                MakeNewHoleB(newX);
        }
    }
}

/* Expand red tunnels by count random-walk attempts from (32,1). Each attempt takes S(5),
 * clamps inward at boundaries, and advances only on accepted excavation;
 * excavation/smoothing and new surface holes consume further S and update dig/exit
 * accounting. */
void far DigOutRNest(int count)
{
    int dir, y, x, newX, newY;

    dir = WORLD_DIR_S;
    y = 1;
    x = 0x20;
    DigTileR(x, y);
    for (; count != 0; count--) {
        dir = (SRand1(5) + dir - 3) & 7;
        newX = x + Dx8[dir];
        newY = y + Dy8[dir];
        if (newX < 1) {
            newX = 1;
            dir = WORLD_DIR_E;
        } else if (newX > 0x3e) {
            newX = 0x3e;
            dir = WORLD_DIR_W;
        }
        if (newY < 2) {
            newY = 1;
            dir = WORLD_DIR_S;
        } else if (newY > 0x3e) {
            newY = 0x3e;
            dir = WORLD_DIR_N;
        }
        if (DigTileThemR(newX, newY) == 1) {
            x = newX;
            y = newY;
            if (y == 1 && HoleMapR[x] == 0)
                MakeNewHoleR(newX);
        }
    }
}

/* Reset player health/carrying/alarm state and choose its starting body: worker at
 * rebirth site, founding queen on surface, or inactive experimental player. A founding
 * queen tries up to 100 sites with two S(16) then two S(8) per try; DOS evaluates each
 * subtraction right operand first (32+second-first). SetMyLife can excavate and draw
 * further S. */
void far InitYelloAnt(void)
{
    MeBase = 0;
    MeEggCarried = 0xfd;
    if (MeDropAlarm != 0) {
        MeDropAlarm = 0;
        ELayerMode = EDIT_SCENT_NONE;
    }
    SetMyHealth(100);

    if (CurGameType != GAME_TYPE_EXPERIMENT) {
        MeColor = 0;
        MeMode = 0;
        if (CurGameType != GAME_TYPE_FULL || MeNestStarted != 0) {
            SetMyLife(2, RebornX, RebornY, 0x10, 2, 0xff);
        } else {
            int x, y;

            x = 0x40;
            y = 0x20;
            {
                int col, count, tries;

                for (tries = 0; tries < 100; tries++) {
                    count = SRand16() - SRand16() + 0x20;
                    col = SRand8() - SRand8() + 0x20;
                    if (MapA[count][col] < 0x10) {
                        x = count;
                        y = col;
                        break;
                    }
                }
            }
            SetMyLife(1, x, y, 0x40, 2, 0xff);
        }
        goto done;
    }
    MePlane = 1;
    MeColor = 0;
    MeMode = 2;
    MeLocX = 0x40;
    MeLocY = 0x20;
    MeType = 0x10;

done:
    ResetYellowVars(MePlane, MeLocX, MeLocY);
}

/* Excavate a starting black queen shaft and chamber, record egg/rebirth coordinates and
 * construct a facing-2 queen. Take S(4)+7 for depth, then S(2) each shaft row and
 * conditional S(3) for persistent wobble; excavation adds S. */
void far PlaceBlackQueen(void)
{
    int x, y, count, wobble;

    count = SRand4() + 7;
    wobble = 0;
    x = 0x20;
    for (y = 1; y < count; y++) {
        DigTileB(x, y);
        if (SRand2() == 0)
            wobble = SRand1(3) - 1;
        if (wobble + x >= 8 && wobble + x <= 0x38)
            x += wobble;
    }
    for (count = 0; count < 2; count++) {
        DigTileB(x, y);
        x++;
        y++;
    }
    DigTileB(x, y);
    LastBlackEgg[0] = x;
    LastBlackEgg[1] = y;
    RebornX = x;
    RebornY = y;
    MakeBlkQueen(x + 2, y, 2);
}

/* Excavate head, tail and egg-side tiles, append head/tail queen entries and increment
 * BlkQueens regardless of append refusal. Direction is zero-based; digging/smoothing
 * consume S. */
void far MakeBlkQueen(int x, int y, int dir)
{
    int d;

    d = dir ^ 4;
    DigTileB(x, y);
    DigTileB(x + Dx8[d], y + Dy8[d]);
    DigTileB(x + 2 * Dx8[d], y + 2 * Dy8[d]);
    AddAntToBList(x, y, dir + 0x60, 9, 0);
    AddAntToBList(x + Dx8[d], y + Dy8[d], dir + 0x68, 9, 0);
    BlkQueens++;
}

/* Excavate a starting red queen shaft and chamber, record LastRedEgg and construct a
 * facing-2 queen. Take S(4)+7 for depth and one S(3)-1 per shaft row for wobble;
 * excavation adds S. */
void far PlaceRedQueen(void)
{
    int x, y, count, wobble;

    count = SRand4() + 7;
    x = 0x20;
    for (y = 1; y < count; y++) {
        DigTileR(x, y);
        wobble = SRand1(3) - 1;
        if (wobble + x >= 8 && wobble + x <= 0x38)
            x += wobble;
    }
    for (count = 0; count < 2; count++) {
        DigTileR(x, y);
        x++;
        y++;
    }
    DigTileR(x, y);
    LastRedEgg[0] = x;
    LastRedEgg[1] = y;
    MakeRedQueen(x + 2, y, 2);
}

/* Excavate head, tail and egg-side tiles, append head/tail queen entries and increment
 * RedQueens regardless of append refusal. Direction is zero-based; digging/smoothing
 * consume S. */
void far MakeRedQueen(int x, int y, int dir)
{
    int d;

    d = dir ^ 4;
    DigTileR(x, y);
    DigTileR(x + Dx8[d], y + Dy8[d]);
    DigTileR(x + 2 * Dx8[d], y + 2 * Dy8[d]);
    AddAntToRList(x, y, dir + 0xE0, 9, 0);
    AddAntToRList(x + Dx8[d], y + Dy8[d], dir + 0xE8, 9, 0);
    RedQueens++;
}

/* Return signed sine scaled to 32767 using a 256-unit full turn, reflected 64-sample
 * resource quadrant and synthesized endpoint; angles wrap through their low byte. */
int far fracSIN(int angle)
{
    int index;
    int value;

    index = angle & 0x7f;
    if (index > 0x3f)
        index = 0x80 - index;

    if (index == 0x40)
        value = 0x7fff;
    else {
        index &= 0x3f;
        value = sine_quadrant_resource[index];
    }
    if ((angle & 0xff) > 0x7f)
        value = -value;

    return value;
}

/* Return cosine scaled to 32767 by shifting the 256-unit sine angle a quarter turn; no
 * RNG or writes. */
int far fracCOS(int angle)
{
    return fracSIN(angle + 0x40);
}

/* Count is placement attempts, not guaranteed food units. Negative count requests
 * 200 attempts centered at (64,8..55). Preserve the distinct house mapping formulas
 * here and in DropFoodA; both are established from the DOS bodies, not unified. */
void far AddFood(int count, int sound)
{
    int x, y, angle, r, i, radius, cx, cy;

    if (sound == 1)
        myBeginSound(SND_ADD_FOOD, 0, 0x7e);
    if (count < 0) {
        cx = 0x40;
        cy = SRand1(0x30) + 8;
        count = 200;
    } else {
        cx = SRand128();
        cy = SRand64();
    }
    LastFoodDrop[0] = cx;
    LastFoodDrop[1] = cy;
    radius = SRand8() + 5;
    for (i = 0; i < count; i++) {
        angle = SRand256();
        r = SRand1(radius);
        x = (long)r * fracCOS(angle) / 0x7fffL + cx;
        y = (long)r * fracSIN(angle) / 0x7fffL + cy;
        if (x >= 0 && x <= 0x7f && y >= 0 && y <= 0x3f && LifeA[x][y] == 0) {
            angle = MapA[x][y];
            if (TERRAINset != 0) {
                if (angle < 0x18) {
                    if (angle < 4)
                        MapA[x][y] = (angle + 6) << 2;
                    else
                        MapA[x][y] = ((angle - 8) & 0xfc) + 0x18;
                    FoodA++;
                } else if (angle < 0x28 && angle % 4 < 3) {
                    MapA[x][y]++;
                    FoodA++;
                }
            } else {
                if (angle < 0x18) {
                    MapA[x][y] = 0x48;
                    FoodA++;
                } else if (angle >= 0x48 && angle < 0x4b) {
                    MapA[x][y]++;
                    FoodA++;
                }
            }
        }
    }
}

/* Scan surface X ascending 0..63 and Y=16..47, appending black soldiers/foragers or
 * workers/diggers on empty terrain<0x50. Each accepted site takes S(10), then S(8) for
 * facing; terrain Life is stamped before list capacity is checked. */
void far AddBlackAnts(int count)
{
    int x;
    int y;
    int base;
    int kind;
    int type;

    for (x = 0; x < 64; x++) {
        for (y = 16; y < 48; y++) {
            if (MapA[x][y] < 0x50 && LifeA[x][y] == 0) {
                switch (SRand1(10)) {
                case 0:
                case 1:
                case 2:
                case 3:
                    base = 0x30;
                    kind = 2;
                    break;
                default:
                    base = 0x10;
                    kind = 4;
                    break;
                }
                type = SRand8() + base;
                LifeA[x][y] = type;
                AddAntToAList(x, y, type, kind, 0);
                if (--count <= 0)
                    return;
                if (ListIndexA >= 1000)
                    return;
            }
        }
    }
}

/* Scan surface X descending 127..64 and Y=16..47, appending red soldiers/foragers or
 * workers/diggers on empty terrain<0x50. Each accepted site takes S(10), then S(8) for
 * facing; terrain Life is stamped before list capacity is checked. */
void far AddRedAnts(int count)
{
    int x;
    int y;
    int base;
    int kind;
    int type;

    for (x = 127; x >= 64; x--) {
        for (y = 16; y < 48; y++) {
            if (MapA[x][y] < 0x50 && LifeA[x][y] == 0) {
                switch (SRand1(10)) {
                case 0:
                case 1:
                case 2:
                case 3:
                    base = 0x30;
                    kind = 2;
                    break;
                default:
                    base = 0x10;
                    kind = 4;
                    break;
                }
                type = SRand8() + base + 0x80;
                LifeA[x][y] = type;
                AddAntToAList(x, y, type, kind, 0);
                if (--count <= 0)
                    return;
                if (ListIndexA >= 1000)
                    return;
            }
        }
    }
}

/* Read surface terrain with one-step boundary wrapping: X above 127 maps to zero,
 * negative X to 127, and likewise Y above 63 to zero or negative to 63. This is not
 * general modulo for arbitrary out-of-range coordinates; no writes or RNG. */
int far GrabMap(int x, int y)
{
    int col, row;

    if (x > 0x7f)
        col = 0;
    else if (x < 0)
        col = 0x7f;
    else
        col = x;
    if (y > 0x3f)
        row = 0;
    else if (y < 0)
        row = 0x3f;
    else
        row = y;
    return MapA[col][row];
}

/* The zero is held in a local: its constant-propagated definition before the first
 * loop keeps that loop's entry test (sub di,di / jmp <outer test>), which a literal 0
 * lets MSC rotate away (worker resB). */
/* Zero surface/nest terrain and Life, exit and scent grids, active-capacity list T/M/S
 * bytes and both yard population grids. Leave list X/Y, lengths and extra overflow slots
 * unchanged; no RNG. */
void far ClrArrays(void)
{
    int x, y, v;

    v = 0;
    for (x = 0; x < 128; x++) {
        for (y = 0; y < 64; y++) {
            MapA[x][y] = v;
            LifeA[x][y] = v;
        }
    }
    for (x = 0; x < 64; x++) {
        for (y = 0; y < 64; y++) {
            MapB[x][y] = v;
            MapR[x][y] = v;
            ExitMapB[x][y] = v;
            ExitMapR[x][y] = v;
            LifeB[x][y] = v;
            LifeR[x][y] = v;
        }
    }
    for (x = 0; x < 64; x++) {
        for (y = 0; y < 32; y++) {
            PherMapF[x][y] = v;
            PherMapA[x][y] = v;
            PherMapBN[x][y] = v;
            PherMapBT[x][y] = v;
            PherMapRN[x][y] = v;
            PherMapRT[x][y] = v;
        }
    }
    for (y = 0; y < 1000; y++) {
        AlistT[y] = v;
        AlistM[y] = v;
        AlistS[y] = v;
    }
    for (y = 0; y < 500; y++) {
        BlistT[y] = v;
        BlistM[y] = v;
        BlistS[y] = v;
        RlistT[y] = v;
        RlistM[y] = v;
        RlistS[y] = v;
    }
    for (x = 0; x < 12; x++) {
        for (y = 0; y < 16; y++) {
            YMapPopB[x][y] = v;
            YMapPopR[x][y] = v;
        }
    }
}
