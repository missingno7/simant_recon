/*
 * Draws and updates the detailed ant view, including tiles, the spider, speech balloons and
 * graphs. It also contains tile loading, EMS tile cache setup and editor event handling.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 0250; partial original translation unit.
 * Windows: mixed (ANTEDIT, _TEXT), from recorded function pairs.
 * Functions not yet exact: DoCalcTile, DrawBalloons.
 * Statement grouping and layout are inferred from /Zi relocation order.
 * Steered functions: edit_redraw_changed_tile.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * edit_post_update_noop: root:0250:0ED2 is empty.
 */


#include "game_ids.h"
#include "yard_ids.h"
#include "pictures_ids.h"
#include "windows_ids.h"

#include "event.h"

typedef char far * far *Handle;

extern int far TileIsVisible(int plane, int x, int y);
extern int far edit_view_columns_tiles;
extern int far edit_view_rows_tiles;
extern int far edit_cached_life_tiles[30][40];

/* Editor tile width in screen pixels, initially 16. LoadTiles selects
 * 12 for display mode 2; other supported paths retain the 16-pixel view.
 * Used in tile rendering, balloon placement and mouse coordinate conversion.
 */
int tileWidth = 16;
/* Editor tile height in screen pixels, initially 16. LoadTiles selects
 * 12 for display mode 2; other supported paths retain the 16-pixel view.
 * Used in tile rendering, balloon placement and mouse coordinate conversion.
 */
int tileHeight = 16;
int g_19C2 = 13;
int g_19C4 = 7;
/* Borrowed editor-message string pointer, initially null. EditMessage
 * replaces it subject to edit_message_deadline; changed first-row tile
 * redraws print it and clear it after expiry. No text is owned by this cell.
 */
char far *editMessage = 0;
/* EditMessage stores TickCount plus duration times three halves, or LONG_MAX
 * for negative duration, and checks the indefinite sentinel before
 * replacement. DOS: root:15D9:009C EditMessage.
 */
long edit_message_deadline = 0;
/* EditMessage compares the old and new pointers and writes one here only on
 * change; the name does not infer an unseen renderer. DOS: root:15D9:009C
 * EditMessage.
 */
int edit_message_dirty = 1;
int g_19D0 = 0;
int g_19D2[8] = { 0, 0, 1, 1, 2, 2, 3, 3 };
int g_19E2[8] = { 4, 0, 5, 1, 6, 2, 7, 3 };

/* The cache is 30x40 words; in the pinned HCEGANT viewport domain, the
 * largest flat invalidation index is 1155. Synthetic index 1201 aliases
 * the spider image header outside that domain.
 */
/*
 * Invalidate the Life render cache for a visible tile using the supplied coordinates
 * directly as cache indices; it does not subtract the camera origin. The existing
 * adjacency note bounds the supported viewport domain.
 */
void far ZapEuMapAt(int plane, int x, int y)
{
    int h;
    int v;

    if (TileIsVisible(plane, x, y) == 1) {
        h = x;
        if (h >= 0 && h < edit_view_columns_tiles) {
            v = y;
            if (v >= 0 && v < edit_view_rows_tiles)
                edit_cached_life_tiles[v][h] = -1;
        }
    }
}

/*
 * Invalidate cached Life rendering over an inclusive viewport-relative tile rectangle; the
 * cache has a fixed 40-word row stride and writes are gated by current viewport
 * dimensions.
 */
void far InvalEuMap(int left, int top, int right, int bottom)
{
    int x;
    int i;
    int y;

    if (left < 0)
        left = 0;
    else if (right > 127)
        right = 127;
    if (top < 0)
        top = 0;
    else if (bottom > 63)
        bottom = 63;
    for (y = top; y <= bottom; y++) {
        i = y * 40 + left;
        for (x = left; x <= right; x++, i++)
            if (x >= 0 && x < edit_view_columns_tiles && y >= 0 && y < edit_view_rows_tiles)
                edit_cached_life_tiles[0][i] = -1;
    }
}

extern void far ems_free_handle(int handle);

/*
 * Free the tile EMS handle when present; the stored handle is not cleared.
 */
void far edit_free_tile_ems(void)
{
    if (g_19D0)
        ems_free_handle(g_19D0);
}

extern int far ems_initialize(void);
extern char far ems_version;
extern int far WinPrintf(char far *format, ...);
extern void far ems_query_page_counts(void);
extern int far ems_total_page_count;
extern int far ems_free_page_count;
extern void far ems_query_page_frame(void);
extern int far ems_allocate_pages(int pages);
extern void far ems_set_handle_name(int handle, char far *name);
extern int far atexit(void (far *func)(void));

/*C*/
/*
 * Reuse an existing tile EMS handle or allocate eight pages with EMS 4.0+, retain its page
 * frame/name and register shutdown cleanup; return whether EMS tile storage is available.
 */
int far edit_alloc_tile_ems(void)
{
    int ok;

    if (g_19D0 != 0)
        return 1;
    if (ems_initialize() && ems_version >= 0x40) {
        WinPrintf("\nEMS version: %x", ems_version);
        ems_query_page_counts();
        WinPrintf("\ntotal pages: %d", ems_total_page_count);
        WinPrintf("\nfree  pages: %d", ems_free_page_count);
        if (ems_free_page_count >= 8) {
            ems_query_page_frame();
            g_19D0 = ems_allocate_pages(8);
            ems_set_handle_name(g_19D0, "TILESXXX");
            atexit(edit_free_tile_ems);
            return 1;
        }
    }
    return 0;
}

extern Handle far edit_life_alt_tiles_handle;
extern void far db_ReleaseHandle(char far * handle);
extern Handle far edit_life_tiles_handle;

/*
 * Release both retained Life tile resources and clear their handles.
 */
void far edit_release_life_tiles(void)
{
    if (edit_life_alt_tiles_handle) {
        db_ReleaseHandle(edit_life_alt_tiles_handle);
        edit_life_alt_tiles_handle = 0;
    }
    if (edit_life_tiles_handle) {
        db_ReleaseHandle(edit_life_tiles_handle);
        edit_life_tiles_handle = 0;
    }
}

static int g_1A2E = -1;

extern int far TERRAINset;
extern char near gfx_display_mode;
extern char far * far res_load_firm_object(int object, int kind);
extern Handle far edit_uploaded_tiles_handle;
extern void far gfx_planar_upload_tiles(char far *p, unsigned seg, int n);
extern void far gfx_planar_upload_plane(char far *p, unsigned seg, int page, unsigned n);
extern void far db_PurgeObject(int object, int kind);
extern Handle far edit_terrain_tiles_handle;
extern void far mem_Free(Handle h);
extern void far db_UnhookObject(int object, int kind);

/*
 * When the cached selector changes, store TERRAINset and load/upload the matching terrain
 * artwork. TERRAINset is also read by game rules, so this resource operation changes
 * logical terrain state.
 */
void far edit_load_terrain_tiles(int set)
{
    int i;

    if (g_1A2E == set)
        return;
    g_1A2E = set;
    TERRAINset = set;
    if ((gfx_display_mode & 1) || gfx_display_mode == 2) {
        if (edit_terrain_tiles_handle)
            mem_Free(edit_terrain_tiles_handle);
        edit_terrain_tiles_handle = res_load_firm_object(10 - set, 9);
        db_UnhookObject(10 - set, 9);
    } else {
        if (g_19D0 == 0)
            edit_release_life_tiles();
        edit_uploaded_tiles_handle = res_load_firm_object(10 - set, 9);
        gfx_planar_upload_tiles(*edit_uploaded_tiles_handle, 0xa000, 0x100);
        for (i = 0; i < 4; i++)
            gfx_planar_upload_plane(*edit_uploaded_tiles_handle + (i << 13), 0xc000, i, 0x2000);
        db_PurgeObject(10 - set, 9);
    }
}

extern int far Barrier;

/*
 * For terrain overlays, select house/yard resources and set the movement Barrier to
 * 0x90/0x50 respectively; the resource selector and collision threshold are coupled.
 */
void far OverlayTileSet(int type, int id)
{
    if (type == 0) {
        if (id == TILESET_HOUSE) {
            edit_load_terrain_tiles(1);
            Barrier = 0x90;
        } else if (id == TILESET_YARD) {
            edit_load_terrain_tiles(0);
            Barrier = 0x50;
        }
    }
}

extern int far edit_tile_renderer_kind;
extern char far * far res_load_with_alloc_type(int object, int kind, int type);
extern long far mem_Size(Handle h);
extern int far mem_handle_above_ems_boundary(Handle h);
extern Handle far Ralloc(long size, int flags, char far *name);
extern char far * far mem_Lock(Handle h);
extern void far * far _fmemcpy(void far *dest, void far *src, unsigned n);
extern void far ems_save_handle_map(int handle);
extern void far ems_map_multiple_pages(int handle, int n, int far *map);
extern char far * far ems_page_frame_pointer;
extern void far ems_restore_handle_map(int handle);
extern Handle far mem_Unlock(Handle h);

/*
 * Initialize terrain/Life tile handles and select the display renderer; planar modes may
 * stage six Life resources in EMS, while Tandy sets 12-pixel tiles.
 */
void far LoadTiles(void)
{
    int i;
    unsigned n;
    Handle h;
    char far *p;

    edit_life_alt_tiles_handle = 0;
    edit_life_tiles_handle = 0;
    edit_terrain_tiles_handle = 0;
    edit_load_terrain_tiles(0);
    switch (gfx_display_mode) {
    case 0:
    case 8:
        edit_alloc_tile_ems();
    case 4:
        edit_tile_renderer_kind = 1;
        if (g_19D0) {
            for (i = 0; i < 6; i++) {
                edit_life_tiles_handle = res_load_with_alloc_type(i + 15, 9, 1);
                n = mem_Size(edit_life_tiles_handle);
                if (mem_handle_above_ems_boundary(edit_life_tiles_handle)) {
                    h = Ralloc((long)n, 9, "emstiles");
                    p = mem_Lock(h);
                    _fmemcpy(p, mem_Lock(edit_life_tiles_handle), n);
                } else {
                    h = 0;
                    p = mem_Lock(edit_life_tiles_handle);
                }
                ems_save_handle_map(g_19D0);
                ems_map_multiple_pages(g_19D0, 4, i < 3 ? g_19D2 : g_19E2);
                _fmemcpy(ems_page_frame_pointer + i % 3 * 0x5000, p, n);
                ems_restore_handle_map(g_19D0);
                mem_Unlock(edit_life_tiles_handle);
                if (h) {
                    mem_Unlock(h);
                    mem_Free(h);
                }
                db_PurgeObject(i + 15, 9);
            }
            edit_life_tiles_handle = 0;
        }
        break;
    case 2:
        tileWidth = tileHeight = 12;
        edit_tile_renderer_kind = 2;
        break;
    case 3:
    case 5:
    case 7:
        edit_tile_renderer_kind = 3;
        break;
    }
}

extern void far * far _fmemset(void far *dest, int c, unsigned n);

/*
 * Mark all 1,200 cached Life tile words invalid so subsequent Edit rendering reconstructs
 * them.
 */
void far edit_invalidate_life_cache(void)
{
    _fmemset(edit_cached_life_tiles, -1, 0x960);
}

extern int far MapPlane;

/*
 * Save the EMS map and map the four tile pages selected by MapPlane.
 */
