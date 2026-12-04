/*
 * Applies experiment mode map editing tools. It digs and fills terrain, adds ants and food,
 * changes scent, and connects or smooths walls.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: overlay section 22 (S22); segment 3BBD; complete original translation unit.
 * Windows: ANTEDIT, from recorded function pairs in the Windows symbol inventory.
 *
 * ANTEDIT run processExp..SetSM, same 23 members in the same order).
 * Built /AL /Os /Oe /Og /Zi (like S22:39C7: one code record per function, which
 * the program-wide __aFchkstk relocation order requires).  processExp takes the
 * third argument processEdit passes (unused).  Declaration placement is part of
 * the fingerprint (identifier-count sensitivity): the ExpAddAnt prototype ahead of
 * processExp fixes its compare order, the IsItWall prototype ahead of IncFoodHere
 * fixes its compares.  DropWall/ExpDig walk local copies of their start point
 * (the copies decide the SI/DI assignment).  IncFoodHere keeps the original
 * dangling else.  The one-line "} else v++;" puts the 52-line-entry record break
 * inside ConnectAll where the original has it.
 */

#include "game_ids.h"
#include "audio_ids.h"
#include "hardware_ids.h"
#include "windows_ids.h"

#include "pt.h"

extern int far MapPlane;
extern int far ExpLastPnt[2];
extern int far IsValidLocation(int plane, int x, int y);
void far DoTool(int x, int y);
void far ExpAddAnt(int x, int y);
void far ReDrawMapEdit(int flags);
extern void far myButton(void);
extern void far GetMousePos(struct Pt far *pt);
extern int far main_cycle_phase;
extern int _fastcall win_IsWinInFront(int win);
extern int far map_viewport_rect[2];
extern int far mapXsize;
extern int far mapYsize;
extern int far editTileRect[2];
extern int far tileWidth;
extern int far MapPnt[2];
extern int far tileHeight;
extern int far CurExpTool;
extern unsigned char far experiment_repeat_phase;

/*
 * Apply the selected tool at the initial tile and during a held drag; scent/kill tools
 * repeat at stationary positions. Advance interaction phases and redraw with the ordinary
 * logical presentation effects.
 */
void far processExp(int x, int y, int shift)
{
    int nx;
    int ny;
    int count;
    struct Pt pt;

    if (MapPlane) {
        count = 0;
        ExpLastPnt[0] = x;
        ExpLastPnt[1] = y;
        if (IsValidLocation(MapPlane, x, y))
            DoTool(x, y);
        ReDrawMapEdit(count);
        while (myButton() == 1) {
            GetMousePos(&pt);
            main_cycle_phase++;
            if (win_IsWinInFront(WIN_MAP)) {
                nx = (pt.x - map_viewport_rect[0]) / mapXsize;
                ny = (pt.y - map_viewport_rect[1]) / mapYsize;
                if (MapPlane > MAP_PLANE_SURFACE)
                    nx -= 32;
            } else {
                nx = (pt.x - editTileRect[0]) / tileWidth + MapPnt[0];
                ny = (pt.y - editTileRect[1]) / tileHeight + MapPnt[1];
            }
            if (nx != x || ny != y) {
                ExpLastPnt[0] = x;
                ExpLastPnt[1] = y;
                x = nx;
                y = ny;
                if (IsValidLocation(MapPlane, x, y))
                    DoTool(x, y);
            }
            if (CurExpTool >= EXP_TOOL_SCENT && IsValidLocation(MapPlane, nx, ny)) {
                DoTool(nx, ny);
                experiment_repeat_phase ^= 1;
            }
            count = (count + 1) & 0x3f;
            ReDrawMapEdit(count);
        }
    }
}

extern int far GetLife(int plane, int x, int y);
extern int far MagnifyMenu(int x, int y, int plane);
void far DropWall(int x, int y, int tx, int ty);
void far ExpDig(int x, int y, int tx, int ty);
void far ExpAddFood(int x, int y);
void far ExpIncSmell(int x, int y);
void far ExpKillAnts(int x, int y);

