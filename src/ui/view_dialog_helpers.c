/*
 * Collects small map and yard window hooks, coordinate conversions and visibility checks. It
 * also supplies dialog waiting, abort and timing helpers.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 00F8; complete original translation unit.
 * Windows: SIMANT, from recorded function pairs in the Windows symbol inventory. Some pairs are
 * HIGH confidence, not confirmed.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * ui_diag_y_step_noop: root:00F8:0365 is an empty far hook called by goStepSE, goStepSW and
 *   goStepNW after the Y component when step==1.
 * ui_ne_y_step_noop: root:00F8:036D is an empty far hook called by goStepNE after the Y
 *   component when step==1.
 * ui_up_step_noop: root:00F8:0375 is an empty far hook called by goStepUp after an unclamped
 *   unit step.
 * ui_down_step_noop: root:00F8:037D is an empty far hook called by goStepDown after an unclamped
 *   unit step.
 * ui_right_step_noop: root:00F8:0385 is an empty far hook called by goStepRight after an
 *   unclamped unit step.
 * ui_diag_x_step_noop: root:00F8:038D is an empty far hook called by all four diagonal step
 *   helpers after an unclamped X component when step==1.
 * ui_left_step_noop: root:00F8:039D is an empty far hook called by goStepLeft after an unclamped
 *   unit step.
 * kbd_escape_test_legacy: root:00F8:040F polls key availability; if available, consumes key and
 *   assigns boolean (key==27) to k. Returns 1 for that boolean or k==12, else 0. With no key, k
 *   is uninitialized stack residue; no caller found. Not a reliable Escape/form-feed predicate.
 * ui_startup_hook_noop: root:00F8:02E7 has only zero-sized stack check and return; initStuff
 *   calls it before OverlayOutsideTiles.
 * ui_startup_query_empty_hook: root:00F8:02EF has only zero-sized stack check and return;
 *   initStuff tests AX against zero before InitSimVars/SeedSRand/SeedRRand. Source body declares
 *   void; no explicit query result is defined. The caller dependence on returned AX is retained,
 *   no recovered identity claimed.
 * yard_message_bitmap_pointer: res_lookup_dynamic_balloon returns this pointer for type
 *   2/resource 30001 (PIC_YARD_MESSAGE_BUFFER), else other/null branches.
 */

#include "game_ids.h"
#include "pictures_ids.h"
#include "windows_ids.h"

#include "rect.h"

#include "point.h"
typedef struct Point Point;

typedef char far * far *Handle;

extern Handle far yardAnimHandle;
extern void far clip_Push(void);
extern void far clip_SetWin(int win);
extern void far hanim_RemoveAllAnimObjects(Handle);
extern void far hanim_RenderAnimSet(Handle);
extern void far hanim_RemoveAnimSet(Handle);
extern void far clip_Pop(void);
extern int _fastcall win_IsWinOpen(int win);
extern void _fastcall win_GetObjRect(int obj, struct Rect far *rect);
extern struct Rect far map_viewport_rect;
extern void far EraseYardCursor(void);

void far win_YardClosed(void)
{
    if (yardAnimHandle) {
        clip_Push();
        clip_SetWin(WIN_YARD);
        hanim_RemoveAllAnimObjects(yardAnimHandle);
        hanim_RenderAnimSet(yardAnimHandle);
        hanim_RemoveAnimSet(yardAnimHandle);
        clip_Pop();
        yardAnimHandle = 0;
    }
    if (win_IsWinOpen(OBJ_YARD_VIEWPORT)) {
        win_GetObjRect(OBJ_YARD_VIEWPORT, &map_viewport_rect);
        map_viewport_rect.left++;
        EraseYardCursor();
    }
}

extern void far EraseMapCursor(void);
extern int far map_yard_redraw_pending;

void far win_MapChanged(void)
{
    if (win_IsWinOpen(WIN_MAP)) {
        EraseMapCursor();
        win_GetObjRect(OBJ_MAP_VIEWPORT, &map_viewport_rect);
        map_yard_redraw_pending = 1;
    }
}