void far edit_map_tile_ems_for_plane(void)
{
    if (g_19D0) {
        ems_save_handle_map(g_19D0);
        if (MapPlane < MAP_PLANE_BLACK_NEST)
            ems_map_multiple_pages(g_19D0, 4, g_19D2);
        else
            ems_map_multiple_pages(g_19D0, 4, g_19E2);
    }
}

/*
 * Restore the prior EMS mapping when the tile EMS handle is present.
 */
void far edit_restore_tile_ems_map(void)
{
    if (g_19D0)
        ems_restore_handle_map(g_19D0);
}

/*
 * Choose surface or nest Life tile resources when EMS is absent, releasing the other set;
 * otherwise map the plane's EMS tile pages.
 */
void far edit_prepare_life_tiles(int which)
{
    if (g_19D0 == 0) {
        if (which == 1) {
            if (edit_life_alt_tiles_handle) {
                db_ReleaseHandle(edit_life_alt_tiles_handle);
                edit_life_alt_tiles_handle = 0;
            }
            if (edit_life_tiles_handle == 0)
                edit_life_tiles_handle = res_load_firm_object(13, 9);
        } else {
            if (edit_life_tiles_handle) {
                db_ReleaseHandle(edit_life_tiles_handle);
                edit_life_tiles_handle = 0;
            }
            if (edit_life_alt_tiles_handle == 0)
                edit_life_alt_tiles_handle = res_load_firm_object(14, 9);
        }
    } else
        edit_map_tile_ems_for_plane();
}

extern unsigned char near edit_current_terrain_tile;
extern void far Punt(char far *format, ...);
extern unsigned near edit_current_life_tile;
extern void far gfx_planar_draw_life_ems(int x, int y, int col, int row, char far *p);
extern void far gfx_planar_draw_life_320(int x, int y, int col, int row, char far *p, int mask);
extern void far gfx_planar_draw_life_hires(int x, int y, int col, int row, char far *p, int mask);
extern void far gfx_tandy_draw_life_tile(int x, int y, char far *tile, char far *life, int mask);
extern void far gfx_mono_draw_life_tile(int x, int y, char far *tile, char far *life, int n);

/*
 * Draw the current life image over its ground tile, selecting the active display backend.
 */
void far edit_draw_life_and_ground_tile(int x, int y)
{
    static int masks[3] = { 0, 3, 1 };
    int row;
    int col;
    int flip;
    int mask;
    char far *base;

    row = edit_current_terrain_tile >> 6;
    col = ((edit_current_terrain_tile & 0x3f) - 0x80) << 7;
    if (edit_current_terrain_tile >= 0x100)
        Punt("Tile >= 256 in PutLifeAndTile");
    if (edit_current_life_tile >= 0x380) {
        edit_current_life_tile -= 0x280;
        flip = 0;
    } else if (edit_current_life_tile >= 0x300) {
        edit_current_life_tile -= 0x200;
        flip = 1;
    } else if (edit_current_life_tile >= 0x200) {
        edit_current_life_tile -= 0x200;
        flip = 1;
    } else {
        edit_current_life_tile -= 0x100;
        flip = 0;
    }
    if (g_19D0 && edit_tile_renderer_kind == 1) {
        gfx_planar_draw_life_ems(x & ~0xf, y, col, row, ems_page_frame_pointer + edit_current_life_tile * 0xa0);
        return;
    }
    base = *(flip == 1 ? edit_life_tiles_handle : edit_life_alt_tiles_handle);
    if (edit_current_life_tile >= 0xf0 && edit_current_life_tile <= 0xff)
        mask = masks[0];
    else
        mask = masks[edit_current_life_tile >> 7];
    if (edit_tile_renderer_kind == 1) {
        if (gfx_display_mode == 4)
            gfx_planar_draw_life_320(x & ~0xf, y, col, row, base + (edit_current_life_tile & 0x7f) * 0xc0, mask);
        else
            gfx_planar_draw_life_hires(x & ~0xf, y, col, row, base + (edit_current_life_tile & 0x7f) * 0xc0, mask);
    } else if (edit_tile_renderer_kind == 2)
        gfx_tandy_draw_life_tile(x & ~1, y, *edit_terrain_tiles_handle + edit_current_terrain_tile * 0x48, base + (edit_current_life_tile & 0x7f) * 0x48, mask);
    else if (edit_tile_renderer_kind == 3)
        gfx_mono_draw_life_tile(x & ~7, y, *edit_terrain_tiles_handle + (edit_current_terrain_tile << 5), base + (edit_current_life_tile << 5), 0x3000 - ((edit_current_life_tile >> 7) << 12));
}

extern void far gfx_planar_compose_life_ems(int col, int row, char far *p);
extern void far gfx_planar_compose_life_320(int col, int row, char far *p, int mask);
extern void far gfx_planar_compose_life_hires(int col, int row, char far *p, int mask);
extern void far gfx_tandy_compose_life_tile(char far *tile, char far *life, int mask);
extern void far gfx_mono_compose_life_tile(char far *tile, char far *life, int n);

/*
 * Decode the current Life sprite index into its resource/flip/mask and compose it with the
 * current terrain tile in the display scratch buffer; normalize the shared Life index as
 * part of drawing.
 */
void far edit_compose_life_tile(void)
{
    static int masks[3] = { 0, 3, 1 };
    int row;
    int col;
    int flip;
    int mask;
    char far *base;

    row = edit_current_terrain_tile >> 6;
    col = ((edit_current_terrain_tile & 0x3f) - 0x80) << 7;
    if (edit_current_terrain_tile >= 0x100)
        Punt("Tile >= 256 in PutLifeAndTile");
    if (edit_current_life_tile >= 0x380) {
        edit_current_life_tile -= 0x280;
        flip = 0;
    } else if (edit_current_life_tile >= 0x300) {
        edit_current_life_tile -= 0x200;
        flip = 1;
    } else if (edit_current_life_tile >= 0x200) {
        edit_current_life_tile -= 0x200;
        flip = 1;
    } else {
        edit_current_life_tile -= 0x100;
        flip = 0;
    }
    if (g_19D0 && edit_tile_renderer_kind == 1) {
        gfx_planar_compose_life_ems(col, row, ems_page_frame_pointer + edit_current_life_tile * 0xa0);
        return;
    }
    base = *(flip == 1 ? edit_life_tiles_handle : edit_life_alt_tiles_handle);
    if (edit_current_life_tile >= 0xf0 && edit_current_life_tile <= 0xff)
        mask = masks[0];
    else
        mask = masks[edit_current_life_tile >> 7];
    if (edit_tile_renderer_kind == 1) {
        if (gfx_display_mode == 4)
            gfx_planar_compose_life_320(col, row, base + (edit_current_life_tile & 0x7f) * 0xc0, mask);
        else
            gfx_planar_compose_life_hires(col, row, base + (edit_current_life_tile & 0x7f) * 0xc0, mask);
    } else if (edit_tile_renderer_kind == 2)
        gfx_tandy_compose_life_tile(*edit_terrain_tiles_handle + edit_current_terrain_tile * 0x48, base + (edit_current_life_tile & 0x7f) * 0x48, mask);
    else if (edit_tile_renderer_kind == 3)
        gfx_mono_compose_life_tile(*edit_terrain_tiles_handle + (edit_current_terrain_tile << 5), base + (edit_current_life_tile << 5), 0x3000 - ((edit_current_life_tile >> 7) << 12));
}

extern void (far * near gfx_put_cached_tile_hook)(int x, int y, int offset);
extern void (far * near gfx_put_picture_hook)(int x, int y, char far *p, int w, int h);

/*
 * Draw the current ground tile at pixel coordinates through the active display backend.
 */
void far edit_draw_ground_tile(int x, int y)
{
    if (edit_current_terrain_tile >= 0x100)
        Punt("PutTile grndTile > 0x100");
    switch (edit_tile_renderer_kind) {
    case 1:
        (*gfx_put_cached_tile_hook)(x, y, (edit_current_terrain_tile - 0x300) << 5);
        break;
    case 2:
        (*gfx_put_picture_hook)(x & ~1, y, *edit_terrain_tiles_handle + edit_current_terrain_tile * 0x48, 12, 12);
        break;
    case 3:
        (*gfx_put_picture_hook)(x & ~0xf, y, *edit_terrain_tiles_handle + (edit_current_terrain_tile << 5), 16, 16);
        break;
    }
}

extern void far gfx_planar_read_tile_plane(int row, int col);
extern char near gfx_row_scratch[];

/*
 * Copy the current terrain tile into the display scratch buffer through planar readback or
 * packed-memory copying.
 */
void far edit_copy_ground_tile(void)
{
    switch (edit_tile_renderer_kind) {
    case 1:
        gfx_planar_read_tile_plane(edit_current_terrain_tile >> 6, ((edit_current_terrain_tile & 0x3f) - 0x80) << 7);
        break;
    case 2:
        _fmemcpy(gfx_row_scratch, *edit_terrain_tiles_handle + edit_current_terrain_tile * 0x48, 0x48);
        break;
    case 3:
        _fmemcpy(gfx_row_scratch, *edit_terrain_tiles_handle + (edit_current_terrain_tile << 5), 0x20);
        break;
    }
}

extern void far clip_SetWin(int win);
extern void far processEdit(struct Event far *event);
extern void far OpenMiniMapWin(void);
extern void far DoWinHelp(int mode);
extern void far EditToolsMenu(void);
extern void far SetMapPlane(int plane);
extern void far GotoMyAnt(void);
extern void far GotoSpider(void);
extern void far GotoBQueen(void);
extern void far GotoRQueen(void);
extern int far GamePaused;
extern void far SetPause(int pause);
extern void far EditScentMenu(void);
extern void far DoHealthSetY(struct Event far *event);
extern void far DoWarnSetB(struct Event far *event);
extern void far clip_Off(void);

/*
 * Dispatch Edit clicks to player/tool actions, minimap/help, planes, focus, pause, scent
 * and warning thresholds. Called actions may alter simulation state and redraw-admitted
 * RNG.
 */
void far ProcEditEvent(struct Event far *event)
{
    clip_SetWin(WIN_EDIT);
    switch (event->code) {
    case 4:
    case 21:
        processEdit(event);
        break;
    case 5:
        OpenMiniMapWin();
        break;
    case 6:
        DoWinHelp(2);
        break;
    case 7:
        EditToolsMenu();
        break;
    case 8:
        SetMapPlane(MAP_PLANE_SURFACE);
        break;
    case 9:
        SetMapPlane(MAP_PLANE_BLACK_NEST);
        break;
    case 10:
        SetMapPlane(MAP_PLANE_RED_NEST);
        break;
    case 11:
        GotoMyAnt();
        break;
    case 12:
        GotoSpider();
        break;
    case 13:
        GotoBQueen();
        break;
    case 14:
        GotoRQueen();
        break;
    case 15:
        SetPause(GamePaused == GAME_RUNNING);
        break;
    case 16:
        EditScentMenu();
        break;
    case 17:
        DoHealthSetY(event);
        break;
    case 18:
        DoWarnSetB(event);
        break;
    }
    clip_Off();
}

int far edit_scroll_and_redraw(int a, int b);

/*
 * Apply a relative tile scroll through edit_scroll_and_redraw, discarding its result.
 */
void far edit_scroll_delta(int a, int b)
{
    edit_scroll_and_redraw(a, b);
}

#include "point.h"
typedef struct Point Pnt;

void far BoundEditPosition(void);
void far UpdateEdit(void);

#include "rect.h"

