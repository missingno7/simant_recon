/*
 * Defines functional menu title geometry and the menu-bar pixel bounds.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 *
 * Supported five-title shipped menu geometry, with static storage duration.
 * Functional source ownership; no historical producer or capacity claim.
 * Left pixel coordinate of each menu-bar title.
 */

/* menu_helpers stores the running x position here; menu_setup registers title
 * hit areas and menu_tracking positions highlights and popup menus from it.
 * DOS: S10:35F5:01C3 menu_track_bar_selection, S10:35F5:0384 menu_track_popup,
 * S17:384C:0039 menu_load_and_register.
 */
int far menu_title_x_pixels[5];
/*
 * Character count of each menu-bar title.
 */
int far menu_title_char_counts[5];

#include "rect.h"

/*
 * Menu-bar pixel bounds used when drawing and constraining windows.
 */
struct Rect far menu_bar_rect;
