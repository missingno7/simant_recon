/*
 * Changes map and yard modes and moves the view to ants, queens or the spider. It also applies
 * ant count, food and patch transfer commands.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 015B; complete original translation unit.
 * Windows: SIMANT, from recorded function pairs in the Windows symbol inventory. Some pairs are
 * HIGH confidence, not confirmed.
 */

#include "game_ids.h"
#include "yard_ids.h"
#include "audio_ids.h"
#include "hardware_ids.h"
#include "pictures_ids.h"
#include "strings_ids.h"
#include "windows_ids.h"

extern int far ListIndexA;
extern int far fd_3D57_0798;
extern void far AddBlackAnts(int count);
extern void far AddRedAnts(int count);
extern void far FullCount(void);

/*
 * Add surface ants of the selected color in batches of 32 or up to the 1,000-entry limit,
 * then recount populations; ant creation draws occur in the callees.
 */
void far AddSomeAnts(int kind)
{
    int count;

    count = ListIndexA;
    if (count < 1000) {
        if (fd_3D57_0798 == 1) {
            if (kind == 1)
                AddBlackAnts(1000 - count);
            else
                AddRedAnts(1000 - count);
        } else if (kind == 1) {
            AddBlackAnts(0x20);
        } else {
            AddRedAnts(0x20);
        }
    }
    FullCount();
}

extern void far CompactListA(void);
extern unsigned char far AlistT[];
extern void far DeadAntHere(int x, int y, int type);
extern unsigned char far AlistY[];
extern unsigned char far AlistX[];
extern int far IsItYellow(int level, int x, int y);

/*
 * Remove up to 51 surface list entries of the selected color, protecting the yellow ant on
 * the red branch, then compact and recount.
 */
void far KillSomeAnts(int mode)
{
    int i;
    int n;
    int type;

    CompactListA();
    FullCount();
    n = 0;
    for (i = ListIndexA - 1; i >= 0; i--) {
        type = AlistT[i];
        if (mode == 1) {
            if (!(type & 0x80)) {
                DeadAntHere(AlistX[i], AlistY[i], 0);
                AlistT[i] = 0;
                if (++n > 50)
                    break;
            }
        } else {
            if (type & 0x80) {
                if (!IsItYellow(1, AlistX[i], AlistY[i])) {
                    DeadAntHere(AlistX[i], AlistY[i], 1);
                    AlistT[i] = 0;
                    if (++n > 50)
                        break;
                }
            }
        }
    }
    CompactListA();
    FullCount();
}

extern unsigned char far MapA[128][64];
extern int far IsItFood(int tile);
extern int far SRand16(void);
extern int far FoodA;

/*
 * Replace each surface food tile with one S SRand16 ground variant and reset the saved
 * surface food counter.
 */
void far SubtractFood(void)
{
    int row, column;

    for (row = 0; row < 0x80; row++)
        for (column = 0; column < 0x40; column++)
            if (IsItFood(MapA[row][column]) == 1)
                MapA[row][column] = SRand16();
    FoodA = 0;
}

extern int far CurEditMode;

/* Stored plane-derived value; direct DOS uses only set and serialize it. */
void far SetEditMode(int value)
{
    CurEditMode = value;
}

static int g_1960[5] = { OBJ_MAP_BLACK_NEST_SCENT, OBJ_MAP_BLACK_TRAIL_SCENT, OBJ_MAP_RED_NEST_SCENT, OBJ_MAP_RED_TRAIL_SCENT, OBJ_MAP_ALARM_SCENT };

extern int far MapMode;
extern int far YardMode;
void far SetYardMode(int newMode);
extern int far MapPlane;
void far SetMapPlane(int plane);
extern void far SetMapTitle(void);
extern void _fastcall win_MakeObjSelected(int obj);
extern void _fastcall win_MakeGroupUnselected(int win, int group);

/*
 * Select the saved map rendering mode; selecting the active scent again returns to
 * surface. Scent modes force the surface plane and update button/title state.
 */