extern struct Rect far editTileRect;
extern void _fastcall win_GetObjRect(int obj, struct Rect far *rect);
extern Pnt far MapPnt;

/*
 * Apply a nonzero tile delta to MapPnt, clamp the saved origin and update Edit; return one
 * for any nonzero request even when clamping prevents displacement. Redraw logical effects
 * remain active.
 */
int far edit_scroll_and_redraw(int dx, int dy)
{
    unsigned long error;
    int i;
    unsigned long fraction;
    int unused;
    int yStep;
    int xStep;
    int xDistance;
    int yDistance;

    if (dx == 0) {
        if (dy == 0)
            return 0;
    }
    xDistance = dx;
    xStep = 1;
    yStep = 1;
    yDistance = dy;
    error = 0;
    if (xDistance < 0) {
        xDistance = -xDistance;
        xStep = -1;
    }
    if (yDistance < 0) {
        yDistance = -yDistance;
        yStep = -1;
    }
    if (yDistance >= xDistance) {
        fraction = ((unsigned long)xDistance << 16) / yDistance;
        for (i = 0; i < yDistance; i++) {
            MapPnt.y += yStep;
            error += fraction;
            if ((error >> 16) & 1) {
                MapPnt.x += xStep;
                error ^= 0x10000L;
            }
        }
        BoundEditPosition();
        UpdateEdit();
        return 1;
    } else {
        fraction = ((unsigned long)yDistance << 16) / xDistance;
        for (i = 0; i < xDistance; i++) {
            MapPnt.x += xStep;
            error += fraction;
            if ((error >> 16) & 1) {
                MapPnt.y += yStep;
                error ^= 0x10000L;
            }
        }
        BoundEditPosition();
        UpdateEdit();
        return 1;
    }
}

/*
 * Recompute Edit's pixel/tile geometry, invalidate its Life cache, mark ribbon dirty and
 * clamp the saved camera origin.
 */
void far win_EditChanged(void)
{
    win_GetObjRect(4, &editTileRect);
    edit_view_columns_tiles = (editTileRect.right - editTileRect.left) / tileWidth;
    edit_view_rows_tiles = (editTileRect.bottom - editTileRect.top) / tileHeight + 1;
    edit_invalidate_life_cache();
    edit_message_dirty = 1;
    BoundEditPosition();
}

extern void far win_Open(int win, ...);

/*
 * Open the Edit window with its retained plane and camera.
 */
void far OpenEditWindow(void)
{
    win_Open(WIN_EDIT);
}

/*
 * Invalidate all cached Life tiles and run the ordinary Edit update, including redraw-
 * admitted spider/balloon RNG and ribbon expiry.
 */
void far ForceUpdateEdit(void)
{
    edit_invalidate_life_cache();
    UpdateEdit();
}

/*
 * Force a complete Edit refresh, retaining its logical presentation/RNG effects during
 * modal animations.
 */
void far DoEditUpdateDraw(void)
{
    ForceUpdateEdit();
}

extern int _fastcall win_IsWinOpen(int win);
void far edit_render_viewport(void);
void far DrawEditGraphs(void);

/*
 * When Edit is open, regenerate its viewport and health bars; viewport rendering runs
 * spider/balloon selection and message expiry, so redraw admission affects shared S and
 * presentation state.
 */
void far UpdateEdit(void)
{
    if (win_IsWinOpen(WIN_EDIT)) {
        clip_SetWin(WIN_EDIT);
        edit_render_viewport();
        DrawEditGraphs();
        clip_Off();
    }
}

/*
 * Run the ordinary open-window Edit update and its logical presentation effects.
 */
void far UpdateEditWindow(void)
{
    UpdateEdit();
}

/*
 * Empty DOS post-Edit-update hook with no additional state or RNG effect.
 */
void far edit_post_update_noop(void)
{
}

extern int far CurGameType;
extern int far CurExpTool;
extern void _fastcall win_SetColorFromObjNum(int obj);
extern void _fastcall win_DrawBitMapAtObjNum(int obj, int id);

/*
 * On content flag 2, recompute/invalidate Edit geometry around viewport rendering and draw
 * the tool icon; rendering retains shared-S speech/palp selection and ribbon expiry.
 */
void far win_DrawEditWindow(int flags)
{
    int id;

    if (flags & 2) {
        win_EditChanged();
        edit_render_viewport();
        win_EditChanged();
        if (CurGameType == GAME_TYPE_EXPERIMENT)
            id = CurExpTool + PIC_EXPERIMENT_TOOL_ICON_BASE;
        else
            id = PIC_NORMAL_TOOL_ICON;
        win_SetColorFromObjNum(7);
        win_DrawBitMapAtObjNum(7, id);
    }
}

/*
 * Clamp the saved Edit origin to the viewport within 128 by 64 surface/Yard or 64 by 64
 * nest coordinates.
 */
void far BoundEditPosition(void)
{
    int limit;
    int ylimit;

    ylimit = 0x40;
    switch (MapPlane) {
    case MAP_PLANE_YARD:
    case MAP_PLANE_SURFACE:
        limit = 0x80;
        break;
    default:
        limit = 0x40;
    }
    if (MapPnt.x < 0)
        MapPnt.x = 0;
    else if (MapPnt.x + edit_view_columns_tiles > limit)
        MapPnt.x = limit - edit_view_columns_tiles;
    if (MapPnt.y < 0)
        MapPnt.y = 0;
    else if (MapPnt.y + edit_view_rows_tiles > ylimit)
        MapPnt.y = ylimit - edit_view_rows_tiles;
}

/*
 * Scroll toward a tile-centered Edit origin and clamp it; a nonzero scroll invokes
 * UpdateEdit and its logical presentation effects.
 */
void far CenterEdit(int x, int y)
{
    int width;

    switch (MapPlane) {
    case MAP_PLANE_YARD:
    case MAP_PLANE_SURFACE:
        width = 0x80;
        break;
    default:
        width = 0x40;
    }
    edit_scroll_delta(x - edit_view_columns_tiles / 2 - MapPnt.x, y - edit_view_rows_tiles / 2 - MapPnt.y);
    BoundEditPosition();
}

extern int far ELayerMode;
extern unsigned char far PherMapA[64][32];
extern unsigned char far PherMapBN[64][32];
extern unsigned char far PherMapBT[64][32];
extern unsigned char far PherMapRN[64][32];
extern unsigned char far PherMapRT[64][32];
extern unsigned char far MapA[128][64];
extern unsigned char far LifeA[128][64];
extern int far MeBase;
extern int far MeType;
extern int far MeEgg;
extern int far MeDir;
extern unsigned char far MapB[64][64];
extern unsigned char far LifeB[64][64];
extern unsigned char far MapR[64][64];
extern unsigned char far LifeR[64][64];

/* OPEN (unclaimed draft, kept in place for CONST/_DATA order and identifier counts):
 * residue: the original keeps the tile value v in [bp-2] (memory) and mx/my in SI/DI with a
 * 4-byte frame; here v wins SI.  Taking &v reproduces the allocation (not adopted).  The
 * sums fd_049A+fd_04C2(+fd_0496) load in the original order only with one declaration
 * between fd_049A and fd_04C2 (mod-17 symbol order). */
extern void (far * far gfx_mask_to_buffer_hook)(char far *src, char far *dst, int x, int y);


extern int far FootX;
extern int far FootY;

/*
 * Resolve viewport-relative coordinates to terrain and Life sprite indices, including
 * surface scent overlays and player head/tail/egg frames. Write render selectors only; no
 * RNG is consumed.
 */
void far DoCalcTile(int x, int y)
{
    int v;
    int mx;
    int my;

    mx = MapPnt.x + x;
    my = MapPnt.y + y;
    if (my > 0x3f) {
        mx += 0x40;
        my &= 0x3f;
    }
    edit_current_terrain_tile = 0;
    edit_current_life_tile = 0;
    switch (MapPlane) {
    case MAP_PLANE_YARD:
    case MAP_PLANE_SURFACE:
        mx &= 0x7f;
        switch (ELayerMode) {
        case MAP_PLANE_YARD:
            v = PherMapA[mx >> 1][my >> 1];
            break;
        case MAP_PLANE_SURFACE:
            v = PherMapBN[mx >> 1][my >> 1];
            break;
        case MAP_PLANE_BLACK_NEST:
            v = PherMapBT[mx >> 1][my >> 1];
            break;
        case MAP_PLANE_RED_NEST:
            v = PherMapRN[mx >> 1][my >> 1];
            break;
        case EDIT_SCENT_RED_TRAIL:
            v = PherMapRT[mx >> 1][my >> 1];
            break;
        default:
            goto noscent;
        }
        if (v > 0x10)
            edit_current_terrain_tile = ((v >> 4) & 0x1f) - 0x10;
        else
            edit_current_terrain_tile = 0;
noscent:
        if (edit_current_terrain_tile == 0)
            edit_current_terrain_tile = MapA[mx][my];
        v = LifeA[mx][my];
        if (v == 0)
            return;
        if (v == 0xff) {
            edit_current_life_tile = MeBase + MeType + 0x380;
            if (MeType < 8)
                edit_current_life_tile += MeEgg;
            else
                edit_current_life_tile += MeDir;
        } else if (v == 0xfe)
            edit_current_life_tile = MeBase + MeDir + MeType + 0x388;
        else
            edit_current_life_tile = v + 0x100;
        break;
    case MAP_PLANE_BLACK_NEST:
        mx &= 0x3f;
        edit_current_terrain_tile = MapB[mx][my] - 0x70;
        v = LifeB[mx][my];
        if (v == 0)
            return;
        switch (v) {
        case 0xfe:
            edit_current_life_tile = MeBase + MeDir + MeType + 0x308;
            break;
        case 0xff:
            edit_current_life_tile = MeBase + MeType + 0x300;
            if (MeType < 8)
                edit_current_life_tile += MeEgg;
            else
                edit_current_life_tile += MeDir;
            break;
        default:
            edit_current_life_tile = v + 0x200;
        }
        break;
    case MAP_PLANE_RED_NEST:
        mx &= 0x3f;
        edit_current_terrain_tile = MapR[mx][my] - 0x70;
        v = LifeR[mx][my];
        if (v == 0)
            return;
        switch (v) {
        case 0xfe:
            edit_current_life_tile = MeBase + MeDir + MeType + 0x308;
            break;
        case 0xff:
            edit_current_life_tile = MeBase + MeType + 0x300;
            if (MeType < 8)
                edit_current_life_tile += MeEgg;
            else
                edit_current_life_tile += MeDir;
            break;
        default:
            edit_current_life_tile = v + 0x200;
        }
        break;
    }
}


extern unsigned char far edit_cached_terrain_tiles[30 * 40];

/* STEERED: copying y through i selects the early DI load; the original locals are unknown.
 * The aggregate point keeps two frame words; one line holds both coordinates (/Zi records). */

/*
 * Recompute a viewport tile and redraw changed imagery, preserving the deferred-cache
 * sentinel.
 */