/*
 * Dispatch the selected Experimental tile action on the current plane; each action owns
 * its terrain, Life, scent and RNG changes.
 */
void far DoTool(int x, int y)
{
    switch (CurExpTool) {
    case EXP_TOOL_MAGNIFY:
        if (GetLife(MapPlane, x, y))
            MagnifyMenu(x, y, MapPlane);
        break;
    case EXP_TOOL_WALL:
        if (MapPlane == MAP_PLANE_SURFACE)
            DropWall(ExpLastPnt[0], ExpLastPnt[1], x, y);
        break;
    case EXP_TOOL_DIG:
        ExpDig(ExpLastPnt[0], ExpLastPnt[1], x, y);
        break;
    case EXP_TOOL_ANT:
        ExpAddAnt(x, y);
        break;
    case EXP_TOOL_FOOD:
        ExpAddFood(x, y);
        break;
    case EXP_TOOL_SCENT:
        ExpIncSmell(x, y);
        break;
    case EXP_TOOL_KILL:
        ExpKillAnts(x, y);
        break;
    }
}

extern void far UpdateEdit(void);
extern void far edit_post_update_noop(void);
extern int _fastcall win_IsWinOpen(int win);
extern void far MakeDMap(int mode);
extern void far DrawMap(void);

/*
 * Refresh the foreground view on each tool pass and the other open view every fourth pass;
 * Edit/Yard redraw effects remain admitted by the called updates.
 */
void far ReDrawMapEdit(int flags)
{
    if (win_IsWinInFront(WIN_EDIT)) {
        UpdateEdit();
        edit_post_update_noop();
        if (!win_IsWinOpen(WIN_MAP))
            return;
        if (flags & 3)
            return;
        MakeDMap(1);
        DrawMap();
        return;
    }

    MakeDMap(1);
    DrawMap();
    if (!win_IsWinOpen(WIN_EDIT))
        return;
    if (flags & 3)
        return;
    UpdateEdit();
    edit_post_update_noop();
}

extern int far IsValidA(int x, int y);
extern unsigned char far MapA[128][64];
extern int far SRand1(unsigned range);
void far ConnectAll(int x, int y);
extern signed char far ExpSubStates[];
extern unsigned char far LifeA[128][64];
extern void far myBeginSound(int sound, int a, int b);
extern int far GetDir(int x1, int y1, int x2, int y2);
extern signed char far Dx9[];
extern signed char far Dy9[];

/*
 * Walk a surface path, adding or removing wall tiles and reconnecting neighbors. Removal
 * takes S(16) per removed tile; loose placement takes S(3) per eligible tile and S(10000)
 * for sound per visited tile.
 */
void far DropWall(int fromX, int fromY, int tx, int ty)
{
    int x;
    int y;
    int dir;

    x = fromX;
    y = fromY;

    while (IsValidA(x, y)) {
        if (*(unsigned char far *)BIOS_KEYBOARD_FLAGS_FARPTR & 8) {
            if (MapA[x][y] > 0x50 && MapA[x][y] < 0x68)
                MapA[x][y] = SRand1(16);
            ConnectAll(x, y);
        } else if (ExpSubStates[EXP_TOOL_WALL] == EXP_WALL_CONNECTED) {
            if (MapA[x][y] < 0x50 && LifeA[x][y] == 0)
                MapA[x][y] = 0x60;
            ConnectAll(x, y);
            myBeginSound(SND_WALL_REMOVE, 0, 0x7e);
        } else {
            if (MapA[x][y] < 0x50 && LifeA[x][y] == 0)
                MapA[x][y] = SRand1(3) + 0x51;
            myBeginSound(SND_FOOD_OR_WALL_ACTION, SRand1(10000) + 2000, 0x7e);
        }
        dir = GetDir(x, y, tx, ty);
        if (Dx9[dir])
            x += Dx9[dir];
        else
            y += Dy9[dir];
        if (dir == 0)
            break;
    }
}

