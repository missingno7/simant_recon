/*
 * Displays fatal errors, alerts and confirmation questions. It also handles DOS critical errors
 * and timed waits for these dialogs.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 1C62; complete original translation unit.
 * Windows: GR, from recorded function pairs in the Windows symbol inventory.
 * Build profile: msc600ax; /AL /Os /Oe /Og /Gs /Zi.
 * Loop structure and statement layout are inferred, not recovered or unique.
 */

#include "events_ids.h"

#include "rect.h"

#include "pt.h"

#include "point.h"

#include "event.h"

struct AlertColors {
    int fill;
    int frame;
    int text;
};

static int g_54F8 = 0;

extern int far vsprintf(char far *buffer, char far *format, char far *args);
extern int far sprintf(char far *buffer, char far *format, ...);
extern int far printf(char far *format, ...);
extern void (far * near gfx_set_attributes_hook)(int fore, int back, int pattern);
extern void far gfx_printf_at(int x, int y, char far *format, ...);
extern void far app_cleanup_and_exit(char far *message, int code);

/*
 * Formats and prints a fatal diagnostic, prevents recursive error handling, then runs application cleanup and exits. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far Punt(char far *format, ...)
{
    char text[140];
    char msg[90];

    if (g_54F8 == 0) {
        g_54F8 = 1;
        vsprintf(msg, format, (char far *)(&format + 1));
        sprintf(text, "FATAL ERROR: PROGRAM ABORTED\n%s", msg);
        printf("\n\n\n\n");
        gfx_set_attributes_hook(0, 15, 0);
        gfx_printf_at(0, 0, text);
        app_cleanup_and_exit(text, 1);
    }
}

extern int far gfx_driver_initialized;
extern void (far * near gfx_restore_text_mode_hook)(void);

/*
 * Restore text video mode when the graphics driver is active.
 */
void far gfx_restore_text_mode(void)
{
    if (gfx_driver_initialized)
        gfx_restore_text_mode_hook();
}

extern void far input_remove_hooks(void);
extern void far mouse_remove_absent_stub(void);

/*
 * Remove input hooks and invoke the mouse cleanup stub.
 */
void far input_shutdown_hooks(void)
{
    input_remove_hooks();
    mouse_remove_absent_stub();
}

/* Alert box.  STEERED (record order only): the key switch leaves the loop through
 * "continue; done: break;" at the end of the body.  A label after the loop compiles to the
 * same bytes but starts a /Zi record at 02CB that the original relocation order excludes;
 * how the original left the loop from its switch is unknown.
 * hit[] retains the original dead store of -1 ([bp-0Ch], never read). */
void far ui_show_alert(char far *msg, int timed);

/*
 * Displays an alert that waits for user acknowledgement before returning. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far ui_message_acknowledge(char far *msg)
{
    ui_show_alert(msg, 0);
}

/*
 * Displays a transient alert that returns according to the alert timing path. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far ui_message_transient(char far *msg)
{
    ui_show_alert(msg, 1);
}

static struct AlertColors g_550C[] = {
    { 0x0f0f, 0x0404, 0x0c0c },
    { 0x0f0f, 0x0909, 0x0b0b }
};

static struct AlertColors far *g_8CBE;
extern struct Rect far * near clip_active_list_offset;
extern struct Pt far gfx_measure_text_cells(char far *text);
extern void far gfx_center_cell_rect(struct Rect far *r, int width, int height);
extern struct Rect far * far gfx_cell_rect_to_pixels(struct Rect far *r);
extern char far * far GSaveRect(struct Rect far *r);
extern void far GRectFill(struct Rect far *r, int color);
extern void far GRectOutline(struct Rect far *r, int width);
void far ui_draw_centered_message_lines(struct Rect far *r, int line, char far *text);
extern int far gfx_center_fixed_text_x(struct Rect far *r, char far *text);
extern char near fontWidth;
extern void far ui_draw_horizontal_button(int x, int y, char far *label, int id);
extern void far input_capture_screen(void);
extern void far input_noop_0510(void);
extern long far TickCount(void);
extern int far StillDown(void);
int far WaitedEnough(long far *timer, int delay);
extern int far kbd_poll_bios_key(void);
extern int far kbd_read_bios_char(void);
extern unsigned char near _ctype[];
extern int far input_event_count(void);
extern void far input_pop_event(struct Event far *ev);
extern void far input_remove_object_rect(int objNum);
extern void far input_release_screen_capture(void);
extern void far gfx_restore_and_free_rect(struct Rect far *r, char far *buf);
extern void far win_FlushEvents(void);
extern void far input_noop_050e(void);

/*
 * Show a Continue alert, optionally expiring after 540 ticks, and restore the covered
 * screen.
 */
