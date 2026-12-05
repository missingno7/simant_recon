#include "world_ids.h"
/*
 * Creates nest entrances and digs or smooths tunnels. It updates both colony maps and fixes
 * their exit maps after terrain changes.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 14EE; complete original translation unit.
 * Windows: SIMONE, from recorded function pairs in the Windows symbol inventory.
 */

extern int far SRand1(unsigned range);
extern int far SRand8(void);
extern int far IsClear3x3(int plane, int x, int y);
extern int far IsItDigable(int colony, int x, int y);

extern int far TERRAINset;
extern unsigned char far MapA[WORLD_SURFACE_WIDTH][WORLD_MAP_HEIGHT];
extern unsigned char far HoleMapB[];
extern int far LastNewHoleB[2];
extern int far LastNewExitB[2];
extern unsigned char far HoleMapR[];
extern int far LastNewHoleR[2];
extern int far LastNewExitR[2];
extern unsigned char far MapB[WORLD_NEST_WIDTH][WORLD_MAP_HEIGHT];
extern unsigned char far MapR[WORLD_NEST_WIDTH][WORLD_MAP_HEIGHT];
extern signed char far Dy8[8];
extern signed char far Dx8[8];
/*
 * Surface hole-border tile values indexed by Dx8/Dy8 direction.
 */
unsigned char hole_border_tile_ids[8] = { 0x19, 0x1A, 0x1C, 0x1F, 0x1E, 0x1D, 0x1B, 0x18 };
extern int far IsItDirt(int value);
extern long far TileTotXB;
extern long far TileTotYB;
extern int far TilesDugB;
extern int far TileMassXB;
extern int far TileMassYB;
extern long far TileTotXR;
extern long far TileTotYR;
extern int far TilesDugR;
extern int far TileMassXR;
extern int far TileMassYR;
extern unsigned char far ExitMapB[WORLD_NEST_WIDTH][WORLD_MAP_HEIGHT];
extern unsigned char far ExitMapR[WORLD_NEST_WIDTH][WORLD_MAP_HEIGHT];

void far CreateNewHole(int x, int y);
void far MakeNewHoleB(int x);
int far CanBeHouseHole(int v);
void far MakeNewHoleR(int x);
void far HoleBorder(int x, int y);
void far DigTileB(int x, int y);
void far DigTileR(int x, int y);
void far SmoothEdgesB(int x, int y);
void far SmoothEdgesR(int x, int y);
int far RIsItDirt(int v);
void far FixExitMapB(int x, int y);
void far FixExitMapR(int x, int y);

/* Test player-requested surface entrance placement: house terrain requires tile<0xc8,
 * yard requires a clear 3x3. Return that test result even when CreateNewHole's stricter
 * edge bounds prevent creation; excavation descendants may consume S. */
int far DigMyNewHole(int x, int y)
{
    int result;

    result = 0;
    if (x >= 1 && x <= 127 && y >= 1 && y <= 63) {
        if (TERRAINset) {
            if (MapA[x][y] < 0xc8)
                result = 1;
        } else {
            result = IsClear3x3(1, x, y);
        }
        if (result == 1)
            CreateNewHole(x, y);
    }
    return result;
}

/* HoleMap[surfaceY] stores surfaceX; nest coordinates are (surfaceY,0).
 * DOS 14EE:005C onward. House direct creation writes 0x59 even though IsItHole
 * recognizes 0x80..0x8f there; the discrepancy is preserved, not interpreted away. */
void far CreateNewHole(int x, int y)
{
    if (x < 1 || x >= 0x7f || y < 1 || y >= 0x3f)
        return;
    if (TERRAINset)
        MapA[x][y] = 0x59;
    else {
        MapA[x][y] = WORLD_YARD_HOLE;
        HoleBorder(x, y);
    }
    if (x < 0x40) {
        HoleMapB[y] = x;
        DigTileB(y, 1);
        LastNewHoleB[0] = x;
        LastNewHoleB[1] = y;
        LastNewExitB[0] = y;
        LastNewExitB[1] = 0;
    } else {
        HoleMapR[y] = x;
        DigTileR(y, 1);
        LastNewHoleR[0] = x;
        LastNewHoleR[1] = y;
        LastNewExitR[0] = y;
        LastNewExitR[1] = 0;
    }
}