void far edit_redraw_changed_tile(int x, int y)
{
    Pnt absolute;
    int i;
    int row;

    i = y;
    row = i;
    absolute.x = MapPnt.x + x; absolute.y = MapPnt.y + row;
    if (x < 0 || row < 0 || x >= 40 || row >= 30)
        return;
    if (absolute.y > 0x3f)
        Punt("Y>MAXAY");
    DoCalcTile(x, row);
    i = row * 40 + x;
    if (edit_cached_life_tiles[0][i] == -2) {
        edit_cached_life_tiles[0][i]++;
        return;
    }
    if (edit_cached_life_tiles[0][i] != edit_current_life_tile || edit_cached_terrain_tiles[i] != edit_current_terrain_tile || (row == 0 && edit_message_dirty != 0)) {
        if (edit_current_life_tile)
            edit_draw_life_and_ground_tile(tileWidth * x + editTileRect.left, tileHeight * row + editTileRect.top);
        else
            edit_draw_ground_tile(tileWidth * x + editTileRect.left, row * tileHeight + editTileRect.top);
        edit_cached_life_tiles[0][i] = edit_current_life_tile;
        edit_cached_terrain_tiles[i] = edit_current_terrain_tile;
    }
}


extern void far clip_Push(void);
void far edit_set_viewport_clip(void);
extern long far TickCount(void);
extern void _fastcall win_SetColorNum(int color);
extern void far ui_draw_centered_clipped_text(char far *msg, struct Rect far *rect, int y);
void far PreDrawSpider(void);
void far PreDrawBalloons(void);
extern int far spider_redraw_tile_left;
void far DrawSpider(void);
void far DrawBalloons(void);
extern int far spider_redraw_tile_top;
extern void far GPutPic(int x, int y, char far *image);
extern Pnt far spider_composite_bitmap;
extern struct Rect far spider_composite_rect;

static struct Rect balTileRect;
static struct Rect balloonRect;
static Handle balBufHandle;
static Pnt edPenPos;
static char far *balBufPtr;

extern void far clip_Pop(void);

/* px and py are never read: their stepping keeps the dead loads of editRect.left/top (and of
 * tileHeight) alive.  The px step constant is not decided by the bytes (px += 16 is a hypothesis;
 * px++ compiles identically).  balloon = spider = 0 stores spider first (worker resG). */
/*
 * Expire the Edit ribbon, prepare/select spider and ant speech, composite overlays and
 * repaint changed tiles. Drawing can advance shared S through DrawSpider/DrawCurBalloons
 * even when no simulation step runs; their pause/option/visibility gates remain in force.
 */
void far edit_render_viewport(void)
{
    int spider;
    int balloon;
    int x;
    int y;
    int px;
    int py;

    balloon = spider = 0;
    clip_Push();
    edit_set_viewport_clip();
    if (editMessage) {
        if (TickCount() > edit_message_deadline) {
            if (editMessage)
                edit_message_dirty = 1;
            editMessage = 0;
        } else {
            win_SetColorNum(3);
            ui_draw_centered_clipped_text(editMessage, &editTileRect, editTileRect.top + 4);
        }
    }
    PreDrawSpider();
    PreDrawBalloons();
    if (spider_redraw_tile_left != 500)
        DrawSpider();
    DrawBalloons();
    edit_prepare_life_tiles(MapPlane / 2);
    py = editTileRect.top;
    for (y = 0; y < edit_view_rows_tiles; y++, py += tileHeight) {
        px = editTileRect.left;
        for (x = 0; x < edit_view_columns_tiles; x++, px += 16) {
            if (x >= balTileRect.left && x < balTileRect.right && y >= balTileRect.top && y < balTileRect.bottom)
                goto drawballoon;
            if ((y >= spider_redraw_tile_top && y < spider_redraw_tile_top + 7 && x >= spider_redraw_tile_left && x < spider_redraw_tile_left + 7)
                || (y == edit_view_rows_tiles - 1 && x == edit_view_columns_tiles - 1)) {
                if (spider)
                    continue;
                GPutPic(spider_composite_rect.left, spider_composite_rect.top, (char far *)&spider_composite_bitmap);
                spider = 1;
                if (balTileRect.left == 500)
                    continue;
            drawballoon:
                if (balloon)
                    continue;
                GPutPic(balloonRect.left, balloonRect.top, balBufPtr);
                balloon = 1;
                continue;
            }
            edit_redraw_changed_tile(x, y);
        }
    }
    edit_restore_tile_ems_map();
    if (balTileRect.left != 500) {
        mem_Unlock(balBufHandle);
        mem_Free(balBufHandle);
    }
    clip_Pop();
    edit_message_dirty = 0;
}

extern int far MeHealth;
extern int far HealthB;
extern int far HealthR;
extern int near _foreColor;
extern void far GRectFill(struct Rect far *rect, int color);
extern void (far * near gfx_set_attributes_hook)(int a, int b, int c);
extern void far GRectOutline(struct Rect far *rect, int width);
extern int near gfx_background_colour;
extern int far MeWarnHealth;
extern int far ConvColor(int color);
extern int far BlkWarnHealth;
extern void far GRectInv(struct Rect far *rect);

/* h is computed from r before top is copied: /Og then sinks h = r.bottom - r.top into the
 * __aFlmul argument list (after the 0x10000L and frac pushes) as in the original.  The three
 * vals[] stores and paired rectangle-edge stores share lines so the /Zi flush
 * falls after 16BA (FORBID (1680,16BA]); this layout is inferred, not unique. */
/*
 * Paint player and colony health bars and the saved player/black warning thresholds; this
 * reads health without changing it or drawing random values.
 */
void far DrawEditGraphs(void)
{
    static int objs[3] = { 0x11, 0x12, 0x13 };
    int obj;
    int h;
    long frac;
    struct Rect r;
    int far *vals[3];
    int i;
    int top;

    vals[0] = &MeHealth; vals[1] = &HealthB; vals[2] = &HealthR;
    for (i = 0; i < 3; i++) {
        obj = objs[i];
        frac = ((long)*vals[i] << 16) / 100;
        win_SetColorFromObjNum(obj);
        win_GetObjRect(obj, &r);
        h = r.bottom - r.top;
        top = r.top;
        r.top = r.bottom - (int)(h * frac / 0x10000L);
        if (r.top < r.bottom) {
            GRectFill(&r, _foreColor);
            if ((gfx_display_mode & 1) && i == 0) {
                (*gfx_set_attributes_hook)(0, 0, 0);
                GRectOutline(&r, 1);
                win_SetColorFromObjNum(obj);
            }
        }
        if (r.top > top) {
            r.bottom = r.top; r.top = top;
            GRectFill(&r, gfx_background_colour);
        }
        if (i == 0) {
            r.top = (100 - MeWarnHealth) * h / 100 + top;
            r.bottom = r.top + 1;
            GRectFill(&r, ConvColor(15));
        }
        if (i == 1) {
            r.top = (100 - BlkWarnHealth) * h / 100 + top;
            r.bottom = r.top + 1;
            GRectInv(&r);
        }
    }
}

extern char far * far _fstrcpy(char far *dest, char far *src);
extern char far * far * far MiscStrs;
extern char far * far _fstrcat(char far *dest, char far *src);
extern char far * far * far ScenarioNameStrs;
extern void far win_SetObjFormatStr(int obj, char far *text);
extern void _fastcall win_DrawTitle(int obj);

/*
 * Build the Edit title from the game type and redraw it if open.
 */
void far SetEditWinTitle(void)
{
    char buf[80];

    _fstrcpy(buf, "SimAnt");
    _fstrcat(buf, MiscStrs[15]);
    _fstrcat(buf, ScenarioNameStrs[CurGameType]);
    win_SetObjFormatStr(1, buf);
    if (win_IsWinOpen(WIN_EDIT)) {
        clip_Push();
        clip_SetWin(WIN_EDIT);
        win_DrawTitle(1);
        clip_Pop();
    }
}

extern int far SpidOn;
extern int far SpidX;
extern int far SpidY;

/*
 * Admit a live surface spider whose scaled anchor lies within inclusive viewport edges;
 * prepare its seven-tile composite bounds or leave the 500 sentinel disabling it.
 */
void far PreDrawSpider(void)
{
    int x, y, px, py;
    int sx, sy;

    spider_composite_rect.top = 0x8000;
    spider_redraw_tile_left = 500;
    spider_redraw_tile_top = 500;
    if (!SpidOn)
        return;
    y = MapPnt.y;
    x = MapPnt.x;
    px = x * tileWidth;
    py = y * tileHeight;
    sx = SpidX;
    sy = SpidY;
    if (gfx_display_mode == 2) {
        sx = sx * 3 / 4;
        sy = sy * 3 / 4;
    }
    if (MapPlane != MAP_PLANE_SURFACE)
        return;
    if (px > sx)
        return;
    if (edit_view_columns_tiles * tileWidth + px < sx)
        return;
    if (py > sy)
        return;
    if (edit_view_rows_tiles * tileHeight + py < sy)
        return;
    spider_composite_bitmap.x = 7 * tileWidth;
    spider_composite_bitmap.y = 7 * tileHeight;
    spider_redraw_tile_left = SpidX / 16 - x - 3;
    spider_redraw_tile_top = SpidY / 16 - y - 3;
}

extern void far anim_bitmap_to_buffer(int x, int y, char far * buf, int id);
void far DrawLegs(int x, int y, int dir, int frame);
void far DrawPalps(int x, int y, int dir);
extern void (far * far gfx_scratch_to_buffer_hook)(char far *p, int stride);
extern void far gfx_buffer_line_target(Pnt far *buf, int mode);
extern int far SMode;
extern int far Scycle;
extern signed char far DBodX[];
extern signed char far DBodY[];
extern int far SpidDir;
extern signed char far BodX[];
extern signed char far BodY[];
extern int far SillySoundsOptionStorage;
extern long far SpidBalloonTicks;
extern int far SRand64(void);
extern int far SRand2(void);
extern int far WantSpiderBalloon;
extern int far spider_message_variant;
extern int far LastSMode;
extern char far * far * far SpiderMsgs;
extern signed char far Dy8[8];
extern signed char far Dx8[8];
extern int far SRand32(void);
void far AddMsgBalloon(int x, int y, int plane, int style, char far *msg);

/*sx,sy,mx,my,l,t*/
/* OPEN: residue register/slot allocation (px in SI, lx/ly in [bp-2]/[bp-4]), statement
 * scheduling of the SpidX/SpidY block and TickCount()/fd_098E compare operand order.
 * NOTE: its local identifier count is load-bearing for later claims (keep 18). */
/*
 * Composite the visible spider over terrain/Life and update its speech. DrawPalps may take
 * one S(4). With Silly enabled, an unpaused expired speech deadline takes SRand64 then
 * SRand2; an independent changed-mode or mode>4 branch takes SRand32, even paused. Store
 * speech flags, variant, last mode and software deadlines as part of redraw.
 */