extern int far MapMode;
extern char far * far * far MwinTitle;
extern void far win_SetObjFormatStr(int obj, ...);
extern int far YardMode;
extern void _fastcall win_DrawTitle(int win);

void far SetMapTitle(void)
{
    win_SetObjFormatStr(OBJ_MAP_TITLE, MwinTitle[MapMode]);
    win_SetObjFormatStr(OBJ_YARD_TITLE, MwinTitle[YardMode + 9]);
    if (win_IsWinOpen(WIN_MAP)) {
        clip_Push();
        clip_SetWin(WIN_MAP);
        win_DrawTitle(OBJ_MAP_TITLE);
        clip_Pop();
    } else if (win_IsWinOpen(WIN_YARD)) {
        clip_Push();
        clip_SetWin(WIN_YARD);
        win_DrawTitle(OBJ_YARD_TITLE);
        clip_Pop();
    }
}

static long g_8BA4;
extern int far WaitedEnough(long far *, int);
extern int far ui_pending_menu_item;
extern char far ui_periodic_event_pump_active;
void far ui_pump_events_edge_scroll(void);

/*
 * Pump events and edge scrolling at two-tick intervals when no menu action is pending.
 */
void far ui_pump_events_periodically(void)
{
    if (WaitedEnough(&g_8BA4, 2) && ui_pending_menu_item == 0) {
        ui_periodic_event_pump_active = 1;
        ui_pump_events_edge_scroll();
        ui_periodic_event_pump_active = 0;
    }
}

extern int far win_Events(void);
extern int far kbd_poll_bios_key(void);
extern int far kbd_scan_state(int);
extern void far DoEvent(void);
extern int far kbd_scroll_lock_state(void);
extern int near mouse_x_pixels;
extern int near gfx_screen_width_pixels;
extern int near mouse_y_pixels;
extern int near gfx_screen_height_pixels;
extern int far edit_scroll_and_redraw(int dx, int dy);

void far ui_pump_events_edge_scroll(void)
{
    int dx, dy;

    if (win_Events() || kbd_poll_bios_key() || kbd_scan_state(0x1d) || ui_pending_menu_item)
        DoEvent();
    do {
        dx = dy = 0;
        if (kbd_scroll_lock_state())
            break;
        if (mouse_x_pixels <= 1)
            dx = -1;
        else if (gfx_screen_width_pixels - 4 <= mouse_x_pixels)
            dx = 1;
        if (mouse_y_pixels < 1)
            dy = -1;
        else if (gfx_screen_height_pixels - 4 <= mouse_y_pixels)
            dy = 1;
        if (!dx && !dy)
            break;
    } while (edit_scroll_and_redraw(dx, dy));
}

extern void _fastcall win_MakeGroupUnselected(int win, int group);

void far ClearMapScentButtons(void)
{
    win_MakeGroupUnselected(WIN_MAP, 2);
}

extern unsigned long far TickCount(void);
int far DialogAbortOrCont(void);

void far myDelay(unsigned ticks)
{
    long t;

    t = TickCount();
    while (!WaitedEnough(&t, ticks / 3) && !win_Events() && !DialogAbortOrCont())
        ;
}

extern void far snd_service_pending(void);
extern int far StillDown(void);

void far myButton(void)
{
    snd_service_pending();
    StillDown();
}

long far MacTickCount(void)
{
    return TickCount() * 3;
}

void far f_00F8_02D7(void)
{
}

void far SetSimCursor(void)
{
}

void far ui_startup_hook_noop(void)
{
}

void far ui_startup_query_empty_hook(void)
{
}

static long g_8BA8;
static int g_8BAC;
extern void far win_FlushEvents(void);

void far DialogWaitInit(int secs)
{
    while (StillDown())
        win_FlushEvents();
    g_8BA8 = TickCount();
    g_8BAC = secs * 18;
}

void far DialogClearWait(void)
{
    g_8BA8 = TickCount();
    g_8BAC = 5400;
}

int far DialogWait(void)
{
    return WaitedEnough(&g_8BA8, g_8BAC);
}

void far f_00F8_035D(void)
{
}

void far ui_diag_y_step_noop(void)
{
}

void far ui_ne_y_step_noop(void)
{
}

void far ui_up_step_noop(void)
{
}

