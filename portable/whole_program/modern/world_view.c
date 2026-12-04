#include "portable/whole_program/enhanced/runtime.h"
#include "portable/whole_program/enhanced/assets.h"
#include "portable/whole_program/enhanced/world.h"
#include "world_view.h"
#include "portable/whole_program/platform/graphics_tile_upload.h"

#include <string.h>

typedef char **Handle;
typedef struct { int16_t x, y; } ModernPoint;

/* Canonical owners (root m0250, m015B, m00F8, S12 m384C). */
extern int16_t MapPlane;
extern int16_t TERRAINset;
extern int16_t tileWidth, tileHeight;
extern ModernPoint MapPnt;              /* MapPnt */
extern int16_t edit_view_columns_tiles, edit_view_rows_tiles;    /* editWidth, editHeight */
extern ModernRect editTileRect;               /* editTileRect */
extern uint8_t edit_current_terrain_tile;                        /* edit-draw scratch: ground tile */
extern uint16_t edit_current_life_tile;                       /* edit-draw scratch: life code */
extern Handle edit_life_tiles_handle, edit_life_alt_tiles_handle;     /* life sprite banks: objects 13, 14 */
extern int16_t spider_redraw_tile_left, spider_redraw_tile_top;    /* spider cells, 500 = none */
extern char *editMessage;                          /* edit view status message */
extern ModernRect map_viewport_rect;               /* mapTileRect */
extern int16_t mapXsize, mapYsize;    /* mapXsize, mapYsize */
extern int16_t map_side_margin_pixels;                  /* just */
extern int16_t multiplier;                  /* multiplier */
extern void DoCalcTile(int16_t x, int16_t y);

void modern_world_view(ModernWorldView *view)
{
    if(enhanced_world_enabled()) {
        const EnhancedSnapshot *f=enhanced_snapshot();memset(view,0,sizeof(*view));
        if(!f)return;
        const EnhancedWorldSnapshot *w=&f->world;
        view->plane=w->plane;view->columns=w->plane<2?128:64;view->rows=64;
        view->tile_width=view->tile_height=16;view->terrain_set=w->terrain_set;
        view->origin_x=w->origin.x;view->origin_y=w->origin.y;
        memcpy(&view->view_rect,&w->hidden_viewport,sizeof(view->view_rect));
        view->view_columns=(view->view_rect.right-view->view_rect.left)/16;
        view->view_rows=(view->view_rect.bottom-view->view_rect.top+15)/16;
        return;
    }
    view->plane = MapPlane;
    view->columns = MapPlane < 2 ? 128 : 64;
    view->rows = 64;
    view->tile_width = tileWidth;
    view->tile_height = tileHeight;
    view->terrain_set = TERRAINset;
    view->origin_x = MapPnt.x;
    view->origin_y = MapPnt.y;
    view->view_columns = edit_view_columns_tiles;
    view->view_rows = edit_view_rows_tiles;
    view->view_rect = editTileRect;
}

/* DoCalcTile reads the plane's map, life and scent arrays and writes only
 * the edit-draw scratch pair edit_current_terrain_tile/edit_current_life_tile (m0250.c:891-992). Restoring the
 * pair makes the call read-only, also when a presentation runs between the
 * canonical decode and its compositor call. */
void modern_world_cell(int x, int y, ModernCell *cell)
{
    if(enhanced_world_enabled()) {
        const EnhancedSnapshot *f=enhanced_snapshot();
        enhanced_world_cell(f?&f->world:NULL,f?f->world.plane:0,x,y,cell);return;
    }
    uint8_t ground = edit_current_terrain_tile;
    uint16_t life = edit_current_life_tile;
    DoCalcTile((int16_t)(x - MapPnt.x), (int16_t)(y - MapPnt.y));
    cell->ground = edit_current_terrain_tile;
    cell->life = edit_current_life_tile;
    edit_current_terrain_tile = ground;
    edit_current_life_tile = life;
}

