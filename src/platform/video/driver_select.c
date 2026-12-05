/*
 * Identifies the graphics adapter and selects its display and resource drivers. It installs the
 * screen and sprite callback tables for the chosen mode.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 205F; complete original translation unit.
 * Windows: none (DOS only), based on the platform-specific code or DOS release data.
 * Build profile: msc600ax; /AL /Os /Oe /Og /Gs /Zi.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * gfx_force_mono_modes: When nonzero driver selection remaps modes 0->5 and 6/8->7, and mode1
 *   uses banked mono setup then records mode5.
 */

#include "rect.h"

char g_6232[9] = { 4, 1, 4, 1, 4, 1, 8, 1, 4 };
char *g_623C[9] = {
    "Hires EGA", "CGA", "Tandy", "Hercules", "Lores EGA", "Mono EGA",
    "MCGA/VGA Color", "MCGA/VGA mono", "VGA Color"
};
int g_6260 = 0;
/*
 * Set after display-driver setup; gates cursor and alert graphics.
 */
int gfx_driver_initialized = 0;
long g_6264[13] = {
    0x222e0L, 0x9c40L, 0xea60L, 0xea60L, 0xea60L, 0xea60L, 0x2e630L, 0xea60L,
    0L, 0L, 0x3a98L, 0x7530L, 0x7530L
};
/* When nonzero driver selection remaps modes 0->5 and 6/8->7, and mode1 uses
 * banked mono setup then records mode5. Initialized zero; nonzero producer not
 * found.
 */
int gfx_force_mono_modes = 0;
/*
 * Display-mode indexed filename prefixes for graphics resources.
 */
char *gfx_resource_prefixes[9] = {
    "hcega", "mono", "tdyga", "mono", "lcega", "mono", "l256", "mono", "hcega"
};

extern void far gfx_reset_driver_callbacks(void);
extern int far gfx_probe_display_adapters(void);
extern int far gfx_bios_has_tandy_signature(void);
extern char near gfx_display_mode;
extern int far printf(char far *format, ...);
extern void far exit(int code);
extern int far sprintf(char far *buf, char far *format, ...);
extern int far db_SetDataBase(char far * name);
extern void far mouse_load_builtin_cursor_pairs(void);
extern void far Punt(char far *message);
extern void far gfx_planar_init_640x350(void);
extern void far gfx_mono_init_banked_640x400(void);
extern void far gfx_load_fonts_mono_350_400(void);
extern void far gfx_mono350_setup_noop(void);
extern void far gfx_tandy_init_tandy(void);
extern void far gfx_load_fonts_tandy(void);
extern void far gfx_tandy_setup_noop(void);
extern void far gfx_mono_init_hercules(void);
extern void far gfx_load_fonts_hercules(void);
extern void far gfx_hercules_setup_noop(void);
extern void far gfx_planar_init_320x200(void);
extern void far gfx_load_font_planar_320(void);
extern void far gfx_planar320_setup_noop(void);
extern void far gfx_mono_init_ega350_mono(void);
extern void far gfx_vga8_init_vga256(void);
extern void far gfx_load_fonts_vga256(void);
extern void far gfx_vga256_setup_noop(void);
extern void far gfx_mono_init_ega480_mono(void);
extern void far gfx_load_fonts_mono_480(void);
extern void far gfx_mono480_setup_noop(void);
extern void far gfx_planar_init_640x480(void);
extern void far gfx_planar640_font_noop(void);
extern void far gfx_planar640_setup_noop(void);
extern void (far * near gfx_select_large_font_hook)(void);
extern int near gfx_screen_width_pixels;
extern struct Rect far gfx_screen_clip_list;
extern int near gfx_screen_height_pixels;
extern void far gfx_mono_buffer_noop(void);
extern void (far * far gfx_buffer_intersection_hook)();
extern void far gfx_mono_buffer_intersection();
extern void (far * far gfx_mask_to_buffer_hook)();
extern void far gfx_mono_mask_bitmap_to_buffer();
extern void (far * far gfx_copy_to_buffer_hook)();
extern void far gfx_mono_copy_bitmap_to_buffer();
extern void (far * far gfx_scratch_to_buffer_hook)();
extern void far gfx_mono_scratch_to_buffer();
extern void far gfx_tandy_buffer_noop(void);
extern void far gfx_tandy_buffer_intersection();
extern void far gfx_tandy_mask_to_buffer();
extern void far gfx_tandy_copy_to_buffer();
extern void far gfx_tandy_scratch_to_buffer();
extern void far gfx_planar_buffer_noop(void);
extern void far gfx_planar_buffer_intersection();
extern void far gfx_planar_mask_to_buffer();
extern void far gfx_planar_copy_to_buffer();
extern void far gfx_planar_scratch_to_buffer();