void far DrawSpider(void)
{
    int py;
    int top;
    int left;
    int ty;
    int j;
    int skip;
    int modx;
    int mody;
    int i;
    int w;
    char far *p;
    int sx;
    int lx;
    int ly;
    int px;

    px = MapPnt.x * tileWidth;
    py = MapPnt.y * tileHeight;
    if (gfx_display_mode == 2) {
        sx = SpidX * 3 / 4;
        modx = sx % 12;
        mody = (SpidY * 3 / 4) % 12;
        left = sx - modx + editTileRect.left - px - 0x24;
        top = SpidY * 3 / 4 - mody + editTileRect.top - py - 0x24;
    } else {
        modx = SpidX & 0xf;
        mody = SpidY & 0xf;
        left = SpidX - modx + editTileRect.left - px - 0x30;
        top = SpidY - mody + editTileRect.top - py - 0x30;
    }
    spider_composite_rect.left = left;
    spider_composite_rect.top = top;
    spider_composite_rect.bottom = top + spider_composite_bitmap.y;
    spider_composite_rect.right = left + spider_composite_bitmap.x;
    edit_prepare_life_tiles(MapPlane / 2);
    w = 2;
    switch (edit_tile_renderer_kind) {
    case 2:
        w = 6;
    case 1:
        skip = 2;
        break;
    case 3:
        skip = 8;
        break;
    }
    skip = tileHeight / skip * spider_composite_bitmap.x - w * 7;
    p = (char far *)&spider_composite_bitmap + 4;
    for (j = 0, ty = spider_redraw_tile_top; j < 7; j++, ty++, p += skip) {
        int tx;
        int n;
        int idx;

        for (idx = ty * 40 + (tx = spider_redraw_tile_left), n = 0; n < 7; n++, tx++, p += w, idx++) {
            DoCalcTile(tx, ty);
            if (idx >= 0 && idx < 1200)
                edit_cached_life_tiles[0][idx] = -1;
            if (edit_current_life_tile)
                edit_compose_life_tile();
            else
                edit_copy_ground_tile();
            (*gfx_scratch_to_buffer_hook)(p, spider_composite_bitmap.x);
        }
    }
    edit_restore_tile_ems_map();
    (gfx_display_mode & 1) ? gfx_buffer_line_target(&spider_composite_bitmap, 0) : (gfx_display_mode == 2 ? gfx_buffer_line_target(&spider_composite_bitmap, 1) : gfx_buffer_line_target(&spider_composite_bitmap, 2));
    if (SMode == 5) {
        lx = DBodX[Scycle] + 0x30;
        ly = DBodY[Scycle] + 0x30;
        if (gfx_display_mode == 2) {
            lx = lx * 3 / 4 + modx;
            ly = ly * 3 / 4 + mody;
        } else {
            lx += modx;
            ly += mody;
        }
        anim_bitmap_to_buffer(lx, ly, &spider_composite_bitmap, Scycle + PIC_SPIDER_CYCLE_FRAME_BASE);
    } else {
        lx = BodX[SpidDir] + 0x30;
        ly = BodY[SpidDir] + 0x30;
        if (gfx_display_mode == 2) {
            anim_bitmap_to_buffer(lx = lx * 3 / 4 + modx, ly = ly * 3 / 4 + mody, &spider_composite_bitmap, SpidDir + PIC_SPIDER_DIRECTION_FRAME_BASE);
            DrawLegs((modx + 0x24) * 4 / 3, (mody + 0x24) * 4 / 3, SpidDir, Scycle & 7);
            DrawPalps((modx + 0x24) * 4 / 3, (mody + 0x24) * 4 / 3, SpidDir);
        } else {
            anim_bitmap_to_buffer(modx + lx, mody + ly, &spider_composite_bitmap, SpidDir + PIC_SPIDER_DIRECTION_FRAME_BASE);
            DrawLegs(modx + 0x30, mody + 0x30, SpidDir, Scycle & 7);
            DrawPalps(modx + 0x30, mody + 0x30, SpidDir);
        }
    }
    if (SillySoundsOptionStorage) {
        if (GamePaused == GAME_RUNNING && SpidBalloonTicks < TickCount()) {
            SpidBalloonTicks = TickCount() + SRand64() + 180;
            if (SRand2() == 0) {
                WantSpiderBalloon = 1;
                if (++spider_message_variant >= 5)
                    spider_message_variant = 0;
            } else
                WantSpiderBalloon = 0;
        }
        if (SMode == LastSMode && SMode <= 4) {
            if (WantSpiderBalloon)
                AddMsgBalloon((Dx8[SpidDir] << 3) + SpidX, (Dy8[SpidDir] << 3) + SpidY, 1, BALLOON_SPIDER_PIXELS,
                              SpiderMsgs[SMode * 5 + spider_message_variant]);
        } else {
            SpidBalloonTicks = TickCount() + SRand32() + 30;
            WantSpiderBalloon = 0;
            LastSMode = SMode;
        }
    }
}

extern void (far * near gfx_fill_rect_hook)(int x0, int y0, int x1, int y1, int color);
extern int far BoyDir;
extern int far BoyHere;
extern int far MowX;
extern int far MowY;

/* OPEN: residue commutative operand order MapPnt.x + EditColumns (original loads the
 * MapPnt member first) - structural, not changed by names or preceding declaration counts. */
/*
 * Draw visible foot/mower overlays and invalidate their map tile regions.
 */
void far edit_draw_foot_mower_overlays(void)
{
    int x;
    int y;
    int t;

    if (MapPnt.x + edit_view_columns_tiles >= FootX && FootX + 15 >= MapPnt.x
        && MapPnt.y + edit_view_rows_tiles >= FootY && FootY + 15 >= MapPnt.y) {
        x = (FootX - MapPnt.x) * tileWidth + editTileRect.left;
        y = (FootY - MapPnt.y) * tileHeight + editTileRect.top;
        (*gfx_fill_rect_hook)(x, y, 15 * tileWidth + x, 15 * tileHeight + y, g_19C4 | 0x10);
        x = FootX - MapPnt.x;
        y = FootY - MapPnt.y;
        if (BoyDir & 1)
            InvalEuMap(x, y, x + 16, y + 6);
        else
            InvalEuMap(x, y, x + 6, y + 16);
        if (BoyHere == 3 || BoyHere == 4) {
            if (MapPnt.x + edit_view_columns_tiles >= MowX && MowX + 0x1b >= MapPnt.x
                && MapPnt.y + edit_view_rows_tiles >= MowY && MowY + 0x1b >= MapPnt.x) {
                x = (MowX - MapPnt.x) * tileWidth + editTileRect.left;
                y = (MowY - MapPnt.y) * tileHeight + editTileRect.top;
                (*gfx_fill_rect_hook)(x, y, 15 * tileWidth + x, 15 * tileHeight + y, g_19C4 | 0x20);
                x = MowX - MapPnt.x;
                y = MowY - MapPnt.y;
                InvalEuMap(x, y, x + 0x1b, y + 0x1b);
            }
        }
    }
}

/*
 * Store the spider-buffer line pen position, scaling coordinates by 3/4 in Tandy mode.
 */
void far ed_MoveTo(int x, int y)
{
    if (gfx_display_mode == 2) {
        x = x * 3 / 4;
        y = y * 3 / 4;
    }
    edPenPos.x = x;
    edPenPos.y = y;
}

extern void far gfx_buffer_line(int x0, int y0, int x1, int y1, int color);

/*
 * Draw from the retained pen to the supplied spider-buffer point and advance the pen,
 * scaling by 3/4 in Tandy mode.
 */
void far ed_LineTo(int x, int y)
{
    if (gfx_display_mode == 2) {
        x = x * 3 / 4;
        y = y * 3 / 4;
    }
    gfx_buffer_line(edPenPos.x, edPenPos.y, x, y, _foreColor);
    edPenPos.x = x;
    edPenPos.y = y;
}

extern int far MeSMode;
extern int far SRand1(unsigned range);
extern int far MeMode;
extern signed char far PyT[4];
extern signed char far PxT[4];
extern signed char far PyT2[4];
extern signed char far PxT2[4];
extern signed char far PyD[4];
extern signed char far PxD[4];
extern signed char far PyD2[4];
extern signed char far PxD2[4];
/*
 * Draw two spider palp paths, using variant zero when SMode<=1 and MeSMode<6, otherwise
 * one shared-S S(4) draw per call. The randomized branch also runs during pause.
 */
void far DrawPalps(int x, int y, int dir)
{
    int r;

    if (SMode <= 1 && MeSMode < 6)
        r = 0;
    else
        r = SRand1(4);
    if (MeMode == 1)
        (*gfx_set_attributes_hook)(ConvColor(1), 0, 0);
    else
        (*gfx_set_attributes_hook)(ConvColor(15), 0, 0);
    switch (dir) {
    case 0:
        ed_MoveTo(x + 4, y - 10);
        ed_LineTo(x + PxT[r], y + PyT[r]);
        ed_LineTo(x + PxT2[r], y + PyT2[r]);
        ed_MoveTo(x - 4, y - 10);
        ed_LineTo(x - PxT[r], y + PyT[r]);
        ed_LineTo(x - PxT2[r], y + PyT2[r]);
        break;
    case 1:
        ed_MoveTo(x + 10, y - 3);
        ed_LineTo(x + PxD[r], y + PyD[r]);
        ed_LineTo(x + PxD2[r], y + PyD2[r]);
        ed_MoveTo(x + 3, y - 10);
        ed_LineTo(x - PyD[r], y - PxD[r]);
        ed_LineTo(x - PyD2[r], y - PxD2[r]);
        break;
    case 2:
        ed_MoveTo(x + 10, y - 4);
        ed_LineTo(x - PyT[r], y - PxT[r]);
        ed_LineTo(x - PyT2[r], y - PxT2[r]);
        ed_MoveTo(x + 10, y + 4);
        ed_LineTo(x - PyT[r], y + PxT[r]);
        ed_LineTo(x - PyT2[r], y + PxT2[r]);
        break;
    case 3:
        ed_MoveTo(x + 10, y + 3);
        ed_LineTo(x + PxD[r], y - PyD[r]);
        ed_LineTo(x + PxD2[r], y - PyD2[r]);
        ed_MoveTo(x + 3, y + 10);
        ed_LineTo(x - PyD[r], y + PxD[r]);
        ed_LineTo(x - PyD2[r], y + PxD2[r]);
        break;
    case 4:
        ed_MoveTo(x + 4, y + 10);
        ed_LineTo(x + PxT[r], y - PyT[r]);
        ed_LineTo(x + PxT2[r], y - PyT2[r]);
        ed_MoveTo(x - 4, y + 10);
        ed_LineTo(x - PxT[r], y - PyT[r]);
        ed_LineTo(x - PxT2[r], y - PyT2[r]);
        break;
    case 5:
        ed_MoveTo(x - 10, y + 3);
        ed_LineTo(x - PxD[r], y - PyD[r]);
        ed_LineTo(x - PxD2[r], y - PyD2[r]);
        ed_MoveTo(x - 3, y + 10);
        ed_LineTo(x + PyD[r], y + PxD[r]);
        ed_LineTo(x + PyD2[r], y + PxD2[r]);
        break;
    case 6:
        ed_MoveTo(x - 10, y - 4);
        ed_LineTo(x + PyT[r], y - PxT[r]);
        ed_LineTo(x + PyT2[r], y - PxT2[r]);
        ed_MoveTo(x - 10, y + 4);
        ed_LineTo(x + PyT[r], y + PxT[r]);
        ed_LineTo(x + PyT2[r], y + PxT2[r]);
        break;
    case 7:
        ed_MoveTo(x - 10, y - 3);
        ed_LineTo(x - PxD[r], y + PyD[r]);
        ed_LineTo(x - PxD2[r], y + PyD2[r]);
        ed_MoveTo(x - 3, y - 10);
        ed_LineTo(x + PyD[r], y - PxD[r]);
        ed_LineTo(x + PyD2[r], y - PxD2[r]);
        break;
    }
}