extern int far DigMyNewHole(int x, int y);
extern void far * far * far WindPromptStrs;
extern void far EditMessage(char far * msg, long ticks, int mode);
extern int far IsItDigable(int plane, int x, int y);
extern void far DigTileB(int x, int y);
extern void far MakeNewHoleB(int x);
extern void far DigTileR(int x, int y);
extern void far MakeNewHoleR(int x);
extern unsigned char far LifeB[64][64];
void far ClearLifeB(int x, int y);
void far FillDirtB(int x, int y);
extern unsigned char far LifeR[64][64];
void far ClearLifeR(int x, int y);
void far FillDirtR(int x, int y);

/*
 * Walk a dig/fill path on the current plane; Alt reverses the tool. Nest filling removes
 * occupants and exit scent, while digging can create surface entrances through the called
 * terrain routines.
 */
void far ExpDig(int fromX, int fromY, int tx, int ty)
{
    int x;
    int y;
    int fill;
    int dir;


    fill = ExpSubStates[EXP_TOOL_DIG];
    if (*(unsigned char far *)BIOS_KEYBOARD_FLAGS_FARPTR & 8)
        fill ^= 1;
    x = fromX;
    y = fromY;
    do {
        if (fill == EXP_DIG_OPEN) {
            switch (MapPlane) {
            case MAP_PLANE_SURFACE:
                if (DigMyNewHole(x, y)) {
                    myBeginSound(SND_DIG, 0, 0x7e);
                } else {
                    myBeginSound(SND_REJECT, 0, 0x7e);
                    EditMessage(WindPromptStrs[PROMPT_HOLE_NO_ROOM], 120L, 1);
                }
                break;
            case MAP_PLANE_BLACK_NEST:
                if (!IsItDigable(2, x, y) || y == 0)
                    break;
                DigTileB(x, y);
                if (y == 1)
                    MakeNewHoleB(x);
                myBeginSound(SND_DIG, 0, 0x7e);
                break;
            case MAP_PLANE_RED_NEST:
                if (!IsItDigable(3, x, y) || y == 0)
                    break;
                DigTileR(x, y);
                if (y == 1)
                    MakeNewHoleR(x);
                myBeginSound(SND_DIG, 0, 0x7e);
                break;
            }
        } else {
            switch (MapPlane) {
            case 1:
                myBeginSound(SND_REJECT, 0, 0x7e);
                EditMessage(WindPromptStrs[PROMPT_NO_SURFACE_FILL], 180L, 1);
                break;
            case 2:
                if (IsItDigable(2, x, y) || y == 0)
                    break;
                if (LifeB[x][y])
                    ClearLifeB(x, y);
                FillDirtB(x, y);
                myBeginSound(SND_NEST_ENTRANCE, 0, 0x7e);
                break;
            case 3:
                if (IsItDigable(3, x, y) || y == 0)
                    break;
                if (LifeR[x][y])
                    ClearLifeR(x, y);
                FillDirtR(x, y);
                myBeginSound(SND_NEST_ENTRANCE, 0, 0x7e);
                break;
            }
        }
        dir = GetDir(x, y, tx, ty);
        x += Dx9[dir];
        y += Dy9[dir];
    } while (dir != 0);
}

extern int far ListIndexB;
extern unsigned char far BlistT[];
extern unsigned char far BlistX[];
extern unsigned char far BlistY[];

/*
 * Mark every black-nest list entry at this tile empty and clear its Life byte; list
 * compaction and population recount are deferred.
 */
void far ClearLifeB(int x, int y)
{
    int i;

    i = ListIndexB;
    while (i) {
        --i;
        if (BlistT[i] != 0 && BlistX[i] == x && BlistY[i] == y)
            BlistT[i] = 0;
    }
    LifeB[x][y] = 0;
}

