#ifndef SIMANT_ENHANCED_OBJECTS_H
#define SIMANT_ENHANCED_OBJECTS_H
#include <stdint.h>
/* Immutable native copy of the game's window/object database (HCEGANT kind 0):
 * the same records win_LoadWindow reads, decoded independently of the source's
 * resource cache, locks and relocated pointers. Loaded with the asset catalog;
 * const after load. Geometry is the authored, half-open rectangle in game
 * pixels, relative to the stored origin (object 0). Presentation data only:
 * runtime visible/enabled/selected state comes from snapshots, never from here. */
typedef struct EnhancedObjectDef {
    uint16_t code;      /* (window index << 8) | object index: the source event code */
    uint8_t type;       /* Obj.type (byte 0x21) */
    uint16_t flags;     /* initial Obj.flags word at +0x24 (include/flags_ids.h) */
    int16_t x, y, w, h; /* window-relative rectangle */
    int16_t picture;    /* kind-2 id at +0x28 (type 6) or +0x2a (type 13 normal), or -1 */
    int16_t group;      /* Obj.group at +0x20, including 0; -1 would mean absent */
    int16_t color;      /* normal colour-table index at +0x26, or -1 */
    const char *text;   /* NUL-terminated DOS bytes at +0x2a (5/9/12) or +0x2e (16..18 format), or NULL */
    const uint8_t *payload; /* verbatim type-dependent bytes starting at +0x28, including saved handle bytes */
    uint16_t payload_size;  /* Obj.record_bytes (+0x22) minus 0x28 */
    int16_t stored_bounds[4]; /* Obj.rect +0x00: authored absolute left/top/right/bottom */
    int16_t layout[4];        /* Obj +0x08: four base terms added to references by _win_CalcObjElement */
    uint16_t operand[4];      /* Obj +0x10: object code for modes 1..4, window argument index for 5 */
    int16_t mode[4];          /* Obj +0x18: 0 zero base, 1..4 reference L/T/R/B, 5 window argument */
    int16_t selected_picture; /* selected kind-2 id at +0x28 for type 13, otherwise -1 */
    uint8_t selected_color;   /* raw selected palette at +0x27; can be outside the colour table */
} EnhancedObjectDef;
typedef struct EnhancedWindowDef {
    uint16_t id;        /* window index << 8, e.g. 0x0100 */
    uint16_t flags;     /* Win.flags word at +0x1c (include/flags_ids.h) */
    int16_t w, h;       /* window extent (object 0) */
    unsigned count;     /* Win.count at +0x0c, index 0 is the window object itself */
    const EnhancedObjectDef *objects; /* sequential Obj records after 0x2c + count * 4 */
    int16_t purge;      /* kind 0 id 0x83 byte: 0 preload, nonzero on demand, -1 if no entry */
} EnhancedWindowDef;
/* Requires enhanced_assets_load to have succeeded. NULL when the window is absent. */
const EnhancedWindowDef *enhanced_window_def(unsigned window_id);
const EnhancedObjectDef *enhanced_object_def(unsigned code);
/* Colour-table entry (kind 0 id 0x81) as shipped, 6 bytes; NULL when out of range. */
const uint8_t *enhanced_window_colour(unsigned index);
/* First three words of kind 0 id 0x80 (preload loop limit, colours, groups). */
unsigned enhanced_window_count(void);
unsigned enhanced_window_colour_count(void);
unsigned enhanced_window_group_count(void);
/* Kind 9 display-mode record. A non-sentinel entry replaces object zero's
 * layout[4] on load and affects computed bounds at the next win_Recalc.
 * Returns NULL when the record or override is absent. */
const int16_t *enhanced_window_layout_override(unsigned display_mode, unsigned window_id);
#endif