extern signed char far Ly[4];
extern signed char far Lx[4];
extern signed char far L1yA[8];
extern signed char far L1xA[8];
extern signed char far L1yB[8];
extern signed char far L1xB[8];
extern signed char far L2yA[8];
extern signed char far L2xA[8];
extern signed char far L2yB[8];
extern signed char far L2xB[8];
extern signed char far L3yA[8];
extern signed char far L3xA[8];
extern signed char far L3yB[8];
extern signed char far L3xB[8];
extern signed char far L4yA[8];
extern signed char far L4xA[8];
extern signed char far L4yB[8];
extern signed char far L4xB[8];
extern signed char far Dy[4];
extern signed char far spider_diagonal_leg_anchor_x[4];
extern signed char far D1yA[8];
extern signed char far D1xA[8];
extern signed char far D1yB[8];
extern signed char far D1xB[8];
extern signed char far D2yA[8];
extern signed char far D2xA[8];
extern signed char far D2yB[8];
extern signed char far D2xB[8];
extern signed char far D3yA[8];
extern signed char far D3xA[8];
extern signed char far D3yB[8];
extern signed char far D3xB[8];
extern signed char far D4yA[8];
extern signed char far D4xA[8];
extern signed char far D4yB[8];
extern signed char far D4xB[8];
/*
 * Draw eight spider leg paths from direction/frame tables, phasing opposite legs four
 * frames apart; no RNG draw occurs here.
 */
void far DrawLegs(int x, int y, int dir, int frame)
{
    int other;

    other = (frame + 4) & 7;
    (*gfx_set_attributes_hook)(ConvColor(15), 0, 0);
    switch (dir) {
    case 0:
        ed_MoveTo(x + Lx[0], y + Ly[0]);
        ed_LineTo(x + L1xA[frame], y + L1yA[frame]);
        ed_LineTo(x + L1xB[frame], y + L1yB[frame]);
        ed_MoveTo(x + Lx[1], y + Ly[1]);
        ed_LineTo(x + L2xA[frame], y + L2yA[frame]);
        ed_LineTo(x + L2xB[frame], y + L2yB[frame]);
        ed_MoveTo(x + Lx[2], y + Ly[2]);
        ed_LineTo(x + L3xA[frame], y + L3yA[frame]);
        ed_LineTo(x + L3xB[frame], y + L3yB[frame]);
        ed_MoveTo(x + Lx[3], y + Ly[3]);
        ed_LineTo(x + L4xA[frame], y + L4yA[frame]);
        ed_LineTo(x + L4xB[frame], y + L4yB[frame]);
        ed_MoveTo(x - Lx[0], y + Ly[0]);
        ed_LineTo(x - L1xA[other], y + L1yA[other]);
        ed_LineTo(x - L1xB[other], y + L1yB[other]);
        ed_MoveTo(x - Lx[1], y + Ly[1]);
        ed_LineTo(x - L2xA[other], y + L2yA[other]);
        ed_LineTo(x - L2xB[other], y + L2yB[other]);
        ed_MoveTo(x - Lx[2], y + Ly[2]);
        ed_LineTo(x - L3xA[other], y + L3yA[other]);
        ed_LineTo(x - L3xB[other], y + L3yB[other]);
        ed_MoveTo(x - Lx[3], y + Ly[3]);
        ed_LineTo(x - L4xA[other], y + L4yA[other]);
        ed_LineTo(x - L4xB[other], y + L4yB[other]);
        break;
    case 1:
        ed_MoveTo(x + spider_diagonal_leg_anchor_x[0], y + Dy[0]);
        ed_LineTo(x + D1xA[frame], y + D1yA[frame]);
        ed_LineTo(x + D1xB[frame], y + D1yB[frame]);
        ed_MoveTo(x + spider_diagonal_leg_anchor_x[1], y + Dy[1]);
        ed_LineTo(x + D2xA[frame], y + D2yA[frame]);
        ed_LineTo(x + D2xB[frame], y + D2yB[frame]);
        ed_MoveTo(x + spider_diagonal_leg_anchor_x[2], y + Dy[2]);
        ed_LineTo(x + D3xA[frame], y + D3yA[frame]);
        ed_LineTo(x + D3xB[frame], y + D3yB[frame]);
        ed_MoveTo(x + spider_diagonal_leg_anchor_x[3], y + Dy[3]);
        ed_LineTo(x + D4xA[frame], y + D4yA[frame]);
        ed_LineTo(x + D4xB[frame], y + D4yB[frame]);
        ed_MoveTo(x - Dy[0], y - spider_diagonal_leg_anchor_x[0]);
        ed_LineTo(x - D1yA[other], y - D1xA[other]);
        ed_LineTo(x - D1yB[other], y - D1xB[other]);
        ed_MoveTo(x - Dy[1], y - spider_diagonal_leg_anchor_x[1]);
        ed_LineTo(x - D2yA[other], y - D2xA[other]);
        ed_LineTo(x - D2yB[other], y - D2xB[other]);
        ed_MoveTo(x - Dy[2], y - spider_diagonal_leg_anchor_x[2]);
        ed_LineTo(x - D3yA[other], y - D3xA[other]);
        ed_LineTo(x - D3yB[other], y - D3xB[other]);
        ed_MoveTo(x - Dy[3], y - spider_diagonal_leg_anchor_x[3]);
        ed_LineTo(x - D4yA[other], y - D4xA[other]);
        ed_LineTo(x - D4yB[other], y - D4xB[other]);
        break;
    case 2:
        ed_MoveTo(x - Ly[0], y + Lx[0]);
        ed_LineTo(x - L1yA[frame], y + L1xA[frame]);
        ed_LineTo(x - L1yB[frame], y + L1xB[frame]);
        ed_MoveTo(x - Ly[1], y + Lx[1]);
        ed_LineTo(x - L2yA[frame], y + L2xA[frame]);
        ed_LineTo(x - L2yB[frame], y + L2xB[frame]);
        ed_MoveTo(x - Ly[2], y + Lx[2]);
        ed_LineTo(x - L3yA[frame], y + L3xA[frame]);
        ed_LineTo(x - L3yB[frame], y + L3xB[frame]);
        ed_MoveTo(x - Ly[3], y + Lx[3]);
        ed_LineTo(x - L4yA[frame], y + L4xA[frame]);
        ed_LineTo(x - L4yB[frame], y + L4xB[frame]);
        ed_MoveTo(x - Ly[0], y - Lx[0]);
        ed_LineTo(x - L1yA[other], y - L1xA[other]);
        ed_LineTo(x - L1yB[other], y - L1xB[other]);
        ed_MoveTo(x - Ly[1], y - Lx[1]);
        ed_LineTo(x - L2yA[other], y - L2xA[other]);
        ed_LineTo(x - L2yB[other], y - L2xB[other]);
        ed_MoveTo(x - Ly[2], y - Lx[2]);
        ed_LineTo(x - L3yA[other], y - L3xA[other]);
        ed_LineTo(x - L3yB[other], y - L3xB[other]);
        ed_MoveTo(x - Ly[3], y - Lx[3]);
        ed_LineTo(x - L4yA[other], y - L4xA[other]);
        ed_LineTo(x - L4yB[other], y - L4xB[other]);
        break;
    case 3:
        ed_MoveTo(x + spider_diagonal_leg_anchor_x[0], y - Dy[0]);
        ed_LineTo(x + D1xA[frame], y - D1yA[frame]);
        ed_LineTo(x + D1xB[frame], y - D1yB[frame]);
        ed_MoveTo(x + spider_diagonal_leg_anchor_x[1], y - Dy[1]);
        ed_LineTo(x + D2xA[frame], y - D2yA[frame]);
        ed_LineTo(x + D2xB[frame], y - D2yB[frame]);
        ed_MoveTo(x + spider_diagonal_leg_anchor_x[2], y - Dy[2]);
        ed_LineTo(x + D3xA[frame], y - D3yA[frame]);
        ed_LineTo(x + D3xB[frame], y - D3yB[frame]);
        ed_MoveTo(x + spider_diagonal_leg_anchor_x[3], y - Dy[3]);
        ed_LineTo(x + D4xA[frame], y - D4yA[frame]);
        ed_LineTo(x + D4xB[frame], y - D4yB[frame]);
        ed_MoveTo(x - Dy[0], y + spider_diagonal_leg_anchor_x[0]);
        ed_LineTo(x - D1yA[other], y + D1xA[other]);
        ed_LineTo(x - D1yB[other], y + D1xB[other]);
        ed_MoveTo(x - Dy[1], y + spider_diagonal_leg_anchor_x[1]);
        ed_LineTo(x - D2yA[other], y + D2xA[other]);
        ed_LineTo(x - D2yB[other], y + D2xB[other]);
        ed_MoveTo(x - Dy[2], y + spider_diagonal_leg_anchor_x[2]);
        ed_LineTo(x - D3yA[other], y + D3xA[other]);
        ed_LineTo(x - D3yB[other], y + D3xB[other]);
        ed_MoveTo(x - Dy[3], y + spider_diagonal_leg_anchor_x[3]);
        ed_LineTo(x - D4yA[other], y + D4xA[other]);
        ed_LineTo(x - D4yB[other], y + D4xB[other]);
        break;
    case 4:
        ed_MoveTo(x - Lx[0], y - Ly[0]);
        ed_LineTo(x - L1xA[frame], y - L1yA[frame]);
        ed_LineTo(x - L1xB[frame], y - L1yB[frame]);
        ed_MoveTo(x - Lx[1], y - Ly[1]);
        ed_LineTo(x - L2xA[frame], y - L2yA[frame]);
        ed_LineTo(x - L2xB[frame], y - L2yB[frame]);
        ed_MoveTo(x - Lx[2], y - Ly[2]);
        ed_LineTo(x - L3xA[frame], y - L3yA[frame]);
        ed_LineTo(x - L3xB[frame], y - L3yB[frame]);
        ed_MoveTo(x - Lx[3], y - Ly[3]);
        ed_LineTo(x - L4xA[frame], y - L4yA[frame]);
        ed_LineTo(x - L4xB[frame], y - L4yB[frame]);
        ed_MoveTo(x + Lx[0], y - Ly[0]);
        ed_LineTo(x + L1xA[other], y - L1yA[other]);
        ed_LineTo(x + L1xB[other], y - L1yB[other]);
        ed_MoveTo(x + Lx[1], y - Ly[1]);
        ed_LineTo(x + L2xA[other], y - L2yA[other]);
        ed_LineTo(x + L2xB[other], y - L2yB[other]);
        ed_MoveTo(x + Lx[2], y - Ly[2]);
        ed_LineTo(x + L3xA[other], y - L3yA[other]);
        ed_LineTo(x + L3xB[other], y - L3yB[other]);
        ed_MoveTo(x + Lx[3], y - Ly[3]);
        ed_LineTo(x + L4xA[other], y - L4yA[other]);
        ed_LineTo(x + L4xB[other], y - L4yB[other]);
        break;
    case 5:
        ed_MoveTo(x - spider_diagonal_leg_anchor_x[0], y - Dy[0]);
        ed_LineTo(x - D1xA[frame], y - D1yA[frame]);
        ed_LineTo(x - D1xB[frame], y - D1yB[frame]);
        ed_MoveTo(x - spider_diagonal_leg_anchor_x[1], y - Dy[1]);
        ed_LineTo(x - D2xA[frame], y - D2yA[frame]);
        ed_LineTo(x - D2xB[frame], y - D2yB[frame]);
        ed_MoveTo(x - spider_diagonal_leg_anchor_x[2], y - Dy[2]);
        ed_LineTo(x - D3xA[frame], y - D3yA[frame]);
        ed_LineTo(x - D3xB[frame], y - D3yB[frame]);
        ed_MoveTo(x - spider_diagonal_leg_anchor_x[3], y - Dy[3]);
        ed_LineTo(x - D4xA[frame], y - D4yA[frame]);
        ed_LineTo(x - D4xB[frame], y - D4yB[frame]);
        ed_MoveTo(x + Dy[0], y + spider_diagonal_leg_anchor_x[0]);
        ed_LineTo(x + D1yA[other], y + D1xA[other]);
        ed_LineTo(x + D1yB[other], y + D1xB[other]);
        ed_MoveTo(x + Dy[1], y + spider_diagonal_leg_anchor_x[1]);
        ed_LineTo(x + D2yA[other], y + D2xA[other]);
        ed_LineTo(x + D2yB[other], y + D2xB[other]);
        ed_MoveTo(x + Dy[2], y + spider_diagonal_leg_anchor_x[2]);
        ed_LineTo(x + D3yA[other], y + D3xA[other]);
        ed_LineTo(x + D3yB[other], y + D3xB[other]);
        ed_MoveTo(x + Dy[3], y + spider_diagonal_leg_anchor_x[3]);
        ed_LineTo(x + D4yA[other], y + D4xA[other]);
        ed_LineTo(x + D4yB[other], y + D4xB[other]);
        break;
    case 6:
        ed_MoveTo(x + Ly[0], y - Lx[0]);
        ed_LineTo(x + L1yA[frame], y - L1xA[frame]);
        ed_LineTo(x + L1yB[frame], y - L1xB[frame]);
        ed_MoveTo(x + Ly[1], y - Lx[1]);
        ed_LineTo(x + L2yA[frame], y - L2xA[frame]);
        ed_LineTo(x + L2yB[frame], y - L2xB[frame]);
        ed_MoveTo(x + Ly[2], y - Lx[2]);
        ed_LineTo(x + L3yA[frame], y - L3xA[frame]);
        ed_LineTo(x + L3yB[frame], y - L3xB[frame]);
        ed_MoveTo(x + Ly[3], y - Lx[3]);
        ed_LineTo(x + L4yA[frame], y - L4xA[frame]);
        ed_LineTo(x + L4yB[frame], y - L4xB[frame]);
        ed_MoveTo(x + Ly[0], y + Lx[0]);
        ed_LineTo(x + L1yA[other], y + L1xA[other]);
        ed_LineTo(x + L1yB[other], y + L1xB[other]);
        ed_MoveTo(x + Ly[1], y + Lx[1]);
        ed_LineTo(x + L2yA[other], y + L2xA[other]);
        ed_LineTo(x + L2yB[other], y + L2xB[other]);
        ed_MoveTo(x + Ly[2], y + Lx[2]);
        ed_LineTo(x + L3yA[other], y + L3xA[other]);
        ed_LineTo(x + L3yB[other], y + L3xB[other]);
        ed_MoveTo(x + Ly[3], y + Lx[3]);
        ed_LineTo(x + L4yA[other], y + L4xA[other]);
        ed_LineTo(x + L4yB[other], y + L4xB[other]);
        break;
    case 7:
        ed_MoveTo(x - spider_diagonal_leg_anchor_x[0], y + Dy[0]);
        ed_LineTo(x - D1xA[frame], y + D1yA[frame]);
        ed_LineTo(x - D1xB[frame], y + D1yB[frame]);
        ed_MoveTo(x - spider_diagonal_leg_anchor_x[1], y + Dy[1]);
        ed_LineTo(x - D2xA[frame], y + D2yA[frame]);
        ed_LineTo(x - D2xB[frame], y + D2yB[frame]);
        ed_MoveTo(x - spider_diagonal_leg_anchor_x[2], y + Dy[2]);
        ed_LineTo(x - D3xA[frame], y + D3yA[frame]);
        ed_LineTo(x - D3xB[frame], y + D3yB[frame]);
        ed_MoveTo(x - spider_diagonal_leg_anchor_x[3], y + Dy[3]);
        ed_LineTo(x - D4xA[frame], y + D4yA[frame]);
        ed_LineTo(x - D4xB[frame], y + D4yB[frame]);
        ed_MoveTo(x + Dy[0], y - spider_diagonal_leg_anchor_x[0]);
        ed_LineTo(x + D1yA[other], y - D1xA[other]);
        ed_LineTo(x + D1yB[other], y - D1xB[other]);
        ed_MoveTo(x + Dy[1], y - spider_diagonal_leg_anchor_x[1]);
        ed_LineTo(x + D2yA[other], y - D2xA[other]);
        ed_LineTo(x + D2yB[other], y - D2xB[other]);
        ed_MoveTo(x + Dy[2], y - spider_diagonal_leg_anchor_x[2]);
        ed_LineTo(x + D3yA[other], y - D3xA[other]);
        ed_LineTo(x + D3yB[other], y - D3xB[other]);
        ed_MoveTo(x + Dy[3], y - spider_diagonal_leg_anchor_x[3]);
        ed_LineTo(x + D4yA[other], y - D4xA[other]);
        ed_LineTo(x + D4yB[other], y - D4xB[other]);
        break;
    }
}

