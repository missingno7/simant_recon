#include "world_ids.h"
/*
 * Builds house and yard patches from map cells. It lays out floors, household fixtures, rocks
 * and yard terrain.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: overlay section 18 (S18); segment 384C; complete original translation unit.
 * Windows: SIMONE, from recorded function pairs in the Windows symbol inventory. Some pairs are
 * HIGH confidence, not confirmed.
 */

#include "pictures_ids.h"

extern int far TERRAINset;
extern int far CurGndTileID;
extern void far OverlayTileSet(int a, int b);
extern void far InitAntLions(int count);
extern void far InitPillar(void);
extern int far DROPdir;
extern unsigned char far MapA[WORLD_SURFACE_WIDTH][WORLD_MAP_HEIGHT];
extern int far SRand1(unsigned range);
extern int far SRand16(void);
extern int far SRand4(void);
extern unsigned char far RT5[30][5];
extern unsigned char far RT3[18][3];

void far MakeMap(int x, int y);
void far MakeHousePatch(int n);
void far FloorTiles(void);
void far CarpetFloorL(void);
void far MakeLint2(int x1, int x2, int y1, int y2);
void far CarpetFloorR(void);
void far MakeKitchenWall(void);
void far MakeSink(void);
void far TileFrame1(int x1, int x2, int y1, int y2);
void far TileFrame2(int x1, int x2, int y1, int y2);
void far MakeOutletV(int x, int y);
void far MakePlugV(int x, int y);
void far MakeOutletH(int x, int y);
void far MakePlugH(int x, int y);
void far MakeKnob(int x, int y);
void far MakePenny(int x, int y);
void far MakeClip(int x, int y);
void far FillMap(int x1, int x2, int y1, int y2, int tile);
void far FillMapLegs(int x1, int x2, int y1, int y2, int tile);
void far MakeYardPatch(void);
void far AddRocks(void);
void far AddRock5(int x, int y, int shape);
void far AddRock3(int x, int y, int shape);

/* Patch selector uses (x<<4)+y, with house IDs through 0x25 and yard above.
 * This selector is distinct from surface MapA[x][y] addressing (DOS MakeMap). */
void far MakeMap(int x, int y)
{
    register int n;

    n = (x << 4) + y;
    if (n > 0x25)
        MakeYardPatch();
    else
        MakeHousePatch(n);
}




/* Select the house tileset when needed, clear lions and initialize creature state, then
 * construct the selected room/fixture layout and DROPdir. Carpet/lint and furniture-
 * floor descendants draw S; tileset/pillar initialization can add logical presentation
 * or terrain effects. */
void far MakeHousePatch(int n)
{
    if (TERRAINset != 1) {
        CurGndTileID = TILESET_HOUSE;
        OverlayTileSet(0, TILESET_HOUSE);
    }
    InitAntLions(0);
    InitPillar();
    switch (n) {
    case 0:
        MakeKitchenWall();
        MakeSink();
        break;
    case 2: case 3: case 17: case 18: case 19: case 33: case 34: case 35:
        FloorTiles();
        break;
    case 4: case 10: case 11: case 13: case 14:
        CarpetFloorL();
        break;
    case 5:
        CarpetFloorL();
        FillMap(0x18, 0x46, 0x14, 0x3f, 2);
        MakePenny(0x28, 0x2d);
        break;
    case 6:
        CarpetFloorL();
        FillMap(0x18, 0x46, 0, 0x3f, 2);
        MakePenny(0x20, 0x14);
        MakeClip(0x26, 0x37);
        break;
    case 7:
        CarpetFloorL();
        FillMap(0x18, 0x46, 0, 0x14, 2);
        MakeClip(0x2a, 0x0a);
        break;
    case 8:
        CarpetFloorL();
        FillMapLegs(0x18, 0x36, 0x0f, 0x2d, 2);
        MakeClip(0x1c, 0x22);
        break;
    case 9:
        FillMap(0, 0x7f, 0, 0x3f, 3);
        DROPdir = 2;
        break;
    case 12:
        CarpetFloorL();
        FillMapLegs(0x2d, 0x5f, 8, 0x2e, 2);
        break;
    case 15:
        CarpetFloorL();
        FillMapLegs(0x32, 0x64, 0x0a, 0x2d, 2);
        MakePenny(0x4b, 0x22);
        break;
    case 20: case 21: case 22: case 23: case 24: case 25:
    case 26: case 27: case 28: case 29: case 30: case 31:
        CarpetFloorR();
        break;
    case 36: case 37:
        FillMap(0, 0x7f, 0, 0x3f, 0);
        DROPdir = 2;
        break;
    default:
        MakeKitchenWall();
        break;
    }
}