void far ui_down_step_noop(void)
{
}

void far ui_right_step_noop(void)
{
}

void far ui_diag_x_step_noop(void)
{
}

void far InvalQueenStorageDisp(void)
{
}

void far ui_left_step_noop(void)
{
}

void far MakeDMap(void)
{
}

extern int far MapPlane;
extern Point far MapPnt;
extern int far edit_view_columns_tiles;
extern int far edit_view_rows_tiles;

int far TileIsVisible(int plane, int x, int y)
{
    int r;

    r = MapPlane == plane && MapPnt.x <= x && MapPnt.x + edit_view_columns_tiles > x
        && MapPnt.y <= y && MapPnt.y + edit_view_rows_tiles > y;
    return r;
}

extern int far kbd_read_key_code(void);

int far kbd_escape_test_legacy(void)
{
    int k;

    if (kbd_poll_bios_key() && (k = kbd_read_key_code() == 0x1b) || k == 12)
        return 1;
    return 0;
}

/*
 * Flush queued window events through the window-system helper.
 */
void far ui_flush_window_events(void)
{
    win_FlushEvents();
}

int far ABS(int value)
{
    if (value < 0)
        return -value;
    return value;
}

void far f_00F8_0477(void)
{
}

extern void far SetMapPlane(int plane);
extern void far win_Swap(int from, int to);
extern void far win_Open(int win);

void far YardToMap(void)
{
    ClearMapScentButtons();
    if (!win_IsWinOpen(WIN_MAP)) {
        if (win_IsWinOpen(WIN_YARD)) {
            SetMapPlane(MAP_PLANE_SURFACE);
            win_Swap(WIN_YARD, WIN_MAP);
        } else {
            win_Open(WIN_MAP);
        }
    }
}

void far MapToYard(void)
{
    if (!win_IsWinOpen(WIN_YARD)) {
        if (win_IsWinOpen(WIN_MAP)) {
            SetMapPlane(MAP_PLANE_YARD);
            win_Swap(WIN_MAP, WIN_YARD);
        } else {
            win_Open(WIN_YARD);
        }
    }
}

extern void _fastcall win_ToTop(int win);

void far OpenMapYard(int unused)
{
    if (win_IsWinOpen(WIN_MAP))
        win_ToTop(WIN_MAP);
    else if (win_IsWinOpen(WIN_YARD))
        win_ToTop(WIN_YARD);
    else
        YardToMap();
}

extern char far *far yardBalloon;
extern char far *far yard_message_bitmap_pointer;

/*
 * Resolve dynamic type-2 objects 30000/30001; other requests return null.
 */
char far * far res_lookup_dynamic_balloon(int object, int type)
{
    if (type == 2) {
        switch (object) {
        case PIC_HUMAN_BALLOON_BUFFER:
            return yardBalloon;
        case PIC_YARD_MESSAGE_BUFFER:
            return yard_message_bitmap_pointer;
        }
    }
    return 0;
}

extern void far ch_SetCacheHooks(char far * (far *cache)(int object, int type));

void far res_install_cache_hook(void)
{
    ch_SetCacheHooks(res_lookup_dynamic_balloon);
}

extern int far WinPrintf(char far *format, ...);
void far win_redraw_current_clip(void);

void far UpdateEverything(void)
{
    WinPrintf("\nUPDATEEVERYTHING!");
    win_redraw_current_clip();
}

extern void _fastcall win_redraw_rect(struct Rect far *rect);
extern struct Rect far gfx_screen_clip_list;

void far win_redraw_current_clip(void)
{
    win_redraw_rect(&gfx_screen_clip_list);
}

int far DialogAbort(void)
{
    if (DialogWait())
        return 1;
    if (kbd_poll_bios_key() && kbd_read_key_code() == 0x1b)
        return 1;
    return 0;
}

int far DialogAbortOrCont(void)
{
    int r;

    if (DialogWait()) {
        WinPrintf("WAIT YES");
        r = 1;
    } else if (kbd_poll_bios_key()) {
        r = kbd_read_key_code();
    } else {
        r = 0;
    }
    if (r == 0)
        WinPrintf("result=%d", r);
    return r;
}