/*
 * Invalidate the map region three tiles around the spider position.
 */
void far edit_invalidate_spider_area(void)
{
    InvalEuMap((SpidX - MapPnt.x * tileWidth) / tileWidth - 3,
                (SpidY - MapPnt.y * tileHeight) / tileHeight - 3,
                (SpidX - MapPnt.x * tileWidth) / tileWidth + 3,
                (SpidY - MapPnt.y * tileHeight) / tileHeight + 3);
}

/* OPEN: residue as edit_draw_foot_mower_overlays: original keeps MapPnt.x in AX after the compare and adds
 * EditColumns; this compiles to load EditColumns then add the [bp-2] CSE temp. */
/*
 * Accept a tile only on the selected plane and within the Edit viewport, requiring three
 * rows above its anchor for speech; this tests logical camera bounds, not window openness.
 */
int far BalloonIsVisible(int plane, int x, int y)
{
    if (plane != MapPlane)
        return 0;
    if (x < MapPnt.x || x >= MapPnt.x + edit_view_columns_tiles)
        return 0;
    if (y - 3 < MapPnt.y || y >= MapPnt.y + edit_view_rows_tiles)
        return 0;
    return 1;
}

extern int far EggBalloonCnt;
extern Pnt far CurEggPnt;
extern int far CurEggPlane;
extern Pnt far LastEggPnt;
extern int far LastEggPlane;

/*
 * Track a visible egg-speech candidate for the next redraw, incrementing the current
 * candidate count when it matches the retained target; selection/RNG is deferred to
 * DrawCurBalloons.
 */
void far EggBalloons(int x, int y, int plane)
{
    if (EggBalloonCnt != 0)
        return;
    if (!BalloonIsVisible(plane, x, y))
        return;
    if (CurEggPnt.x == x && CurEggPnt.y == y && CurEggPlane == plane) {
        EggBalloonCnt++;
        return;
    }
    LastEggPnt.x = x;
    LastEggPnt.y = y;
    LastEggPlane = plane;
}

extern int far FightBalloonCnt;
extern Pnt far CurFightPnt;
extern int far CurFightPlane;
extern Pnt far LastFightPnt;
extern int far LastFightPlane;

/*
 * Track a visible fight-speech candidate for the next redraw, incrementing the current
 * candidate count on a retained-target match; selection/RNG is deferred to
 * DrawCurBalloons.
 */
void far FightBalloons(int x, int y, int plane)
{
    if (FightBalloonCnt != 0)
        return;
    if (!BalloonIsVisible(plane, x, y))
        return;
    if (CurFightPnt.x == x && CurFightPnt.y == y && CurFightPlane == plane) {
        FightBalloonCnt++;
        return;
    }
    LastFightPnt.x = x;
    LastFightPnt.y = y;
    LastFightPlane = plane;
}

extern int far QueenBalloonCnt;
extern Pnt far CurQueenPnt;
extern int far CurQueenPlane;
extern Pnt far LastQueenPnt;
extern int far LastQueenPlane;

/*
 * Track a visible queen-speech candidate for the next redraw, incrementing the current
 * candidate count on a retained-target match; selection/RNG is deferred to
 * DrawCurBalloons.
 */
void far QueenBalloons(int x, int y, int plane)
{
    if (QueenBalloonCnt != 0)
        return;
    if (!BalloonIsVisible(plane, x, y))
        return;
    if (CurQueenPnt.x == x && CurQueenPnt.y == y && CurQueenPlane == plane) {
        QueenBalloonCnt++;
        return;
    }
    LastQueenPnt.x = x;
    LastQueenPnt.y = y;
    LastQueenPlane = plane;
}

extern int far RestBalloonCnt;
extern Pnt far CurRestPnt;
extern int far CurRestPlane;
extern Pnt far LastRestPnt;
extern int far LastRestPlane;

/*
 * Track a visible resting-ant speech candidate for the next redraw, incrementing the
 * current candidate count on a retained-target match; selection/RNG is deferred to
 * DrawCurBalloons.
 */
void far RestBalloons(int x, int y, int plane)
{
    if (RestBalloonCnt != 0)
        return;
    if (!BalloonIsVisible(plane, x, y))
        return;
    if (CurRestPnt.x == x && CurRestPnt.y == y && CurRestPlane == plane) {
        RestBalloonCnt++;
        return;
    }
    LastRestPnt.x = x;
    LastRestPnt.y = y;
    LastRestPlane = plane;
}

extern int far message_balloon_count;
extern Pnt far CurBalloonPnts[];
extern int far CurBalloonPlane[];
extern int far CurBalloonFlags[];
extern char far * far CurBalloonMsgs[];

/*
 * Queue at most six visible balloons, retaining plane/style/text and converting tile
 * anchors to pixels; spider style supplies pixel coordinates directly. This queues without
 * drawing or taking RNG.
 */
void far AddMsgBalloon(int x, int y, int plane, int style, char far *msg)
{
    int tx;
    int ty;

    if (style == BALLOON_SPIDER_PIXELS) {
        tx = x / tileWidth;
        ty = y / tileHeight;
    } else {
        tx = x;
        ty = y;
    }
    if (message_balloon_count >= 6)
        return;
    if (!BalloonIsVisible(plane, tx, ty))
        return;
    CurBalloonPnts[message_balloon_count].x = style == BALLOON_SPIDER_PIXELS ? x : tileWidth * x + 8;
    CurBalloonPnts[message_balloon_count].y = style == BALLOON_SPIDER_PIXELS ? y : tileHeight * y + 8;
    CurBalloonPlane[message_balloon_count] = plane;
    CurBalloonFlags[message_balloon_count] = style;
    CurBalloonMsgs[message_balloon_count] = msg;
    message_balloon_count++;
}

extern int far WantBFightBalloon;
extern int far BFightBalloonIndex;
extern char far * far * far BFightMsgs;
extern int far WantRFightBalloon;
extern int far RFightBalloonIndex;
extern char far * far * far RFightMsgs;
extern int far WantEggBalloon;
extern long far BFightBalloonTicks;
extern long far RFightBalloonTicks;
extern long far EggBalloonTicks;
extern long far QueenBalloonTicks;
extern int far SRand4(void);
extern int far egg_message_index;
extern char far * far * far EggMsgs;
extern int far WantQueenBalloon;
extern int far QueenBalloonIndex;
extern char far * far * far QueenMsgs;
extern int far WantRestBalloon;
extern int far RestBalloonIndex;
extern char far * far * far RestMsgs;
extern void far font_SetFont(int font);
extern Handle far MakeBalloon(char far *msg, int flags);
extern long far RestBalloonTicks;
extern Handle far mem_Alloc(long size, int flags, char far *name);
extern void (far * far gfx_buffer_intersection_hook)(void far *a, void far *b, void far *c, void far *d);

