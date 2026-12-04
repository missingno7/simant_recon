#include "canonical_graphics_data.h"
extern void (*driver_callback_table[25])();
#include "graphics_s00_map_tables.h"

#include "graphics.h"
#include "graphics_bitmap_source.h"

#include <string.h>
#include <stdlib.h>

/* Proven symbolic targets of the two words read at gfx_planar_pack2_patterns + FC:
 * DispatchS00[0].segment and DispatchS00[1].offset. The canonical value is
 * the fresh working link documented in the map-cache investigation, not an
 * alternative original oracle. No executable data or host pointer is read. */
enum {
    ORIGINAL_RASTER_SEGMENT = 0x31ad,
    CANONICAL_RASTER_SEGMENT = 0x3075,
    ORIGINAL_640_TABLE_OFFSET = 0x1f9e,
    ORIGINAL_DISPATCH_OFFSET = 0x2098,
    SMALL_FONT_CALLBACK_OFFSET = 0x166a,
    REFERENCE_LOAD_PARAGRAPH = 0x0824
};
const SimS00MapDosLayout sim_s00_map_original_reference = {
    ORIGINAL_RASTER_SEGMENT, SMALL_FONT_CALLBACK_OFFSET, REFERENCE_LOAD_PARAGRAPH
};
static SimS00MapDosLayout s_dos_layout;
static int s_dos_layout_bound;

void sim_s00_map_unbind_dos_layout(void)
{
    memset(&s_dos_layout, 0, sizeof(s_dos_layout));
    s_dos_layout_bound = 0;
}

SimS00MapTableStatus sim_s00_map_bind_dos_layout(const SimS00MapDosLayout *layout)
{
    sim_s00_map_unbind_dos_layout();
    if (layout == NULL)
        return SIM_S00_MAP_TABLE_BAD_ARGUMENT;
    if ((layout->raster_segment != ORIGINAL_RASTER_SEGMENT &&
         layout->raster_segment != CANONICAL_RASTER_SEGMENT) ||
        layout->next_callback_offset != SMALL_FONT_CALLBACK_OFFSET)
        return SIM_S00_MAP_TABLE_UNSUPPORTED_LAYOUT;
    s_dos_layout = *layout;
    s_dos_layout_bound = 1;
    return SIM_S00_MAP_TABLE_OK;
}

/* The original lookup rows are described here as visual dither tokens rather
 * than copied object bytes. A token selects the bit pattern contributed by a
 * source map color to one EGA plane. */
typedef enum SimDitherToken {
    DITHER_CLEAR = 0,
    DITHER_SOLID,
    DITHER_EVEN,
    DITHER_ODD
} SimDitherToken;

typedef struct SimDitherColor {
    SimDitherToken plane[4];
} SimDitherColor;

