/*
 * Provides menu bar and menu item state helpers. It also contains timers, mouse position and
 * button tracking functions used by the interface.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 1FD2; complete original translation unit.
 * Windows: GR, from recorded function pairs in the Windows symbol inventory. Some pairs are HIGH
 * confidence, not confirmed.
 * Build profile: msc600ax; /AL /Os /Oe /Og /Gs /Zi.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * menu_set_prefix_10: root:1FD2:0077 selects title[id>>4] when low nibble is zero, else
 *   item[id>>4][(id-1)&15], then replaces its prefix byte with (old&80h)+10h.
 * menu_set_prefix_20: root:1FD2:00D6 selects title[id>>4] when low nibble is zero, else
 *   item[id>>4][(id-1)&15], then replaces its prefix byte with (old&80h)+20h.
 * input_event_ring_modulus: Input enqueue/dequeue wrap indexes at this word (initialized 7).
 * input_event_ring_state: Source spells this 18-byte state as Timer, but assembly uses +0 count,
 *   +2 write index, +4 read index, +12 buffer offset for the 16-byte input_event ring. The
 *   reused structure layout is not a timer semantic claim.
 */

#include "rect.h"

#include "point.h"
typedef struct Point Point;

struct Timer {
    struct Rect r;
    void (far *fn)();
    int ticks;
    char a;
    char b;
    char c;
    char d;
};

struct MenuData {
    char far * far *titles;
    char far * far *items[16];
};

#include "event.h"

extern void far input_enqueue_event_args();
extern void far mouse_default_cursor_thunk();

/*
 * First color supplied to the desktop mixed-fill operation.
 */
int desktop_fill_colour_a = 0x707;
/*
 * Second color supplied to the desktop mixed-fill operation.
 */
int desktop_fill_colour_b = 0x707;
/*
 * Background color shared by normal and selected menu text.
 */
int menu_normal_background_colour = 0x101;
/*
 * Foreground color for normal menu text and background when selected.
 */
int menu_normal_text_colour = 0xb0b;
/*
 * Foreground color selected for disabled menu text.
 */
int menu_disabled_text_colour = 0xf0f;
/* Seven 16-byte input event slots. input_enqueue_event_args fills the
 * ring and input_get_next_event dequeues it using the adjacent modulus
 * and state indices; no game simulation state is stored in this queue.
 */
struct Event near input_queue[7];
/* Input enqueue/dequeue wrap indexes at this word (initialized 7). Enqueue
 * rejects next-write==read, leaving one ring slot unused; not the other
 * 18-byte hotbox queues.
 */
int input_event_ring_modulus = 7;
/* Source spells this 18-byte state as Timer, but assembly uses +0 count, +2
 * write index, +4 read index, +12 buffer offset for the 16-byte input_event
 * ring. The reused structure layout is not a timer semantic claim.
 */
struct Timer input_event_ring_state = { { 0, 0, 0, 0xff }, 0, (int)(struct Event near *)input_queue, 5, 0, 10, 0 };
struct Timer g_6004 = { { 0, 0, 100, 100 }, input_enqueue_event_args, 1, 1, 1, 0, 10 };
struct Timer g_6016 = { { 0, 0, 100, 100 }, mouse_default_cursor_thunk, 1, 1, 1, 0, -1 };
struct Timer g_6028 = { { 0, 0, 100, 100 }, mouse_default_cursor_thunk, 1, 1, 1, 0, -1 };
struct Timer g_603A = { { 0, 0, 0x27f, 0x10 }, input_enqueue_event_args, 0, 0, 0, 0, 0x1f };
/* menu_tracking wraps previous/next indices modulo this value and uses count
 * minus one when wrapping left from the first title. DOS: S10:35F5:01C3
 * menu_track_bar_selection.
 */
int menu_bar_title_count = 0;
int g_604E = 0x100;
int g_6050 = 0;
int g_6052 = 0;
/* menu_setup loads and rebases nested pointers here; menu_tracking reads table
 * zero for titles and table m+1 for the selected popup. DOS: S10:35F5:01C3
 * menu_track_bar_selection, S17:384C:0039 menu_load_and_register.
 */
struct MenuData far *menu_resource_tables = 0;

extern int far vsprintf(char far *buffer, char far *format, char far *args);
void far menu_set_draw_colours(int mode);
extern void far GPutStr(int x, int y, char far *text);

/*
 * Print a formatted menu label, selecting disabled colors from its leading high bit.
 */
void far menu_printf_label(int x, int y, int color, char far *format, ...)
{
    char buf[32];

    vsprintf(buf, format, (char far *)(&format + 1));
    if (buf[0] & 0x80) {
        menu_set_draw_colours(color + 2);
        buf[0] &= 0x7f;
    } else {
        menu_set_draw_colours(color);
    }
    GPutStr(x, y, buf);
}