extern int far ListIndexR;
extern unsigned char far RlistT[];
extern unsigned char far RlistX[];
extern unsigned char far RlistY[];

/*
 * Mark every red-nest list entry at this tile empty and clear its Life byte; list
 * compaction and population recount are deferred.
 */
void far ClearLifeR(int x, int y)
{
    int i;

    i = ListIndexR;
    while (i) {
        --i;
        if (RlistT[i] != 0 && RlistX[i] == x && RlistY[i] == y)
            RlistT[i] = 0;
    }
    LifeR[x][y] = 0;
}

extern int far IsClearTile(int plane, int x, int y);
extern void far AddAntToAList(int x, int y, int type, int a, int b);
extern unsigned char far MapB[64][64];
extern void far AddAntToBList(int x, int y, int type, int a, int b);
extern unsigned char far MapR[64][64];
extern void far AddAntToRList(int x, int y, int type, int a, int b);

/*
 * Take one S(8) direction/attribute draw before placement guards, select the tool's color,
 * and add an ant to the current plane, excavating nest terrain if needed.
 */
void far ExpAddAnt(int x, int y)
{
    int amt;

    amt = SRand1(8) + 16;
    if (ExpSubStates[EXP_TOOL_ANT] == EXP_ANT_RED)
        amt += 0x80;

    switch (MapPlane) {
    case MAP_PLANE_SURFACE:
        if (IsClearTile(1, x, y))
            AddAntToAList(x, y, amt, 2, 0);
        else
            return;
        break;
    case MAP_PLANE_BLACK_NEST:
        if (y == 0)
            return;
        if (MapB[x][y] >= 0x1c)
            DigTileB(x, y);
        if (amt > 0x80)
            AddAntToBList(x, y, amt, 7, 0);
        else
            AddAntToBList(x, y, amt, 2, 0);
        break;
    case MAP_PLANE_RED_NEST:
        if (y == 0)
            return;
        if (MapR[x][y] >= 0x1c)
            DigTileR(x, y);
        if (amt > 0x80)
            AddAntToRList(x, y, amt, 2, 0);
        else
            AddAntToRList(x, y, amt, 7, 0);
        break;
    }

    myBeginSound(SND_EGG_ACTION, 0, 0x7e);
}

int far IncFoodHere(int x, int y);

/*
 * Apply food at one tile or 20 scattered attempts. Scatter takes two S(9) coordinate draws
 * per attempt; each successful Alt removal additionally draws in IncFoodHere.
 */
void far ExpAddFood(int x, int y)
{
    int i;
    int fx;
    int fy;

    if (ExpSubStates[EXP_TOOL_FOOD] == EXP_FOOD_SINGLE) {
        if (IncFoodHere(x, y))
            myBeginSound(SND_FOOD_ACTION, 0, 0x7e);
    } else {
        myBeginSound(SND_ADD_FOOD, 0, 0x7e);
        for (i = 0; i < 20; i++) {
            fx = SRand1(9) + x - 4;
            fy = SRand1(9) + y - 4;
            if (IsValidLocation(MapPlane, fx, fy))
                IncFoodHere(fx, fy);
        }
    }
}

int far GetSM(int x, int y);
void far SetSM(int x, int y, int val);
void far SmoothMany(int x, int y);

/*
 * Change the selected surface scent cell by +70 or Alt -40, clamp to 0..255, and smooth it
 * and its cardinal neighbors in order.
 */
void far ExpIncSmell(int x, int y)
{
    int sx;
    int sy;
    int v;

    if (MapPlane == MAP_PLANE_SURFACE) {
        sx = x >> 1;
        sy = y >> 1;
        v = GetSM(sx, sy);
        if (*(unsigned char far *)BIOS_KEYBOARD_FLAGS_FARPTR & 8)
            v -= 40;
        else
            v += 70;
        if (v < 0)
            v = 0;
        if (v > 255)
            v = 255;
        SetSM(sx, sy, v);
        SmoothMany(sx, sy);
        myBeginSound(SND_SCENT_TOOL, 0, 0x7e);
    }
}

