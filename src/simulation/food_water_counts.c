/*
 * Updates ant counts, water, food and eggs. It also supplies direction, distance and nest
 * entrance helpers used throughout the simulation.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 0BE8; complete original translation unit.
 * Windows: SIMONE, from recorded function pairs in the Windows symbol inventory. Some pairs are
 * HIGH confidence, not confirmed.
 * Build profile: msc600ax; /AL /Os /Oe /Og.
 */

#include "game_ids.h"
#include "yard_ids.h"
#include "audio_ids.h"
#include "strings_ids.h"

#include "ant_ids.h"
extern int far SRand1(unsigned range);
extern int far SRand2(void);
extern int far RRand(int range);
extern void far Feedback(void);
extern void far DrownBList(int y);
extern void far DrownRList(int y);
extern void far ZapEuMapAt(int plane, int x, int y);

extern void far myBeginSound(int a, int b, int c);

extern void far myBeginSong(int id, int arg);
extern void far PictStrnDialog(int a, int b, int c);

extern signed char far Dx8[8];
extern signed char far Dy8[8];
extern unsigned char far red_yard_population_tail[][16];
extern int far ClearRainFlag;
extern unsigned char far MapA[128][64];
extern unsigned char far MapB[64][64];
extern unsigned char far MapR[64][64];
extern unsigned char far ExitMapB[64][64];
extern unsigned char far ExitMapR[64][64];
extern unsigned char far LifeB[64][64];
extern unsigned char far LifeR[64][64];
extern unsigned char far AlistT[];
extern unsigned char far BlistT[];
extern unsigned char far RlistT[];
extern unsigned char far PherMapA[64][32];
extern unsigned char far PherMapF[64][32];
extern unsigned char far PherMapBN[64][32];
extern unsigned char far PherMapBT[64][32];
extern unsigned char far PherMapRN[64][32];
extern unsigned char far PherMapRT[64][32];
extern long far LastThemeTime;
extern int far LastThemeSong;
extern int far WaterTable;
unsigned char far RxTab[100];
unsigned char far RyTab[100];
/* Adult census groups 1..5, excluding eggs, queen tails and fight markers. */
int far BpopT;
/* Same census reduction as BpopT for red colony entries. */
int far RpopT;
extern int far RainOn;
extern int far JustXfered;
extern int far BlackWon;
extern int far IsGameOver;
extern int far ColonyTotalRed;
extern int far MeType;
extern int far MeColor;
extern int far CurYardPnt[2];
extern int far MeMode;
extern int far CastePopB[6];
extern int far CastePopR[6];
extern int far ListIndexA;
extern int far ListIndexB;
extern int far ListIndexR;
extern int far CurGameType;
/* Index T>>3: black classes 0..15, red classes 16..31; age/dir dropped. */
extern int far TemCensus[32];
extern int far TERRAINset;
extern int far DROPdir;
extern int far FoodA;
extern int far FoodB;
extern int far FoodR;
/*
 * Horizontal offsets for the four-direction food-map walk.
 */
unsigned char food_walk_dx[4] = { 0, 1, 0, 0xFF };
/*
 * Vertical offsets for the four-direction food-map walk.
 */
unsigned char food_walk_dy[4] = { 0xFF, 0, 1, 0 };
extern int far SRand16(void);
extern int far SRand8(void);
extern long far TickCount(void);
extern void far DigTileB(int x, int y);
extern void far DigTileR(int x, int y);
extern void far AddAntToBList(int x, int y, int life, int state, int dir);
extern void far AddAntToRList(int x, int y, int life, int state, int dir);

void far CountAnts(void);
void far PlaceDrop(int i);
void far CountUpdate(void);
void far AddWater(int y);
void far DropWater(int y);
void far FoodFall(int x, int y);
int far InNestBounds(int x, int y);

/* CountAnts: counts ants per caste (Win16 CountAnts, LOW confidence).  The far data
   externs above are declared in address order; with that declaration order the
   commutative sums below come out in the original operand order (SYM-1). */