void far menu_enable(int id);
void far menu_disable(int id);

/*
 * Set a menu title or item's enabled state.
 */
void far menu_set_enabled(int id, int on)
{
    if (on)
        menu_enable(id);
    else
        menu_disable(id);
}

/*
 * Sets or clears the menu-title prefix marker while preserving the string?s high-bit control flag. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far menu_set_prefix_10(int id)
{
    char far *p;

    if (!(id & 15))
        p = menu_resource_tables->titles[id >> 4];
    else
        p = menu_resource_tables->items[id >> 4][(id - 1) & 15];
    *p = (*p & 0x80) + 0x10;
}

/*
 * Sets or clears the menu-item prefix marker while preserving the string?s high-bit control flag. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far menu_set_prefix_20(int id)
{
    char far *p;

    if (!(id & 15))
        p = menu_resource_tables->titles[id >> 4];
    else
        p = menu_resource_tables->items[id >> 4][(id - 1) & 15];
    *p = (*p & 0x80) + 0x20;
}

extern char far * far _fstrcpy(char far *dest, char far *src);

/*
 * Copies the supplied string into the selected menu option?s text storage. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far SetMenuOptionText(int id, char far *text)
{
    char far *p;

    if (!(id & 15))
        p = menu_resource_tables->titles[id >> 4];
    else
        p = menu_resource_tables->items[id >> 4][(id - 1) & 15];
    _fstrcpy(p, text);
}

extern int far menu_title_x_pixels[];

/*
 * Enable a menu entry and redraw it immediately when it is a bar title.
 */
void far menu_enable(int id)
{
    char far *p;
    int menu;

    if (!(id & 15)) {
        menu = id >> 4;
        p = menu_resource_tables->titles[menu];
        *p &= 0x7f;
        menu_printf_label(menu_title_x_pixels[menu], 1, 1, p);
    } else {
        p = menu_resource_tables->items[id >> 4][(id - 1) & 15];
        *p &= 0x7f;
    }
}

/*
 * Disable a menu entry and redraw it immediately when it is a bar title.
 */
void far menu_disable(int id)
{
    char far *p;
    int menu;

    if (!(id & 15)) {
        menu = id >> 4;
        p = menu_resource_tables->titles[menu];
        *p = (*p & 0x7f) + 0x80;
        menu_printf_label(menu_title_x_pixels[menu], 1, 1, p);
    } else {
        p = menu_resource_tables->items[id >> 4][(id - 1) & 15];
        *p = (*p & 0x7f) + 0x80;
    }
}

extern void (far * near gfx_set_attributes_hook)(int a, int b, int c);

/*
 * Select menu drawing colors and pattern for one of four states.
 */
void far menu_set_draw_colours(int mode)
{
    switch (mode) {
    case 0:
        gfx_set_attributes_hook(menu_normal_text_colour, menu_normal_background_colour, 0);
        break;
    case 1:
        gfx_set_attributes_hook(menu_normal_background_colour, menu_normal_text_colour, 0xc0);
        break;
    case 2:
        gfx_set_attributes_hook(menu_disabled_text_colour, menu_normal_background_colour, 0x30);
        break;
    case 3:
        gfx_set_attributes_hook(menu_disabled_text_colour, menu_normal_text_colour, 0x30);
        break;
    }
}

extern struct Rect far * far gfx_screen_rect(void);
void far input_prepend_cursor_region(struct Rect far *r, void (far *fn)(), int ticks);

/*
 * Registers a full-screen cursor hot-box with identifier 100 so the caller can capture subsequent pointer events. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far input_capture_screen(void)
{
    input_prepend_cursor_region(gfx_screen_rect(), mouse_default_cursor_thunk, 100);
}

extern char far input_cursor_regions[];
extern void far hotbox_remove_id(int ticks, char far *slot);

/*
 * Removes the full-screen cursor hot-box used to capture pointer events. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far input_release_screen_capture(void)
{
    hotbox_remove_id(100, input_cursor_regions);
}

extern void far hotbox_prepend(struct Timer far *t, char far *slot);

/*
 * Prepend a rectangle and callback to the cursor-region chain.
 */
void far input_prepend_cursor_region(struct Rect far *r, void (far *fn)(), int ticks)
{
    g_6016.r.left = r->left;
    g_6016.r.top = r->top;
    g_6016.r.right = r->right;
    g_6016.r.bottom = r->bottom;
    g_6016.ticks = ticks;
    g_6016.fn = fn;
    hotbox_prepend(&g_6016, input_cursor_regions);
}

/*
 * Remove an identifier from the cursor-region chain.
 */