/* If the nest tile is diggable, excavate it in the chosen colony; rows 0/1 also open the
 * top tile and create its surface hole. Terrain, hole correspondence and dig accounting
 * change; delegated excavation consumes S. */
void far DigMyTile(int colony, int x, int y)
{
    if (IsItDigable(colony, x, y)) {
        if (colony == 2) {
            if (y <= 1) {
                MapB[x][0] = WORLD_NEST_HOLE;
                MakeNewHoleB(x);
                if (y != 1)
                    return;
            }
            DigTileB(x, y);
        } else {
            if (y <= 1) {
                MapR[x][0] = WORLD_NEST_HOLE;
                MakeNewHoleR(x);
                if (y != 1)
                    return;
            }
            DigTileR(x, y);
        }
    }
}

/* Take S(31) once for a scan origin, then try 34 wrapped candidate surface X positions
 * for nest column x. Write terrain, hole correspondence and last-hole/exit coordinates
 * on success and excavate row one, with further S draws in digging/smoothing. */
void far MakeNewHoleB(int x)
{
    int i;
    int v;
    int y;
    int start;

    start = SRand1(31);
    if (TERRAINset) {
        for (i = 0; i < 34; i++) {
            y = (start + i) % 32 + 2;
            v = CanBeHouseHole(MapA[y][x]);
            if (v) {
                MapA[y][x] = v;
                LastNewHoleB[0] = y;
                LastNewHoleB[1] = x;
                LastNewExitB[0] = x;
                LastNewExitB[1] = 0;
                break;
            }
        }
        if (i == 34)
            return;
    } else {
        for (i = 0; i < 34; i++) {
            y = (i + start) % 32 + 2;
            if (IsClear3x3(1, y, x)) {
                MapA[y][x] = WORLD_YARD_HOLE;
                LastNewHoleB[0] = y;
                LastNewHoleB[1] = x;
                LastNewExitB[0] = x;
                LastNewExitB[1] = 0;
                HoleBorder(y, x);
                break;
            }
        }
        if (i == 34)
            return;
    }
    HoleMapB[x] = y;
    DigTileB(x, 1);
}

/* Map supported house floor/wall bytes to entrance tiles (0x80..0x8a); return zero for
 * unsupported terrain without modifying state. */
int far CanBeHouseHole(int v)
{
    if (v == 0)
        return 0x86;
    if (v == 2)
        return 0x8a;
    if (v == 3)
        return 0x8a;
    if (v >= 0x5e) {
        if (v < 0x62)
            return v + 0x22;
        if (v == 0x66)
            return 0x85;
        if (v == 0x68)
            return 0x84;
    }
    return 0;
}

/* Take S(31) once for a mirrored scan origin, then try 34 candidate surface X positions
 * for nest column x. Write terrain, hole correspondence and last-hole/exit coordinates
 * on success and excavate row one, with further S draws in digging/smoothing. */
void far MakeNewHoleR(int x)
{
    int i;
    int v;
    int y;
    int start;

    start = SRand1(31);
    if (TERRAINset) {
        for (i = 0; i < 34; i++) {
            y = 0x7e - (start + i) % 32;
            v = CanBeHouseHole(MapA[y][x]);
            if (v) {
                MapA[y][x] = v;
                LastNewHoleR[0] = y;
                LastNewHoleR[1] = x;
                LastNewExitR[0] = x;
                LastNewExitR[1] = 0;
                break;
            }
        }
        if (i == 34)
            return;
    } else {
        for (i = 0; i < 34; i++) {
            y = 0x7e - (i + start) % 32;
            if (IsClear3x3(1, y, x)) {
                MapA[y][x] = WORLD_YARD_HOLE;
                LastNewHoleR[0] = y;
                LastNewHoleR[1] = x;
                LastNewExitR[0] = x;
                LastNewExitR[1] = 0;
                HoleBorder(y, x);
                break;
            }
        }
        if (i == 34)
            return;
    }
    HoleMapR[x] = y;
    DigTileR(x, 1);
}

