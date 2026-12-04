/*
 * Handles map window events, view setup and map image generation. It draws map data and keeps
 * the view cursor aligned with the selected location.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: overlay section 12 (S12); segment 384C; partial original translation unit.
 * Windows: ANTEDIT, from recorded function pairs in the Windows symbol inventory. Some pairs are
 * HIGH confidence, not confirmed.
 * Functions not yet exact: DrawMapCursor.
 */

#include "game_ids.h"
#include "yard_ids.h"
#include "audio_ids.h"
#include "hardware_ids.h"
#include "pictures_ids.h"
#include "windows_ids.h"

#include <string.h>

#include "event.h"

#include "rect.h"

static int g_298E = 0;
/* Map redraw carry flag, initially zero. map_render_immediate clears it
 * before drawing; DrawMapFoot can set it to 1 after invalidating the cached
 * image. At the end it becomes the next map_yard_redraw_pending value.
 */
int newMapForce = 0;
static int g_2992 = -1;
static int g_2994 = 0;
/* Minimap buffer-retention selector, initially zero. Mini_DrawMapI
 * allocates and frees its two temporary image handles when zero; nonzero
 * uses the existing handles. No subsequent DOS writer is established.
 */
int mapMem = 0;
static int g_2998 = -1;
/* Borrowed map/yard message string pointer stored in a DOS long, zero
 * when absent. EditMessage/yard_update_message install it; map rendering
 * clears it after map_message_deadline and redraws the affected top rows.
 */
long mapMessage = 0;
/*
 * Map/yard message expiry in TickCount units; LONG_MAX means indefinite.
 */
long map_message_deadline = 0;
/*
 * Forces map and yard refresh after message or view changes.
 */
int map_yard_redraw_pending = 0;
static int g_29A4 = 0;

/*
 * Empty DOS map shutdown entry; the retained generated-buffer allocation is not released
 * here.
 */
void far DeinitMapFunctions(void)
{
}

extern long far RallocMemoryFree(void);
extern long far RallocMemorySoft(void);
extern int far WinPrintf(char far * format, ...);
extern char far * far * far mem_Alloc(long size, int kind, char far *name);
extern char far * far * far map_generated_buffer_handle;
extern char near gfx_display_mode;
extern int far mapXsize;
extern int far mapYsize;
extern void (far * far map_wide_row_converter)();
extern void (far * far map_narrow_row_converter)();
extern void far gfx_planar_map128_pack2();
extern void far gfx_planar_map64_pack2();
extern void far gfx_tandy_map_duplicate_rows();
extern void far WindowsMono_MakeTable4x4a();
extern void far WindowsMono_MakeTable4x4b();
extern void far gfx_planar_map128_pack4();
extern void far gfx_planar_map64_pack4();

/*
 * Allocate the retained 8,192-byte map color buffer and choose per-display tile scale and
 * wide/narrow row converters.
 */
void far InitMapFunctions(void)
{
    WinPrintf("\nFREE+SOFT AT INITMAP=%ld", RallocMemoryFree() + RallocMemorySoft());
    map_generated_buffer_handle = mem_Alloc(0x2000L, 1, "Generated buffer window");
    switch (gfx_display_mode) {
    case 0:
    case 8:
        mapXsize = 4;
        mapYsize = 4;
        map_wide_row_converter = gfx_planar_map128_pack2;
        map_narrow_row_converter = gfx_planar_map64_pack2;
        break;
    case 2:
        mapXsize = 2;
        mapYsize = 2;
        map_wide_row_converter = gfx_tandy_map_duplicate_rows;
        map_narrow_row_converter = gfx_tandy_map_duplicate_rows;
        break;
    case 3:
    case 5:
    case 7:
        mapXsize = 4;
        mapYsize = 4;
        map_wide_row_converter = WindowsMono_MakeTable4x4a;
        map_narrow_row_converter = WindowsMono_MakeTable4x4b;
        break;
    case 4:
        mapXsize = 2;
        mapYsize = 2;
        map_wide_row_converter = gfx_planar_map128_pack4;
        map_narrow_row_converter = gfx_planar_map64_pack4;
        break;
    }
}