/* Fill MapA with alternating 16-tile floor squares and grout/intersection tiles, then
 * set food-fall direction north. This is simulation terrain used by movement and
 * carrying rules, not pixel-only drawing. */
void far FloorTiles(void)
{
    int x, y;

    for (x = 0; x < 128; x++)
        for (y = 0; y < 64; y++)
            if (((x >> 4) + (y >> 4)) & 1)
                MapA[x][y] = 0;
            else
                MapA[x][y] = 1;
    for (y = 0; y < 64; y += 16)
        for (x = 0; x < 128; x++)
            if ((x + y) & 0x10)
                MapA[x][y] = 0x60;
            else
                MapA[x][y] = 0x61;
    for (x = 0; x < 128; x += 16)
        for (y = 0; y < 64; y++)
            if (MapA[x][y] < 2) {
                if ((x + y) & 0x10)
                    MapA[x][y] = 0x5e;
                else
                    MapA[x][y] = 0x5f;
            } else {
                if ((x + y) & 0x10)
                    MapA[x][y] = 0x5d;
                else
                    MapA[x][y] = 0x5c;
            }
    DROPdir = 0;
}


/* Build a left wall/carpet surface layout, scatter lint and stamp a horizontal outlet;
 * set food-fall direction east. MakeLint2 draws S per scanned cell and per accepted lint
 * site. */
void far CarpetFloorL(void)
{
    FillMap(0, 0x14, 0, 0x3f, 0x64);
    FillMap(0x15, 0x15, 0, 0x3f, 0x7a);
    FillMap(0x16, 0x17, 0, 0x3f, 0x7b);
    FillMap(0x17, 0x7f, 0, 0x3f, 3);
    MakeLint2(0x17, 0x7f, 0, 0x3f);
    MakeOutletH(2, 0x19);
    DROPdir = 1;
}


/* Scan an inclusive surface rectangle: draw S(200) once per cell and, on zero, S(2) once
 * to write lint tile 0x3e/0x3f. Other terrain is preserved. */
void far MakeLint2(int x1, int x2, int y1, int y2)
{
    int x, y;

    for (x = x1; x <= x2; x++)
        for (y = y1; y <= y2; y++)
            if (SRand1(200) == 0)
                MapA[x][y] = SRand1(2) + 0x3e;
}

/* Build a right wall/carpet surface layout, scatter lint and stamp a horizontal outlet;
 * set food-fall direction west. MakeLint2 draws S per scanned cell and per accepted lint
 * site. */
void far CarpetFloorR(void)
{
    FillMap(0, 0x69, 0, 0x3f, 3);
    MakeLint2(0, 0x69, 0, 0x3f);
    FillMap(0x6a, 0x6a, 0, 0x3f, 0x7c);
    FillMap(0x68, 0x69, 0, 0x3f, 0x7b);
    FillMap(0x6a, 0x7f, 0, 0x3f, 0x64);
    MakeOutletH(0x71, 0x23);
    DROPdir = 3;
}


/* Construct the kitchen wall/floor grid and two vertical outlets in MapA; set food-fall
 * direction south. Terrain bytes affect traversability; no RNG here. */
void far MakeKitchenWall(void)
{
    int x, y;

    FillMap(0, 0x7f, 0, 0x17, 0x62);
    FillMap(0, 0x7f, 0x18, 0x3f, 0);
    for (y = 0; y < 0x18; y += 8)
        for (x = 0; x < 128; x++)
            MapA[x][y] = 0x68;
    for (x = 0; x < 128; x += 8)
        for (y = 0; y < 0x18; y++)
            if (MapA[x][y] == 0x62)
                MapA[x][y] = 0x66;
            else
                MapA[x][y] = 0x67;
    for (x = 0; x < 128; x++)
        if (MapA[x][0x17] == 0x62)
            MapA[x][0x17] = 0x68;
        else
            MapA[x][0x17] = 0x69;
    MakeOutletV(0x24, 2);
    MakeOutletV(0x54, 2);
    DROPdir = 2;
}


