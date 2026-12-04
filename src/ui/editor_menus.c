/*
 * Handles scent, editing, ant and magnification menus. These menus select tools and change
 * yellow ant health or black colony warning settings.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: overlay section 5 (S05); segment 35F5; complete original translation unit.
 * Windows: ANTEDIT, from recorded function pairs in the Windows symbol inventory. Some pairs are
 * HIGH confidence, not confirmed.
 * Build profile: msc600ax; /AL /Os /Og /Oe.
 */


#include "game_ids.h"
#include "yard_ids.h"
#include "audio_ids.h"
#include "hardware_ids.h"
#include "pictures_ids.h"
#include "windows_ids.h"

#include "rect.h"

#include "pt.h"

#include "event.h"

extern int far ELayerMode;
extern int far win_DoProxMenu(int, int, ...);
extern void far clip_SetWin(int win);
extern void _fastcall win_SetObjSelectedState(int obj, int state);
extern void far ForceUpdateEdit(void);

/*
 * Select the saved Edit scent layer and force regeneration, including any redraw-admitted
 * balloon or spider updates.
 */
void far EditScentMenu(void)
{
    int r;

    r = win_DoProxMenu(WIN_SCENT_MENU, ELayerMode + 1);
    if (r == PROX_MENU_CANCEL)
        return;
    ELayerMode = r - 1;
    clip_SetWin(WIN_EDIT);
    win_SetObjSelectedState(0x10, ELayerMode != EDIT_SCENT_NONE);
    ForceUpdateEdit();
}

static int toolMenus[8] = { -1, WIN_WALL_TOOL_MENU, WIN_DIG_TOOL_MENU, WIN_ANT_TOOL_MENU, WIN_FOOD_TOOL_MENU, WIN_SCENT_TOOL_MENU, WIN_KILL_TOOL_MENU, -1 };

extern void _fastcall win_GetObjRect(int obj, struct Rect far *rect);
extern int far CurGameType;
extern int far CurExpTool;
void far SetExpTool(int tool);
extern int far MeDir;
extern int far MeType;
extern int far MeLocY;
extern int far MeLocX;
extern int far MePlane;
extern void far ClearMyLife(int plane, int x, int y, int type, int dir);
extern int far MeMode;
extern void far InitSpider(void);
extern void far SetEditWinTitle(void);
extern void far myBeginSound(int, int, int);
extern int far DoExpMenu(int x, int y);
extern int far WinPrintf(char far * fmt, ...);
extern void far InitYelloAnt(void);
extern int far MapPlane;
extern void far SetMyLife(int, int, int, int, int, int);
extern void far myBeginSong(int id, int arg);
extern void far clip_Push(void);
extern void _fastcall win_DrawBitMapAtObjNum(int obj, int id);
extern void far clip_Pop(void);
extern int _fastcall win_IsWinOpen(int win);

/*
 * Switch between ant play and Experimental tools, removing or restoring the player's Life
 * footprint and initializing the spider or yellow ant on the corresponding transition.
 */
void far EditToolsMenu(void)
{
    struct Rect r;
    int item;

    win_GetObjRect(7, &r);
    switch (CurGameType) {
    case GAME_TYPE_QUICK:
        if (win_DoProxMenu(WIN_QUICK_GAME_TOOLS_MENU, -1, r.right + 2, r.top) < 0)
            break;
        SetExpTool(CurExpTool);
        CurGameType = GAME_TYPE_EXPERIMENT;
        ClearMyLife(MePlane, MeLocX, MeLocY, MeType, MeDir);
        MeMode = 2;
        InitSpider();
        SetEditWinTitle(0, 0);
        myBeginSound(SND_ACCEPT, 0, 0x7e);
        break;
    case GAME_TYPE_FULL:
        win_DoProxMenu(WIN_FULL_GAME_TOOLS_MENU, -1, r.right + 2, r.top);
        break;
    case GAME_TYPE_EXPERIMENT:
        WinPrintf("\nITEM=%x, startTool=%x", item = DoExpMenu(r.right + 2, r.top), 7);
        if (item == PROX_MENU_CANCEL)
            break;
        if (item == EXP_TOOL_RETURN_TO_ANT) {
            CurGameType = GAME_TYPE_QUICK;
            InitYelloAnt();
            if (MapPlane == MAP_PLANE_SURFACE)
                SetMyLife(MePlane, MeLocX, MeLocY, MeType, MeDir, 0xff);
            SetEditWinTitle(0, 0);
            myBeginSong(SONG_RETURN_TO_ANT, 0x7e);
        }
        SetExpTool(item);
        clip_Push();
        clip_SetWin(WIN_EDIT);
        win_DrawBitMapAtObjNum(7, CurExpTool + PIC_EXPERIMENT_TOOL_ICON_BASE);
        clip_Pop();
        if (win_IsWinOpen(WIN_MAP)) {
            clip_Push();
            clip_SetWin(WIN_MAP);
            win_DrawBitMapAtObjNum(OBJ_MAP_TOOLS, CurExpTool + PIC_EXPERIMENT_TOOL_ICON_BASE);
            clip_Pop();
        }
        break;
    }
}