extern void far MapAreaEvent(struct Event far *ev);
extern void far MapToYard(void);
extern void far ClearMapScentButtons(void);
extern void far SetMapPlane(int plane);
extern void _fastcall win_ToTop(int win);
extern void far SetMapModeAnt(int mode);
extern void far OpenModeWindow(void);
void far MapToYellowAnt(struct Event far *ev);
extern void far OpenCasteWindow(void);
extern void far MysteryButton(void);
extern void far OpenHistoryWindow(void);
extern void far ScoreDialog(void);
extern void far OpenInfoWindow(void);
extern int far LessonTemp;
extern void far DoWinHelp(int win);
extern void far MapToolsMenu(void);
extern void far DrawCastePopUp(void);

/*
 * Dispatch Map clicks to plane/scent selection, camera/player commands, tools and dialogs.
 * Mystery/score actions can change simulation or saved score, and view changes admit their
 * normal redraw effects.
 */
void far ProcMapEvent(struct Event far *ev)
{
    switch (ev->code) {
    case OBJ_MAP_VIEWPORT: MapAreaEvent(ev); break;
    case OBJ_MAP_YARD: MapToYard(); break;
    case OBJ_MAP_SURFACE: ClearMapScentButtons(); SetMapPlane(MAP_PLANE_SURFACE); break;
    case OBJ_MAP_BLACK_NEST: ClearMapScentButtons(); SetMapPlane(MAP_PLANE_BLACK_NEST); break;
    case OBJ_MAP_RED_NEST: ClearMapScentButtons(); SetMapPlane(MAP_PLANE_RED_NEST); win_ToTop(WIN_MAP); break;
    case OBJ_MAP_BLACK_NEST_SCENT: SetMapModeAnt(MAP_MODE_BLACK_NEST_SCENT); win_ToTop(WIN_MAP); break;
    case OBJ_MAP_BLACK_TRAIL_SCENT: SetMapModeAnt(MAP_MODE_BLACK_TRAIL_SCENT); break;
    case OBJ_MAP_ALARM_SCENT: SetMapModeAnt(MAP_MODE_ALARM_SCENT); break;
    case OBJ_MAP_RED_NEST_SCENT: SetMapModeAnt(MAP_MODE_RED_NEST_SCENT); break;
    case OBJ_MAP_RED_TRAIL_SCENT: SetMapModeAnt(MAP_MODE_RED_TRAIL_SCENT); break;
    case 0x10e: g_2994 = !g_2994; break;
    case OBJ_MAP_BEHAVIOR: OpenModeWindow(); break;
    case OBJ_MAP_YELLOW_ANT: MapToYellowAnt(ev); break;
    case OBJ_MAP_CASTE: OpenCasteWindow(); break;
    case OBJ_MAP_MYSTERY: MysteryButton(); break;
    case OBJ_MAP_HISTORY: OpenHistoryWindow(); break;
    case OBJ_MAP_SCORE: ScoreDialog(); break;
    case OBJ_MAP_INFO: OpenInfoWindow(); break;
    case OBJ_MAP_HELP: LessonTemp = 1; DoWinHelp(OBJ_MAP_HELP_PICTURE); break;
    case OBJ_MAP_TOOLS: MapToolsMenu(); break;
    case OBJ_MAP_CASTE_POPULATION: DrawCastePopUp(); break;
    }
}

extern void far win_Open(int win, ...);

/*
 * Open the Map window with its retained mode and camera.
 */
void far OpenMapWindow(void)
{
    win_Open(WIN_MAP);
}

extern int _fastcall win_IsWinOpen(int win);
extern void far clip_Push(void);
extern void far clip_SetWin(int win);
extern int far MapPnt[2];
extern struct Rect far map_viewport_rect;
extern struct Rect far mapCursorRect;
extern int far edit_view_rows_tiles;
extern int far map_side_margin_pixels;
extern int far edit_view_columns_tiles;
extern void far GRectInvOutline(struct Rect far *rect, int width);
extern void far clip_Pop(void);


