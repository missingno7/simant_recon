#include "objects.h"
#include "assets.h"
#include <limits.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>

enum {
    WINDOW_SLOTS = 45,
    DISPLAY_MODES = 9,
    PURGE_BYTES = 0x28,
    OFFSET_BYTES = 0x140,
    WINDOW_HEADER_BYTES = 0x2c,
    OBJECT_HEADER_BYTES = 0x28
};

static EnhancedWindowDef windows[WINDOW_SLOTS];
static int16_t offsets[DISPLAY_MODES][OFFSET_BYTES / 8][4];
static bool offset_present[DISPLAY_MODES];
static const uint8_t *colours;
static unsigned window_count, colour_count, group_count;
static bool loaded;

static uint16_t word(const uint8_t *p)
{
    return p[0] | (uint16_t)p[1] << 8;
}

static bool decode_object(EnhancedObjectDef *obj, uint16_t code,
                          const uint8_t *p, unsigned size, const int16_t origin[4])
{
    unsigned text_offset = 0;
    unsigned minimum = OBJECT_HEADER_BYTES;
    obj->code = code;
    obj->group = p[0x20];
    obj->type = p[0x21];
    obj->flags = word(p + 0x24);
    obj->color = p[0x26];
    obj->selected_color = p[0x27];
    obj->picture = obj->selected_picture = -1;
    obj->payload = p + OBJECT_HEADER_BYTES;
    obj->payload_size = size - OBJECT_HEADER_BYTES;

    for (unsigned i = 0; i < 4; ++i) {
        obj->stored_bounds[i] = (int16_t)word(p + 2 * i);
        obj->layout[i] = (int16_t)word(p + 0x08 + 2 * i);
        obj->operand[i] = word(p + 0x10 + 2 * i);
        obj->mode[i] = (int16_t)word(p + 0x18 + 2 * i);
    }
    int x = obj->stored_bounds[0] - origin[0], y = obj->stored_bounds[1] - origin[1];
    int w = obj->stored_bounds[2] - obj->stored_bounds[0];
    int h = obj->stored_bounds[3] - obj->stored_bounds[1];
    if (x < INT16_MIN || x > INT16_MAX || y < INT16_MIN || y > INT16_MAX ||
        w < 0 || w > INT16_MAX || h < 0 || h > INT16_MAX)
        return false;
    obj->x = x;
    obj->y = y;
    obj->w = w;
    obj->h = h;

    /* win_object_record_size describes the variants. win_DrawObjectI
     * reads inline strings and kind-2 IDs directly, with no pointer fixup.
     * The bytes after the string's terminator have no known use. */
    switch (obj->type) {
    case 0: case 2: case 15: case 19: case 20: case 21: case 22:
        minimum = 0x29;
        break;
    case 4:
        minimum = 0x38;  /* source initializes List at +0x2a on load */
        break;
    case 5: case 9: case 12:
        text_offset = 0x2a;
        break;
    case 16: case 17: case 18:
        text_offset = 0x2e;  /* +0x2a is a runtime format-result handle */
        break;
    case 6: case 7: case 8:
        minimum = 0x2a;  /* kind-2 ID (6) or linked object code (7/8) */
        break;
    case 13:
        minimum = 0x2c;
        break;
    }
    if (size < minimum)
        return false;
    if (text_offset) {
        if (text_offset >= size || !memchr(p + text_offset, 0, size - text_offset))
            return false;
        obj->text = (const char *)(p + text_offset);
    }
    if (obj->type == 6)
        obj->picture = (int16_t)word(p + 0x28);
    if (obj->type == 13) {
        obj->selected_picture = (int16_t)word(p + 0x28);
        obj->picture = (int16_t)word(p + 0x2a);
    }
    return true;
}