void far ui_show_alert(char far *msg, int timed)
{
    int x;
    int y;
    int down;
    int hit[1];
    struct Pt size;
    long stamp;
    char far *save;
    struct Rect r;
    struct Rect pr;
    struct Event ev;
    int c;

    hit[0] = -1;
    g_8CBE = &g_550C[timed];
    clip_active_list_offset = 0;
    size = gfx_measure_text_cells(msg);
    gfx_center_cell_rect(&r, size.x + 2, size.y + 4);
    pr = *gfx_cell_rect_to_pixels(&r);
    save = GSaveRect(&pr);
    GRectFill(&pr, g_8CBE->fill);
    gfx_set_attributes_hook(g_8CBE->frame, g_8CBE->frame, 0x20);
    GRectOutline(&pr, 4);
    gfx_set_attributes_hook(0x404, g_8CBE->fill, 0);
    ui_draw_centered_message_lines(&r, r.top, msg);
    x = gfx_center_fixed_text_x(&pr, "Continue") / fontWidth;
    y = r.bottom - 2;
    gfx_set_attributes_hook(g_8CBE->frame, g_8CBE->text, 0xc0);
    ui_draw_horizontal_button(x, y, "Continue", EVENT_ALERT_BUTTON_BASE);
    gfx_set_attributes_hook(g_8CBE->frame, g_8CBE->text, 0);
    input_capture_screen();
    input_noop_0510();
    stamp = TickCount();
    down = StillDown();
    for (;;) {
        if (timed && WaitedEnough(&stamp, 0x21c))
            break;
        if (kbd_poll_bios_key()) {
            if ((c = kbd_read_bios_char()) == 0)
                kbd_read_bios_char();
            switch ((_ctype[c + 1] & 2) ? c - 0x20 : c) {
            case '\n':
            case '\r':
            case 'C':
                goto done;
            }
        }
        if (down)
            down = StillDown();
        else if (StillDown())
            break;
        if (input_event_count()) {
            input_pop_event(&ev);
            if ((ev.code >> 8) == 9)
                break;
        }
        continue;
done:
        break;
    }
    input_remove_object_rect(EVENT_ALERT_BUTTON_BASE);
    input_release_screen_capture();
    gfx_restore_and_free_rect(&pr, save);
    while (StillDown())
        ;
    win_FlushEvents();
    input_noop_050e();
}

extern int far font_FontHeight(void);
extern char far * far _fstrchr(char far *s, int c);
extern unsigned int far _fstrlen(char far *s);
extern char far * far _fstrncpy(char far *dst, char far *src, unsigned int n);
extern void far GPutStr(int x, int y, char far *text);

/*
 * Draw newline-separated message lines centered in a cell rectangle.
 */
void far ui_draw_centered_message_lines(struct Rect far *r, int line, char far *text)
{
    int n;
    char far *nl;
    int len;
    struct Rect pr;
    char buf[80];

    line *= font_FontHeight();
    pr = *gfx_cell_rect_to_pixels(r);
    n = 0;
    while (*text) {
        if ((nl = _fstrchr(text, '\n')) == 0) {
            len = _fstrlen(text);
            nl = text + len - 1;
        } else
            len = nl - text;
        _fstrncpy(buf, text, len);
        buf[len] = 0;
        text = nl + 1;
        line += font_FontHeight();
        GPutStr(gfx_center_fixed_text_x(&pr, buf), line, buf);
        n++;
    }
}

int far ui_choice_prompt(char far *msg, int set);

/*
 * Ask for Yes/No confirmation and return true only for Yes.
 */
int far ui_confirm_action(char far *what)
{
    char buf[150];

    sprintf(buf, "%s: Are you sure?", what);
    return ui_choice_prompt(buf, 0) == 0;
}

static char far *g_5554[] = { "\rYes", "\033No" };
static char far *g_555C[] = { "\rYes", "\0No", "\033Cancel" };
static char far *g_5568[] = { "\rRetry", "\033Cancel" };
static char far * far *g_5570[] = { g_5554, g_555C, g_5568 };
static struct Rect g_557C = { 9, 30, 14, 50 };
static int g_5584[] = { 2, 3, 2 };

void far kbd_drain_bios_chars(void);
int far gfx_restore_text_mode_success(void);
extern int far kbd_read_key_code(void);
extern int far ui_step_button_focus(int key, int far * sel, int count, int id);


/* Declaration order is inferred (declaration numbers, docs/codegen-rules.md): these two
 * and the prototype of gfx_restore_text_mode_success above come before ui_choice_prompt, sys_nerr after it.
 * Other placements change ui_choice_prompt or ui_error_text. */
extern char far * near sys_errlist[];
extern char near dos_critical_error_selector;
/* Shows a message with a row of buttons and returns the index of the one chosen, by
 * its key or by the mouse. `v` first accumulates the minimum width of the button row
 * and later holds the buttons' vertical position, and `j` also indexes the key search:
 * the frame has one word for each and the zero stores match only this way. */