#define C(a,b,c,d) {{a,b,c,d}}
static const SimDitherColor s_table_640[25] = {
    C(DITHER_CLEAR,DITHER_CLEAR,DITHER_CLEAR,DITHER_CLEAR),
    C(DITHER_SOLID,DITHER_CLEAR,DITHER_CLEAR,DITHER_CLEAR),
    C(DITHER_CLEAR,DITHER_SOLID,DITHER_CLEAR,DITHER_CLEAR),
    C(DITHER_SOLID,DITHER_SOLID,DITHER_CLEAR,DITHER_CLEAR),
    C(DITHER_CLEAR,DITHER_CLEAR,DITHER_SOLID,DITHER_CLEAR),
    C(DITHER_SOLID,DITHER_CLEAR,DITHER_SOLID,DITHER_CLEAR),
    C(DITHER_CLEAR,DITHER_SOLID,DITHER_SOLID,DITHER_CLEAR),
    C(DITHER_SOLID,DITHER_SOLID,DITHER_SOLID,DITHER_CLEAR),
    C(DITHER_CLEAR,DITHER_CLEAR,DITHER_CLEAR,DITHER_SOLID),
    C(DITHER_SOLID,DITHER_CLEAR,DITHER_CLEAR,DITHER_SOLID),
    C(DITHER_CLEAR,DITHER_SOLID,DITHER_CLEAR,DITHER_SOLID),
    C(DITHER_SOLID,DITHER_SOLID,DITHER_CLEAR,DITHER_SOLID),
    C(DITHER_CLEAR,DITHER_CLEAR,DITHER_SOLID,DITHER_SOLID),
    C(DITHER_SOLID,DITHER_CLEAR,DITHER_SOLID,DITHER_SOLID),
    C(DITHER_CLEAR,DITHER_SOLID,DITHER_SOLID,DITHER_SOLID),
    C(DITHER_SOLID,DITHER_SOLID,DITHER_SOLID,DITHER_SOLID),
    C(DITHER_SOLID,DITHER_EVEN,DITHER_CLEAR,DITHER_EVEN),
    C(DITHER_SOLID,DITHER_EVEN,DITHER_CLEAR,DITHER_EVEN),
    C(DITHER_SOLID,DITHER_CLEAR,DITHER_CLEAR,DITHER_CLEAR),
    C(DITHER_EVEN,DITHER_ODD,DITHER_CLEAR,DITHER_CLEAR),
    C(DITHER_CLEAR,DITHER_SOLID,DITHER_CLEAR,DITHER_CLEAR),
    C(DITHER_ODD,DITHER_SOLID,DITHER_CLEAR,DITHER_CLEAR),
    C(DITHER_SOLID,DITHER_SOLID,DITHER_CLEAR,DITHER_CLEAR),
    C(DITHER_EVEN,DITHER_EVEN,DITHER_ODD,DITHER_CLEAR),
    C(DITHER_CLEAR,DITHER_CLEAR,DITHER_SOLID,DITHER_CLEAR)
};
static const SimDitherColor s_table_320[25] = {
    C(DITHER_SOLID,DITHER_SOLID,DITHER_SOLID,DITHER_SOLID),
    C(DITHER_CLEAR,DITHER_SOLID,DITHER_SOLID,DITHER_SOLID),
    C(DITHER_CLEAR,DITHER_CLEAR,DITHER_SOLID,DITHER_SOLID),
    C(DITHER_CLEAR,DITHER_CLEAR,DITHER_SOLID,DITHER_CLEAR),
    C(DITHER_SOLID,DITHER_CLEAR,DITHER_SOLID,DITHER_SOLID),
    C(DITHER_SOLID,DITHER_CLEAR,DITHER_SOLID,DITHER_CLEAR),
    C(DITHER_SOLID,DITHER_CLEAR,DITHER_CLEAR,DITHER_CLEAR),
    C(DITHER_SOLID,DITHER_SOLID,DITHER_CLEAR,DITHER_SOLID),
    C(DITHER_CLEAR,DITHER_SOLID,DITHER_CLEAR,DITHER_SOLID),
    C(DITHER_CLEAR,DITHER_SOLID,DITHER_CLEAR,DITHER_CLEAR),
    C(DITHER_CLEAR,DITHER_SOLID,DITHER_SOLID,DITHER_CLEAR),
    C(DITHER_CLEAR,DITHER_SOLID,DITHER_SOLID,DITHER_CLEAR),
    C(DITHER_SOLID,DITHER_SOLID,DITHER_SOLID,DITHER_SOLID),
    C(DITHER_SOLID,DITHER_SOLID,DITHER_SOLID,DITHER_CLEAR),
    C(DITHER_CLEAR,DITHER_CLEAR,DITHER_CLEAR,DITHER_SOLID),
    C(DITHER_CLEAR,DITHER_CLEAR,DITHER_CLEAR,DITHER_CLEAR),
    C(DITHER_CLEAR,DITHER_SOLID,DITHER_SOLID,DITHER_ODD),
    C(DITHER_CLEAR,DITHER_SOLID,DITHER_SOLID,DITHER_ODD),
    C(DITHER_CLEAR,DITHER_SOLID,DITHER_SOLID,DITHER_SOLID),
    C(DITHER_CLEAR,DITHER_EVEN,DITHER_SOLID,DITHER_SOLID),
    C(DITHER_CLEAR,DITHER_CLEAR,DITHER_SOLID,DITHER_SOLID),
    C(DITHER_CLEAR,DITHER_CLEAR,DITHER_SOLID,DITHER_EVEN),
    C(DITHER_CLEAR,DITHER_CLEAR,DITHER_SOLID,DITHER_CLEAR),
    C(DITHER_ODD,DITHER_CLEAR,DITHER_SOLID,DITHER_ODD),
    C(DITHER_SOLID,DITHER_CLEAR,DITHER_SOLID,DITHER_SOLID)
};
#undef C

static uint8_t dither_byte(SimDitherToken token)
{
    switch (token) {
    case DITHER_CLEAR: return 0x00;
    case DITHER_SOLID: return 0xff;
    case DITHER_EVEN: return 0x55;
    case DITHER_ODD: return 0xaa;
    default: return 0;
    }
}