extern int far multiplier;
extern void far win_MapChanged(void);
extern int far MapMode;
extern char far * far * far map_generated_image_handle;
extern char far * far mem_Lock(char far * far *handle);
extern char far * far * far mem_Unlock(char far * far * handle);
extern unsigned char far LifeA[128][64];
extern unsigned char far MapA[128][64];
extern int far TERRAINset;
extern unsigned char far LTab[];
extern unsigned char far HTab[];
extern unsigned char far CTab[];
extern unsigned char far bw_LTab[];
extern unsigned char far bw_HTab[];
extern unsigned char far bw_CTab[];
extern unsigned char far LifeR[64][64];
extern unsigned char far MapR[64][64];
extern unsigned char far LifeB[64][64];
extern unsigned char far MapB[64][64];
extern unsigned char far bw_CTabR[];
extern unsigned char far CTabR[];
extern int far BpopT;
extern int far RpopT;
extern int far HealthR;
extern int near gfx_screen_width_pixels;
extern void far font_SetFont(int font);
extern void far win_PrintfAtObj(int obj, char far *format, ...);
extern int far HealthB;
extern void far win_DrawHBar(int obj, long fraction);
extern char far * far * far map_scanline_image_handle;
extern void far Punt(char far *msg);
extern unsigned char far PherMapBN[];
extern unsigned char far PherMapBT[];
extern unsigned char far PherMapRN[];
extern unsigned char far PherMapRT[];
extern unsigned char far PherMapA[];
extern int far ConvColor(int color);
extern long far TickCount(void);
extern void _fastcall win_SetColorNum(int color);
extern void far ui_draw_centered_clipped_text(char far * msg, struct Rect far * rect, int y);
extern void far clip_SubInclude(struct Rect far *rect);
extern int far SpidOn;
extern int far MapPlane;
extern int far SpidX;
extern int far SpidY;
extern int far SpidDir;
extern void far mem_Free(char far * far *handle);
extern void far clip_Off(void);
extern int far CurGameType;
extern int far CurExpTool;
extern void _fastcall win_SetColorFromObjNum(int obj);
extern void _fastcall win_DrawBitMapAtObjNum(int obj, int id);
extern int _fastcall win_DrawBitMap(int x, int y, int id);
extern int far FootHere;
extern int far FootX;
extern int far FootY;
extern int far BoyDir;
extern int far BoyHere;
extern int far MowX;
extern int far MowY;
extern void far AddFood(int count, int sound);
extern void far myBeginSound(int sound, int a, int b);
extern void far KillSomeAnts(int side);
extern void far AddSomeAnts(int side);
extern void far SubtractFood(void);
extern void far GotoMyAnt(void);
extern void _fastcall win_GetObjRect(int obj, struct Rect far *rect);
/*
 * Invert the Edit viewport outline in an open Map only when not already shown; retain its
 * pixel rectangle for erasure.
 */
void far DrawMapCursor(void)
{
    if (!win_IsWinOpen(0x100) || g_298E != 0)
        return;
    clip_Push();
    clip_SetWin(0x100);
    mapCursorRect.top = mapYsize * MapPnt[1] + map_viewport_rect.top;
    mapCursorRect.bottom = mapCursorRect.top + mapYsize * edit_view_rows_tiles;
    mapCursorRect.left = mapXsize * MapPnt[0] + map_viewport_rect.left + map_side_margin_pixels;
    mapCursorRect.right = mapCursorRect.left + mapXsize * edit_view_columns_tiles;
    GRectInvOutline(&mapCursorRect, 2);
    g_298E = 1;
    clip_Pop();
}



/*
 * Erase the retained Map viewport outline by inverting it again when marked visible.
 */
void far EraseMapCursor(void)
{
    if (!win_IsWinOpen(WIN_MAP) || g_298E != 1)
        return;
    clip_Push();
    clip_SetWin(WIN_MAP);
    GRectInvOutline(&mapCursorRect, 2);
    g_298E = 0;
    clip_Pop();
}

/*
 * Alternate between showing and erasing the retained Edit viewport outline on Map.
 */
void far ToggleMapCursor(void)
{
    if (g_298E)
        EraseMapCursor();
    else
        DrawMapCursor();
}