void far CountAnts(void)
{
    int i;
    int n;
    int v;

    CastePopR[0] = 0;
    CastePopB[0] = 0;
    for (i = 0; i < 32; i++)
        TemCensus[i] = 0;
    for (n = ListIndexA; n > 0; ) {
        v = AlistT[--n];
        if (v)
            TemCensus[v >> 3]++;
    }
    for (n = ListIndexB; n > 0; ) {
        v = BlistT[--n];
        if (v)
            TemCensus[v >> 3]++;
    }
    for (n = ListIndexR; n > 0; ) {
        v = RlistT[--n];
        if (v)
            TemCensus[v >> 3]++;
    }
    if (MeMode == 0) {
        if (MeColor == 0)
            TemCensus[MeType >> 3]++;
        else
            TemCensus[(MeType | 0x80) >> 3]++;
    }
    CastePopB[0] = TemCensus[0];
    CastePopB[1] = TemCensus[1] + TemCensus[2] + TemCensus[3] + TemCensus[5];
    CastePopB[2] = TemCensus[6] + TemCensus[7] + TemCensus[9];
    CastePopB[3] = TemCensus[4];
    CastePopB[4] = TemCensus[8];
    if (CastePopB[5] && TemCensus[12] == 0 && JustXfered == 0) {
        myBeginSong(SONG_BLACK_QUEEN_DIED, 0x7e);
        PictStrnDialog(0, STR_BLACK_QUEEN_DIED, 1);
        if (CurGameType <= GAME_TYPE_QUICK) {
            PictStrnDialog(0, STR_DEFEATED_BY_REDS, 1);
            IsGameOver = 1;
            BlackWon = 0;
        }
    }
    CastePopB[5] = TemCensus[12];
    CastePopR[0] = TemCensus[16];
    CastePopR[1] = TemCensus[18] + TemCensus[19] + TemCensus[21] + TemCensus[17];
    CastePopR[2] = TemCensus[23] + TemCensus[22] + TemCensus[25];
    CastePopR[3] = TemCensus[20];
    CastePopR[4] = TemCensus[24];
    if (CastePopR[5] && TemCensus[28] == 0 && JustXfered == 0) {
        myBeginSong(SONG_RED_QUEEN_DIED, 0x7e);
        PictStrnDialog(0, STR_RED_QUEEN_DIED, 1);
        if (CurGameType <= GAME_TYPE_QUICK) {
            PictStrnDialog(0, STR_DEFEATED_REDS, 1);
            IsGameOver = 1;
            BlackWon = 1;
        }
        if (CurGameType == GAME_TYPE_FULL && ColonyTotalRed == 1 && CurYardPnt[0] == 0xb && CurYardPnt[1] == 8)
            red_yard_population_tail[SRand1(6)][0] = 0x14;
    }
    BpopT = CastePopB[3] + CastePopB[1] + CastePopB[2] + CastePopB[4] + CastePopB[5];
    CastePopR[5] = TemCensus[28];
    RpopT = CastePopR[5] + CastePopR[4] + CastePopR[1] + CastePopR[3] + CastePopR[2];
    JustXfered = 0;
}


/* Recompute caste populations and queen-loss outcomes, then run feedback. Descendants
 * can display dialogs and consume S; this is not a read-only census. */
void far FullCount(void)
{
    CountAnts();
    CountUpdate();
}

/* Run gameplay feedback, including its tutorial, hunger, outcome and presentation paths;
 * no separate counting is done here. */
void far CountUpdate(void)
{
    Feedback();
}

/* On yard terrain, advance 100 raindrop tiles and wet/dry nest rows. Wet steps draw
 * S(50) for sound and S(10) for rising water, with per-expired-drop S(14) and two R
 * draws via PlaceDrop. Clearing rain draws S(14) per rain tile; draining draws S(10)
 * only below row 64, then DropWater draws per open tile. */
void far DoWater(void)
{
    int i;
    int x;
    int y;
    int v;

    if (RainOn && !TERRAINset) {
        if (SRand1(50) == 0)
            myBeginSound(SND_RAIN, 0, 0x40);
        ClearRainFlag = 1;
        if (SRand1(10) == 0 && WaterTable > 4) {
            --WaterTable;
            AddWater(WaterTable);
        }
        for (i = 0; i < 100; i++) {
            x = RxTab[i];
            y = RyTab[i];
            v = MapA[x][y];
            if (v >= 0x74 && v < 0x77)
                MapA[x][y]++;
            else {
                if (v == 0x77)
                    MapA[x][y] = SRand1(14);
                PlaceDrop(i);
            }
        }
    } else if (!TERRAINset) {
        if (ClearRainFlag == 1) {
            ClearRainFlag = 0;
            for (i = 0; i < 100; i++) {
                x = RxTab[i];
                y = RyTab[i];
                v = MapA[x][y];
                if (v >= 0x74 && v <= 0x77)
                    MapA[x][y] = SRand1(14);
            }
        }
        if (WaterTable < 0x40 && SRand1(10) == 0) {
            DropWater(WaterTable);
            WaterTable++;
        }
    }
}