extern int far FindInAList(int x, int y);
extern int far Tindex;
extern unsigned char far AlistT[];
extern void far DeadAntHere(int x, int y, int type);
extern int far SpidX;
extern int far SpidY;
extern void far KillSpider(void);
extern int far FindInLionList(int x, int y);
extern void far KillAntLion(int index);
extern int far FindInBList(int x, int y, int life);
extern int far FindInRList(int x, int y, int life);

/*
 * Make eight kill attempts at one tile or scattered positions, removing list/Life
 * occupants and surface predators. Scatter takes two S(9) coordinates and one S(1000)
 * sound draw on each attempt.
 */
void far ExpKillAnts(int x, int y)
{
    int n;
    int i;
    int kx;
    int ky;
    int v;

    n = ExpSubStates[EXP_TOOL_KILL] == EXP_KILL_SCATTER ? 8 : 1;
    for (i = 0; i < 8; i++) {
        if (n == 1) {
            kx = x;
            ky = y;
            myBeginSound(SND_EXPERIMENT_KILL, 0, 0x7e);
        } else {
            kx = SRand1(9) + x - 4;
            ky = SRand1(9) + y - 4;
            myBeginSound(SND_EXPERIMENT_KILL, SRand1(1000) + 0x278f, 0x7e);
        }
        if (IsValidLocation(MapPlane, kx, ky)) {
            switch (MapPlane) {
            case MAP_PLANE_SURFACE:
                if (LifeA[kx][ky]) {
                    Tindex = FindInAList(kx, ky);
                    if (Tindex >= 0) {
                        DeadAntHere(kx, ky, AlistT[Tindex] & 0x80);
                        AlistT[Tindex] = 0;
                        LifeA[kx][ky] = 0;
                    }
                }
                if ((SpidX >> 4) == kx && (SpidY >> 4) == ky)
                    KillSpider();
                v = MapA[kx][ky];
                if (v >= 0x38 && v <= 0x3e)
                    KillAntLion(FindInLionList(kx, ky));
                break;
            case MAP_PLANE_BLACK_NEST:
                v = LifeB[kx][ky];
                if (v) {
                    Tindex = FindInBList(kx, ky, v);
                    if (Tindex >= 0) {
                        BlistT[Tindex] = 0;
                        LifeB[kx][ky] = 0;
                    }
                }
                break;
            case MAP_PLANE_RED_NEST:
                v = LifeR[kx][ky];
                if (v) {
                    Tindex = FindInRList(kx, ky, v);
                    if (Tindex >= 0) {
                        RlistT[Tindex] = 0;
                        LifeR[kx][ky] = 0;
                    }
                }
                break;
            }
        }
    }
}

extern int far GetMap(int plane, int x, int y);
extern int far FoodA;
extern int far FoodB;
extern int far FoodR;
extern void far SetMap(int plane, int x, int y, int value);

void far ConnectWall(int x, int y);
int far IsItWall(int value);

/*
 * Raise a tile's food level or Alt-remove food with one S(8) ground draw; update the plane
 * food counters as written. The unbraced removal tests bind the else clauses to the inner
 * counter tests.
 */