/* Stamp the fixed sink, basin frames, taps and drain terrain into MapA through inclusive
 * fills and fixture stamps; no RNG or Life updates. */
void far MakeSink(void)
{
    FillMap(0x25, 0x5b, 0x1a, 0x38, 1);
    FillMap(0x29, 0x44, 0x21, 0x35, 0xc2);
    FillMap(0x2a, 0x44, 0x23, 0x35, 0xc1);
    TileFrame2(0x28, 0x44, 0x20, 0x35);
    FillMap(0x49, 0x58, 0x21, 0x35, 0xc2);
    FillMap(0x4a, 0x58, 0x23, 0x35, 0xc1);
    TileFrame2(0x48, 0x58, 0x20, 0x35);
    TileFrame1(0x25, 0x5b, 0x1a, 0x38);
    MakeKnob(0x2c, 0x1b);
    MakeKnob(0x3c, 0x1b);
    MapA[0x3e][0x1d] = 0x4d;
    MakeKnob(0x34, 0x1b);
    MakeKnob(0x34, 0x24);
    FillMap(0x34, 0x38, 0x1d, 0x26, 0x4e);
    FillMap(0x34, 0x34, 0x1d, 0x26, 0x43);
    FillMap(0x38, 0x38, 0x1d, 0x26, 0x44);
    MapA[0x34][0x28] = 0x45;
    MapA[0x38][0x28] = 0x48;
    FillMap(0x36, 0x38, 0x29, 0x2a, 0xc2);
    FillMap(0x39, 0x3a, 0x23, 0x2a, 0xc2);
}

/* Stamp one style of inclusive rectangular terrain border with distinct corner tiles
 * into MapA; coordinates are tile units and no clipping is performed. */
void far TileFrame1(int x1, int x2, int y1, int y2)
{
    FillMap(x1, x2, y1, y1, 0x54);
    FillMap(x1, x2, y2, y2, 0x51);
    FillMap(x1, x1, y1, y2, 0x5a);
    FillMap(x2, x2, y1, y2, 0x5b);
    MapA[x1][y1] = 0x53;
    MapA[x2][y1] = 0x55;
    MapA[x1][y2] = 0x50;
    MapA[x2][y2] = 0x52;
}

/* Stamp the second style of inclusive rectangular terrain border and its corner tiles
 * into MapA; coordinates are tile units and no clipping is performed. */
void far TileFrame2(int x1, int x2, int y1, int y2)
{
    FillMap(x1, x2, y1, y1, 0x51);
    FillMap(x1, x2, y2, y2, 0x54);
    FillMap(x1, x1, y1, y2, 0x5b);
    FillMap(x2, x2, y1, y2, 0x5a);
    MapA[x1][y1] = 0x56;
    MapA[x2][y1] = 0x58;
    MapA[x1][y2] = 0x57;
    MapA[x2][y2] = 0x59;
}


/* Fill and frame a 9x13 vertical outlet footprint in surface terrain, stamp two plugs
 * and the centre screw; no clipping or RNG. */
void far MakeOutletV(int x, int y)
{
    FillMap(x, x + 8, y, y + 12, 0x63);
    TileFrame1(x, x + 8, y, y + 12);
    MakePlugV(x + 2, y + 2);
    MakePlugV(x + 2, y + 7);
    MapA[x + 4][y + 6] = 0x65;
}

static unsigned char plugV[4][5] = {
    0x6b, 0x6c, 0x6c, 0x6c, 0x6d,
    0x71, 0x78, 0x64, 0x78, 0x72,
    0x71, 0x79, 0x74, 0x79, 0x72,
    0x6e, 0x6f, 0x6f, 0x6f, 0x70
};

/* Copy the fixed 5x4 vertical plug terrain stamp to MapA at tile (x,y), with no clipping
 * or RNG. */
void far MakePlugV(int x, int y)
{
    int i, j;

    for (i = 0; i < 5; i++)
        for (j = 0; j < 4; j++)
            MapA[x + i][y + j] = plugV[j][i];
}


/* Fill and frame a 13x9 horizontal outlet footprint in surface terrain, stamp two plugs
 * and the centre screw; no clipping or RNG. */
void far MakeOutletH(int x, int y)
{
    FillMap(x, x + 12, y, y + 8, 0x63);
    TileFrame1(x, x + 12, y, y + 8);
    MakePlugH(x + 2, y + 2);
    MakePlugH(x + 7, y + 2);
    MapA[x + 6][y + 4] = 0x65;
}