static uint8_t lookup_byte(const SimDitherColor *table, uint8_t color,
                           unsigned plane)
{
    if (color == 0xff) {
        /* Two SHL AL,1 wrap FF to FC. Four XLATs increment BX, crossing
         * two bytes into slot 0. MZ relocation adds the load paragraph to
         * its segment word; the following callback offset is not relocated. */
        uint8_t index = (uint8_t)(color << 1);
        unsigned dispatch_byte;
        uint16_t word;
        index = (uint8_t)(index << 1);
        /* The two admitted layouts have the same table/dispatch spacing. */
        dispatch_byte = ORIGINAL_640_TABLE_OFFSET + index + plane -
                        ORIGINAL_DISPATCH_OFFSET;
        word = dispatch_byte < 4 ?
            (uint16_t)(s_dos_layout.raster_segment + s_dos_layout.load_paragraph) :
            s_dos_layout.next_callback_offset;
        return (uint8_t)(word >> ((dispatch_byte & 1u) * 8u));
    }
    return dither_byte(table[color].plane[plane]);
}

static SimS00MapTableStatus check_colors(const uint8_t *source, size_t count,
                                         int table_640)
{
    size_t i;
    for (i = 0; i < count; ++i) {
        if (source[i] < 25)
            continue;
        if (source[i] != 0xff || !table_640)
            return SIM_S00_MAP_TABLE_UNSUPPORTED_COLOR;
        if (!s_dos_layout_bound)
            return SIM_S00_MAP_TABLE_LAYOUT_UNBOUND;
    }
    return SIM_S00_MAP_TABLE_OK;
}

static SimS00MapTableStatus check_spans(const uint8_t *source, size_t source_size,
                                        size_t need_source,
                                        uint8_t *destination, size_t destination_size,
                                        size_t need_destination)
{
    if (source == NULL || destination == NULL)
        return SIM_S00_MAP_TABLE_BAD_ARGUMENT;
    if (source_size != need_source || destination_size != need_destination)
        return SIM_S00_MAP_TABLE_BAD_SPAN;
    return SIM_S00_MAP_TABLE_OK;
}

static SimS00MapTableStatus expand_4lane(const uint8_t *source, size_t source_size,
                                         uint8_t *destination, size_t destination_size,
                                         const SimDitherColor *table,
                                         size_t source_pixels, size_t output_size)
{
    size_t i;
    size_t groups = source_pixels / 2u;
    SimS00MapTableStatus status = check_spans(source, source_size, source_pixels,
                                               destination, destination_size,
                                               output_size);
    if (status != SIM_S00_MAP_TABLE_OK)
        return status;
    status = check_colors(source, source_pixels, 1);
    if (status != SIM_S00_MAP_TABLE_OK)
        return status;
    memset(destination, 0, output_size);
    for (i = 0; i < groups; ++i) {
        unsigned lane;
        for (lane = 0; lane < 4; ++lane) {
            uint8_t first = lookup_byte(table, source[2u * i], lane);
            uint8_t second = lookup_byte(table, source[2u * i + 1u], lane);
            uint8_t first_rotated = (uint8_t)((first << 1) | (first >> 7));
            uint8_t second_rotated = (uint8_t)((second << 1) | (second >> 7));
            size_t offset = (size_t)lane * groups + i;
            size_t rotated_offset = 4u * groups + offset;
            destination[offset] = (uint8_t)((first & 0xf0u) | (second & 0x0fu));
            destination[rotated_offset] = (uint8_t)((first_rotated & 0xf0u) |
                                                    (second_rotated & 0x0fu));
            destination[8u * groups + offset] = destination[offset];
            destination[12u * groups + offset] = destination[rotated_offset];
        }
    }
    return SIM_S00_MAP_TABLE_OK;
}

static SimS00MapTableStatus expand_2bit(const uint8_t *source, size_t source_size,
                                        uint8_t *destination, size_t destination_size,
                                        const SimDitherColor *table,
                                        size_t source_pixels, size_t pixels_per_byte,
                                        size_t output_size)
{
    static const uint8_t masks[4] = {0xc0, 0x30, 0x0c, 0x03};
    size_t i;
    size_t groups = source_pixels / pixels_per_byte;
    SimS00MapTableStatus status = check_spans(source, source_size, source_pixels,
                                               destination, destination_size,
                                               output_size);
    if (status != SIM_S00_MAP_TABLE_OK)
        return status;
    status = check_colors(source, source_pixels, 0);
    if (status != SIM_S00_MAP_TABLE_OK)
        return status;
    memset(destination, 0, output_size);
    for (i = 0; i < groups; ++i) {
        size_t n;
        for (n = 0; n < pixels_per_byte; ++n) {
            unsigned plane;
            for (plane = 0; plane < 4; ++plane) {
                uint8_t pattern = dither_byte(table[source[i * pixels_per_byte + n]]
                                              .plane[plane]);
                size_t index = (size_t)plane * groups + i;
                destination[index] |= (uint8_t)(pattern & masks[n]);
            }
        }
        /* The assembly duplicates each generated horizontal row into the
         * second half of the destination image. */
        for (unsigned plane = 0; plane < 4; ++plane) {
            size_t offset = (size_t)plane * groups + i;
            destination[4u * groups + offset] = destination[offset];
        }
    }
    return SIM_S00_MAP_TABLE_OK;
}