/* The nested egg guards add three /Zi line entries before the queen timer.
 * With the earlier rectangle grouping, the flush falls at 49B5, before the
 * forbidden interval (49B8,4AFC]. Grouping is inferred, not recovered. */
/*
 * Adopt visible speech candidates and update black fight, red fight, egg, queen, rest
 * channels in that order; require Silly and no scent overlay. Each unpaused expired
 * channel takes two S draws: fights SRand32/SRand2 with +60 ticks, egg SRand32/SRand4 with
 * +170, queen SRand32/SRand4 with +180, rest SRand64/SRand2 with +120. Store deadlines,
 * message indices/flags and queue enabled balloons.
 */
void far DrawCurBalloons(void)
{
    if (!SillySoundsOptionStorage || ELayerMode != EDIT_SCENT_NONE)
        return;
    if (FightBalloonCnt == 0 && LastFightPnt.x >= 0 && LastFightPnt.y >= 0) {
        CurFightPnt = LastFightPnt;
        CurFightPlane = LastFightPlane;
        FightBalloonCnt++;
        RFightBalloonTicks = 0;
        BFightBalloonTicks = 0;
    }
    if (FightBalloonCnt > 0) {
        if (GamePaused == GAME_RUNNING) {
            if (BFightBalloonTicks < TickCount()) {
                BFightBalloonTicks = TickCount() + SRand32() + 60;
                if (SRand2() == 0) {
                    WantBFightBalloon = 1;
                    if (BFightMsgs[++BFightBalloonIndex] == 0)
                        BFightBalloonIndex = 0;
                } else
                    WantBFightBalloon = 0;
            }
            if (RFightBalloonTicks < TickCount()) {
                RFightBalloonTicks = TickCount() + SRand32() + 60;
                if (SRand2() == 0) {
                    WantRFightBalloon = 1;
                    if (RFightMsgs[++RFightBalloonIndex] == 0)
                        RFightBalloonIndex = 0;
                } else
                    WantRFightBalloon = 0;
            }
        }
        if (WantBFightBalloon)
            AddMsgBalloon(CurFightPnt.x, CurFightPnt.y, CurFightPlane, BALLOON_BLACK_FIGHT, BFightMsgs[BFightBalloonIndex]);
        if (WantRFightBalloon)
            AddMsgBalloon(CurFightPnt.x, CurFightPnt.y, CurFightPlane, BALLOON_RED_FIGHT, RFightMsgs[RFightBalloonIndex]);
    }
    if (EggBalloonCnt == 0)
        if (LastEggPnt.x >= 0)
            if (LastEggPnt.y >= 0) {
                CurEggPnt = LastEggPnt;
                CurEggPlane = LastEggPlane;
                EggBalloonCnt++;
                EggBalloonTicks = 0;
                WantEggBalloon = 0;
            }
    if (EggBalloonCnt > 0) {
        if (GamePaused == GAME_RUNNING)
            if (EggBalloonTicks < TickCount()) {
                EggBalloonTicks = TickCount() + SRand32() + 170;
                if (SRand4() == 0) {
                    WantEggBalloon = 1;
                    if (EggMsgs[++egg_message_index] == 0)
                        egg_message_index = 0;
                } else
                    WantEggBalloon = 0;
            }
        if (WantEggBalloon)
            AddMsgBalloon(CurEggPnt.x, CurEggPnt.y, CurEggPlane, BALLOON_EGG_QUEEN_REST, EggMsgs[egg_message_index]);
    }
    if (QueenBalloonCnt == 0 && LastQueenPnt.x >= 0 && LastQueenPnt.y >= 0) {
        CurQueenPnt = LastQueenPnt;
        CurQueenPlane = LastQueenPlane;
        QueenBalloonCnt++;
        QueenBalloonTicks = 0;
        WantQueenBalloon = 0;
    }
    if (QueenBalloonCnt > 0) {
        if (GamePaused == GAME_RUNNING && QueenBalloonTicks < TickCount()) {
            QueenBalloonTicks = TickCount() + SRand32() + 180;
            if (SRand4() == 0) {
                WantQueenBalloon = 1;
                if (QueenMsgs[++QueenBalloonIndex] == 0)
                    QueenBalloonIndex = 0;
            } else
                WantQueenBalloon = 0;
        }
        if (WantQueenBalloon)
            AddMsgBalloon(CurQueenPnt.x, CurQueenPnt.y, CurQueenPlane, BALLOON_EGG_QUEEN_REST, QueenMsgs[QueenBalloonIndex]);
    }
    if (RestBalloonCnt == 0 && LastRestPnt.x >= 0 && LastRestPnt.y >= 0) {
        CurRestPnt = LastRestPnt;
        CurRestPlane = LastRestPlane;
        RestBalloonCnt++;
        RestBalloonTicks = 0;
        WantRestBalloon = 0;
    }
    if (RestBalloonCnt > 0) {
        if (GamePaused == GAME_RUNNING && RestBalloonTicks < TickCount()) {
            RestBalloonTicks = TickCount() + SRand64() + 120;
            if (SRand2() == 0) {
                WantRestBalloon = 1;
                if (RestMsgs[++RestBalloonIndex] == 0)
                    RestBalloonIndex = 0;
            } else
                WantRestBalloon = 0;
        }
        if (WantRestBalloon)
            AddMsgBalloon(CurRestPnt.x, CurRestPnt.y, CurRestPlane, BALLOON_EGG_QUEEN_REST, RestMsgs[RestBalloonIndex]);
    }
}

/*
 * Incomplete DOS entry: checks balloon visibility/message and clears two local buffers,
 * but produces no balloon or persistent state change.
 */
void far EditMsgBalloon(int x, int y, int plane, int style, char far *msg)
{
    char line1[256];
    char line2[256];

    if (BalloonIsVisible(plane, (x >> 4) + MapPnt.x, (y >> 4) + MapPnt.y) && msg != 0) {
        line2[0] = 0;
        line1[0] = 0;
    }
}

/*
 * Run the five-channel speech update/queue operation in DrawCurBalloons, retaining its
 * option, scent, candidate, pause and shared-S draw gates.
 */
void far PreDrawBalloons(void)
{
    DrawCurBalloons();
}


/* OPEN: residue frame layout (0x58), i in DI, pic pointer in memory; logic complete. */

/*
 * Composite at most one visible queued balloon over terrain/Life and any spider buffer,
 * invalidate covered tiles, then clear the entire queue. This stage takes no RNG;
 * DrawCurBalloons already made the speech choices.
 */
void far DrawBalloons(void)
{
    int idx;
    int tx;
    int col;
    int ty;
    int wt;
    int wpix;
    int skip;
    int ht;
    int bpp;
    int rowbytes;
    int div;
    int by;
    int bx;
    int saved;
    int shown;
    Pnt pos;
    Handle hs[1];
    char far *dst;
    char far *bufp;
    int far *pic;
    Handle h;
    int i;
    int row;
    unsigned n; /* low-word byte count retained for _fmemset */

    font_SetFont(2);
    bpp = 2;
    rowbytes = 0x80;
    switch (edit_tile_renderer_kind) {
    case 2:
        bpp = 6;
        rowbytes = 0x48;
    case 1:
        div = 2;
        break;
    case 3:
        div = 8;
        rowbytes = 0x20;
        break;
    }
    if (spider_redraw_tile_left == 500)
        edit_set_viewport_clip();
    balTileRect.left = 500;
    for (i = 0, shown = 0; i < message_balloon_count; i++) {
        if (shown >= 1 || CurBalloonMsgs[i] == 0)
            break;
        pos = CurBalloonPnts[i];
        if (!BalloonIsVisible(CurBalloonPlane[i], pos.x / tileWidth, pos.y / tileHeight))
            continue;
        WinPrintf("Vis message %s at %d,%d", CurBalloonMsgs[i], pos.x, pos.y);
        shown++;
        hs[i] = h = MakeBalloon(CurBalloonMsgs[i], 0);
        pic = (int far *)mem_Lock(h);
        by = pos.y - pic[5] - 4;
        bx = pos.x + 4;
        wt = (bx % tileWidth + pic[4] + tileWidth - 1) / tileWidth;
        ht = (by % tileHeight + pic[5] + tileHeight - 1) / tileHeight;
        balTileRect.top = by / tileHeight - MapPnt.y;
        balTileRect.left = bx / tileWidth - MapPnt.x;
        balTileRect.bottom = ht + balTileRect.top;
        balTileRect.right = balTileRect.left + wt;
        wpix = tileWidth * wt;
        n = ht * wt * rowbytes;
        /* Original CWD-sign-extends the 16-bit allocation sum; keep n unsigned for _fmemset. */
        balBufHandle = mem_Alloc((long)(int)(n + 4), 9, "balbuf");
        balBufPtr = mem_Lock(balBufHandle);
        bufp = balBufPtr;
        ((int far *)bufp)[0] = tileWidth * wt;
        ((int far *)bufp)[1] = tileHeight * ht;
        skip = tileHeight / div * ((int far *)bufp)[0] - wt * bpp;
        dst = bufp + 4;
        _fmemset(dst, 0, n);
        balloonRect.left = tileWidth * balTileRect.left + editTileRect.left;
        balloonRect.top = tileHeight * balTileRect.top + editTileRect.top;
        balloonRect.bottom = balloonRect.top + ((int far *)bufp)[1];
        balloonRect.right = balloonRect.left + ((int far *)bufp)[0];
        edit_prepare_life_tiles(MapPlane / 2);
        saved = i;
        for (row = 0, ty = balTileRect.top; row < ht; row++, ty++, dst += skip) {
            idx = ty * 40 + balTileRect.left;
            for (tx = balTileRect.left, col = 0; col < wt; col++, tx++, dst += bpp, idx++) {
                DoCalcTile(tx, ty);
                if (edit_current_life_tile)
                    edit_compose_life_tile();
                else
                    edit_copy_ground_tile();
                (*gfx_scratch_to_buffer_hook)(dst, wpix);
                if (idx >= 0 && idx < 1200)
                    edit_cached_life_tiles[0][idx] = -1;
            }
        }
        edit_restore_tile_ems_map();
        if (spider_redraw_tile_left != 500)
            (*gfx_buffer_intersection_hook)(&spider_composite_rect, &spider_composite_bitmap, &balloonRect, bufp);
        (*gfx_mask_to_buffer_hook)((char far *)pic + 8, bufp, bx % tileWidth, by % tileHeight);
        if (spider_redraw_tile_left != 500)
            (*gfx_buffer_intersection_hook)(&balloonRect, bufp, &spider_composite_rect, &spider_composite_bitmap);
        mem_Unlock(h);
        mem_Free(h);
        i = saved;
    }
    font_SetFont(0);
    message_balloon_count = 0;
}


extern struct Rect far edit_object15_rect;
extern void far clip_intersect_rect_list(struct Rect far *rects);

/*
 * Intersect the active clip with the Edit tile rectangle plus object 0x15, retaining the
 * latter's screen rectangle.
 */
void far edit_set_viewport_clip(void)
{
    struct Rect rects[3];

    win_GetObjRect(0x15, &edit_object15_rect);
    rects[0] = editTileRect;
    rects[1] = edit_object15_rect;
    rects[2].top = 0x8000;
    clip_intersect_rect_list(rects);
}
