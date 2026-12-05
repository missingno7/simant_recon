/*
 * Loads Macintosh format bitmap fonts and converts their byte order for DOS. It measures strings
 * and glyphs and builds text images.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 25E7; complete original translation unit.
 * Windows: SIMTWO, from recorded function pairs in the Windows symbol inventory.
 * Build profile: msc600ax; /AL /Od /Zi.
 */

typedef struct _iobuf FILE;

struct Font {
    int fontType;
    int firstChar;
    int lastChar;
    int widMax;
    int kernMax;
    int nDescent;
    int fRectWidth;
    int fRectHeight;
    int owTLoc;
    int ascent;
    int descent;
    int leading;
    int rowWords;
    char far *image;
    int far *locTable;
    int far *owTable;
    int proportional;
    int missing;
};

extern int g_6740;
extern int g_673E;

int g_673E = 80;
int g_6740 = 16;

extern unsigned far fread(void far *buf, unsigned size, unsigned count, FILE far *fp);

/*
 * Byte-swaps the word fields in a loaded font image into the DOS host word order. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far font_read_big_endian_words(int far *p, int count, FILE far *fp)
{
    int w;
    int i;
    unsigned char ch1;
    unsigned char ch2;

    fread(p, count, 2, fp);
    for (i = 0; i < count; i++) {
        w = *p;
        ch1 = ((unsigned char *)&w)[0];
        ch2 = ((unsigned char *)&w)[1];
        w = (ch1 << 8) | ch2;
        *p++ = w;
    }
}

extern char far * far mem_malloc(unsigned size, char far *name);
extern FILE far * far fopen(char far *name, char far *mode);
extern void far free(void far *p);
extern int far fclose(FILE far *fp);

int far _font_StringWidth(unsigned char far *s, struct Font far *font);

/*
 * Loads a font resource and initializes its glyph data and metric tables. The recorded static call path contains no S/R draw or SaveRec write.
 */
struct Font far * far font_ReadFont(char far *name)
{
    FILE far *fp;
    struct Font far *font;
    int count;
    int size;

    font = (struct Font far *)mem_malloc(0x2a, "FontHeader");
    if (font == 0)
        return 0;
    fp = fopen(name, "rb");
    if (fp == 0) {
        free(font);
        return 0;
    }
    font_read_big_endian_words((int far *)font, 13, fp);
    if (font->fRectHeight > g_6740) {
        free(font);
        return 0;
    }
    count = font->lastChar - font->firstChar + 3;
    size = font->rowWords * font->fRectHeight * 2;
    font->image = mem_malloc(size, "FONTIMAGE");
    font->locTable = (int far *)mem_malloc(count * 2, "locTable");
    font->owTable = (int far *)mem_malloc(count * 2, "owTable");
    fread(font->image, size, 1, fp);
    font_read_big_endian_words(font->locTable, count, fp);
    font_read_big_endian_words(font->owTable, count, fp);
    fclose(fp);
    font->proportional = (font->fontType & 0x2000) == 0;
    font->missing = font->lastChar - font->firstChar + 1;
    return font;
}

/*
 * Writes a diagnostic dump of the currently loaded font data; it does not change game simulation state. The recorded static call path contains no S/R draw or SaveRec write.
 */
struct Font far * far font_DumpFont(struct Font far *font)
{
    if (font == 0)
        return 0;
    if (font->image)
        free(font->image);
    if (font->locTable)
        free(font->locTable);
    if (font->owTable)
        free(font->owTable);
    if (font)
        free(font);
    return 0;
}

extern unsigned far _fstrlen(char far *s);

#include "bitmap.h"

extern struct Bitmap far out_buffer;
extern void far ClearBuffer(char far *buf, int size);
extern int far source_bitmap_width;
extern int far dest_bitmap_width;
extern void far DrawChar(char far *, char far *, int, int, int, int);

/*
 * Returns the pixel width of a string using the explicitly supplied font record. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far _font_StringWidth(unsigned char far *s, struct Font far *font)
{
    char c;
    int extra;
    int i;
    int result;

    i = 0;
    result = 0;
    if (font->proportional) {
        if (font->kernMax < 0)
            extra = 1;
        else
            extra = 0;
        while (s[i]) {
            if (font->owTable[s[i]] != -1) {
                result += (unsigned char)font->owTable[s[i]];
                i++;
            } else {
                result += (unsigned char)font->owTable[font->missing];
                i++;
            }
            result += extra;
        }
    } else {
        result = _fstrlen(s) * font->widMax;
    }
    return result;
}

/*
 * Returns the pixel width of one character using the explicitly supplied font record. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far _font_CharWidth(int ch, struct Font far *font)
{
    int extra;
    int i;
    int result;

    i = 0;
    result = 0;
    ch &= 0xff;
    if (font->proportional) {
        if (font->kernMax < 0)
            extra = 1;
        else
            extra = 0;
        if (font->owTable[ch] != -1)
            result += (unsigned char)font->owTable[ch];
        else
            result += (unsigned char)font->owTable[font->missing];
        result += extra;
    } else {
        result = font->widMax;
    }
    return result;
}

/*
 * Returns the pixel height stored in the explicitly supplied font record. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far _font_FontHeight(struct Font far *font)
{
    return font->fRectHeight - 1;
}

/*
 * Returns the line advance for the supplied font record. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far _font_LineHeight(struct Font far *font)
{
    return font->leading + font->fRectHeight - 1;
}

/*
 * Allocates and renders a string into a bitmap using the supplied font, returning its pixel buffer. The recorded static call path contains no S/R draw or SaveRec write.
 */
struct Bitmap far * far font_MakeImage(unsigned char far *s, int x, struct Font far *font)
{
    register int i;
    int xofs;
    int width;
    int edge;
    int pen;
    int glyphWidth;
    int kk;
    unsigned char ch;
    int sx;

    i = 0;
    pen = x;
    width = font->widMax;
    ClearBuffer(out_buffer.bits, g_673E * g_6740);
    source_bitmap_width = font->rowWords * 2;
    dest_bitmap_width = (_font_StringWidth(s, font) + x + 7) >> 3;
    out_buffer.height = font->fRectHeight;
    edge = (g_673E << 3) - font->fRectWidth;
    for (i = 0; s[i] && pen < edge; i++) {
        ch = s[i];
        if (font->owTable[ch] == -1)
            ch = (unsigned char)font->missing;
        kk = (unsigned)font->owTable[ch] >> 8;
        if (font->proportional)
            width = (unsigned char)font->owTable[ch];
        sx = font->locTable[ch];
        glyphWidth = font->locTable[ch + 1] - sx;
        if (font->kernMax < 0) {
            xofs = 0;
            width++;
        } else {
            xofs = font->kernMax + kk;
        }
        DrawChar(font->image + source_bitmap_width, out_buffer.bits, glyphWidth, font->fRectHeight - 1, sx, pen + xofs);
        pen += width;
    }
    out_buffer.width = pen;
    out_buffer.height--;
    return &out_buffer;
}