void far input_remove_cursor_region(int ticks)
{
    hotbox_remove_id(ticks, input_cursor_regions);
}

extern void far hotbox_append(struct Timer far *t, char far *slot);

/*
 * Replace a cursor-region entry and append it to the chain.
 */
void far input_append_cursor_region(struct Rect far *r, void (far *fn)(), int ticks)
{
    g_6016.r.left = r->left;
    g_6016.r.top = r->top;
    g_6016.r.right = r->right;
    g_6016.r.bottom = r->bottom;
    g_6016.ticks = ticks;
    g_6016.fn = fn;
    hotbox_remove_id(ticks, input_cursor_regions);
    hotbox_append(&g_6016, input_cursor_regions);
}

extern char far input_object_hit_regions[];

/*
 * Adds an object rectangle to the object-hit queue under its window/object identifier. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far input_register_object_rect(struct Rect far *r, int ticks)
{
    g_6004.r.left = r->left;
    g_6004.r.top = r->top;
    g_6004.r.right = r->right;
    g_6004.r.bottom = r->bottom;
    g_6004.ticks = ticks;
    hotbox_remove_id(ticks, input_object_hit_regions);
    hotbox_prepend(&g_6004, input_object_hit_regions);
}

/*
 * Removes the object-hit queue entry associated with the supplied window/object identifier. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far input_remove_object_rect(int ticks)
{
    hotbox_remove_id(ticks, input_object_hit_regions);
}

extern char far input_proximity_regions[];

/*
 * Register a window proximity rectangle in the proximity-region chain.
 */
void far input_register_proximity_rect(struct Rect far *r, int ticks)
{
    g_603A.r.left = r->left;
    g_603A.r.top = r->top;
    g_603A.r.right = r->right;
    g_603A.r.bottom = r->bottom;
    g_603A.ticks = ticks;
    hotbox_remove_id(ticks, input_proximity_regions);
    hotbox_prepend(&g_603A, input_proximity_regions);
}

/*
 * Remove a proximity rectangle by identifier.
 */
void far input_remove_proximity_rect(int ticks)
{
    hotbox_remove_id(ticks, input_proximity_regions);
}

extern int far hotbox_get_rect(int id, char far *slot, struct Rect far *out);

/*
 * Get the registered object hit rectangle for an identifier.
 */
int far input_get_object_hit_rect(int id, struct Rect far *out)
{
    return hotbox_get_rect(id, input_object_hit_regions, out);
}

extern int near mouse_x_pixels;
extern int near mouse_y_pixels;

/*
 * Returns the current stored pointer coordinates to the caller. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far GetMousePos(Point far *pt)
{
    pt->x = mouse_x_pixels;
    pt->y = mouse_y_pixels;
}

/*
 * Tests whether a point lies inside a rectangle using inclusive left/top and exclusive right/bottom edges. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far PointInRect(Point far *pt, struct Rect far *r)
{
    if (r->right > pt->x && r->left <= pt->x && r->top <= pt->y && pt->y < r->bottom)
        return 1;
    return 0;
}

extern void far hotbox_contains_pointer(int ticks, char far *slot);

/*
 * Probe whether the pointer lies in an object's registered hit rectangle.
 */
void far input_probe_object_hit_rect(int ticks)
{
    hotbox_contains_pointer(ticks, input_object_hit_regions);
}

extern unsigned char near mouse_button_state;
extern int far kbd_scan_state(int key);

