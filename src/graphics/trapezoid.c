/*
 * Fills a quadrilateral one scanline at a time. Its edges advance using 16.16 fixed point
 * arithmetic.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 1FAA; complete original translation unit.
 * Windows: GR, from recorded function pairs in the Windows symbol inventory.
 * Build profile: msc600ax; /AL /Os /Oe /Og /Gs /Zi.
 *
 * The local copy `p = q` is what makes /Og load the far pointer with a split
 * `mov di,[bp+6]; mov es,[bp+8]` (and spill it to a temp) instead of `les di,[bp+6]`;
 * `top` doubles as the scanline counter (no separate y: frame 0x22).
 */

#include "pt.h"

extern char near gfx_display_mode;
extern void (far * near gfx_set_attributes_hook)(int a, int b, int c);
extern void (far * near gfx_invert_rect_hook)(int left, int top, int right, int bottom);
extern void (far * near gfx_fill_rect_hook)(int x0, int y0, int x1, int y1, int color);
extern void (far * near gfx_pattern_rect_hook)(int x0, int y0, int x1, int y1, int color);

/*
 * Rasterizes a four-point trapezoid one scanline at a time through the active fill, pattern or invert callbacks. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far TrapFill(struct Pt far *q, int fore, int back)
{
    int top;
    int x0;
    int x1;
    int bottom;
    long dy;
    long sl;
    long sr;
    long fl;
    long fr;
    struct Pt far *p;

    p = q;
    top = p[0].y;
    bottom = p[2].y;
    x0 = p[0].x;
    x1 = p[1].x;
    dy = bottom - top;
    sl = ((long)(x0 - p[3].x) << 16) / dy;
    sr = ((long)(x1 - p[2].x) << 16) / dy;
    fl = (long)x0 << 16;
    fr = (long)x1 << 16;
    if (gfx_display_mode & 1)
        fore = back;
    (*gfx_set_attributes_hook)(fore, back, fore);
    for (; top < bottom; top++) {
        if (fore == -1)
            (*gfx_invert_rect_hook)(x0, top, x1, top + 1);
        else if (back == fore)
            (*gfx_fill_rect_hook)(x0, top, x1, top + 1, fore);
        else
            (*gfx_pattern_rect_hook)(x0, top, x1, top + 1, 0x20);
        fl -= sl;
        x0 = fl >> 16;
        fr -= sr;
        x1 = fr >> 16;
    }
}
