/*
 * Defines the functional spider composition bitmap, its pixel rectangle and seven-tile redraw origin.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

typedef struct Point {
    int x;
    int y;
} Point;

typedef struct SpiderImage {
    Point dimensions;
    unsigned char pixels[6272];
} SpiderImage;

/* Width and height are the four-byte prefix; supported VGA8 HCEGANT
 * accesses fit the 6,276-byte owner. Synthetic oversized dimensions do
 * not establish a larger original allocation.
 */
SpiderImage far spider_composite_bitmap;

#include "rect.h"

/* Left tile of the seven-by-seven spider redraw area; 500 disables it. */
int far spider_redraw_tile_left;
/* Top tile of the seven-by-seven spider redraw area; 500 disables it. */
int far spider_redraw_tile_top;
/*
 * Screen rectangle occupied by the spider composite bitmap.
 */
struct Rect far spider_composite_rect;