/* Stamp directional entrance-border tiles on valid neighbouring surface cells below
 * WORLD_YARD_HOLE; leave the centre and higher terrain untouched. */
void far HoleBorder(int x, int y)
{
    int i;
    int nx;
    int ny;

    for (i = 0; i < 8; i++) {
        ny = Dy8[i] + y;
        nx = Dx8[i] + x;
        if (nx < 0 || nx > 127 || ny < 0 || ny > 63)
            continue;
        if (MapA[nx][ny] < WORLD_YARD_HOLE)
            MapA[nx][ny] = hole_border_tile_ids[i];
    }
}

/* Excavate black dry dirt with S(8), update tile sums/count/centroid, then smooth four
 * neighbours and refresh local exit potential even if no dirt changed. Below row 53 draw
 * S(64) for a connecting hole into red, whose excavation adds S; smoothing can also draw
 * S. */
void far DigTileB(int x, int y)
{
    if (IsItDirt(MapB[x][y])) {
        MapB[x][y] = SRand8();
        TileTotXB += x;
        TileTotYB += y;
        TilesDugB++;
        if (TilesDugB > 0) {
            TileMassXB = TileTotXB / TilesDugB;
            TileMassYB = TileTotYB / TilesDugB;
        }
        if (y > 0x35 && SRand1(64) == 0) {
            MapB[x][y] = 0x14;
            DigTileR(x, y);
            MapR[x][y] = 0x14;
        }
    }
    SmoothEdgesB(x, y - 1);
    SmoothEdgesB(x + 1, y);
    SmoothEdgesB(x, y + 1);
    SmoothEdgesB(x - 1, y);
    FixExitMapB(x, y);
}

/* Excavate red dry dirt with S(8) and update tile sums/count/centroid; always smooth
 * four neighbours and refresh local exit potential. Smoothing may draw additional S;
 * this path does not roll for a cross-nest connection. */
void far DigTileR(int x, int y)
{
    if (IsItDirt(MapR[x][y])) {
        MapR[x][y] = SRand8();
        TileTotXR += x;
        TileTotYR += y;
        TilesDugR++;
        if (TilesDugR > 0) {
            TileMassXR = TileTotXR / TilesDugR;
            TileMassYR = TileTotYR / TilesDugR;
        }
    }
    SmoothEdgesR(x, y - 1);
    SmoothEdgesR(x + 1, y);
    SmoothEdgesR(x, y + 1);
    SmoothEdgesR(x - 1, y);
    FixExitMapR(x, y);
}

/* Reject edge columns or sites beside existing vertical openings; otherwise excavate,
 * update black dig accounting, smooth neighbours and refresh exit potential. Nonzero
 * rows take S(8); row zero creates a surface hole, whose helpers draw S. Return accepted
 * excavation. */
int far DigTileThemB(int x, int y)
{
    if (y < 0x3f && !IsItDirt(MapB[x][y + 1]))
        return 0;
    if (y > 2 && !IsItDirt(MapB[x][y - 1]))
        return 0;
    if (x == 0 || x > 0x3e)
        return 0;
    if (y == 0) {
        MapB[x][y] = WORLD_NEST_HOLE;
        MakeNewHoleB(x);
    } else
        MapB[x][y] = SRand8();
    TileTotXB += x;
    TileTotYB += y;
    TilesDugB++;
    if (TilesDugB > 0) {
        TileMassXB = TileTotXB / TilesDugB;
        TileMassYB = TileTotYB / TilesDugB;
    }
    SmoothEdgesB(x, y - 1);
    SmoothEdgesB(x + 1, y);
    SmoothEdgesB(x, y + 1);
    SmoothEdgesB(x - 1, y);
    FixExitMapB(x, y);
    return 1;
}

