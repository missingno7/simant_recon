/*
 * Handles the map tools menu and the small map window. It creates the map image table, draws the
 * view and maintains its cursor.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: overlay section 4 (S04); segment 35F5; complete original translation unit.
 * Windows: ANTEDIT, from recorded function pairs in the Windows symbol inventory. Some pairs are
 * HIGH confidence, not confirmed.
 */

#include "game_ids.h"
#include "yard_ids.h"
#include "audio_ids.h"
#include "flags_ids.h"
#include "pictures_ids.h"
#include "windows_ids.h"

#include "rect.h"

#include "pt.h"

#include "event.h"

static int miniCursorOn = 0;
static int subMenus[8] = { -1, WIN_WALL_TOOL_MENU, WIN_DIG_TOOL_MENU, WIN_ANT_TOOL_MENU, WIN_FOOD_TOOL_MENU, WIN_SCENT_TOOL_MENU, WIN_KILL_TOOL_MENU, -1 };


extern void _fastcall win_GetObjRect(int obj, struct Rect far *rect);
extern int far CurGameType;
extern void _fastcall win_GetObjSize(int obj, struct Pt far *size);
extern int far win_DoProxMenu(int, int, ...);
extern void far SetExpTool(int tool);
extern int far CurExpTool;
extern int far MeDir;
extern int far MeType;
extern int far MeLocY;
extern int far MeLocX;
extern int far MePlane;
extern void far ClearMyLife(int plane, int x, int y, int type, int dir);
extern int far MeMode;
extern void far InitSpider(void);
extern void far SetEditWinTitle(void);
extern void far myBeginSound(int sound, int a, int b);
extern int far DoExpMenu(int x, int y);
extern void far InitYelloAnt(void);
extern int far MapPlane;
extern void far SetMyLife(int plane, int x, int y, int type, int dir, int code);
extern void far myBeginSong(int id, int arg);
extern int _fastcall win_IsWinOpen(int win);
extern void far clip_Push(void);
extern void far clip_SetWin(int win);
extern void _fastcall win_SetColorFromObjNum(int obj);
extern void _fastcall win_DrawBitMapAtObjNum(int obj, int id);
extern void far clip_Pop(void);
extern struct Rect far map_viewport_rect;
extern int far PointInRect(struct Pt far *pt, struct Rect far *r);
extern int far WinPrintf(char far * fmt, ...);
extern int far mapYsize;
extern int far mapXsize;
extern int far MapPnt[2];
extern int far tileWidth;
extern int far editTileRect[2];
extern int far tileHeight;
extern void far processEdit(struct Event far *ev);
extern int far multiplier;
extern void far EraseMapCursor(void);
extern void far CenterEdit(int x, int y);
extern void far UpdateEdit(void);
extern void far DrawMapCursor(void);
extern void far GetMousePos(struct Pt far *pt);
extern int far myButton(void);
extern void far OpenEditWindow(void);
extern char near gfx_display_mode;
extern void far gfx_planar_map64_pack8(char far *src, char far *dst);
extern void far gfx_planar_map128_pack8(char far *src, char far *dst);
extern void far Windows_MakeTable1x1(char far *src, char far *dst, int mult);
extern void far WindowsMono_MakeTable2x2b(char far *src, char far *dst, int y);
extern void far WindowsMono_MakeTable2x2a(char far *src, char far *dst, int y);
extern struct Rect far miniMapRect;
extern int far minimap_side_margin_pixels;
extern int far mapMem;
extern char far * far * far mem_Alloc(long size, int flag, char far * name);
extern char far * far map_scanline_image_handle;
extern char far * far map_generated_image_handle;
extern void far map_generate_surface_colours(void);
extern void far map_generate_nest_colours(void);
extern int near minimap_x_scale;
extern int far MapMode;
extern void far map_expand_scent_colours(unsigned char far *map);
extern unsigned char far PherMapBN[];
extern unsigned char far PherMapBT[];
extern unsigned char far PherMapRN[];
extern unsigned char far PherMapRT[];
extern unsigned char far PherMapA[];
extern int far ConvColor(int color);
extern void (far * near gfx_fill_rect_hook)(int left, int top, int right, int bottom, int color);
extern char far * far mem_Lock(char far * far * handle);
extern int near minimap_y_scale;
extern void (far * near gfx_put_picture_hook)(int x, int y, char far *line, int width, int height);
extern char far * far * far mem_Unlock(char far * far * handle);
extern void far mem_Free(char far * far * handle);
extern void far win_Open(int, ...);
extern void _fastcall win_Close(int win);
extern void far OpenMapYard(void);
extern int _fastcall win_GetEvent(struct Event far *);
extern void far win_FlushEvents(void);
extern struct Rect far miniMapCursorRect;
extern int far edit_view_rows_tiles;
extern int far edit_view_columns_tiles;
extern void far GRectInvOutline(struct Rect far *r, int width);