static bool decode_window(unsigned id, const uint8_t *p, size_t size, int purge)
{
    if (size < WINDOW_HEADER_BYTES)
        return false;
    unsigned count = word(p + 0x0c);
    /* RepointObjects overwrites the serialized far-pointer slots. Record
     * locations come from the sequential strides, never from those slots. */
    size_t at = WINDOW_HEADER_BYTES + 4 * count;
    if (!count || count > 256 || at > size || size - at < OBJECT_HEADER_BYTES)
        return false;
    EnhancedObjectDef *objects = calloc(count, sizeof(*objects));
    if (!objects)
        return false;
    EnhancedWindowDef *win = &windows[id];
    win->id = id << 8;
    win->flags = word(p + 0x1c);
    win->count = count;
    win->objects = objects;
    win->purge = purge;

    int16_t origin[4];
    for (unsigned i = 0; i < 4; ++i)
        origin[i] = (int16_t)word(p + at + 2 * i);
    for (unsigned i = 0; i < count; ++i) {
        if (size - at < OBJECT_HEADER_BYTES)
            return false;
        unsigned stride = word(p + at + 0x22);
        if (stride < OBJECT_HEADER_BYTES || stride > INT16_MAX || stride > size - at ||
            !decode_object(&objects[i], win->id | i, p + at, stride, origin))
            return false;
        at += stride;
    }
    win->w = objects[0].w;
    win->h = objects[0].h;
    return at == size;
}

int enhanced_objects_load(void)
{
    size_t size;
    const uint8_t *counts = enhanced_resource(0x80, 0, &size);
    if (!counts || size < 6)
        return 0;
    window_count = word(counts);
    colour_count = word(counts + 2);
    group_count = word(counts + 4);
    if (!window_count || window_count > PURGE_BYTES)
        return 0;

    colours = enhanced_resource(0x81, 0, &size);
    if (!colours || size != (size_t)colour_count * 6)
        return 0;
    const uint8_t *purge = enhanced_resource(0x83, 0, &size);
    if (!purge || size != PURGE_BYTES)
        return 0;

    for (unsigned i = 0; i < WINDOW_SLOTS; ++i) {
        const uint8_t *p = enhanced_resource(i, 0, &size);
        if (p ? !decode_window(i, p, size, i < PURGE_BYTES ? purge[i] : -1)
              : i < window_count)
            return 0;
    }
    for (unsigned mode = 0; mode < DISPLAY_MODES; ++mode) {
        const uint8_t *p = enhanced_resource(mode, 9, &size);
        if (!p)
            continue;
        /* win_LoadAllWindows copies 0x140 bytes into 45 initialized slots. */
        if (size != OFFSET_BYTES)
            return 0;
        for (unsigned i = 0; i < OFFSET_BYTES / 8; ++i)
            for (unsigned axis = 0; axis < 4; ++axis)
                offsets[mode][i][axis] = (int16_t)word(p + 8 * i + 2 * axis);
        offset_present[mode] = true;
    }
    loaded = true;
    return 1;
}

void enhanced_objects_free(void)
{
    for (unsigned i = 0; i < WINDOW_SLOTS; ++i)
        free((void *)windows[i].objects);
    memset(windows, 0, sizeof(windows));
    memset(offset_present, 0, sizeof(offset_present));
    colours = NULL;
    window_count = colour_count = group_count = 0;
    loaded = false;
}

const EnhancedWindowDef *enhanced_window_def(unsigned window_id)
{
    unsigned slot = window_id >> 8;
    if (!loaded || (window_id & 0xff) || slot >= WINDOW_SLOTS || !windows[slot].objects)
        return NULL;
    return &windows[slot];
}

const EnhancedObjectDef *enhanced_object_def(unsigned code)
{
    const EnhancedWindowDef *win = enhanced_window_def(code & ~0xffu);
    unsigned index = code & 0xff;
    return win && index < win->count ? &win->objects[index] : NULL;
}

const uint8_t *enhanced_window_colour(unsigned index)
{
    return loaded && index < colour_count ? colours + 6 * index : NULL;
}

unsigned enhanced_window_count(void) { return loaded ? window_count : 0; }
unsigned enhanced_window_colour_count(void) { return loaded ? colour_count : 0; }
unsigned enhanced_window_group_count(void) { return loaded ? group_count : 0; }

const int16_t *enhanced_window_layout_override(unsigned display_mode, unsigned window_id)
{
    unsigned slot = window_id >> 8;
    if (!loaded || display_mode >= DISPLAY_MODES || !offset_present[display_mode] ||
        (window_id & 0xff) || slot >= OFFSET_BYTES / 8 || offsets[display_mode][slot][0] == INT16_MIN)
        return NULL;
    return offsets[display_mode][slot];
}