/* edit_draw_life_and_ground_tile's interpretation of a life code: sprite bank, record index
 * and recolouring mode (masks {0,3,1} by code>>7; 0xF0..0xFF use mode 0). */
static const uint8_t *life_record(unsigned code, int16_t *mask_mode)
{
    static const int16_t masks[3] = { 0, 3, 1 };
    Handle bank;
    if (code >= 0x380) { code -= 0x280; bank = edit_life_alt_tiles_handle; }
    else if (code >= 0x200) { code -= 0x200; bank = edit_life_tiles_handle; }
    else { code -= 0x100; bank = edit_life_alt_tiles_handle; }
    if (bank == NULL || *bank == NULL || (code >> 7) > 2) return NULL;
    *mask_mode = code >= 0xf0 && code <= 0xff ? masks[0] : masks[code >> 7];
    return (const uint8_t *)*bank + (code & 0x7fu) * 0xc0u;
}

uint32_t modern_world_cell_key(const ModernCell *cell)
{
    if(enhanced_world_enabled())return (uint32_t)cell->ground|(uint32_t)cell->life<<8;
    int16_t mode;
    uint32_t loaded = cell->life && life_record(cell->life, &mode) != NULL;
    return (uint32_t)cell->ground | (uint32_t)cell->life << 8 | loaded << 24;
}

int modern_world_cell_pixels(const ModernCell *cell, uint8_t pixels[256])
{
    if(enhanced_world_enabled()) {
        const EnhancedSnapshot *f=enhanced_snapshot();
        return f && enhanced_asset_cell(f->world.terrain_set,cell->ground,cell->life,pixels);
    }
    uint8_t ground[128], composed[128];
    const uint8_t *bits = ground, *record;
    int16_t mode = 0;
    unsigned row, x;
    if (!sim_graphics_tile_record(cell->ground, ground)) return 0;
    if (cell->life && (record = life_record(cell->life, &mode)) != NULL) {
        /* EGA/VGA (gfx_display_mode 0 and 8) composite with gfx_planar_compose_life_hires. */
        sim_graphics_tile_compose(ground, record, mode, SIM_GRAPHICS_TILE_COMPOSE_303F, composed);
        bits = composed;
    }
    /* Row-interleaved planar: per row, plane p's 16 pixels at bytes 2p, 2p+1. */
    for (row = 0; row < 16u; ++row)
        for (x = 0; x < 16u; ++x) {
            unsigned byte = x >> 3, bit = 7u - (x & 7u), plane, index = 0;
            for (plane = 0; plane < 4u; ++plane)
                index |= (unsigned)((bits[row * 8u + plane * 2u + byte] >> bit) & 1u) << plane;
            pixels[row * 16u + x] = (uint8_t)index;
        }
    return 1;
}

const char *modern_world_status_message(void)
{
    if(enhanced_world_enabled()) {const EnhancedSnapshot *f=enhanced_snapshot();return f&&f->world.status[0]?f->world.status:NULL;}
    return editMessage;
}

int modern_world_spider_cells(int *left, int *top)
{
    if (spider_redraw_tile_left == 500 || MapPlane != 1) return 0;
    *left = spider_redraw_tile_left;
    *top = spider_redraw_tile_top;
    return 1;
}

void modern_overview_view(ModernOverviewView *view)
{
    if(enhanced_world_enabled()) {
        const EnhancedSnapshot *f=enhanced_snapshot();memset(view,0,sizeof(*view));if(!f)return;
        memcpy(&view->tiles,&f->overview.tiles,sizeof(view->tiles));
        view->cell_width=f->overview.cell_width;view->cell_height=f->overview.cell_height;
        view->pad=f->overview.pad;view->multiplier=f->overview.multiplier;return;
    }
    view->tiles = map_viewport_rect;
    view->cell_width = mapXsize;
    view->cell_height = mapYsize;
    view->pad = map_side_margin_pixels;
    view->multiplier = multiplier;
}