extern unsigned char far LifeA[128][64];
extern unsigned char far LifeB[64][64];
extern unsigned char far LifeR[64][64];
extern int far MapPnt[2];
extern int far tileWidth;
extern int far editTileRect[2];
extern int far tileHeight;
extern void _fastcall win_GetObjSize(int obj, struct Pt far *size);
extern int near gfx_screen_width_pixels;
extern int near gfx_screen_height_pixels;
extern void far win_Open(int, ...);
extern char far * far * far EggStr;
extern char far * far * far CasteStr;
extern void far font_SetFont(int font);
extern void far win_PrintfAtObj(int obj, char far *format, ...);
extern int far FindInAList(int x, int y);
extern unsigned char far AlistM[];
extern int far FindInBList(int x, int y, int t);
extern unsigned char far BlistM[];
extern int far FindInRList(int x, int y, int t);
extern unsigned char far RlistM[];
extern char far * far * far ModeStr;
/* AntMenu's externs are declared here, and SetMyLife/myBeginSound use unnamed
   parameters: the declaration layout reproduces the original's symbol-table state
   (register choices in MagnifyMenu and AntMenu depend on it). */
extern int far MeNestStarted;
extern int far edit_view_columns_tiles;
extern int far edit_view_rows_tiles;
extern void far YellowCommand(int cmd);
extern char far * far * far LoadStr;
extern void far ButtonHeldInit(void);
extern int far ButtonHeld(void);
extern void far ButtonHeldEnd(void);
extern void _fastcall win_Close(int win);

/*
 * Inspect a tile's Life caste and list activity while the button is held; return its Life
 * byte, or -1 for an empty tile.
 */
int far MagnifyMenu(int x, int y, int plane)
{
    int k;
    int caste;
    int t;
    char far *name;
    struct Pt size;
    int wx;
    int wy;
    int i;

    if (plane <= 1)
        t = LifeA[x][y];
    else if (plane == 2)
        t = LifeB[x][y];
    else
        t = LifeR[x][y];
    if (t == 0)
        return -1;
    wx = (x - MapPnt[0] + 1) * tileWidth + editTileRect[0];
    wy = (y - MapPnt[1] - 1) * tileHeight + editTileRect[1];
    win_GetObjSize(WIN_MAGNIFY, &size);
    if (size.x + wx > gfx_screen_width_pixels)
        wx -= tileWidth + size.x;
    if (size.y + wy > gfx_screen_height_pixels)
        wy = gfx_screen_height_pixels - size.y;
    win_Open(WIN_MAGNIFY, wx, wy);
    caste = (t & 0x78) >> 3;
    if (caste == 0)
        name = EggStr[t & 7];
    else
        name = CasteStr[caste];
    font_SetFont(2);
    win_PrintfAtObj(OBJ_MAGNIFY_CASTE, name);
    switch (plane) {
    case 1:
        if ((i = FindInAList(x, y)) >= 0)
            k = AlistM[i];
        else
            k = 0;
        break;
    case 2:
        if ((i = FindInBList(x, y, LifeB[x][y])) >= 0)
            k = BlistM[i];
        else
            k = 0;
        break;
    case 3:
        if ((i = FindInRList(x, y, LifeR[x][y])) >= 0)
            k = RlistM[i];
        else
            k = 0;
        break;
    }
    win_PrintfAtObj(OBJ_MAGNIFY_ACTIVITY, ModeStr[k]);
    win_PrintfAtObj(OBJ_MAGNIFY_LOAD, LoadStr[caste]);
    font_SetFont(0);
    ButtonHeldInit();
    while (win_IsWinOpen(WIN_MAGNIFY) && ButtonHeld())
        ;
    ButtonHeldEnd();
    win_Close(WIN_MAGNIFY);
    WinPrintf("tileNum=%d", t);
    return t;
}