static SimS00MapTableStatus map_four_plane(const uint8_t *source, size_t source_size,
                                           uint8_t *destination, size_t destination_size,
                                           int small)
{
    const SimDitherColor *table = s_table_640;
    /* Assembly's four-cell packer emits a pair of 4-plane rows. */
    return expand_4lane(source, source_size, destination, destination_size,
                        table, small ? 64u : 128u,
                        small ? 0x200u : 0x400u);
}

SimS00MapTableStatus sim_s00_map_0000(const uint8_t *source, size_t source_size,
                                      uint8_t *destination, size_t destination_size)
{
    return map_four_plane(source, source_size, destination, destination_size, 0);
}

SimS00MapTableStatus sim_s00_map_0137(const uint8_t *source, size_t source_size,
                                      uint8_t *destination, size_t destination_size)
{
    return map_four_plane(source, source_size, destination, destination_size, 1);
}

SimS00MapTableStatus sim_s00_map_026A(const uint8_t *source, size_t source_size,
                                      uint8_t *destination, size_t destination_size)
{
    return expand_2bit(source, source_size, destination, destination_size,
                       s_table_320, 128u, 4u, 0x100u);
}

SimS00MapTableStatus sim_s00_map_03A9(const uint8_t *source, size_t source_size,
                                      uint8_t *destination, size_t destination_size)
{
    return expand_2bit(source, source_size, destination, destination_size,
                       s_table_320, 64u, 4u, 0x80u);
}

static SimS00MapTableStatus expand_minimap(const uint8_t *source, size_t source_size,
                                           uint8_t *destination, size_t destination_size,
                                           SimS00MapTableProfile profile,
                                           size_t source_pixels, size_t columns,
                                           size_t output_size)
{
    static const uint8_t bit_masks[8] = {0x80,0x40,0x20,0x10,0x08,0x04,0x02,0x01};
    const SimDitherColor *table;
    size_t i;
    SimS00MapTableStatus status;
    if (profile == SIM_S00_MAP_TABLE_640)
        table = s_table_640;
    else if (profile == SIM_S00_MAP_TABLE_320)
        table = s_table_320;
    else
        return SIM_S00_MAP_TABLE_BAD_ARGUMENT;
    status = check_spans(source, source_size, source_pixels,
                         destination, destination_size, output_size);
    if (status != SIM_S00_MAP_TABLE_OK)
        return status;
    status = check_colors(source, source_pixels, profile == SIM_S00_MAP_TABLE_640);
    if (status != SIM_S00_MAP_TABLE_OK)
        return status;
    memset(destination, 0, output_size);
    for (i = 0; i < source_pixels; ++i) {
        size_t column = i / 8u;
        unsigned position = (unsigned)(i & 7u);
        unsigned plane;
        for (plane = 0; plane < 4; ++plane) {
            uint8_t pattern = lookup_byte(table, source[i], plane);
            destination[(size_t)plane * columns + column] |=
                (uint8_t)(pattern & bit_masks[position]);
        }
    }
    return SIM_S00_MAP_TABLE_OK;
}

SimS00MapTableStatus sim_s00_map_04D8(const uint8_t *source, size_t source_size,
                                      uint8_t *destination, size_t destination_size,
                                      SimS00MapTableProfile profile)
{
    return expand_minimap(source, source_size, destination, destination_size,
                          profile, 128u, 16u, 64u);
}

SimS00MapTableStatus sim_s00_map_06A3(const uint8_t *source, size_t source_size,
                                      uint8_t *destination, size_t destination_size,
                                      SimS00MapTableProfile profile)
{
    return expand_minimap(source, source_size, destination, destination_size,
                          profile, 64u, 8u, 32u);
}