void far SetMapModeAnt(int mode)
{
    if (MapMode == mode && mode >= MAP_MODE_BLACK_NEST_SCENT && mode <= MAP_MODE_ALARM_SCENT)
        mode = MAP_MODE_SURFACE;
    switch (mode) {
    case MAP_MODE_YARD:
        MapMode = mode;
        SetYardMode(YardMode);
        break;
    case MAP_MODE_BLACK_NEST_SCENT:
    case MAP_MODE_BLACK_TRAIL_SCENT:
    case MAP_MODE_RED_NEST_SCENT:
    case MAP_MODE_RED_TRAIL_SCENT:
    case MAP_MODE_ALARM_SCENT:
        if (MapPlane != MAP_PLANE_SURFACE)
            SetMapPlane(MAP_PLANE_SURFACE);
    case MAP_MODE_SURFACE:
    case MAP_MODE_BLACK_NEST:
    case MAP_MODE_RED_NEST:
        MapMode = mode;
        SetMapTitle();
        if (mode >= MAP_MODE_BLACK_NEST_SCENT && mode <= MAP_MODE_ALARM_SCENT)
            win_MakeObjSelected(g_1960[mode - MAP_MODE_BLACK_NEST_SCENT]);
        else
            win_MakeGroupUnselected(WIN_MAP, 2);
        break;
    }
}

static int g_1984[4] = { OBJ_YARD_YARD_HOUSE, OBJ_YARD_YARD_HOUSE, OBJ_YARD_STRATEGIC, OBJ_YARD_GRAPHIC };

extern int far OldMapPlane;
extern int far WinPrintf(char far *format, ...);
extern void _fastcall win_LockWin(int win);
extern void _fastcall win_MakeObjInvisible(int obj);
extern int near gfx_screen_width_pixels;
extern void _fastcall win_UnlockWin(int win);
extern void far win_YardClosed(void);
extern void _fastcall win_MakeObjVisible(int obj);
extern void _fastcall win_SetObjBitmap(int obj, int bitmap);
extern int _fastcall win_IsWinOpen(int win);
extern void far clip_Push(void);
extern void far clip_SetWin(int win);
extern void _fastcall win_DrawObjectNum(int objNum);
extern void far clip_Pop(void);
extern void far win_Swap(int from, int to);
extern void far DrawYard(void);

/*
 * Select the saved graphical/strategic/colony Yard view or restore the old map plane; swap
 * windows and redraw. Graphical redraws retain rain/swarm RNG and saved-state effects.
 */
void far SetYardMode(int newMode)
{
    if (newMode == YARD_VIEW_RESTORE_MAP) {
        SetMapPlane(OldMapPlane);
    } else {
        WinPrintf("\nYardmode=%d, newMode=%d", YardMode, newMode);
        if (newMode != YARD_VIEW_YARD && newMode != YARD_VIEW_HOUSE) {
            YardMode = newMode;
            win_LockWin(WIN_YARD);
            win_MakeObjInvisible(OBJ_YARD_BACKGROUND);
            if (gfx_screen_width_pixels != 0x140)
                win_MakeObjInvisible(OBJ_YARD_AUX_BITMAP);
            win_UnlockWin(WIN_YARD);
            win_YardClosed();
        } else {
            YardMode = newMode;
            win_LockWin(WIN_YARD);
            win_MakeObjVisible(OBJ_YARD_BACKGROUND);
            if (gfx_screen_width_pixels != 0x140)
                win_MakeObjVisible(OBJ_YARD_AUX_BITMAP);
            win_UnlockWin(WIN_YARD);
            win_YardClosed();
            win_SetObjBitmap(OBJ_YARD_BACKGROUND, newMode + PIC_YARD_MODE_BACKGROUND_BASE);
            if (win_IsWinOpen(WIN_YARD)) {
                clip_Push();
                clip_SetWin(WIN_YARD);
                win_DrawObjectNum(OBJ_YARD_BACKGROUND);
                if (gfx_screen_width_pixels != 0x140)
                    win_DrawObjectNum(OBJ_YARD_AUX_BITMAP);
                clip_Pop();
            }
        }
        if (!win_IsWinOpen(WIN_YARD) && win_IsWinOpen(WIN_MAP))
            win_Swap(WIN_MAP, WIN_YARD);
        clip_Push();
        clip_SetWin(WIN_YARD);
        /* Source-produced YardMode is 0..3; mode 4 bypasses this lookup. A direct
         * mode-5 control reads 5241h from following data as an object ID; malformed
         * save reachability is unproved.
         */
        win_MakeObjSelected(g_1984[YardMode]);
        clip_Pop();
        DrawYard();
    }
    SetMapTitle();
}

