/* Test-only link over the ordinary executable. Take the resident census before
 * InitApplicationWindows installs hooks or changes any layout, and take the
 * on-demand census at win_LoadWindow's final unlock (which can drop the handle). */
#include "portable/whole_program/enhanced/objects.h"
#include "portable/whole_program/window_source_globals.h"
#include "portable/whole_program/window_source_rects.h"
#include <stdio.h>
#include <stdlib.h>

extern int16_t __real_win_LoadAllWindows(void);
extern void __real_win_UnlockWin(int16_t);
extern void win_LoadWindow(int16_t), win_LockWin(int16_t);
extern char *win_ObjAddr(int16_t), *win_WinAddr(int16_t);
extern char **win_handles[];
extern char win_colors[][6];

static FILE *runtime;
static int pending = -1;
static unsigned captured;

static void check(int condition, const char *reason)
{
    if (!condition) {
        fprintf(stderr, "Object database probe: %s\n", reason);
        exit(1);
    }
}

static unsigned word(const uint8_t *p)
{
    return p[0] | (unsigned)p[1] << 8;
}

static void bytes(FILE *f, const uint8_t *p, size_t n)
{
    fputc(' ', f);
    if (!p)
        fputc('-', f);
    else {
        fputc('x', f);
        for (size_t i = 0; i < n; ++i)
            fprintf(f, "%02x", p[i]);
    }
}

static void words(FILE *f, const int16_t p[4])
{
    for (unsigned i = 0; i < 4; ++i)
        fprintf(f, " %d", p[i]);
}

static void raw_words(FILE *f, const uint8_t *p)
{
    for (unsigned i = 0; i < 4; ++i)
        fprintf(f, " %d", (int16_t)word(p + 2 * i));
}

static void string(FILE *f, const uint8_t *p, size_t limit)
{
    size_t i = 0;
    if (p) {
        while (i < limit && p[i])
            ++i;
        check(i < limit, "unterminated text");
    }
    bytes(f, p, i);
}

static void catalog_dump(const char *path)
{
    FILE *f = fopen(path, "w");
    check(f != NULL, "open native dump");
    fprintf(f, "M %u %u %u\n", enhanced_window_count(),
            enhanced_window_colour_count(), enhanced_window_group_count());
    for (unsigned i = 0; i < enhanced_window_colour_count(); ++i) {
        fprintf(f, "C %u", i);
        bytes(f, enhanced_window_colour(i), 6);
        fputc('\n', f);
    }
    for (unsigned mode = 0; mode < 9; ++mode)
        for (unsigned i = 0; i < 45; ++i) {
            const int16_t *offset = enhanced_window_layout_override(mode, i << 8);
            if (offset) {
                fprintf(f, "D %u %u", mode, i << 8);
                words(f, offset);
                fputc('\n', f);
            }
        }
    for (unsigned i = 0; i < 45; ++i) {
        const EnhancedWindowDef *w = enhanced_window_def(i << 8);
        if (!w)
            continue;
        fprintf(f, "W %u %u %d %d %u %d\n", w->id, w->flags, w->w, w->h, w->count, w->purge);
        for (unsigned j = 0; j < w->count; ++j) {
            const EnhancedObjectDef *o = enhanced_object_def(w->id | j);
            check(o == &w->objects[j], "inconsistent object lookup");
            fprintf(f, "O %u %u %u %d %d %d %d %d %d %d %u %d %u",
                    o->code, o->type, o->flags, o->x, o->y, o->w, o->h,
                    o->picture, o->group, o->color, o->payload_size, o->selected_picture, o->selected_color);
            words(f, o->stored_bounds);
            words(f, o->layout);
            for (unsigned axis = 0; axis < 4; ++axis)
                fprintf(f, " %u", o->operand[axis]);
            words(f, o->mode);
            string(f, (const uint8_t *)o->text, o->payload_size);
            bytes(f, o->payload, o->payload_size);
            fputc('\n', f);
        }
        if (w->count < 256)
            check(!enhanced_object_def(w->id | w->count), "out-of-range object found");
    }
    check(!enhanced_window_def(1) && !enhanced_object_def(0x10000) &&
          !enhanced_window_def(0x2d00) && !enhanced_window_colour(enhanced_window_colour_count()),
          "out-of-range window or colour found");
    check(fclose(f) == 0, "write native dump");
}

static void source_dump(int16_t win)
{
    const uint8_t *w = (const uint8_t *)win_WinAddr(win);
    unsigned count = word(w + 0x0c);
    fprintf(runtime, "W %u %u %u", (uint16_t)win, word(w + 0x1c), count);
    raw_words(runtime, w);
    const struct Rect *offset = &win_offsets[(uint16_t)win >> 8];
    fprintf(runtime, " %d %d %d %d\n", offset->left, offset->top, offset->right, offset->bottom);

    for (unsigned i = 0; i < count; ++i) {
        unsigned code = (uint16_t)win | i;
        const uint8_t *o = (const uint8_t *)win_ObjAddr(code);
        unsigned type = o[0x21], size = word(o + 0x22), text_at = 0;
        if (type == 5 || type == 9 || type == 12)
            text_at = 0x2a;
        if (type >= 16 && type <= 18)
            text_at = 0x2e;
        check(!text_at || text_at < size, "short source text record");
        fprintf(runtime, "O %u %u %u %u %u %u %u", code, type,
                word(o + 0x24), o[0x20], o[0x26], o[0x27], size);
        raw_words(runtime, o);
        raw_words(runtime, o + 8);
        string(runtime, text_at ? o + text_at : NULL, size - text_at);
        fputc('\n', runtime);
    }
}

void __wrap_win_UnlockWin(int16_t win)
{
    if (win == pending) {
        source_dump(win);
        ++captured;
        pending = -1;
    }
    __real_win_UnlockWin(win);
}

int16_t __wrap_win_LoadAllWindows(void)
{
    const char *native_path = getenv("SIMANT_OBJECTS_NATIVE");
    const char *runtime_path = getenv("SIMANT_OBJECTS_RUNTIME");
    check(native_path && runtime_path, "dump paths");
    catalog_dump(native_path);
    runtime = fopen(runtime_path, "w");
    check(runtime != NULL, "open source dump");
    int16_t result = __real_win_LoadAllWindows();
    check(result == 1, "source load-all return");
    fprintf(runtime, "M %d %d %d %d\n", gfx_display_mode, win_numOfWindows,
            win_numOfColors, win_numOfGroups);
    for (int i = 0; i < win_numOfColors; ++i) {
        fprintf(runtime, "C %d", i);
        bytes(runtime, (const uint8_t *)win_colors[i], 6);
        fputc('\n', runtime);
    }
    for (int i = 0; i < win_numOfWindows; ++i) {
        int16_t win = i << 8;
        if (!win_handles[i]) {
            pending = win;
            unsigned before = captured;
            win_LoadWindow(win);
            check(captured == before + 1, "missed final on-demand unlock");
            fprintf(runtime, "L %u\n", (uint16_t)win);
        } else {
            win_LockWin(win);
            source_dump(win);
            __real_win_UnlockWin(win);
        }
    }
    check(fclose(runtime) == 0, "write source dump");
    exit(0);
}