/*
 * Detects the display adapter and mode, selects driver callbacks, opens the matching resource database, loads cursor/font resources and initializes video state. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far gfx_select_driver_resources(char far *dbname)
{
    char path[100];
    char far *msg;
    int mode;
    int adapter;
    int display;
    int info;

    gfx_reset_driver_callbacks();
    info = gfx_probe_display_adapters();
    display = (char)(info >> 8);
    adapter = info & 0xff;
    mode = -1;
    if (adapter & 0x80) {
        mode = 3;
    } else {
        switch (adapter) {
        case 1:
            msg = "MDA system detected. Cannot run graphics.";
            break;
        case 2:
            mode = gfx_bios_has_tandy_signature() ? 2 : 1;
            break;
        case 4:
            mode = 7;
            break;
        case 5:
            if (display == 3 || display == 5) {
                mode = 8;
                break;
            }
        case 3:
            switch (display) {
            case 1:
            case 4:
                mode = 5;
                break;
            case 2:
                mode = 1;
                break;
            case 3:
            case 5:
                mode = 0;
                break;
            }
            break;
        }
    }
    if (gfx_display_mode == -1) {
        if (mode == -1) {
            printf(msg);
            exit(4);
        }
        gfx_display_mode = mode;
    }
    if (gfx_force_mono_modes) {
        switch (gfx_display_mode) {
        case 0:
            gfx_display_mode = 5;
            break;
        case 1:
            gfx_display_mode = 1;
            break;
        case 6:
        case 8:
            gfx_display_mode = 7;
            break;
        }
    }
    sprintf(path, "%s%s", gfx_resource_prefixes[gfx_display_mode], dbname);
    db_SetDataBase(path);
    mouse_load_builtin_cursor_pairs();
    switch (gfx_display_mode) {
    case 0:
        gfx_planar_init_640x350();
        gfx_planar640_font_noop();
        gfx_planar640_setup_noop();
        break;
    case 1:
        if (gfx_force_mono_modes) {
            gfx_mono_init_banked_640x400();
            gfx_display_mode = 5;
        }
        gfx_load_fonts_mono_350_400();
        gfx_mono350_setup_noop();
        break;
    case 2:
        gfx_tandy_init_tandy();
        gfx_load_fonts_tandy();
        gfx_tandy_setup_noop();
        break;
    case 3:
        gfx_mono_init_hercules();
        gfx_load_fonts_hercules();
        gfx_hercules_setup_noop();
        break;
    case 4:
        gfx_planar_init_320x200();
        gfx_load_font_planar_320();
        gfx_planar320_setup_noop();
        break;
    case 5:
        gfx_mono_init_ega350_mono();
        gfx_load_fonts_mono_350_400();
        gfx_mono350_setup_noop();
        break;
    case 6:
        gfx_vga8_init_vga256();
        gfx_load_fonts_vga256();
        gfx_vga256_setup_noop();
        break;
    case 7:
        gfx_mono_init_ega480_mono();
        gfx_load_fonts_mono_480();
        gfx_mono480_setup_noop();
        break;
    case 8:
        gfx_planar_init_640x480();
        gfx_planar640_font_noop();
        gfx_planar640_setup_noop();
        break;
    default:
        Punt("Illegal graphics mode for this version of SimCity");
        break;
    }
    (*gfx_select_large_font_hook)();
    gfx_screen_clip_list.right = gfx_screen_width_pixels;
    gfx_screen_clip_list.bottom = gfx_screen_height_pixels;
    gfx_driver_initialized = 1;
    if (gfx_display_mode & 1) {
        gfx_mono_buffer_noop();
        gfx_buffer_intersection_hook = gfx_mono_buffer_intersection;
        gfx_mask_to_buffer_hook = gfx_mono_mask_bitmap_to_buffer;
        gfx_copy_to_buffer_hook = gfx_mono_copy_bitmap_to_buffer;
        gfx_scratch_to_buffer_hook = gfx_mono_scratch_to_buffer;
    } else if (gfx_display_mode == 2) {
        gfx_tandy_buffer_noop();
        gfx_buffer_intersection_hook = gfx_tandy_buffer_intersection;
        gfx_mask_to_buffer_hook = gfx_tandy_mask_to_buffer;
        gfx_copy_to_buffer_hook = gfx_tandy_copy_to_buffer;
        gfx_scratch_to_buffer_hook = gfx_tandy_scratch_to_buffer;
    } else {
        gfx_planar_buffer_noop();
        gfx_buffer_intersection_hook = gfx_planar_buffer_intersection;
        gfx_mask_to_buffer_hook = gfx_planar_mask_to_buffer;
        gfx_copy_to_buffer_hook = gfx_planar_copy_to_buffer;
        gfx_scratch_to_buffer_hook = gfx_planar_scratch_to_buffer;
    }
}