static unsigned char plugH[5][4] = {
    0x6b, 0x6c, 0x6c, 0x6d,
    0x71, 0x76, 0x77, 0x72,
    0x71, 0x64, 0x64, 0x72,
    0x71, 0x76, 0x77, 0x72,
    0x6e, 0x6f, 0x6f, 0x70
};

/* Copy the fixed 4x5 horizontal plug terrain stamp to MapA at tile (x,y), with no
 * clipping or RNG. */
void far MakePlugH(int x, int y)
{
    int i, j;

    for (i = 0; i < 4; i++)
        for (j = 0; j < 5; j++)
            MapA[x + i][y + j] = plugH[j][i];
}

static unsigned char knob[5][5] = {
    0x40, 0x41, 0x41, 0x41, 0x42,
    0x43, 0x4e, 0x4e, 0x4e, 0x44,
    0x43, 0x4e, 0x4c, 0x4e, 0x44,
    0x43, 0x4e, 0x4e, 0x4e, 0x44,
    0x46, 0x47, 0x47, 0x47, 0x49
};

/* Copy the fixed 5x5 tap/knob terrain stamp to MapA at tile (x,y), with no clipping or
 * RNG. */
void far MakeKnob(int x, int y)
{
    int i, j;

    for (i = 0; i < 5; i++)
        for (j = 0; j < 5; j++)
            MapA[x + i][y + j] = knob[j][i];
}

static unsigned char penny[3][3] = {
    0x28, 0x29, 0x2a,
    0x2b, 0x2c, 0x2d,
    0x2e, 0x2f, 0x30
};

/* Copy the fixed 3x3 penny terrain stamp to MapA at tile (x,y), with no clipping or RNG. */
void far MakePenny(int x, int y)
{
    int i, j;

    for (i = 0; i < 3; i++)
        for (j = 0; j < 3; j++)
            MapA[x + i][y + j] = penny[j][i];
}

static unsigned char clip[3][3] = {
    0x00, 0x31, 0x32,
    0x33, 0x34, 0x35,
    0x36, 0x37, 0x00
};

/* Copy nonzero cells of the fixed 3x3 paperclip terrain stamp to MapA; zero cells
 * preserve the underlying terrain. No clipping or RNG. */
void far MakeClip(int x, int y)
{
    int i, j;

    for (i = 0; i < 3; i++)
        for (j = 0; j < 3; j++)
            if (clip[j][i])
                MapA[x + i][y + j] = clip[j][i];
}

/* Fill an inclusive rectangle of MapA with a terrain byte, narrowing tile to byte;
 * caller supplies bounds and no occupancy or RNG changes occur. */
void far FillMap(int x1, int x2, int y1, int y2, int tile)
{
    int x, y;

    for (x = x1; x <= x2; x++)
        for (y = y1; y <= y2; y++)
            MapA[x][y] = tile;
}

/* Fill a furniture rectangle, taking S(20) per cell and conditional S(5)+0x38 for
 * scattered terrain, then overwrite four 4x4 leg blocks with 0xc0. No bounds clipping or
 * Life updates. */
void far FillMapLegs(int x1, int x2, int y1, int y2, int tile)
{
    int x, y;

    FillMap(x1, x2, y1, y2, tile);
    for (x = x1; x <= x2; x++)
        for (y = y1; y <= y2; y++)
            if (SRand1(20) == 0)
                MapA[x][y] = SRand1(5) + 0x38;
    FillMap(x1, x1 + 3, y1, y1 + 3, 0xc0);
    FillMap(x2 - 3, x2, y1, y1 + 3, 0xc0);
    FillMap(x1, x1 + 3, y2 - 3, y2, 0xc0);
    FillMap(x2 - 3, x2, y2 - 3, y2, 0xc0);
}



/* Select yard tileset, fill all 8192 ground cells with S(16), add rocks and choose lion
 * count with S(4)+1, then initialize creatures. Scatter passes attempt 20/30/100/128
 * features using S(125),S(61) per site and an extra S(2) on accepted two-cell sites; all
 * writes are terrain. */