/* Draw R(128), then R(64), storing one rain slot's surface coordinates. On ground below
 * 14 write the first rain tile, clear alarm/F/trail scents and reduce both entrance
 * scents by up to 20 at half resolution. */
void far PlaceDrop(int i)
{
    int x;
    int y;

    x = RRand(128);
    y = RRand(64);
    RxTab[i] = x;
    RyTab[i] = y;
    if (MapA[x][y] < 0xe) {
        MapA[x][y] = 0x74;
        x >>= 1;
        y >>= 1;
        PherMapF[x][y] = PherMapA[x][y] = 0;
        if (PherMapBN[x][y] >= 0x14)
            PherMapBN[x][y] -= 0x14;
        else
            PherMapBN[x][y] = 0;
        PherMapBT[x][y] = 0;
        if (PherMapRN[x][y] >= 0x14)
            PherMapRN[x][y] -= 0x14;
        else
            PherMapRN[x][y] = 0;
        PherMapRT[x][y] = 0;
    }
}

/* Initialize all 100 rain slots via PlaceDrop: 200 R draws total, with its terrain and
 * scent writes even before rain animation advances. */
void far InitWater(void)
{
    int i;

    for (i = 0; i < 100; ++i)
        PlaceDrop(i);
}

/* Flood row y in both nests, marking eligible ants to drown and invalidating map tiles.
 * Open tiles become 0x4e; others gain 0x2f. No RNG is drawn here. */
void far AddWater(int y)
{
    int x;
    int v;
    int t;

    DrownBList(y);
    DrownRList(y);
    for (x = 0; x < 64; x++) {
        v = MapB[x][y];
        if (v < 0x20)
            t = 0x4e;
        else
            t = v + 0x2f;
        MapB[x][y] = t;
        v = MapR[x][y];
        if (v < 0x20)
            t = 0x4e;
        else
            t = v + 0x2f;
        MapR[x][y] = t;
        ZapEuMapAt(2, x, y);
        ZapEuMapAt(3, x, y);
    }
}

/* Drain one row in black-then-red order per X; each open-water 0x4e tile takes one S(8),
 * other tiles subtract 0x2f. Write terrain and invalidate both nest views. */
void far DropWater(int y)
{
    int x;
    int v;
    int t;

    for (x = 0; x < 64; x++) {
        v = MapB[x][y];
        if (v == 0x4e)
            t = SRand1(8);
        else
            t = v - 0x2f;
        MapB[x][y] = t;
        v = MapR[x][y];
        if (v == 0x4e)
            t = SRand1(8);
        else
            t = v - 0x2f;
        MapR[x][y] = t;
        ZapEuMapAt(2, x, y);
        ZapEuMapAt(3, x, y);
    }
}

/* Remove one surface food unit and decrement positive FoodA. Exhausting yard tile 0x48
 * takes one S(16); house exhaustion restores its encoded floor without a draw. */
void far PickupFoodA(int x, int y)
{
    int v;

    v = MapA[x][y];
    if (!TERRAINset) {
        if (v == 0x48)
            MapA[x][y] = SRand16();
        else
            MapA[x][y]--;
    } else {
        if (v % 4 == 0)
            MapA[x][y] = (v - 0x18) >> 2;
        else
            MapA[x][y]--;
    }
    if (FoodA > 0)
        FoodA--;
}

/* Attempt one surface food placement, increasing FoodA on direct success; house barriers
 * below 0x40 delegate to FoodFall and report success even if its walk places nothing. No
 * RNG is drawn. */
int far DropFoodA(int x, int y)
{
    int v;

    v = MapA[x][y];
    if (TERRAINset == 1) {
        if (v < 4) {
            MapA[x][y] = (v + 6) << 2;
            FoodA++;
            return 1;
        }
        if (v >= 8 && v < 0x18) {
            v = (v - 8) >> 2;
            MapA[x][y] = (v + 6) << 2;
            FoodA++;
            return 1;
        }
        if (v >= 0x18 && v < 0x27) {
            MapA[x][y]++;
            FoodA++;
            return 1;
        }
        if (v < 0x40) {
            FoodFall(x, y);
            return 1;
        }
    } else {
        if (v < 0x4b) {
            if (v >= 0x48) {
                MapA[x][y]++;
                FoodA++;
                return 1;
            }
            MapA[x][y] = 0x48;
            FoodA++;
            return 1;
        }
    }
    return 0;
}