SimS00MapTableStatus sim_s00_map_transform_draw(
    SimGraphicsDriver *graphics, SimS00MapTableTransform transform,
    int16_t x, int16_t y, const uint8_t *source, size_t source_size)
{
    uint8_t planar[0x400];
    size_t planar_size;
    int16_t width;
    int16_t height;
    SimS00MapTableStatus status;
    SimS00MapTableProfile profile;

    if (graphics == NULL || source == NULL)
        return SIM_S00_MAP_TABLE_BAD_ARGUMENT;
    if ((*( SimGraphicsBitmapCallback *)(void *)&driver_callback_table[9]) == NULL || sim_graphics_source_owner() != graphics)
        return SIM_S00_MAP_TABLE_RENDERER_UNBOUND;
    profile = gfx_screen_width_pixels == 320 ? SIM_S00_MAP_TABLE_320 :
                                        SIM_S00_MAP_TABLE_640;
    switch (transform) {
    case SIM_S00_TRANSFORM_0000:
        planar_size = 0x400; width = 512; height = 4;
        status = sim_s00_map_0000(source, source_size, planar, planar_size);
        break;
    case SIM_S00_TRANSFORM_0137:
        planar_size = 0x200; width = 256; height = 4;
        status = sim_s00_map_0137(source, source_size, planar, planar_size);
        break;
    case SIM_S00_TRANSFORM_026A:
        planar_size = 0x100; width = 256; height = 2;
        status = sim_s00_map_026A(source, source_size, planar, planar_size);
        break;
    case SIM_S00_TRANSFORM_03A9:
        planar_size = 0x80; width = 128; height = 2;
        status = sim_s00_map_03A9(source, source_size, planar, planar_size);
        break;
    case SIM_S00_TRANSFORM_04D8:
        planar_size = 0x40; width = 128; height = 1;
        status = sim_s00_map_04D8(source, source_size, planar, planar_size,
                                  profile);
        break;
    case SIM_S00_TRANSFORM_06A3:
        planar_size = 0x20; width = 64; height = 1;
        status = sim_s00_map_06A3(source, source_size, planar, planar_size,
                                  profile);
        break;
    default:
        return SIM_S00_MAP_TABLE_BAD_ARGUMENT;
    }
    if (status != SIM_S00_MAP_TABLE_OK)
        return status;
    (*( SimGraphicsBitmapCallback *)(void *)&driver_callback_table[9])(x, y, (char *)planar, width, height);
    return graphics->last_status == SIM_GRAPHICS_OK ? SIM_S00_MAP_TABLE_OK :
        SIM_S00_MAP_TABLE_RENDERER_FAILED;
}

static void require_transform(SimS00MapTableStatus status)
{
    if (status != SIM_S00_MAP_TABLE_OK)
        abort();
}

void gfx_planar_map128_pack2(char *source, char *destination, int16_t source_width, int16_t count)
{
    (void)source_width;
    (void)count;
    require_transform(sim_s00_map_0000((const uint8_t *)source, 128,
                                        (uint8_t *)destination, 0x400));
}

void gfx_planar_map64_pack2(char *source, char *destination, int16_t source_width, int16_t count)
{
    (void)source_width;
    (void)count;
    require_transform(sim_s00_map_0137((const uint8_t *)source, 64,
                                        (uint8_t *)destination, 0x200));
}

void gfx_planar_map128_pack4(char *source, char *destination, int16_t source_width, int16_t count)
{
    (void)source_width;
    (void)count;
    require_transform(sim_s00_map_026A((const uint8_t *)source, 128,
                                        (uint8_t *)destination, 0x100));
}

void gfx_planar_map64_pack4(char *source, char *destination, int16_t source_width, int16_t count)
{
    (void)source_width;
    (void)count;
    require_transform(sim_s00_map_03A9((const uint8_t *)source, 64,
                                        (uint8_t *)destination, 0x80));
}

static SimS00MapTableProfile active_profile(void)
{
    SimGraphicsDriver *graphics = sim_graphics_source_owner();
    if (graphics == NULL)
        abort();
    return gfx_screen_width_pixels == 320 ? SIM_S00_MAP_TABLE_320 :
                                     SIM_S00_MAP_TABLE_640;
}

void gfx_planar_map128_pack8(char *source, char *destination)
{
    require_transform(sim_s00_map_04D8((const uint8_t *)source, 128,
                                        (uint8_t *)destination, 64,
                                        active_profile()));
}

void gfx_planar_map64_pack8(char *source, char *destination)
{
    require_transform(sim_s00_map_06A3((const uint8_t *)source, 64,
                                        (uint8_t *)destination, 32,
                                        active_profile()));
}