int far IncFoodHere(int x, int y)
{
    int base;
    int v;

    if (MapPlane == MAP_PLANE_SURFACE)
        base = 0x48;
    else
        base = 0x10;
    v = GetMap(MapPlane, x, y);
    if (*(unsigned char far *)BIOS_KEYBOARD_FLAGS_FARPTR & 8) {
        if (base > v)
            return 0;
        if (base + 3 < v)
            return 0;
        v = SRand1(8);
        if (MapPlane == MAP_PLANE_SURFACE)
            if (FoodA > 0)
                FoodA--;
        else if (MapPlane == MAP_PLANE_BLACK_NEST)
            if (FoodB > 0)
                FoodB--;
        else
            if (FoodR > 0)
                FoodR--;
    } else {
        if (base + 2 < v)
            return 0;
        if (base > v) {
            if (v < 0x18)
                v = base;
        } else v++;
        if (MapPlane == MAP_PLANE_SURFACE)
            FoodA++;
        else if (MapPlane == MAP_PLANE_BLACK_NEST)
            FoodB++;
        else
            FoodR++;
    }
    SetMap(MapPlane, x, y, v);
    return 1;
}


/*
 * Recompute connected-wall shapes for the tile and each valid cardinal neighbor.
 */
void far ConnectAll(int x, int y)
{
    ConnectWall(x, y);
    if (IsValidA(x, y - 1) == 1)
        ConnectWall(x, y - 1);
    if (IsValidA(x + 1, y) == 1)
        ConnectWall(x + 1, y);
    if (IsValidA(x, y + 1) == 1)
        ConnectWall(x, y + 1);
    if (IsValidA(x - 1, y) == 1)
        ConnectWall(x - 1, y);
}

int far WallNeighbors(int x, int y, int plane);

static unsigned char wallShape[16] = {
    0x60, 0x64, 0x65, 0x66, 0x62, 0x61, 0x62, 0x61,
    0x63, 0x63, 0x60, 0x60, 0x67, 0x67, 0x67, 0x67
};

/*
 * Replace a connected surface wall's shape from its four-neighbor wall mask.
 */
void far ConnectWall(int x, int y)
{
    if (IsItWall(MapA[x][y]))
        MapA[x][y] = wallShape[WallNeighbors(x, y, 1)];
}

/*
 * Return wall-presence bits west, south, east, north as bits 3..0 using the requested
 * plane's tile reads.
 */
int far WallNeighbors(int x, int y, int plane)
{
    int n;

    n = 0;
    if (IsItWall(GetMap(plane, x - 1, y)) == 1)
        n++;
    n <<= 1;
    if (IsItWall(GetMap(plane, x, y + 1)) == 1)
        n++;
    n <<= 1;
    if (IsItWall(GetMap(plane, x + 1, y)) == 1)
        n++;
    n <<= 1;
    if (IsItWall(GetMap(plane, x, y - 1)) == 1)
        n++;
    return n;
}

/*
 * Recognize connected-wall terrain values 0x60..0x67.
 */
int far IsItWall(int value)
{
    return value >= 0x60 && value <= 0x67;
}

extern int far TilesDugB;
extern long far TileTotXB;
extern long far TileTotYB;
extern void far SmoothEdgesB(int x, int y);
extern unsigned char far ExitMapB[64][64];

/*
 * Fill a black-nest tile with dirt, clear Life and exit scent, adjust excavated-tile
 * centroid totals when count exceeds one, and smooth adjacent edges.
 */
void far FillDirtB(int x, int y)
{
    MapB[x][y] = '.';
    LifeB[x][y] = 0;

    if (TilesDugB > 1) {
        TileTotXB -= x;
        if (TileTotXB < 0)
            TileTotXB = 0;
        TileTotYB -= y;
        if (TileTotYB < 0)
            TileTotYB = 0;
        --TilesDugB;
    }

    SmoothEdgesB(x, y - 1);
    SmoothEdgesB(x + 1, y);
    SmoothEdgesB(x, y + 1);
    SmoothEdgesB(x - 1, y);

    ExitMapB[x][y] = 0;
}

extern int far TilesDugR;
extern long far TileTotXR;
extern long far TileTotYR;
extern void far SmoothEdgesR(int x, int y);
extern unsigned char far ExitMapR[64][64];

/*
 * Fill a red-nest tile with dirt, clear Life and exit scent, adjust excavated-tile
 * centroid totals when count exceeds one, and smooth adjacent edges.
 */