#include "point.h"
typedef struct Point Point;

extern int far EditRows;
extern int far EditColumns;
extern void far InvalEuMap(int left, int top, int right, int bottom);
extern int far hScrollMax;
extern void far CenterEdit(int x, int y);
extern void far UpdateEdit(void);
extern void far edit_post_update_noop(void);
extern Point far CurYardPnt;
extern Point far YMapPnt;
extern void far clip_Off(void);

/*
 * Store the logical plane, bound horizontal scrolling, center the Edit camera or select
 * the current yard patch, and synchronize view buttons. Edit updates can run presentation-
 * coupled logical effects.
 */
void far SetMapPlaneLocation(int plane, int x, int y)
{
    int win, obj;

    if (plane != MAP_PLANE_YARD)
        InvalEuMap(0, 0, EditColumns, EditRows);
    else
        OldMapPlane = MapPlane;
    MapPlane = plane;
    if (plane == MAP_PLANE_SURFACE)
        hScrollMax = 0x80 - EditColumns;
    else
        hScrollMax = 0x40 - EditColumns;
    if (MapPlane != MAP_PLANE_YARD) {
        CenterEdit(x, y);
        UpdateEdit();
        edit_post_update_noop();
    } else {
        YMapPnt = CurYardPnt;
    }
    SetMapModeAnt(MapPlane);
    win = obj = 0;
    switch (MapPlane) {
    case MAP_PLANE_YARD:
        obj = OBJ_MAP_YARD;
        break;
    case MAP_PLANE_SURFACE:
        win = 8;
        obj = OBJ_MAP_SURFACE;
        break;
    case MAP_PLANE_BLACK_NEST:
        win = 9;
        obj = OBJ_MAP_BLACK_NEST;
        break;
    case MAP_PLANE_RED_NEST:
        win = 10;
        obj = OBJ_MAP_RED_NEST;
        break;
    }
    if (win) {
        clip_SetWin(WIN_EDIT);
        win_MakeObjSelected(win);
        clip_Off();
    }
    if (obj) {
        clip_SetWin(WIN_MAP);
        win_MakeObjSelected(obj);
        win_MakeGroupUnselected(WIN_MAP, 2);
        clip_Off();
    }
}

extern int far map_background_redraw_phase;

/*
 * Center the current plane's camera or switch plane and center there; reset map redraw
 * phase when staying on the same non-yard plane.
 */
void far GotoMapPoint(int plane, int x, int y)
{
    if (MapPlane == plane && plane > MAP_PLANE_YARD) {
        CenterEdit(x, y);
        map_background_redraw_phase = 0;
    } else {
        SetMapPlaneLocation(plane, x, y);
    }
}

extern int far MapPlane2EditTab[];
extern Point far AMapPnt;
extern Point far BMapPnt;
extern Point far RMapPnt;

/*
 * Restore the selected plane's saved camera and edit mode, then update views. Entering
 * Yard stores OldMapPlane twice through SetMapPlaneLocation, leaving it zero.
 */
void far SetMapPlane(int plane)
{
    Point pt;

    if (plane != MAP_PLANE_YARD)
        InvalEuMap(0, 0, EditColumns, EditRows);
    else
        OldMapPlane = MapPlane;
    MapPlane = plane;
    if (plane == MAP_PLANE_SURFACE)
        hScrollMax = 0x80 - EditColumns;
    else
        hScrollMax = 0x40 - EditColumns;
    SetEditMode(MapPlane2EditTab[MapPlane]);
    switch (MapPlane) {
    case MAP_PLANE_YARD:
        pt = YMapPnt;
        break;
    case MAP_PLANE_SURFACE:
        pt = AMapPnt;
        break;
    case MAP_PLANE_BLACK_NEST:
        pt = BMapPnt;
        break;
    case MAP_PLANE_RED_NEST:
        pt = RMapPnt;
        break;
    }
    SetMapPlaneLocation(plane, pt.x, pt.y);
    if (MapPlane != MAP_PLANE_YARD)
        CenterEdit(pt.x, pt.y);
    SetMapModeAnt(MapPlane);
    UpdateEdit();
}