int far ui_choice_prompt(char far *msg, int set)
{
    int c;
    int i;
    int j;
    int h;
    int v;
    int width;
    int count;
    int sel;
    char far * far *labels;
    struct Pt size;
    char far *save;
    struct Rect pr;
    int widths[8];
    struct Event ev;

    sel = -1;
    kbd_drain_bios_chars();
    labels = g_5570[set];
    size = gfx_measure_text_cells(msg);
    width = size.x;
    count = g_5584[set];
    v = h = j = 0;
    while (j < count) {
        widths[j] = _fstrlen(labels[j] + 1);
        h += widths[j];
        j++;
        v += 2;
    }
    if (width < v)
        width = v;
    gfx_center_cell_rect(&g_557C, width + 2, size.y + 4);
    pr = *gfx_cell_rect_to_pixels(&g_557C);
    save = GSaveRect(&pr);
    GRectFill(&pr, 0xf2f);
    gfx_set_attributes_hook(0x404, 0x404, 0x40);
    GRectOutline(&pr, 4);
    gfx_set_attributes_hook(0, 0, 0);
    GRectOutline(&pr, 1);
    gfx_set_attributes_hook(0x404, 0xf0f, 0xc0);
    ui_draw_centered_message_lines(&g_557C, g_557C.top, msg);
    h = (width - h - 2) / 2 + g_557C.left;
    v = g_557C.bottom - 2;
    gfx_set_attributes_hook(0x404, 0xc0c, 0xc0);
    for (j = 0; j < count; j++) {
        ui_draw_horizontal_button(h, v, labels[j] + 1, j + EVENT_ALERT_BUTTON_BASE);
        h += widths[j] + 2;
    }
    input_capture_screen();
    for (;;) {
        if (kbd_poll_bios_key() && (c = kbd_read_key_code()) > 0) {
            if (_ctype[c + 1] & 2)
                c -= 0x20;
            for (j = 0; j < count; j++) {
                if (labels[j][0] == c || labels[j][1] == c) {
                    ev.code = j;
                    goto done;
                }
            }
            ui_step_button_focus(c, &sel, count, EVENT_ALERT_BUTTON_BASE);
        }
        if (input_event_count()) {
            input_pop_event(&ev);
            if ((ev.code >> 8) == 9)
                break;
        }
    }
done:
    for (i = 0; i < count; i++)
        input_remove_object_rect(i + EVENT_ALERT_BUTTON_BASE);
    input_release_screen_capture();
    gfx_restore_and_free_rect(&pr, save);
    return (unsigned char)ev.code;
}

/* No reference to this function was found.  It calls gfx_restore_text_mode and returns 1; the
 * parameter list is a hypothesis (none is read). */
/*
 * Restore text mode if active, then return 1.
 */
int far gfx_restore_text_mode_success(void)
{
    gfx_restore_text_mode();
    return 1;
}


extern int near sys_nerr;

static char far *g_567A[] = {
    "Write-protection error",
    "Unknown unit",
    "Drive not ready",
    "Unknown command",
    "Data error (bad CRC)",
    "Bad request structure length",
    "seek error",
    "unknown media type",
    "sector not found",
    "printer out of paper",
    "write fault",
    "read fault",
    "general failure",
    "abort request"
};

static int g_56B2 = 12;

/*
 * Select runtime error text or the current DOS critical-error message.
 */
char far * far ui_error_text(int err)
{
    if (err > sys_nerr || err < 0)
        return g_567A[dos_critical_error_selector];
    return sys_errlist[err];
}

/*
 * Uses TickCount elapsed time, including wrap handling, to report whether the requested delay has passed. This UI wait feeds the redraw-clock admission path, which affects when timing-dependent operations run; it draws no RNG itself and writes no SaveRec field.
 */
int far WaitedEnough(long far *timer, int delay)
{
    int result;

    if (TickCount() < *timer || *timer + delay <= TickCount())
        result = 1;
    else
        result = 0;
    if (result)
        *timer = TickCount();
    return result;
}

/*
 * Discard all currently queued BIOS characters.
 */
void far kbd_drain_bios_chars(void)
{
    while (kbd_poll_bios_key())
        kbd_read_bios_char();
}

/*
 * Save the covered pixels and draw a centered alert frame; return its saved buffer.
 */
char far * far ui_save_and_draw_alert_frame(struct Rect far *r, int width, int height, int timed)
{
    char far *save;

    gfx_center_cell_rect(r, width, height);
    *r = *gfx_cell_rect_to_pixels(r);
    save = GSaveRect(r);
    g_8CBE = &g_550C[timed];
    clip_active_list_offset = 0;
    GRectFill(r, g_8CBE->fill);
    gfx_set_attributes_hook(g_8CBE->frame, g_8CBE->frame, 0x20);
    GRectOutline(r, 4);
    gfx_set_attributes_hook(0x404, g_8CBE->fill, 0);
    return save;
}