/* Walk from (a,b) using DROPdir until a house floor below 4 receives food or bounds
 * terminate the walk. Offsets are unsigned bytes, so 0xff advances by 255 rather than
 * -1; increment FoodA only on placement. */
void far FoodFall(int a, int b)
{
    int v;
    int go;
    int x;
    int y;

    go = 1;
    x = a;
    y = b;
    while (go) {
        v = MapA[x][y];
        if (v < 4) {
            MapA[x][y] = (v + 6) << 2;
            FoodA++;
            go = 0;
        }
        x += food_walk_dx[DROPdir];
        y += food_walk_dy[DROPdir];
        if (x < 0 || x > 0x7f)
            go = 0;
        if (y < 0 || y > 0x3f)
            go = 0;
    }
}

/* Remove food only from black nest tiles 0x10..0x13 and decrement positive FoodB;
 * exhausting 0x10 draws S(8) once for the exposed floor. */
void far PickupFoodB(int x, int y)
{
    int v;
    int flag;

    flag = 0;
    v = MapB[x][y];
    if (v == 0x10) {
        MapB[x][y] = SRand8();
        flag = 1;
    } else if (v >= 0x11 && v <= 0x13) {
        MapB[x][y]--;
        flag = 1;
    }
    if (flag == 1 && FoodB > 0)
        FoodB--;
}

/* Remove food only from red nest tiles 0x10..0x13 and decrement positive FoodR;
 * exhausting 0x10 draws S(8) once for the exposed floor. */
void far PickupFoodR(int x, int y)
{
    int v;
    int flag;

    flag = 0;
    v = MapR[x][y];
    if (v == 0x10) {
        MapR[x][y] = SRand8();
        flag = 1;
    } else if (v >= 0x11 && v <= 0x13) {
        MapR[x][y]--;
        flag = 1;
    }
    if (flag == 1 && FoodR > 0)
        FoodR--;
}


/* If black list capacity and interior nest bounds permit, excavate the tile and append
 * the supplied egg attribute in mode 8 with S=0, overwriting Life. Excavation can
 * consume S and change exit potentials. */
void far PlaceEggB(int x, int y, int life)
{
    if (ListIndexB < ANT_NEST_LIMIT && InNestBounds(x, y)) {
        DigTileB(x, y);
        AddAntToBList(x, y, life, 8, 0);
        LifeB[x][y] = life;
    }
}

/* If red list capacity and interior nest bounds permit, excavate the tile and append the
 * supplied egg attribute in mode 8 with S=0, overwriting Life. Excavation can consume S
 * and change exit potentials. */
void far PlaceEggR(int x, int y, int life)
{
    if (ListIndexR < ANT_NEST_LIMIT && InNestBounds(x, y)) {
        DigTileR(x, y);
        AddAntToRList(x, y, life, 8, 0);
        LifeR[x][y] = life;
    }
}

/* Return an eight-way direction numbered 1..8 from coordinate signs, or zero for
 * coincident points; north is 1 and east is 3. No distance weighting or RNG. */
int far GetDir(int x1, int y1, int x2, int y2)
{
    int dx;
    int dy;

    dy = y2 - y1;
    dx = x2 - x1;
    if (dx == 0) {
        if (dy == 0)
            return 0;
        if (dy < 0)
            return 1;
        return 5;
    }
    if (dx > 0) {
        if (dy < 0)
            return 2;
        if (dy == 0)
            return 3;
        return 4;
    }
    if (dy > 0)
        return 6;
    if (dy == 0)
        return 7;
    return 8;
}

/* Return squared Euclidean distance in coordinate units squared, with signed long
 * products; callers sometimes narrow the result to a DOS word. */
long far GetDis(int x1, int y1, int x2, int y2)
{
    return (long)(y2 - y1) * (y2 - y1) + (long)(x2 - x1) * (x2 - x1);
}

/* Accept interior nest coordinates x=0..63, y=1..63; row zero is excluded even though it
 * exists in the terrain arrays. */
int far InNestBounds(int x, int y)
{
    if (x >= 0 && x <= 0x3f && y >= 1 && y <= 0x3f)
        return 1;
    return 0;
}

/* Recognize dry diggable nest dirt bytes 0x20..0x2e; this predicate differs from the
 * broader smoothing predicate RIsItDirt. */