/* Reject edge columns or sites beside existing vertical openings; otherwise excavate,
 * update red dig accounting, smooth neighbours and refresh exit potential. Nonzero rows
 * take S(8); row zero creates a surface hole, whose helpers draw S. Return accepted
 * excavation. */
int far DigTileThemR(int x, int y)
{
    if (y < 0x3f) {
        if (!IsItDirt(MapR[x][y + 1]))
            return 0;
    }
    if (y > 2) {
        if (!IsItDirt(MapR[x][y - 1]))
            return 0;
    }
    if (x == 0)
        return 0;
    if (x > 0x3e)
        return 0;
    if (y == 0) {
        MapR[x][y] = WORLD_NEST_HOLE;
        MakeNewHoleR(x);
    } else
        MapR[x][y] = SRand8();
    TileTotXR += x;
    TileTotYR += y;
    TilesDugR++;
    if (TilesDugR > 0) {
        TileMassXR = TileTotXR / TilesDugR;
        TileMassYR = TileTotYR / TilesDugR;
    }
    SmoothEdgesR(x, y - 1);
    SmoothEdgesR(x + 1, y);
    SmoothEdgesR(x, y + 1);
    SmoothEdgesR(x - 1, y);
    FixExitMapR(x, y);
    return 1;
}

/* N/E/S/W solid-neighbor bits select the border tile; wet inputs add 0x2f.
 * RIsItDirt differs from IsItDirt. There is no negative-y guard in the DOS body;
 * callers must establish the usable domain (world-model/state-machines.json). */
void far SmoothEdgesB(int x, int y)
{
    int v;
    int bits;

    if (x < 0 || x > 63 || y > 63)
        return;
    if (y == 0) {
        if (MapB[x][y] < 0x30)
            MapB[x][y] = WORLD_NEST_HOLE;
        return;
    }
    v = MapB[x][y];
    if (v < 0x20)
        return;
    if (v > WORLD_NEST_SMOOTH_DRY_LAST && v < 0x4f)
        return;
    v = v > 0x4d ? WORLD_SMOOTH_WET_OFFSET : 0;
    bits = 0;
    if (y < 2)
        bits = WORLD_SOLID_N;
    else if (RIsItDirt(MapB[x][y - 1]))
        bits = WORLD_SOLID_N;
    if (x > 0x3e)
        bits |= WORLD_SOLID_E;
    else if (RIsItDirt(MapB[x + 1][y]))
        bits |= WORLD_SOLID_E;
    if (y > 0x3e)
        bits |= WORLD_SOLID_S;
    else if (RIsItDirt(MapB[x][y + 1]))
        bits |= WORLD_SOLID_S;
    if (x < 1)
        bits |= WORLD_SOLID_W;
    else if (RIsItDirt(MapB[x - 1][y]))
        bits |= WORLD_SOLID_W;
    if (bits)
        MapB[x][y] = bits + v + WORLD_SMOOTH_DIRT_BASE;
    else if (v == 0)
        MapB[x][y] = SRand8();
    else
        MapB[x][y] = WORLD_NEST_WATER_OPEN;
}


/* Recognize smoothing-solid bytes >=0x20 except 0x30..0x4e; this intentionally includes
 * values beyond the dry diggable range. */
int far RIsItDirt(int v)
{
    if (v < 0x20)
        return 0;
    if (v > 0x2f && v < 0x4f)
        return 0;
    return 1;
}

/* N/E/S/W solid-neighbor bits select the border tile; wet inputs add 0x2f.
 * RIsItDirt differs from IsItDirt. There is no negative-y guard in the DOS body;
 * callers must establish the usable domain (world-model/state-machines.json). */
