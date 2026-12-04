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