/*
 * Choose commands for the controlled ant, unestablished queen or spider; keyboard
 * modifiers expose larger recruitment and laser commands.
 */
int far AntMenu(struct Event far *ev)
{
    static char antCmds[4] = { YELLOW_CMD_QUEEN_DROP_OR_LIFT, YELLOW_CMD_QUEEN_BECOME_WORKER, YELLOW_CMD_HELP, YELLOW_CMD_HELP };
    static char nestCmds[6] = { YELLOW_CMD_RECRUIT_FIVE, YELLOW_CMD_RECRUIT_TEN, YELLOW_CMD_RELEASE, YELLOW_CMD_RELEASE_ALL, YELLOW_CMD_EXCHANGE_BODY, YELLOW_CMD_HELP };
    static char spiderCmds[4] = { YELLOW_CMD_SPIDER_TARGET, YELLOW_CMD_SPIDER_HUNT, YELLOW_CMD_EXCHANGE_BODY, YELLOW_CMD_HELP };
    int n;
    int r;
    int cmd;
    int x, y;

    n = 5;
    if (MeType == 0x40 && MeNestStarted == 0)
        n = 2;
    /* Dead menu-placement test (x, y unused).  MSC eliminates the arithmetic but keeps
       the ES segment loads, the first compare of the || and the n = 5/2 setup; only
       those survive in the original, so the exact expressions are a hypothesis. */
    x = MapPnt[0] + edit_view_columns_tiles;
    if (x < MeLocX)
        x = MeLocX;
    if (MapPnt[1] + 2 > MeLocY || MeLocY - edit_view_rows_tiles < n)
        y = x;
    WinPrintf("ANTMENU");
    if (MeMode == 0) {
        if (MeType == 0x40 && MeNestStarted == 0)
            r = win_DoProxMenu(WIN_UNNESTED_QUEEN_MENU, -1, ev->h, ev->v);
        else
            r = win_DoProxMenu(WIN_ANT_COMMAND_MENU, -1, ev->h, ev->v);
    } else if (MeMode == 1)
        r = win_DoProxMenu(WIN_SPIDER_COMMAND_MENU, -1, ev->h, ev->v);
    else
        r = -1;
    if (r >= 0) {
        cmd = r;
        if (MeMode == 1) {
            cmd = spiderCmds[cmd];
            if (cmd == YELLOW_CMD_SPIDER_HUNT && (*(char far *)BIOS_KEYBOARD_FLAGS_FARPTR & 8))
                cmd = YELLOW_CMD_SPIDER_LASER;
        } else if (MeType == 0x40 && MeNestStarted == 0)
            cmd = antCmds[cmd];
        else {
            cmd = nestCmds[cmd];
            if (cmd == YELLOW_CMD_RECRUIT_TEN && (*(char far *)BIOS_KEYBOARD_FLAGS_FARPTR & 3))
                cmd = YELLOW_CMD_RECRUIT_THOUSAND;
        }
        YellowCommand(cmd);
    }
    return r;
}

/*
 * Store the selected Experimental tool for subsequent clicks and drags.
 */
void far SetExpTool(int tool)
{
    CurExpTool = tool;
}

extern int far BlkWarnHealth;
extern void far UpdateEdit(void);

/*
 * Convert the warning-bar click height to the saved black-colony health threshold, then
 * update Edit.
 */
void far DoWarnSetB(struct Event far *ev)
{
    struct Rect r;

    win_GetObjRect(0x12, &r);
    BlkWarnHealth = (r.bottom - ev->v) * 100 / (r.bottom - r.top);
    UpdateEdit();
}

extern int far MeWarnHealth;

/*
 * Convert the warning-bar click height to the saved player health threshold, then update
 * Edit.
 */
void far DoHealthSetY(struct Event far *ev)
{
    struct Rect r;

    win_GetObjRect(0x11, &r);
    MeWarnHealth = (r.bottom - ev->v) * 100 / (r.bottom - r.top);
    UpdateEdit();
}

extern int _fastcall win_IsWinInFront(int win);
extern void far OpenMapYard(void);
extern void far OpenEditWindow(void);

/*
 * Bring forward Map/Yard when Edit is in front, otherwise open Edit.
 */
void far DoTab(void)
{
    if (win_IsWinInFront(WIN_EDIT))
        OpenMapYard();
    else
        OpenEditWindow();
}