/*
 * Dispatch the map bitmap operation according to whether its scale multiplier is 64.
 */
void far map_dispatch_scaled_bitmap(char far *src, char far *dst, int n)
{
    if (multiplier == 64)
        (*map_narrow_row_converter)(src, dst, multiplier, n);
    else
        (*map_wide_row_converter)(src, dst, multiplier, n);
}


/*
 * Notify the map-window change handler after map data changes.
 */
void far map_notify_view_changed(void)
{
    win_MapChanged();
}


/*
 * Project surface Life and terrain to map color indices, optionally retaining cached
 * empty-tile background; map-mode changes invalidate the view. No RNG or simulation
 * mutation occurs here.
 */
void far map_generate_surface_colours(void)
{
    int fresh;
    unsigned char far *buf;
    unsigned char far *p;
    unsigned char far *q;
    int x, y, c;

    fresh = g_2994;
    if (MapMode != g_2992) {
        map_notify_view_changed();
        g_2992 = MapMode;
        fresh = 0;
    }
    buf = (unsigned char far *)mem_Lock(map_generated_image_handle);
    if (fresh) {
        _fmemcpy(buf, mem_Lock(map_generated_buffer_handle), 0x2000);
        mem_Unlock(map_generated_buffer_handle);
    }
    p = &LifeA[0][0];
    q = &MapA[0][0];
    if (!(gfx_display_mode & 1)) {
        if (TERRAINset == 1) {
            for (x = 0; x < 64; x++, p -= 0x1fff, q -= 0x1fff)
                for (y = 0; y < 128; y++, p += 64, q += 64) {
                    c = *p;
                    if (c) *buf++ = LTab[c >> 3]; else if (!fresh) *buf++ = HTab[*q]; else buf++;
                }
        } else {
            for (x = 0; x < 64; x++, p -= 0x1fff, q -= 0x1fff)
                for (y = 0; y < 128; y++, p += 64, q += 64) {
                    c = *p;
                    if (c) *buf++ = LTab[c >> 3]; else if (!fresh) *buf++ = CTab[*q]; else buf++;
                }
        }
    } else {
        if (TERRAINset == 1) {
            for (x = 0; x < 64; x++, p -= 0x1fff, q -= 0x1fff)
                for (y = 0; y < 128; y++, p += 64, q += 64) {
                    c = *p;
                    if (c) *buf++ = bw_LTab[c >> 3]; else if (!fresh) *buf++ = bw_HTab[*q]; else buf++;
                }
        } else {
            for (x = 0; x < 64; x++, p -= 0x1fff, q -= 0x1fff)
                for (y = 0; y < 128; y++, p += 64, q += 64) {
                    c = *p;
                    if (c) *buf++ = bw_LTab[c >> 3]; else if (!fresh) *buf++ = bw_CTab[*q]; else buf++;
                }
        }
    }
    mem_Unlock(map_generated_image_handle);
}


/*
 * Expand the 64 by 32 pheromone bytes to a 128 by 64 map image with 2 by 2 blocks and
 * display-specific intensity colors.
 */
void far map_expand_scent_colours(unsigned char far *src)
{
    unsigned char far *buf;
    int x, y, i;
    unsigned char c;

    buf = (unsigned char far *)mem_Lock(map_generated_image_handle);
    g_2992 = MapMode;
    if (gfx_display_mode & 1) {
        for (x = 0; x < 32; x++)
            for (y = 0; y < 64; y++) {
                i = ((x << 7) + y) << 1;
                c = src[(y << 5) + x];
                c = c ? (c >> 4) + 0x2e : 0;
                buf[i] = c;
                buf[i + 1] = c;
                buf[i + 0x80] = c;
                buf[i + 0x81] = c;
            }
    } else {
        for (x = 0; x < 32; x++)
            for (y = 0; y < 64; y++) {
                i = ((x << 7) + y) << 1;
                c = src[(y << 5) + x];
                c = c ? (c >> 5) + 0x10 : 0xb;
                buf[i] = c; buf[i + 1] = c;
                buf[i + 0x80] = c; buf[i + 0x81] = c;
            }
    }
    mem_Unlock(map_generated_image_handle);
}