void far MakeYardPatch(void)
{
    int row, col, i, t;

    if (TERRAINset != 0) {
        CurGndTileID = TILESET_YARD;
        OverlayTileSet(0, TILESET_YARD);
    }
    for (row = 0; row < 128; row++)
        for (col = 0; col < 64; col++)
            MapA[row][col] = SRand16();
    AddRocks();
    InitAntLions(SRand4() + 1);
    InitPillar();
    for (i = 0; i < 20; i++) {
        row = SRand1(0x7d) + 1;
        col = SRand1(0x3d) + 1;
        if (MapA[row][col] < 0x18 && MapA[row + 1][col] < 0x18 &&
            MapA[row][col + 1] < 0x18 && MapA[row + 1][col + 1] < 0x18) {
            MapA[row][col] = 0x20;
            MapA[row + 1][col] = 0x21;
            MapA[row][col + 1] = 0x22;
            MapA[row + 1][col + 1] = 0x23;
        }
    }
    for (i = 0; i < 30; i++) {
        row = SRand1(0x7d) + 1;
        col = SRand1(0x3d) + 1;
        if (MapA[row][col] < 0x18 && MapA[row + 1][col] < 0x18) {
            t = (SRand1(2) + 0x12) << 1;
            MapA[row][col] = t;
            MapA[row + 1][col] = t + 1;
        }
    }
    for (i = 0; i < 100; i++) {
        row = SRand1(0x7d) + 1;
        col = SRand1(0x3d) + 1;
        if (MapA[row][col] < 0x18)
            MapA[row][col] = 0x28;
    }
    for (i = 0; i < 128; i++) {
        row = SRand1(0x7d) + 1;
        col = SRand1(0x3d) + 1;
        if (MapA[row][col] < 0x18)
            MapA[row][col] = 0x51;
    }
}


/* Choose n=S(3)+2, then attempt six 5x5 stamps per n and twelve 3x3 stamps per n. Each
 * attempt draws Y then X (S(58),S(122) or S(60),S(124)), even if stamping rejects it;
 * helpers write surface terrain atomically per stamp. */
void far AddRocks(void)
{
    int i, n;

    n = SRand1(3) + 2;
    for (i = 0; i < n; i++) {
        AddRock5(SRand1(0x7a), SRand1(0x3a), 0);
        AddRock5(SRand1(0x7a), SRand1(0x3a), 1);
        AddRock5(SRand1(0x7a), SRand1(0x3a), 2);
        AddRock5(SRand1(0x7a), SRand1(0x3a), 3);
        AddRock5(SRand1(0x7a), SRand1(0x3a), 4);
        AddRock5(SRand1(0x7a), SRand1(0x3a), 5);
    }
    for (i = 0; i < n * 2; i++) {
        AddRock3(SRand1(0x7c), SRand1(0x3c), 0);
        AddRock3(SRand1(0x7c), SRand1(0x3c), 1);
        AddRock3(SRand1(0x7c), SRand1(0x3c), 2);
        AddRock3(SRand1(0x7c), SRand1(0x3c), 3);
        AddRock3(SRand1(0x7c), SRand1(0x3c), 4);
        AddRock3(SRand1(0x7c), SRand1(0x3c), 5);
    }
}


/* RT5 is [shape*5+row][column]; zero is transparent. Check the
 * entire stamp for destination >0x10 before any write, so rejection is atomic. */
void far AddRock5(int x, int y, int shape)
{
    int i, j, t, k;

    k = shape * 5;
    for (i = 0; i < 5; i++)
        for (j = 0; j < 5; j++)
            if (RT5[k + j][i] && MapA[x + i][y + j] > 0x10)
                return;
    for (i = 0; i < 5; i++)
        for (j = 0; j < 5; j++)
            if ((t = RT5[k + j][i]) != 0)
                MapA[x + i][y + j] = t;
}


/* RT3 is [shape*3+row][column]; zero is transparent. Check the
 * entire stamp for destination >0x10 before any write, so rejection is atomic. */
void far AddRock3(int x, int y, int shape)
{
    int i, j, t, k;

    k = shape * 3;
    for (i = 0; i < 3; i++)
        for (j = 0; j < 3; j++)
            if (RT3[k + j][i] && MapA[x + i][y + j] > 0x10)
                return;
    for (i = 0; i < 3; i++)
        for (j = 0; j < 3; j++)
            if ((t = RT3[k + j][i]) != 0)
                MapA[x + i][y + j] = t;
}