void far MapToolsMenu(void);
void far MapAreaEvent(struct Event far *);
void far Mini_MakeTable(char far *, char far *, int);
void far Mini_DrawMapI(void);
void far OpenMiniMapWin(void);
void far DrawMiniMapCursor(void);
void far EraseMiniMapCursor(void);

/*
 * Select Experimental tools or switch Quick/Experimental play in place, updating player
 * Life, mode, spider state and tool icons in both views.
 */
void far MapToolsMenu(void)
{
    struct Rect r;
    struct Pt size;
    int item;

    win_GetObjRect(OBJ_MAP_TOOLS, &r);
    switch (CurGameType) {
    case GAME_TYPE_QUICK:
        win_GetObjSize(WIN_QUICK_GAME_TOOLS_MENU, &size);
        if (win_DoProxMenu(WIN_QUICK_GAME_TOOLS_MENU, -1, (r.right - size.x + r.left) / 2, r.top - size.y - 4) < 0)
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
        win_GetObjSize(WIN_FULL_GAME_TOOLS_MENU, &size);
        win_DoProxMenu(WIN_FULL_GAME_TOOLS_MENU, -1, (r.right - size.x + r.left) / 2, r.top - size.y - 4);
        break;
    case GAME_TYPE_EXPERIMENT:
        win_GetObjSize(WIN_EXPERIMENT_TOOLS_MENU, &size);
        item = DoExpMenu((r.right - size.x + r.left) / 2, r.top - size.y - 4);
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
        if (win_IsWinOpen(WIN_MAP)) {
            clip_Push();
            clip_SetWin(WIN_MAP);
            win_SetColorFromObjNum(OBJ_MAP_TOOLS);
            win_DrawBitMapAtObjNum(OBJ_MAP_TOOLS, CurExpTool + PIC_EXPERIMENT_TOOL_ICON_BASE);
            clip_Pop();
        }
        if (win_IsWinOpen(WIN_EDIT)) {
            clip_Push();
            clip_SetWin(WIN_EDIT);
            win_SetColorFromObjNum(7);
            win_DrawBitMapAtObjNum(7, CurExpTool + PIC_EXPERIMENT_TOOL_ICON_BASE);
            clip_Pop();
        }
        break;
    }
}


/*
 * Convert Map pixels to tile/click commands or drag the Edit camera, persisting its origin
 * and admitting Edit redraw effects; double click opens Edit.
 */