/*
 * Project the selected nest's Life/terrain to map colors, identifying player markers
 * separately; optionally retain cached empty-tile background.
 */
void far map_generate_nest_colours(void)
{
    int fresh;
    unsigned char far *buf;
    unsigned char far *p;
    unsigned char far *q;
    int x, y, c;

    fresh = g_2994;
    if (MapMode != g_2992) {
        map_notify_view_changed();
        g_2992 = MapMode;
        fresh = 0;
    }
    buf = (unsigned char far *)mem_Lock(map_generated_image_handle);
    if (fresh) {
        _fmemcpy(buf, mem_Lock(map_generated_buffer_handle), 0x2000);
        mem_Unlock(map_generated_buffer_handle);
    }
    if (MapMode == MAP_MODE_RED_NEST) {
        p = &LifeR[0][0];
        q = &MapR[0][0];
    } else {
        p = &LifeB[0][0];
        q = &MapB[0][0];
    }
    if (gfx_display_mode & 1) {
        for (x = 0; x < 64; x++, p -= 0xfff, q -= 0xfff)
            for (y = 0; y < 64; y++, p += 64, q += 64) {
                c = *p;
                switch (c) {
                case 0:
                    if (!fresh) *buf++ = bw_CTabR[*q >> 2]; else buf++;
                    break;
                case 0xfe:
                case 0xff:
                    *buf++ = 0x27;
                    break;
                default:
                    if (c & 0x80) *buf++ = 0x25; else *buf++ = 0x23;
                    break;
                }
            }
    } else {
        for (x = 0; x < 64; x++, p -= 0xfff, q -= 0xfff)
            for (y = 0; y < 64; y++, p += 64, q += 64) {
                c = *p;
                switch (c) {
                case 0:
                    if (!fresh) *buf++ = CTabR[*q >> 2]; else buf++;
                    break;
                case 0xfe:
                case 0xff:
                    *buf++ = 1;
                    break;
                default:
                    if (c & 0x80) *buf++ = 3; else *buf++ = 0xf;
                    break;
                }
            }
    }
    mem_Unlock(map_generated_image_handle);
}


/*
 * Display cached black/red populations and relative population/health bars, showing red
 * health as zero when no red ants remain.
 */
void far DrawMapData(void)
{
    int popMax, redHealth;
    long maxPop;

    popMax = 1;
    if (BpopT > popMax)
        popMax = BpopT;
    if (RpopT > popMax)
        popMax = RpopT;
    redHealth = RpopT == 0 ? 0 : HealthR;
    font_SetFont(gfx_screen_width_pixels == 320 ? 0 : 3);
    win_PrintfAtObj(OBJ_MAP_BLACK_POPULATION_TEXT, "%-d", BpopT);
    win_PrintfAtObj(OBJ_MAP_RED_POPULATION_TEXT, "%-d", RpopT);
    font_SetFont(0);
    win_DrawHBar(OBJ_MAP_BLACK_HEALTH_BAR, ((long)HealthB << 16) / 100);
    maxPop = popMax;
    win_DrawHBar(OBJ_MAP_BLACK_POPULATION_BAR, ((long)BpopT << 16) / maxPop);
    win_DrawHBar(OBJ_MAP_RED_HEALTH_BAR, ((long)redHealth << 16) / 100);
    win_DrawHBar(OBJ_MAP_RED_POPULATION_BAR, ((long)RpopT << 16) / maxPop);
}

extern void (far * near gfx_fill_rect_hook)(int left, int top, int right, int bottom, int color);
extern void (far * near gfx_put_picture_hook)(int x, int y, char far *image, int width, int height);
void far DrawMapSpider(int x, int y, int kind);
void far DrawMapFoot(void);

/*
 * Build and draw changed map rows, expire the map ribbon on its software deadline, overlay
 * spider/foot and restore the cursor; Yard mode instead opens Yard. Render buffers and
 * dirty flags are updated here.
 */