extern int far LessonTemp;
extern int far MePlane;
extern int far MeLocY;
extern int far MeLocX;

/*
 * Mark the tutorial observation and center Edit on the player, switching planes if needed.
 */
void far CenterAnt(void)
{
    LessonTemp = 1;
    if (MePlane != MapPlane)
        SetMapPlane(MePlane);
    CenterEdit(MeLocX, MeLocY);
}

extern int far CurGameType;
extern void far myBeginSound(int a, int b, int c);

/*
 * Mark the tutorial observation and focus the player's tile; reject this action in
 * Experimental mode.
 */
void far GotoMyAnt(void)
{
    LessonTemp = 1;
    if (CurGameType == GAME_TYPE_EXPERIMENT)
        myBeginSound(SND_REJECT, 0, 0x7e);
    else
        GotoMapPoint(MePlane, MeLocX, MeLocY);
}

extern int far SpidOn;
extern int far SpidY;
extern int far SpidX;

/*
 * Focus the surface camera on the live spider's fixed-point position, or sound rejection
 * when it is absent.
 */
void far GotoSpider(void)
{
    if (SpidOn == 0)
        myBeginSound(SND_REJECT, 0, 0x7e);
    else
        GotoMapPoint(MAP_PLANE_SURFACE, SpidX >> 4, SpidY >> 4);
}

extern Point far LastBlackEgg;

/*
 * Focus the black nest camera at the last black egg position.
 */
void far GotoBQueen(void)
{
    GotoMapPoint(MAP_PLANE_BLACK_NEST, LastBlackEgg.x, LastBlackEgg.y);
}

extern Point far LastRedEgg;

/*
 * Focus the red nest camera at the last red egg position.
 */
void far GotoRQueen(void)
{
    GotoMapPoint(MAP_PLANE_RED_NEST, LastRedEgg.x, LastRedEgg.y);
}

void far f_015B_0780(void)
{
}

void far f_015B_0788(void)
{
}

void far f_015B_0790(void)
{
}

extern int far ColonyTotalBlack;
extern int far BpopT;
extern void far PictStrnDialog(int a, int b, int c);
extern unsigned char far YMapPopB[][16];
extern int far MeType;
extern int far MeNestStarted;
extern void far myBeginSong(int id, int arg);
extern void far DrawMap(void);
extern int far JustXfered;
extern int far QueenStorageB;
extern int far QueenStorageR;
extern int far SwarmCntB;
extern int far SwarmCntR;
extern void far InvalQueenStorageDisp(void);
extern int far YMapSeeds[][12];
extern unsigned char far YMapPopR[][16];
extern void far RandWorld(unsigned seed, int blackSize, int redSize, int x, int y);
extern int far HealthR;

/*
 * Validate a Full Game colony transfer, select the patch, clear queen/swarm stocks and
 * regenerate its world from the saved patch seed/populations. RandWorld supplies the RNG
 * and simulation changes.
 */