void far MapAreaEvent(struct Event far *ev)
{
    struct Pt last;
    int x;
    int y;

    if (!PointInRect((struct Pt far *)&ev->h, &map_viewport_rect))
        return;
    last.x = (int)0x8000;
    WinPrintf("ePtr->mouse_flags=%x, MRPRESSED=%x", ev->modifiers, 0x800);
    if (ev->modifiers & 0x4800) {
        y = (ev->v - map_viewport_rect.top) / mapYsize;
        ev->h = ((ev->h - map_viewport_rect.left) / mapXsize - MapPnt[0]) * tileWidth + editTileRect[0];
        ev->v = (y - MapPnt[1]) * tileHeight + editTileRect[1];
        if (ev->modifiers & 0x4000)
            ev->modifiers = 0x2000;
        else
            ev->modifiers = 0x200;
        processEdit(ev);
        return;
    }
    do {
        if (last.x != ev->h || last.y != ev->v) {
            last = *(struct Pt far *)&ev->h;
            x = (ev->h - map_viewport_rect.left) / mapXsize;
            if (multiplier == 0x40)
                x -= 0x20;
            y = (ev->v - map_viewport_rect.top) / mapYsize;
            if (x >= 0 && x < multiplier) {
                EraseMapCursor();
                CenterEdit(x, y);
                UpdateEdit();
                DrawMapCursor();
            }
        }
        if (ev->modifiers & EVENT_MOD_DOUBLE_CLICK_MASK) {
            OpenEditWindow();
            return;
        }
        GetMousePos((struct Pt far *)&ev->h);
    } while (myButton());
}


/*
 * Convert one generated map row to the selected display's minimap bitmap packing, using
 * multiplier for surface/nest width.
 */
void far Mini_MakeTable(char far *src, char far *dst, int y)
{
    switch (gfx_display_mode) {
    case 0:
    case 4:
    case 8:
        if (multiplier == 0x40)
            gfx_planar_map64_pack8(src, dst);
        else
            gfx_planar_map128_pack8(src, dst);
        break;
    case 2:
        Windows_MakeTable1x1(src, dst, multiplier);
        break;
    case 3:
    case 5:
    case 7:
        if (multiplier == 0x40)
            WindowsMono_MakeTable2x2b(src, dst, y);
        else
            WindowsMono_MakeTable2x2a(src, dst, y);
        break;
    }
}


/*
 * Generate and paint 64 minimap rows from Life/terrain or selected scent, using shared map
 * buffers and allocating temporary ones when mapMem is zero.
 */
void far Mini_DrawMapI(void)
{
    char far *table;
    char far *line;
    int i;
    int y;
    int n;

    win_GetObjRect(OBJ_MINIMAP_VIEWPORT, &miniMapRect);
    multiplier = 0x80;
    minimap_side_margin_pixels = 0;
    if (mapMem == 0) {
        map_scanline_image_handle = mem_Alloc(0x400L, 1, "Map window image");
        map_generated_image_handle = mem_Alloc(0x2000L, 1, "Generated map window");
    }
    if (MapPlane < MAP_PLANE_BLACK_NEST)
        map_generate_surface_colours();
    if (MapPlane > MAP_PLANE_SURFACE && MapPlane < 4) {
        map_generate_nest_colours();
        multiplier = 0x40;
        minimap_side_margin_pixels = minimap_x_scale << 5;
    }
    switch (MapMode) {
    case MAP_MODE_BLACK_NEST_SCENT:
        map_expand_scent_colours(PherMapBN);
        break;
    case MAP_MODE_BLACK_TRAIL_SCENT:
        map_expand_scent_colours(PherMapBT);
        break;
    case MAP_MODE_RED_NEST_SCENT:
        map_expand_scent_colours(PherMapRN);
        break;
    case MAP_MODE_RED_TRAIL_SCENT:
        map_expand_scent_colours(PherMapRT);
        break;
    case MAP_MODE_ALARM_SCENT:
        map_expand_scent_colours(PherMapA);
        break;
    }
    (*gfx_fill_rect_hook)(miniMapRect.left, miniMapRect.top, miniMapRect.left + minimap_side_margin_pixels,
              miniMapRect.bottom, ConvColor(15));
    (*gfx_fill_rect_hook)(miniMapRect.right - minimap_side_margin_pixels - 1, miniMapRect.top, miniMapRect.right,
              miniMapRect.bottom, ConvColor(15));
    table = mem_Lock(map_generated_image_handle);
    line = mem_Lock(map_scanline_image_handle);
    n = 64;
    y = miniMapRect.top;
    for (i = 0; i < n; i++, y += minimap_y_scale) {
        Mini_MakeTable(table + multiplier * i, line, y);
        (*gfx_put_picture_hook)(miniMapRect.left + minimap_side_margin_pixels, y, line, multiplier * minimap_x_scale, minimap_y_scale);
    }
    mem_Unlock(map_scanline_image_handle);
    mem_Unlock(map_generated_image_handle);
    if (mapMem == 0) {
        mem_Free(map_scanline_image_handle);
        mem_Free(map_generated_image_handle);
    }
}