/*
 * Reports whether a mouse button or the configured Enter, Space or Delete key remains pressed. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far StillDown(void)
{
    int mods;

    mods = mouse_button_state & 3;
    if (kbd_scan_state(0x52) || kbd_scan_state(0x39))
        mods |= 1;
    if (kbd_scan_state(0x53))
        mods |= 2;
    return mods;
}

static long lastTick;
static int shiftHeld;
static int countdown;
extern unsigned long far TickCount(void);

/*
 * Starts repeat tracking by recording TickCount and initializing the held-button delay and shift state. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far ButtonHeldInit(void)
{
    lastTick = TickCount();
    countdown = 2;
    shiftHeld = 0;
}

/*
 * Waits through the initial two TickCount changes, then reports whether the button or key is still held. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far ButtonHeld(void)
{
    if (countdown) {
        if (TickCount() != lastTick) {
            countdown--;
            lastTick = TickCount();
        }
    } else {
        if (shiftHeld || StillDown())
            shiftHeld = 1;
        else
            shiftHeld = 0;
        if (shiftHeld && !StillDown())
            return 0;
    }
    return 1;
}

extern void far win_FlushEvents(void);

/*
 * Waits until the button/key is released, then flushes pending window events. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far ButtonHeldEnd(void)
{
    while (StillDown())
        ;
    win_FlushEvents();
}

extern void far GMixedFill(struct Rect far *r, int fore, int back);
int far menu_layout_bar(int draw);

/*
 * Fills the desktop presentation and redraws the menu bar using the current menu layout. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far win_redraw_desktop_menu(void)
{
    GMixedFill(gfx_screen_rect(), desktop_fill_colour_a, desktop_fill_colour_b);
    menu_layout_bar(1);
}

extern void far Punt(char far *format, ...);

/*
 * Stores the requested state in the selected menu item; an invalid menu/item reference takes the fatal error path. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far SetMenuItemState(int id, char state)
{
    if (!menu_resource_tables)
        Punt("Attempt to SetMenuItemState with no menu loaded!");
    *menu_resource_tables->items[id >> 4][id & 15] = state;
}

extern void (far * near gfx_select_large_font_hook)(void);
extern struct Rect far menu_bar_rect;
extern char near gfx_font_height_pixels;
extern int near gfx_fill_pattern;
extern int near gfx_background_colour;
extern void far GRectFill(struct Rect far *rect, int color);
extern unsigned far _fstrlen(char far *s);
extern int far menu_title_char_counts[];
extern char near fontWidth;
extern int near gfx_screen_width_pixels;

/*
 * Calculate menu-bar title positions and optionally paint the bar.
 */
int far menu_layout_bar(int draw)
{
    int i;
    int total;
    int x;
    char far * far *t;

    if (!menu_resource_tables)
        return 0;
    gfx_select_large_font_hook();
    menu_bar_rect = *gfx_screen_rect();
    menu_bar_rect.bottom = gfx_font_height_pixels + menu_bar_rect.top + 3;
    menu_set_draw_colours(1);
    if (draw)
        GRectFill(&menu_bar_rect, gfx_background_colour | gfx_fill_pattern);
    i = 0;
    total = 0;
    for (t = menu_resource_tables->titles; *t; t++) {
        menu_title_char_counts[i] = _fstrlen(*t);
        total += menu_title_char_counts[i];
        i++;
    }
    menu_bar_title_count = i;
    if (i > 1) {
        g_6050 = (gfx_screen_width_pixels / fontWidth - total) / (i - 1);
        if (g_6050 > 3)
            g_6050 = 3;
        else if (g_6050 < 1)
            g_6050 = 1;
        i = x = 0;
        for (t = menu_resource_tables->titles; *t; t++, i++) {
            menu_title_x_pixels[i] = x;
            if (draw)
                menu_printf_label(x, 1, 1, *t);
            x += (menu_title_char_counts[i] + g_6050) * fontWidth;
        }
    }
    return 1;
}

extern void far mouse_set_position(int x, int y);
extern int far menu_track_bar_selection(struct Event far *ev);

/*
 * Move the pointer to a menu title and begin tracking that menu.
 */
void far menu_open_by_index(int menu)
{
    struct Event ev;
    int x;

    x = fontWidth * 4 + menu_title_x_pixels[menu];
    ev.code = menu;
    *((char *)&ev.modifiers + 1) = 0;
    mouse_set_position(x, 1);
    menu_track_bar_selection(&ev);
}

extern int far input_event_count(void);
extern void far input_pop_event(struct Event far *ev);

/*
 * Discard the raw queued input events.
 */
void far input_discard_queued_events(void)
{
    struct Event ev;

    while (input_event_count())
        input_pop_event(&ev);
}

extern int far kbd_poll_bios_key(void);
extern int far kbd_read_key_code(void);

/*
 * Consume queued keys until Return is found or no key remains.
 */
int far kbd_poll_return_key(void)
{
    while (kbd_poll_bios_key())
        if (kbd_read_key_code() == 13)
            return 1;
    return 0;
}

extern int _fastcall win_GetEvent(struct Event far *ev);

/*
 * Wait for a window event or Escape; finish button tracking on an event.
 */
int far win_wait_event_or_escape(struct Event far *ev)
{
    while (!win_GetEvent(ev))
        if (kbd_poll_bios_key() && kbd_read_key_code() == 0x1b)
            return 0;
    ButtonHeldEnd();
    return 1;
}

extern int far gr_BitMapSize(Point far *size, int object);

/*
 * Register or remove an object hit rectangle sized from a bitmap resource.
 */
void far input_set_bitmap_hit_rect(int x, int y, int object, int ticks, int show)
{
    Point size;
    struct Rect r;

    if (show) {
        gr_BitMapSize(&size, object);
        r.left = x;
        r.right = x + size.x;
        r.top = y;
        r.bottom = y + size.y;
        input_register_object_rect(&r, ticks);
    } else {
        input_remove_object_rect(ticks);
    }
}