void far FillDirtR(int x, int y)
{
    MapR[x][y] = '.';
    LifeR[x][y] = 0;

    if (TilesDugR > 1) {
        TileTotXR -= x;
        if (TileTotXR < 0)
            TileTotXR = 0;
        TileTotYR -= y;
        if (TileTotYR < 0)
            TileTotYR = 0;
        --TilesDugR;
    }

    SmoothEdgesR(x, y - 1);
    SmoothEdgesR(x + 1, y);
    SmoothEdgesR(x, y + 1);
    SmoothEdgesR(x - 1, y);

    ExitMapR[x][y] = 0;
}

void far SmoothACell(int x, int y);

/*
 * Smooth the selected scent cell, north/east/south/west neighbors, then the center again;
 * later averages see earlier writes.
 */
void far SmoothMany(int x, int y)
{
    SmoothACell(x, y);
    SmoothACell(x, y - 1);
    SmoothACell(x + 1, y);
    SmoothACell(x, y + 1);
    SmoothACell(x - 1, y);
    SmoothACell(x, y);
}

/*
 * Average the four cardinal scent reads, then average that result with the center and
 * write it through SetSM; out-of-range reads contribute -1.
 */
void far SmoothACell(int x, int y)
{
    int v;

    v = GetSM(x, y - 1);
    v += GetSM(x + 1, y);
    v += GetSM(x, y + 1);
    v += GetSM(x - 1, y);
    v = (v / 4 + GetSM(x, y)) / 2;
    SetSM(x, y, v);
}

/*
 * Accept coordinates in the 64 by 32 surface pheromone grid.
 */
int far IsValidSLoc(int x, int y)
{
    if (x >= 0 && x <= 63 && y >= 0 && y <= 31)
        return 1;
    return 0;
}

extern unsigned char far PherMapBN[64][32];
extern unsigned char far PherMapBT[64][32];
extern unsigned char far PherMapRN[64][32];
extern unsigned char far PherMapRT[64][32];
extern unsigned char far PherMapA[64][32];

/* Experiment scent order differs from ELayerMode: alarm is last here. */
/*
 * Read the Experimental tool's selected surface scent byte, or return -1 outside the 64 by
 * 32 grid. The submenu scent order places alarm last, unlike ELayerMode.
 */
int far GetSM(int x, int y)
{
    int v;

    if (!IsValidSLoc(x, y))
        return -1;
    switch (ExpSubStates[EXP_TOOL_SCENT]) {
    case EXP_SCENT_BLACK_NEST:
        v = PherMapBN[x][y];
        break;
    case EXP_SCENT_BLACK_TRAIL:
        v = PherMapBT[x][y];
        break;
    case EXP_SCENT_RED_NEST:
        v = PherMapRN[x][y];
        break;
    case EXP_SCENT_RED_TRAIL:
        v = PherMapRT[x][y];
        break;
    case EXP_SCENT_ALARM:
        v = PherMapA[x][y];
        break;
    }
    return v;
}

/*
 * Write the Experimental tool's selected surface scent byte when coordinates are valid;
 * clamp above 255 only, leaving negative values to byte conversion.
 */
void far SetSM(int x, int y, int val)
{
    if (IsValidSLoc(x, y)) {
        if (val > 255)
            val = 255;
        switch (ExpSubStates[EXP_TOOL_SCENT]) {
        case EXP_SCENT_BLACK_NEST:
            PherMapBN[x][y] = val;
            break;
        case EXP_SCENT_BLACK_TRAIL:
            PherMapBT[x][y] = val;
            break;
        case EXP_SCENT_RED_NEST:
            PherMapRN[x][y] = val;
            break;
        case EXP_SCENT_RED_TRAIL:
            PherMapRT[x][y] = val;
            break;
        case EXP_SCENT_ALARM:
            PherMapA[x][y] = val;
            break;
        }
    }
}