void far map_render_immediate(void)
{
    int n, row, off, y, sx, sy;
    char far *img;
    char far *gen;
    char far *old;

    if (MapMode == MAP_MODE_YARD) {
        MapToYard();
        return;
    }
    multiplier = 0x80;
    map_side_margin_pixels = newMapForce = 0;
    map_scanline_image_handle = mem_Alloc(0x400L, 1, "Map window image");
    map_generated_image_handle = mem_Alloc(0x2000L, 1, "Generated map window");
    if (MapMode != g_2992)
        win_MapChanged();
    switch (MapMode) {
    case MAP_MODE_YARD:
        Punt("Draw map - yard");
        break;
    case MAP_MODE_SURFACE:
        map_generate_surface_colours();
        break;
    case MAP_MODE_BLACK_NEST:
    case MAP_MODE_RED_NEST:
        map_generate_nest_colours();
        multiplier = 0x40;
        map_side_margin_pixels = mapXsize << 5;
        break;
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
    n = (map_viewport_rect.bottom - map_viewport_rect.top) / mapYsize;
    if (n > 64)
        WinPrintf("\nYMAXCOUNT =%d!!!!!", n);
    n = 64;
    (*gfx_fill_rect_hook)(map_viewport_rect.left, map_viewport_rect.top, map_viewport_rect.left + map_side_margin_pixels,
              map_viewport_rect.bottom, ConvColor(15));
    (*gfx_fill_rect_hook)(map_viewport_rect.right - map_side_margin_pixels, map_viewport_rect.top, map_viewport_rect.right,
              map_viewport_rect.bottom, ConvColor(15));
    EraseMapCursor();
    if (mapMessage) {
        if (TickCount() > map_message_deadline) {
            if (mapMessage)
                g_29A4 = 1;
            mapMessage = 0;
        } else {
            win_SetColorNum(3);
            ui_draw_centered_clipped_text(mapMessage, &map_viewport_rect, map_viewport_rect.top + 4);
        }
    }
    clip_Push();
    clip_SubInclude(&map_viewport_rect);
    img = mem_Lock(map_generated_image_handle);
    gen = mem_Lock(map_scanline_image_handle);
    if (SpidOn && !g_2994 && MapPlane == MAP_PLANE_SURFACE) {
        sx = SpidX >> 4;
        sy = SpidY >> 4;
    } else
        sy = 0x7fff;
    old = mem_Lock(map_generated_buffer_handle);
    y = map_viewport_rect.top;
    for (row = 0, off = 0; row < n; row++, y += mapYsize) {
        if (_fmemcmp(old + off, img + off, multiplier) || map_yard_redraw_pending || (row < 8 && g_29A4)) {
            _fmemcpy(old + off, img + off, multiplier);
            map_dispatch_scaled_bitmap(img + off, gen, y);
            (*gfx_put_picture_hook)(map_viewport_rect.left + map_side_margin_pixels, y, gen, multiplier * mapXsize, mapYsize);
        }
        off += multiplier;
        if (sy != 0x7fff && sy + 4 <= row) {
            DrawMapSpider(sx, sy, SpidDir);
            sy = 0x7fff;
        }
    }
    if (sy != 0x7fff)
        DrawMapSpider(sx, sy, SpidDir);
    mem_Unlock(map_generated_buffer_handle);
    mem_Unlock(map_scanline_image_handle);
    mem_Unlock(map_generated_image_handle);
    mem_Free(map_scanline_image_handle);
    mem_Free(map_generated_image_handle);
    if (MapPlane == MAP_PLANE_SURFACE && !g_2994)
        DrawMapFoot();
    DrawMapCursor();
    clip_Pop();
    map_yard_redraw_pending = newMapForce;
    g_29A4 = 0;
}



/*
 * When Map is open, render its image and colony statistics under the window clip;
 * rendering can expire its ribbon.
 */
void far DrawMap(void)
{
    if (win_IsWinOpen(WIN_MAP)) {
        clip_SetWin(WIN_MAP);
        map_render_immediate();
        DrawMapData();
        clip_Off();
    }
}


/*
 * On content flag 2, redirect Yard mode or invalidate/render Map and draw the selected
 * tool icon; map rendering retains ribbon expiry.
 */
void far win_DrawMapWindow(int flags)
{
    int id;

    if (flags & 2) {
        if (MapMode == MAP_MODE_YARD)
            MapToYard();
        else {
            win_MapChanged();
            clip_SetWin(WIN_MAP);
            DrawMapData();
            map_render_immediate();
            id = CurGameType == GAME_TYPE_EXPERIMENT ? CurExpTool + PIC_EXPERIMENT_TOOL_ICON_BASE : PIC_NORMAL_TOOL_ICON;
            win_SetColorFromObjNum(OBJ_MAP_TOOLS);
            win_DrawBitMapAtObjNum(OBJ_MAP_TOOLS, id);
        }
    }
}


/*
 * Draw the directional spider icon at tile coordinates and invalidate five cached map rows
 * for its next redraw.
 */
void far DrawMapSpider(int x, int y, int kind)
{
    int ys;
    unsigned char far *p;

    if (gfx_screen_width_pixels == 320) {
        x = x * 2 - 3;
        ys = y * 2 - 3;
    } else {
        x = x * 4 - 3;
        ys = y * 4 - 3;
    }
    win_DrawBitMap(x + map_viewport_rect.left, ys + map_viewport_rect.top, kind + PIC_MAP_SPIDER_FRAME_BASE);
    y -= 2;
    if (map_generated_buffer_handle) {
        p = (unsigned char far *)mem_Lock(map_generated_buffer_handle);
        p += multiplier * y;
        for (x = y + 5; y < x; y++, p += multiplier) {
            if (y >= 64)
                break;
            if (y >= 0)
                *p = 0xff;
        }
        mem_Unlock(map_generated_buffer_handle);
    }
}


/*
 * Draw active foot/mower icons, invalidate eight cached map rows and force another map
 * redraw; no movement or damage is applied here.
 */
void far DrawMapFoot(void)
{
    int x, y, end;
    unsigned char far *p;

    if (FootHere == 0)
        return;
    x = FootX << 2;
    y = FootY << 2;
    if (gfx_screen_width_pixels == 320) {
        x >>= 1;
        y >>= 1;
    }
    win_DrawBitMap(x + map_viewport_rect.left, y + map_viewport_rect.top, BoyDir + PIC_MAP_FOOT_FRAME_BASE);
    if (BoyHere == 3 || BoyHere == 4) {
        x = MowX << 2;
        y = MowY << 2;
        if (gfx_screen_width_pixels == 320) {
            x >>= 1;
            y >>= 1;
        }
        win_DrawBitMap(x + map_viewport_rect.left, y + map_viewport_rect.top, (BoyDir & 1) + PIC_MAP_FOOT_ALTERNATE_BASE);
    }
    y = FootY;
    if (map_generated_buffer_handle) {
        p = (unsigned char far *)mem_Lock(map_generated_buffer_handle);
        p += multiplier * y;
        for (end = y + 8; y < end; y++, p += multiplier) {
            if (y >= 64)
                break;
            if (y >= 0)
                *p = 0xff;
        }
        mem_Unlock(map_generated_buffer_handle);
    }
    newMapForce = 1;
}


/*
 * Normally focus the player; Ctrl modifiers instead add/remove food or ants using the
 * clicked button half for color. Those delegated actions retain their RNG/state effects.
 */
void far MapToYellowAnt(struct Event far *ev)
{
    struct Rect r;
    int side;

    if (*(unsigned char far *)BIOS_KEYBOARD_FLAGS_FARPTR & 4) {
        if (*(unsigned char far *)BIOS_KEYBOARD_FLAGS_FARPTR & 3) {
            win_GetObjRect(OBJ_MAP_YELLOW_ANT, &r);
            side = (r.left + r.right) / 2;
            side = ev->h >= side ? 0 : 1;
            if (*(unsigned char far *)BIOS_KEYBOARD_FLAGS_FARPTR & 8)
                KillSomeAnts(side);
            else
                AddSomeAnts(side);
        } else if (*(unsigned char far *)BIOS_KEYBOARD_FLAGS_FARPTR & 8) {
            myBeginSound(SND_ADD_FOOD, 0, 0x7e);
            SubtractFood();
        } else
            AddFood(0x96, 1);
    } else
        GotoMyAnt();
}