void far XferPatch(void)
{
    int x, y;

    y = YMapPnt.y;
    x = YMapPnt.x;
    if (x == CurYardPnt.x && CurYardPnt.y == y)
        return;
    if (CurGameType != GAME_TYPE_FULL) {
        myBeginSound(SND_REJECT, 0, 0x7e);
        PictStrnDialog(PIC_NONE, STR_TRANSFER_FULL_GAME_ONLY, 1);
    } else if (ColonyTotalBlack <= 1 && BpopT <= 1) {
        myBeginSound(SND_REJECT, 0, 0x7e);
        PictStrnDialog(PIC_NONE, STR_TRANSFER_POPULATION_TOO_LOW, 1);
    } else if (YMapPopB[x][y] < 1 && (MeType != 0x40 || MeNestStarted != 0)) {
        myBeginSound(SND_REJECT, 0, 0x7e);
        PictStrnDialog(PIC_NONE, STR_NO_BLACK_COLONY, 1);
    } else {
        myBeginSong(SONG_PATCH_TRANSFER, 0x7e);
        CurYardPnt.x = x;
        CurYardPnt.y = y;
        DrawMap();
        JustXfered = 1;
        QueenStorageB = 0;
        QueenStorageR = 0;
        SwarmCntB = 0;
        SwarmCntR = 0;
        InvalQueenStorageDisp();
        MeNestStarted = 1;
        RandWorld(YMapSeeds[y][x], YMapPopB[x][y], YMapPopR[x][y], x, y);
        if (YMapPopR[x][y] == 0)
            HealthR = 0;
        if ((x << 4) + y > 0x24)
            PictStrnDialog(PIC_NONE, STR_TRANSFER_TO_YARD, 0);
        else
            PictStrnDialog(PIC_NONE, STR_TRANSFER_TO_HOUSE, 0);
    }
}

#include "rect.h"

#include "event.h"

extern void far * far * far WindPromptStrs;
extern void far EditMessage(char far *, long, int);
extern int far LayDownQueenMode;
extern int _fastcall win_GetEvent(struct Event far *);
extern void far GetMousePos(Point far *);
extern int _fastcall win_IsWinInFront(int);
extern Point far map_viewport_rect;
extern Point far yard_screen_origin;
extern void far InvertPatch(int, int);
extern int far BColoniesStarted;
extern int far ColonyUpdateFlag;
extern void far MakeDMap(int);
extern void far UpdateYard(void);
extern void far myDelay(long);

/*
 * Interactively spend stored black queens to seed yard colonies within three patches of
 * the current one; update selection, populations, started count and colony redraw flag.
 * Redraws can advance presentation-coupled RNG.
 */
void far PlaceQueenInYard(void)
{
    int x, y;
    int lastX, lastY;
    int patchX, patchY;
    int done;
    Point pt;
    struct Rect r;
    struct Event ev;

    patchX = -1;
    if (QueenStorageB < 1) {
        myBeginSound(SND_REJECT, 0, 0x7e);
        if (CurGameType != GAME_TYPE_FULL)
            EditMessage(WindPromptStrs[PROMPT_PLACE_QUEEN_FULL_ONLY], 180L, 1);
        else
            EditMessage(WindPromptStrs[PROMPT_NO_NEW_QUEENS], 180L, 1);
        return;
    }
    if (LayDownQueenMode == 1)
        LayDownQueenMode = 0;
    r.left = CurYardPnt.x - 3;
    r.right = CurYardPnt.x + 3;
    r.top = CurYardPnt.y - 3;
    r.bottom = CurYardPnt.y + 3;
    if (r.left < 0)
        r.left = 0;
    else if (r.left > 11)
        r.left = 11;
    if (r.right < 0)
        r.right = 0;
    else if (r.right > 11)
        r.right = 11;
    if (r.top < 0)
        r.top = 0;
    else if (r.top > 15)
        r.top = 15;
    if (r.bottom < 0)
        r.bottom = 0;
    else if (r.bottom > 15)
        r.bottom = 15;
    do {
        EditMessage(WindPromptStrs[PROMPT_PLACE_QUEEN], -2L, 1);
        lastY = lastX = -1;
        done = 0;
        while (!done) {
            if (win_GetEvent(&ev) && ev.code == OBJ_YARD_VIEWPORT) {
                pt = *(Point *)&ev.h;
                done = 1;
            } else {
                GetMousePos(&pt);
            }
            if (!win_IsWinInFront(WIN_YARD))
                goto out;
            y = pt.y - map_viewport_rect.y;
            x = pt.x - map_viewport_rect.x;
            if (gfx_screen_width_pixels == 0x140) {
                x = (x + 2) * 2;
                y = (y - 8) * 2;
            }
            y = (y - yard_screen_origin.y) / 10;
            x = (y * 10 - yard_screen_origin.x + x) / 28;
            WinPrintf("\nYARD AREA @ %d, %d  : %d, %d", x, y, 12, 16);
            if (lastX != x || lastY != y) {
                lastX = x;
                lastY = y;
                if (patchX != -1) {
                    InvertPatch(patchX, patchY);
                    patchX = -1;
                }
                if (r.left <= x && r.right >= x && y >= r.top && y <= r.bottom) {
                    if (CurYardPnt.x != x || CurYardPnt.y != y) {
                        InvertPatch(x, y);
                        patchX = x;
                        patchY = y;
                    }
                    YMapPnt.x = x;
                    YMapPnt.y = y;
                }
            }
        }
        if (patchX != -1) {
            InvertPatch(patchX, patchY);
            patchX = -1;
        }
        if (r.left <= x && r.right >= x && y >= r.top && y <= r.bottom) {
            myBeginSong(SONG_RETURN_TO_ANT, 0x7e);
            QueenStorageB--;
            YMapPopB[x][y]++;
            BColoniesStarted++;
            MakeDMap(ColonyUpdateFlag = 1);
            DrawMap();
            EditMessage(WindPromptStrs[PROMPT_COLONY_STARTED], 120L, 1);
            if (QueenStorageB <= 0)
                return;
            UpdateYard();
        } else {
            EditMessage(WindPromptStrs[PROMPT_OUT_OF_BOUNDS], 120L, 1);
            myBeginSound(SND_REJECT, 0, 0x7e);
            if (*(char far *)BIOS_KEYBOARD_FLAGS_FARPTR & 3)
                myDelay(30L);
        }
    } while (*(char far *)BIOS_KEYBOARD_FLAGS_FARPTR & 3);
    return;
out:
    EditMessage(0L, -2L, 1);
}