/*
 * Open the scaled minimap and track camera dragging until closure; convert pixels to
 * tiles, update saved Edit origin and run ordinary Edit redraw effects.
 */
void far OpenMiniMapWin(void)
{
    struct Pt pt;
    struct Event ev;
    int x;
    int y;

    if (gfx_display_mode & 1)
        minimap_x_scale = minimap_y_scale = 2;
    else
        minimap_x_scale = minimap_y_scale = 1;
    win_Open(WIN_MINIMAP);
    Mini_DrawMapI();
    DrawMiniMapCursor();
    if (myButton()) {
        while (myButton())
            ;
        GetMousePos(&pt);
        if (PointInRect(&pt, &miniMapRect)) {
            win_Close(WIN_MINIMAP);
            OpenMapYard();
            return;
        }
    }
    while (win_IsWinOpen(WIN_MINIMAP)) {
        if (!win_GetEvent(&ev) || !win_IsWinOpen(WIN_MINIMAP) ||
            !PointInRect((struct Pt far *)&ev.h, &miniMapRect))
            continue;
        pt.x = (int)0x8000;
        do {
            if (pt.x != ev.h || pt.y != ev.v) {
                pt = *(struct Pt far *)&ev.h;
                x = (ev.h - miniMapRect.left) / minimap_x_scale;
                if (multiplier == 0x40)
                    x -= 0x20;
                y = (ev.v - miniMapRect.top) / minimap_y_scale;
                if (x >= 0 && x < multiplier) {
                    EraseMiniMapCursor();
                    EraseMapCursor();
                    CenterEdit(x, y);
                    UpdateEdit();
                    DrawMapCursor();
                    DrawMiniMapCursor();
                }
            }
            GetMousePos((struct Pt far *)&ev.h);
        } while (myButton());
    }
    win_FlushEvents();
}


/*
 * Compute and invert the Edit viewport outline in minimap pixels, retaining its rectangle
 * and visible flag.
 */
void far DrawMiniMapCursor(void)
{
    miniMapCursorRect.left = MapPnt[0] * minimap_x_scale + miniMapRect.left + minimap_side_margin_pixels;
    miniMapCursorRect.top = MapPnt[1] * minimap_y_scale + miniMapRect.top;
    miniMapCursorRect.bottom = miniMapCursorRect.top + edit_view_rows_tiles * minimap_y_scale;
    miniMapCursorRect.right = miniMapCursorRect.left + edit_view_columns_tiles * minimap_x_scale;
    GRectInvOutline(&miniMapCursorRect, 1);
    miniCursorOn = 1;
}

/*
 * Invert the retained minimap viewport outline again and clear its visible flag; callers
 * must ensure it was drawn.
 */
void far EraseMiniMapCursor(void)
{
    GRectInvOutline(&miniMapCursorRect, 1);
    miniCursorOn = 0;
}

/* Shows the minimap cursor if it is hidden and hides it if it is shown. No caller is
 * recorded in the DOS code (a menu or key handler may reach it through a table). */
void far ToggleMiniMapCursor(void)
{
    if (miniCursorOn)
        EraseMiniMapCursor();
    else
        DrawMiniMapCursor();
}
