/*
 * Draws bitmap resources at window objects. It also prints text inside a rectangle and handles
 * picture buffer formats.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 259D; complete original translation unit.
 * Windows: SIMTWO, from recorded function pairs in the Windows symbol inventory.
 * Build profile: msc600ax; /AL /Os /Oe /Og /Gs /Zi.
 */

#include "rect.h"

#include "picture.h"

extern char far * far db_LoadObject(int object, int kind);
extern void far db_ReleaseObject(unsigned object, int kind);
extern void far GPutPacked(int x, int y, char far *pic);
extern void far GPutPic(int x, int y, char far *image);
extern void far GPutImg(int x, int y, char far *image);
extern void far * far malloc(unsigned size);
extern void far free(void far * block);
extern int far WinPrintf(char far *format, ...);
extern void far gfx_tandy_mask_to_buffer(char far *image, char far *buffer, int shift, int flag);
extern void far gfx_mono_mask_bitmap_to_buffer(char far *image, char far *buffer, int shift, int flag);
extern void far gfx_planar_mask_to_buffer(char far *image, char far *buffer, int shift, int flag);
extern void far GRectFill(struct Rect far *rect, int color);
extern void _fastcall win_LockWin(int win);
extern void _fastcall win_UnlockWin(int win);
extern char far * _fastcall win_ObjAddr(int obj);
extern int far font_FontHeight(void);
extern int far font_CharWidth(int c);
extern void far font_PrintStr(int x, int y, char far *text);
extern char far * far _fstrncpy(char far *dst, char far *src, unsigned int n);

extern int near _foreColor;
extern char near gfx_fill_pattern;
extern char near gfx_display_mode;
extern unsigned int (far * near gfx_picture_size_hook)(int x0, int y0, int x1, int y1);
extern void (far * near gfx_capture_rect_hook)(int x0, int y0, int x1, int y1, char far *buffer);

int _fastcall win_DrawBitMap(int x, int y, int id);


/*
 * Loads and draws a picture resource at pixel coordinates, converting masked pictures to a captured background buffer when needed; returns whether the resource loaded. The recorded static call path contains no S/R draw or SaveRec write.
 */
int _fastcall win_DrawBitMap(int x, int y, int id)
{
    char far *h;
    struct Pic far *pic;
    int x1;
    int y1;
    unsigned int n;

    h = db_LoadObject(id, 2);
    if (h != 0) {
        pic = *(struct Pic far * far *)h;
        if (pic->type == -1) {
            GPutPacked(x, y, (char far *)pic);
            db_ReleaseObject(id, 2);
            return 1;
        }
        /* STEERING: this folded range check preserves the split DI/ES reload.
           The original eliminated expression is unknown; x is a hypothesis. */
        if ((unsigned)x >= 0 && (*(struct Pic far * far *)h)->type == (int)0x8000) {
            GPutPacked(x, y, *(char far * far *)h);
        }
        else if (pic->type == 0) {
            if (pic->mode == 1)
                GPutImg(x, y, (char far *)pic + 8);
            else
                GPutPic(x, y, (char far *)pic + 8);
        }
        else if (pic->type == 3) {
            if (gfx_display_mode == 2) {
                x1 = ((x & ~1) + pic->width + 3) & ~1;
                y1 = pic->height + y;
                h = malloc((*gfx_picture_size_hook)(x & ~1, y, x1, y1));
                (*gfx_capture_rect_hook)(x & ~1, y, x1, y1, h);
                gfx_tandy_mask_to_buffer((char far *)pic + 8, h, x & 1, 0);
                GPutPic(x & ~1, y, h);
            } else {
                x1 = ((x & ~7) + pic->width + 15) & ~7;
                y1 = pic->height + y;
                n = (*gfx_picture_size_hook)(x & ~7, y, x1, y1);
                WinPrintf("\nGGetPic - trans @ %d, %d (%d, %d), bytes=%u", x & ~7, y, x1, y1, n);
                h = malloc(n + 1);
                h[n] = 0xf3;
                (*gfx_capture_rect_hook)(x & ~7, y, x1, y1, h);
                WinPrintf("\nGPutPic size AA %d, %d, tag=%x", *(int far *)h, *(int far *)h + 2, (unsigned char)h[n]);
                if (gfx_display_mode & 1)
                    gfx_mono_mask_bitmap_to_buffer((char far *)pic + 8, h, x & 7, 0);
                else
                    gfx_planar_mask_to_buffer((char far *)pic + 8, h, x & 7, 0);
                WinPrintf("\nGPutPic size %d, %d, tag=%x", *(int far *)h, *(int far *)h + 2, (unsigned char)h[n]);
                GPutPic(x & ~7, y, h);
            }
            free(h);
        }
        db_ReleaseObject(id, 2);
        return 1;
    }
    return 0;
}



/*
 * Draws a bitmap at the rectangle origin, filling the rectangle with the current pattern if the resource cannot be loaded. The recorded static call path contains no S/R draw or SaveRec write.
 */
void _fastcall win_DrawBitMapAtObj(int id, struct Rect far *rect)
{
    if (!win_DrawBitMap(rect->left, rect->top, id))
        GRectFill(rect, gfx_fill_pattern | _foreColor);
}

/*
 * Locks the containing window, draws the bitmap at the numbered object origin (or fills on load failure), then unlocks it. The recorded static call path contains no S/R draw or SaveRec write.
 */
void _fastcall win_DrawBitMapAtObjNum(int obj, int id)
{
    struct Rect far *rect;

    win_LockWin(obj);
    rect = (struct Rect far *)win_ObjAddr(obj);
    if (!win_DrawBitMap(rect->left, rect->top, id))
        GRectFill(rect, gfx_fill_pattern | _foreColor);
    win_UnlockWin(obj);
}

/* `start` (always 0, read only in `brk == start`) and the order of the chained zero
   assignment reproduce the original's two dead stores: MSC keeps the store of a local whose
   only read is later replaced by the propagated constant, and the home of the enregistered i
   receives its own store in chain position (worker resG).  The name is a hypothesis. */
void _fastcall win_PrintTextInRect(int first, char far *text, struct Rect far *rect)
{
    int c;
    int start;
    int pixw;
    int brk;
    int line;
    int done;
    char far *p;
    int y;
    int w;
    int lh;
    int nlines;
    int len;
    char buf[150];
    int i;

    w = rect->right - rect->left;
    y = rect->top;
    lh = font_FontHeight();
    nlines = (rect->bottom - rect->top) / lh;
    line = 0;
    while (*text) {
        if (first + nlines <= line)
            break;
        p = text;
        done = start = i = brk = pixw = 0;
        while (pixw < w && !done) {
            c = *p++;
            pixw += font_CharWidth(c);
            if (pixw < w) {
                switch (c) {
                case 0:
                case 10:
                case 13:
                    done = 1;
                case ' ':
                case '(':
                case '[':
                case '{':
                    brk = i - 1;
                    break;
                case '!':
                case ')':
                case ',':
                case '-':
                case '.':
                case '?':
                case ']':
                case '}':
                    brk = i;
                    break;
                }
            }
            i++;
        }
        if (brk == start)
            brk = i - 1;
        if (first <= line) {
            len = brk + 1;
            _fstrncpy(buf, text, len);
            buf[len] = 0;
            font_PrintStr(rect->left, y, buf);
        }
        text += len;
        while (*text == ' ')
            text++;
        if (*text == 10 || *text == 13)
            text++;
        y += lh;
        line++;
    }
}