extern int far RRand(int limit);
extern void far AddFood(int count, int sound);
extern void far myBeginSoundReverse(int a, int b, int c);
extern void far snd_cheat_request_noop(int a);
extern void far MakeNewHoleR(int x);
extern void far MakeNewHoleB(int x);
extern int far AlwaysHealthy;
extern int far HealthB;
extern int far Invincible;
extern int far RevSpider;
extern int far MeSMode;

/*
 * Take one R RRand(15) choice and apply its ant, food, hole, health, cheat or spider-mode
 * effect. Selected generators and redraws may consume additional random values.
 */
void far MysteryButton(void)
{
    int i;

    switch (RRand(15)) {
    case 0:
    case 1:
        AddSomeAnts(0);
        AddSomeAnts(0);
        break;
    case 2:
        AddSomeAnts(1);
        AddSomeAnts(1);
        break;
    case 3:
        KillSomeAnts(0);
        KillSomeAnts(0);
        break;
    case 4:
        KillSomeAnts(1);
        KillSomeAnts(1);
        break;
    case 5:
        AddFood(0x96, 1);
        break;
    case 6:
        myBeginSoundReverse(0x20, 0, 0x7e);
        SubtractFood();
        break;
    case 7:
        snd_cheat_request_noop(0);
        break;
    case 8:
        for (i = 0; i < 0x20; i++)
            MakeNewHoleR(i * 2);
        break;
    case 9:
        for (i = 0; i < 0x20; i++)
            MakeNewHoleB(i * 2);
        break;
    case 10:
        AlwaysHealthy = 0;
        HealthB = 0;
        HealthR = 0;
        break;
    case 11:
        if (Invincible = !Invincible)
            myBeginSound(SND_ACCEPT, 0, 0x7e);
        else
            myBeginSound(SND_REJECT, 0, 0x7e);
        break;
    case 12:
        RevSpider = !RevSpider;
        break;
    case 13:
        PictStrnDialog(PIC_NONE, STR_GLEN_CAMPBELL_RIDDLE, 0);
        snd_cheat_request_noop(1);
        PictStrnDialog(PIC_NONE, STR_ELVIS_MINUS_TWO, 0);
        break;
    case 14:
        MeSMode = 8;
        myBeginSound(SND_ACCEPT, 0x2b77, 0x7e);
        break;
    }
}