void far SmoothEdgesR(int x, int y)
{
    int v;
    int bits;

    if (x < 0 || x > 63 || y > 63)
        return;
    if (y == 0) {
        if (MapR[x][y] < 0x30)
            MapR[x][y] = WORLD_NEST_HOLE;
        return;
    }
    v = MapR[x][y];
    if (v < 0x20)
        return;
    if (v > WORLD_NEST_SMOOTH_DRY_LAST && v < 0x4f)
        return;
    v = v > 0x4d ? WORLD_SMOOTH_WET_OFFSET : 0;
    bits = 0;
    if (y < 2)
        bits = WORLD_SOLID_N;
    else if (RIsItDirt(MapR[x][y - 1]))
        bits = WORLD_SOLID_N;
    if (x > 0x3e)
        bits |= WORLD_SOLID_E;
    else if (RIsItDirt(MapR[x + 1][y]))
        bits |= WORLD_SOLID_E;
    if (y > 0x3e)
        bits |= WORLD_SOLID_S;
    else if (RIsItDirt(MapR[x][y + 1]))
        bits |= WORLD_SOLID_S;
    if (x < 1)
        bits |= WORLD_SOLID_W;
    else if (RIsItDirt(MapR[x - 1][y]))
        bits |= WORLD_SOLID_W;
    if (bits)
        MapR[x][y] = bits + v + WORLD_SMOOTH_DIRT_BASE;
    else if (v == 0)
        MapR[x][y] = SRand8();
    else
        MapR[x][y] = WORLD_NEST_WATER_OPEN;
}


/* autosearch: exact after rules CSE-INLINE, STMT-SWAP */
/* Local exit potential, not a global shortest-path recomputation: near top seed
 * 255 for hole/254 otherwise; deeper use max valid neighbor minus one, floored at zero. */
void far FixExitMapB(int x, int y)
{
    int i;
    int nx;
    int ny;
    int best;

    if (y < 2) {
        if (MapB[x][y] == WORLD_NEST_HOLE)
            ExitMapB[x][y] = WORLD_EXIT_HOLE_SEED;
        else
            ExitMapB[x][y] = WORLD_EXIT_TOP_SEED;
        return;
    }
    best = 0;
    for (i = 0; i < WORLD_DIR_COUNT; i++) {
        nx = Dx8[i] + x;
        ny = Dy8[i] + y;
        if (nx < 0 || nx > 63 || ny < 0 || ny > 63)
            continue;
        if (ExitMapB[nx][ny] > best)
            best = ExitMapB[nx][ny];
    }
    if (best)
        ExitMapB[x][y] = best - 1;
    else
        ExitMapB[x][y] = 0;
}

/* autosearch: exact after rules CSE-INLINE, STMT-SWAP */
/* Local exit potential, not a global shortest-path recomputation: near top seed
 * 255 for hole/254 otherwise; deeper use max valid neighbor minus one, floored at zero. */
void far FixExitMapR(int x, int y)
{
    int i;
    int nx;
    int ny;
    int best;

    if (y < 2) {
        if (MapR[x][y] == WORLD_NEST_HOLE)
            ExitMapR[x][y] = WORLD_EXIT_HOLE_SEED;
        else
            ExitMapR[x][y] = WORLD_EXIT_TOP_SEED;
        return;
    }
    best = 0;
    for (i = 0; i < WORLD_DIR_COUNT; i++) {
        nx = Dx8[i] + x;
        ny = Dy8[i] + y;
        if (nx < 0 || nx > 63 || ny < 0 || ny > 63)
            continue;
        if (ExitMapR[nx][ny] > best)
            best = ExitMapR[nx][ny];
    }
    if (best)
        ExitMapR[x][y] = best - 1;
    else
        ExitMapR[x][y] = 0;
}


/* This bulk flood uses +0x31 and open 0x50, unlike AddWater (+0x2f/open 0x4e).
 * DOS 14EE:0E46. Only black nest rows 3..63 change; retain both transformations. */
void far FloodNestB(void)
{
    int x;
    int y;
    int v;

    for (x = 0; x < 64; x++) {
        for (y = 3; y < 64; y++) {
            v = MapB[x][y];
            if (v >= 0x20 && v <= 0x2d)
                MapB[x][y] += 0x31;
            else if (MapB[x][y] <= 0x13)
                MapB[x][y] = 0x50;
        }
    }
}