int far IsItDirt(int value)
{
    if (value >= 0x20 && value <= 0x2e)
        return 1;
    return 0;
}

/* Choose the strongest black exit-potential neighbour excluding the reverse direction,
 * returning 1..8 or zero. At y=1 return north for a hole, otherwise draw S(2) once for
 * east/west. */
int far GetExitDirB(int x, int y, int dir)
{
    int back;
    int best;
    int bestValue;
    int i;
    int nx;
    int ny;
    int value;

    if (y == 1) {
        if (MapB[x][0] == 0x18)
            return 1;
        return SRand2() * 4 + 3;
    }
    back = dir ^ 4;
    best = 0;
    bestValue = 0;
    for (i = 0; i < 8; i++) {
        ny = Dy8[i] + y;
        nx = Dx8[i] + x;
        if (nx < 0 || nx > 63 || ny < 0 || ny > 63)
            continue;
        value = ExitMapB[nx][ny];
        if (value > bestValue && back != i) {
            bestValue = value;
            best = i + 1;
        }
    }
    return best;
}

/* Choose the strongest red exit-potential neighbour excluding the reverse direction,
 * returning 1..8 or zero. At y=1 return north for a hole, otherwise draw S(2) once for
 * east/west. */
int far GetExitDirR(int x, int y, int dir)
{
    int back;
    int best;
    int bestValue;
    int i;
    int nx;
    int ny;
    int value;

    if (y == 1) {
        if (MapR[x][0] == 0x18)
            return 1;
        return SRand2() * 4 + 3;
    }
    back = dir ^ 4;
    best = 0;
    bestValue = 0;
    for (i = 0; i < 8; i++) {
        ny = Dy8[i] + y;
        nx = Dx8[i] + x;
        if (nx < 0 || nx > 63 || ny < 0 || ny > 63)
            continue;
        value = ExitMapR[nx][ny];
        if (value > bestValue && back != i) {
            bestValue = value;
            best = i + 1;
        }
    }
    return best;
}

/* Return a zero-based nonreverse neighbour with nonzero black exit potential no greater
 * than the current tile's, or -1. Each equal-best candidate draws S(2) once for
 * replacement; lower values replace deterministically. */
int far GetEnterDirB(int x, int y, int dir)
{
    int back;
    int best;
    int bestValue;
    int i;
    int nx;
    int ny;
    int value;

    back = dir ^ 4;
    best = -1;
    bestValue = ExitMapB[x][y];
    for (i = 0; i < 8; i++) {
        if (back == i)
            continue;
        ny = Dy8[i] + y;
        nx = Dx8[i] + x;
        if (nx < 0 || nx > 63 || ny < 0 || ny > 63)
            continue;
        value = ExitMapB[nx][ny];
        if (value == 0)
            continue;
        if (bestValue < value)
            continue;
        if (bestValue > value) {
            bestValue = value;
            best = i;
        } else if (SRand2()) {
            bestValue = value;
            best = i;
        }
    }
    return best;
}

/* Return a zero-based nonreverse neighbour with nonzero red exit potential no greater
 * than the current tile's, or -1. Each equal-best candidate draws S(2) once for
 * replacement; lower values replace deterministically. */
int far GetEnterDirR(int x, int y, int dir)
{
    int back;
    int best;
    int bestValue;
    int i;
    int nx;
    int ny;
    int value;

    back = dir ^ 4;
    best = -1;
    bestValue = ExitMapR[x][y];
    for (i = 0; i < 8; i++) {
        if (back == i)
            continue;
        ny = Dy8[i] + y;
        nx = Dx8[i] + x;
        if (nx < 0 || nx > 63 || ny < 0 || ny > 63)
            continue;
        value = ExitMapR[nx][ny];
        if (value == 0)
            continue;
        if (bestValue < value)
            continue;
        if (bestValue > value) {
            bestValue = value;
            best = i;
        } else if (SRand2()) {
            bestValue = value;
            best = i;
        }
    }
    return best;
}


/* After 7200 TickCount ticks, save a new deadline origin, cycle the theme variant and
 * request its song. This sound schedule writes saved theme state without consuming RNG
 * here. */
void far TryAntTheme(void)
{
    if (TickCount() >= LastThemeTime + 0x1c20) {
        LastThemeTime = TickCount();
        if (++LastThemeSong > THEME_VARIANT_LAST)
            LastThemeSong = THEME_VARIANT_FIRST;
        myBeginSong(LastThemeSong + SONG_ANT_THEME_BASE, 0x7e);
    }
}


