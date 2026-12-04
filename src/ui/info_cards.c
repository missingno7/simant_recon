/*
 * Displays the information window and card resources with styled text. It also contains byte
 * order conversion helpers used when reading those resources.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: overlay section 23 (S23); segment 39C7; complete original translation unit.
 * Windows: _TEXT, from recorded function pairs in the Windows symbol inventory. This is outside
 * the six named application groups.
 * Nested-test and statement layout is inferred from /Zi relocation order, not recovered.
 */

#include "windows_ids.h"

int g_2E04[16] = { 0 };
int g_2E24 = 0;
int g_2E26 = 0x80;

/*
 * Swap the two 16-bit halves of a resource long after per-word byte swapping.
 */
void far XFlipLong(unsigned far *words)
{
    unsigned first = words[0];
    words[0] = words[1];
    words[1] = first;
}

/*
 * Swap bytes in each two-byte resource word in place; length must be even because the
 * final pair is not separately bounded.
 */
void far FlipWords(unsigned char far *bytes, long length)
{
    long i;
    unsigned char saved;

    for (i = 0L; i < length; i += 2L) {
        saved = bytes[i];
        bytes[i] = bytes[i + 1L];
        bytes[i + 1L] = saved;
    }
}

void far DisplayCard(int card);

#include "rect.h"

struct HotSpot {
    struct Rect r;
    int id;
};

struct TextRez {
    char name[32];
    int id;
};

struct StyleRun {
    long pos;
    int height;
    int ascent;
    int font;
    int face;
    int size;
    int color[3];
};

static struct HotSpot far fd_4EE5_0000[64];
static struct HotSpot far fd_4EE5_0280[64];
struct TextRez far fd_4EE5_0500[] = {
    { "HIGHLIGHTED", 901 },
    { "CHITIN", 910 },
    { "MAXILLAE", 911 },
    { "OCELLI", 912 },
    { "INFRABUCCAL", 913 },
    { "CROP", 914 },
    { "MIDGUT", 915 },
    { "TROPHALLAXIS", 916 },
    { "CASTE", 917 },
    { "LARVAE", 918 },
    { "PUPATE", 919 },
    { "CASTES", 920 },
    { "PUPAE", 921 },
    { "ECLOSE", 922 },
    { "CALLOWS", 923 },
    { "PHEROMONES", 924 },
    { "BROOD", 925 },
    { "HONEYDEW", 926 },
    { "APHIDS", 927 },
    { "BREEDERS", 928 },
    { "RECRUIT", 929 },
    { "FORAGE", 963 },
    { "FORAGING", 964 },
    { "QUEENCHAMBER", 965 },
    { "NURSERIES", 966 },
    { "EGGS", 967 },
    { "NOP", 0 }
};

/*
 * Redraw the retained information card when content flag 2 is set.
 */
void far win_DrawInfoWindow(int flags)
{
    if (flags & 2)
        DisplayCard(g_2E26);
}

static int g_8C22;
static int g_8C24;

extern unsigned int far _fstrlen(char far *s);
extern void far font_SetFont(int font);
extern int far font_FontHeight(void);
extern void far Punt(char far *format, ...);
extern char far * far _fstrncpy(char far *, char far *, unsigned int);
extern int far WinPrintf(char far *format, ...);
extern void far font_PrintStr(int x, int y, char far *text);
extern char far * far _fstrcpy(char far *dst, char far *src);
extern unsigned char near _ctype[];
extern int far _fstrcmp(char far *a, char far *b);
extern int far font_CharWidth(int c);


/*
 * Wrap resource text using two style-selected fonts and draw within the requested line
 * range; optionally record recognized styled phrases as clickable popup rectangles.
 */
void far win_PrintStyleTextInRect(char far *text, int far *styl, struct Rect far *rect,
                                  int firstLine, int font1, int font2, int record)
{
    char buf[120];
    int n;
    int idx;
    int x;
    int start;
    int brk;
    int done;
    int w;
    int line;
    int maxLines;
    int lineH;
    int y;
    int width;
    int len;
    int pos;
    int styleIdx;
    struct StyleRun far *styles;

    styleIdx = 0;
    pos = 0;
    styles = styl ? (struct StyleRun far *)(styl + 1) : 0;
    len = _fstrlen(text);
    width = rect->right - rect->left;
    y = rect->top + 4;
    font_SetFont(font1);
    lineH = font_FontHeight();
    font_SetFont(font2);
    if (font_FontHeight() > lineH)
        lineH = font_FontHeight();
    maxLines = (rect->bottom - rect->top) / lineH;
    if (record)
        g_8C24 = 0;
    if (styl && styles->face == 0x100)
        font_SetFont(font2);
    else
        font_SetFont(font1);
    for (line = 0; len > pos && line < firstLine + maxLines; line++) {
        w = 0;
        done = 0;
        brk = 0;
        start = pos;
        x = rect->left + 1;
        while (width > w && done == 0) {
            if (styl)
                if (*styl > styleIdx + 1)
                    if (styles[styleIdx + 1].pos <= (long)pos) {
                        styleIdx++;
                        n = pos - start;
                        if (n > 0) {
                            if (n > 110)
                                Punt("len = %d", n);
                            _fstrncpy(buf, &text[start], n);
                            buf[n] = 0;
                            WinPrintf("%d(%d)(%d): [%s]\n", pos, n, styles[styleIdx].face, buf);
                            font_PrintStr(x, y, buf);
                            if (record && styles[styleIdx - 1].face == 0x100) {
                                idx = 0;
                                while (buf[idx] == ' ')
                                    _fstrcpy(buf + idx, buf + idx + 1);
                                for (; buf[idx]; idx++)
                                    if ((_ctype + 1)[buf[idx]] & 2)
                                        buf[idx] -= 0x20;
                                for (idx = 0; fd_4EE5_0500[idx].id != 0; idx++)
                                    if (_fstrcmp(buf, fd_4EE5_0500[idx].name) == 0)
                                        break;
                                if (fd_4EE5_0500[idx].id != 0) {
                                    fd_4EE5_0000[g_8C24].r.left = x;
                                    fd_4EE5_0000[g_8C24].r.right = rect->left + w;
                                    fd_4EE5_0000[g_8C24].r.top = y;
                                    fd_4EE5_0000[g_8C24].r.bottom = y + lineH;
                                    fd_4EE5_0000[g_8C24].id = fd_4EE5_0500[idx].id;
                                    g_8C24++;
                                } else {
                                    WinPrintf("\nERROR: Cannot file text rez(%s)\n", buf);
                                }
                            }
                        }
                        x = rect->left + w + 1;
                        if (styles[styleIdx].face == 0x100)
                            font_SetFont(font2);
                        else
                            font_SetFont(font1);
                        start = pos;
                    }
            w += font_CharWidth(text[pos]);
            if (w < width) {
                switch (text[pos]) {
                case 0:
                case '\n':
                case '\r':
                    done = 1;
                case ' ':
                case '(':
                case '[':
                case '{':
                    brk = pos;
                    break;
                case '!':
                case ')':
                case ',':
                case '-':
                case '.':
                case '?':
                case ']':
                case '}':
                    brk = pos + 1;
                    break;
                }
            }
            pos++;
        }
        if (brk != 0) {
            pos = brk;
            if (pos < start)
                start = pos;
        }
        if (line >= firstLine)
            if ((n = pos - start) > 0) {
                _fstrncpy(buf, &text[start], n);
                buf[n] = 0;
                font_PrintStr(x, y, buf);
            }
        while (text[pos] == ' ')
            pos++;
        if (text[pos] == '\n' || text[pos] == '\r')
            pos++;
        y += lineH;
    }
}


/* The three nested tests above take three declaration numbers. These unnamed
 * parameters preserve the later functions' declaration context; spelling is inferred. */
extern char far * far res_load_with_alloc_type(int, int, int);
extern char far * far mem_Lock(char far * far * handle);

/*
 * Measure wrapped resource text height in pixels using the greater of the two font heights
 * and style-run face selection.
 */
int far win_GetStyleTextHeight(char far *text, int far *styl, int width, int font1, int font2)
{
    int w;
    int pos;
    int brk;
    int done;
    int lineH;
    int lines;
    int styleIdx;
    int len;
    struct StyleRun far *styles;

    styleIdx = 0;
    pos = 0;
    lines = 0;
    styles = styl ? (struct StyleRun far *)(styl + 1) : 0;
    len = _fstrlen(text);
    font_SetFont(font1);
    lineH = font_FontHeight();
    font_SetFont(font2);
    if (font_FontHeight() > lineH)
        lineH = font_FontHeight();
    if (styl) {
        if (styles->face == 0x100)
            font_SetFont(font2);
        else
            font_SetFont(font1);
    } else
        font_SetFont(font1);
    while (pos < len) {
        w = 0;
        done = 0;
        brk = 0;
        while (w < width && done == 0) {
            if (styl)
                if (styleIdx + 1 < *styl && styles[styleIdx + 1].pos <= (long)pos) {
                    styleIdx++;
                    if (styles[styleIdx].face == 0x100)
                        font_SetFont(font2);
                    else
                        font_SetFont(font1);
                }
            w += font_CharWidth(text[pos]);
            if (w < width) {
                switch (text[pos]) {
                case 0:
                case '\n':
                case '\r':
                    done = 1;
                case ' ':
                case '(':
                case '[':
                case '{':
                    brk = pos;
                    break;
                case '!':
                case ')':
                case ',':
                case '-':
                case '.':
                case '?':
                case ']':
                case '}':
                    brk = pos + 1;
                    break;
                }
            }
            pos++;
        }
        if (brk != 0)
            pos = brk;
        while (text[pos] == ' ')
            pos++;
        if (text[pos] == '\n' || text[pos] == '\r')
            pos++;
        lines++;
    }
    return lines * lineH;
}


extern void far win_SetObjFormatStr(int obj, char far *text);
/* Offsets the additional nested test in win_GetStyleTextHeight (inferred layout). */
extern char far * far * far mem_Unlock(char far * far *);
extern void far db_PurgeObject(int object, int kind);
extern void _fastcall win_DrawTitle(int obj);
extern void _fastcall win_GetObjRect(int obj, struct Rect far *rect);
extern void far clip_SetWin(int win);
extern void far clip_SubInclude(struct Rect far *rect);
extern long far mem_Size(char far * far * handle);
extern void _fastcall win_SetColorFromObjNum(int obj);
/* The prototypes without parameter names in this file are written that way because the
 * operand order of DisplayCard's pointer sums depends on how many identifiers the file
 * has declared before it (docs/codegen-rules.md); the names are not known to be absent
 * in the original. */
extern void far * far _fmemcpy(void far *, void far *, unsigned int);
extern int _fastcall win_DrawBitMap(int x, int y, int id);
extern void far * far _fmemchr(void far *, int, unsigned int);
extern void far * far _fmemmove(void far *, void far *, unsigned int);
extern void far debug_message_noop(char far *text);

struct PicRec {
    int id;
    int top;
    int left;
    int bottom;
    int right;
    int nLinks;
};

struct TextRec {
    struct Rect r;
    int nFrames;
};


/* Draws an information card: its title, then the picture records (with their link
 * rectangles) and the styled text records of the card resource.
 * `k` counts the picture links as well as the text frames and the style runs, and the
 * title is walked with its own pointer: only this assignment of variables gives the
 * original frame. */
void far DisplayCard(int card)
{
    long size;
    long off;
    char far *h1;
    char far *h2;
    char far *p;
    char far *q;
    char far *cur;
    char far *base;
    struct Rect r;
    char hdr[4];
    struct PicRec pic;
    struct TextRec tr;
    int k;
    int i;
    int t;
    int rez;
    char far *hText;
    char far *hStyl;
    int far *styl;
    char far *text;
    int tlen;
    struct StyleRun far *styles;
    char far *nul;

    off = 4;
    g_2E26 = card;
    WinPrintf("DisplayCard(cardRez)(%d)\n", card);
    h1 = res_load_with_alloc_type(card, 0x11, 1);
    if (h1 == 0) {
        WinPrintf("Card Resource not found.\n");
        return;
    }
    h2 = res_load_with_alloc_type(card, 0x13, 1);
    if (h2 != 0) {
        p = mem_Lock(h2);
        for (cur = p; *cur; cur++)
            if (*cur == '_')
                *cur = ' ';
        win_SetObjFormatStr(OBJ_INFO_TITLE, p);
        mem_Unlock(h2);
        db_PurgeObject(card, 0x13);
        win_DrawTitle(OBJ_INFO_TITLE);
    }
    win_GetObjRect(OBJ_INFO_CONTENT, &r);
    clip_SetWin(WIN_INFO);
    clip_SubInclude(&r);
    size = mem_Size(h1);
    base = mem_Lock(h1);
    win_SetColorFromObjNum(OBJ_INFO_CONTENT);
    g_8C22 = 0;
    while (off < size) {
        _fmemcpy(hdr, &base[off], 4);
        off += 4;
        switch (hdr[0]) {
        case 'P':
            _fmemcpy(&pic, &base[off], 12);
            off += 12;
            FlipWords((unsigned char far *)&pic, 12);
            win_DrawBitMap(pic.left + r.left, pic.top + r.top, pic.id);
            win_SetColorFromObjNum(OBJ_INFO_CONTENT);
            for (k = 0; k < pic.nLinks; k++) {
                _fmemcpy(&fd_4EE5_0280[g_8C22], &base[off], 10);
                off += 10;
                FlipWords((unsigned char far *)&fd_4EE5_0280[g_8C22], 10);
                t = fd_4EE5_0280[g_8C22].r.left;
                fd_4EE5_0280[g_8C22].r.left = fd_4EE5_0280[g_8C22].r.top;
                fd_4EE5_0280[g_8C22].r.top = t;
                t = fd_4EE5_0280[g_8C22].r.right;
                fd_4EE5_0280[g_8C22].r.right = fd_4EE5_0280[g_8C22].r.bottom;
                fd_4EE5_0280[g_8C22].r.bottom = t;
                g_8C22++;
            }
            break;
        case 'T':
            _fmemcpy(&tr, &base[off], 10);
            off += 10;
            FlipWords((unsigned char far *)&tr, 10);
            WinPrintf("Text: %#x %#x %#x %#x NumOfFrames: %#x\n",
                      tr.r.left, tr.r.top, tr.r.right, tr.r.bottom, tr.nFrames);
            for (k = 0; k < tr.nFrames; k++) {
                _fmemcpy(&rez, &base[off], 2);
                off += 2;
                FlipWords((unsigned char far *)&rez, 2);
                t = tr.r.left;
                tr.r.left = tr.r.top;
                tr.r.top = t;
                t = tr.r.right;
                tr.r.right = tr.r.bottom;
                tr.r.bottom = t;
                hText = res_load_with_alloc_type(rez, 10, 1);
                if (hText == 0)
                    continue;
                hStyl = res_load_with_alloc_type(rez, 0x15, 1);
                styl = 0;
                text = mem_Lock(hText);
                tlen = mem_Size(hText);
                if (hStyl != 0) {
                    styl = (int far *)mem_Lock(hStyl);
                    FlipWords((unsigned char far *)styl, mem_Size(hStyl));
                    styles = styl ? (struct StyleRun far *)(styl + 1) : 0;
                    for (k = 0; k < *styl; k++)
                        XFlipLong((unsigned far *)&styles[k]);
                } else {
                    styles = 0;
                }
                while ((nul = _fmemchr(text, 0, tlen - 4)) != 0) {
                    off = nul - text;
                    q = nul;
                    while (*q < ' ' && off < tlen - 4) {
                        q++;
                        off++;
                    }
                    _fmemmove(nul, q, tlen - (int)off);
                    if (styl) {
                        for (i = 0; i < *styl; i++)
                            if (styles[i].pos >= off)
                                styles[i].pos -= q - nul;
                    }
                    tlen += nul - q;
                }
                WinPrintf("\nINFO TEXT REC: %d\n", rez);
                debug_message_noop(text);
                tr.r.left += r.left;
                tr.r.top += r.top;
                tr.r.right += r.left;
                tr.r.bottom += r.top;
                win_PrintStyleTextInRect(text, styl, &tr.r, 0, 2, 5, 1);
                font_SetFont(0);
                mem_Unlock(hText);
                db_PurgeObject(rez, 10);
                if (hStyl != 0) {
                    mem_Unlock(hStyl);
                    db_PurgeObject(rez, 0x15);
                }
            }
            break;
        default:
            WinPrintf("Unknown Resource.\n");
            off = size;
            break;
        }
    }
    mem_Unlock(h1);
    db_PurgeObject(card, 0x11);
}



#include "point.h"

#include "event.h"

extern int _fastcall win_IsWinOpen(int win);
extern void far win_Open(int win);
extern int near gfx_screen_width_pixels;
extern int _fastcall win_GetEvent(struct Event far *ev);
void far ProcInfoEvent(struct Event far *ev);

/*
 * Open information browsing, initializing card/history to 0x80 on first open; the
 * 320-pixel display runs a modal card-event loop.
 */
void far OpenInfoWindow(void)
{
    struct Event ev;

    if (win_IsWinOpen(WIN_INFO) == 0) {
        g_2E26 = 0x80;
        g_2E04[0] = 0x80;
        g_2E24 = 0;
    }
    win_Open(WIN_INFO);
    if (gfx_screen_width_pixels == 0x140) {
        while (win_IsWinOpen(WIN_INFO)) {
            if (win_GetEvent(&ev))
                ProcInfoEvent(&ev);
        }
    }
}

extern void far clip_Push(void);
extern char far * far GSaveRect(struct Rect far *);
extern char near gfx_display_mode;
extern int near _foreColor;
extern void far GBoxFillOutline(int, int, int, int, int);
extern int far StillDown(void);
extern int far win_Events(void);
extern void far gfx_restore_and_free_rect(struct Rect far *, char far *);
extern void far clip_Pop(void);

/*
 * Load styled explanatory text, measure and place a popup inside the information view,
 * then restore its saved screen rectangle after mouse release.
 */
void far PopUpInfoWindow(int x, int top, int bottom, int rez)
{
    int k;
    int halfW;
    int winH;
    int far *styl;
    struct StyleRun far *styles;
    char far *bits;
    struct Rect wr;
    struct Rect frame;
    struct Rect box;
    char far *hText;
    char far *hStyl;
    char far *text;

    top -= 4;
    bottom += 4;
    win_GetObjRect(OBJ_INFO_CONTENT, &wr);
    clip_Push();
    clip_SubInclude(&wr);
    halfW = (wr.right - wr.left) / 2;
    winH = wr.bottom - wr.top;
    box.left = wr.left - halfW / 2 + x;
    box.right = halfW / 2 + wr.left + x;
    if (box.left < wr.left + 4) {
        box.left = wr.left + 4;
        box.right = box.left + halfW;
    }
    if (box.right > wr.right - 4) {
        box.right = wr.right - 4;
        box.left = box.right - halfW;
    }
    hText = res_load_with_alloc_type(rez, 10, 1);
    if (hText != 0) {
        hStyl = res_load_with_alloc_type(rez, 0x15, 1);
        styl = 0;
        text = mem_Lock(hText);
        if (hStyl != 0) {
            styl = (int far *)mem_Lock(hStyl);
            FlipWords((unsigned char far *)styl, mem_Size(hStyl));
            styles = styl ? (struct StyleRun far *)(styl + 1) : 0;
            for (k = 0; k < *styl; k++)
                XFlipLong((unsigned far *)&styles[k]);
        }
        k = win_GetStyleTextHeight(text, styl, halfW, 2, 5) + 5;
        if (k + bottom > winH - 10) {
            box.top = wr.top - k + top;
            box.bottom = wr.top + top;
        } else {
            box.top = wr.top + bottom;
            box.bottom = box.top + k;
        }
        frame = box;
        frame.left -= 4;
        frame.right += 4;
        frame.bottom += 4;
        frame.top -= 4;
        if (frame.top < wr.top) {
            frame.top = wr.top;
            frame.bottom = wr.top + k + 8;
        } else if (frame.bottom > wr.bottom) {
            frame.bottom = wr.bottom;
            frame.top = wr.bottom - k - 8;
        }
        bits = GSaveRect(&frame);
        win_SetColorFromObjNum(OBJ_INFO_CONTENT);
        if (gfx_display_mode & 1)
            _foreColor = 0x80;
        GBoxFillOutline(frame.left, frame.top, frame.right, frame.bottom, 1);
        win_PrintStyleTextInRect(text, styl, &box, 0, 2, 5, 0);
        mem_Unlock(hText);
        db_PurgeObject(rez, 10);
        if (hStyl != 0) {
            mem_Unlock(hStyl);
            db_PurgeObject(rez, 0x15);
        }
    }
    while (StillDown())
        win_Events();
    gfx_restore_and_free_rect(&frame, bits);
    clip_Pop();
}

extern int far PointInRect(struct Point far *pt, struct Rect far *rect);
extern void _fastcall win_DrawWindow(int win);

/*
 * Resolve picture/text link hit rectangles to card navigation, back history or a held
 * explanatory popup; maintain the 16-slot browsing history.
 */
void far ProcInfoEvent(struct Event far *ev)
{
    struct Rect wr;
    struct Point pt;
    int i;
    int found;
    int prev;

    win_GetObjRect(OBJ_INFO_CONTENT, &wr);
    if (ev->code != OBJ_INFO_CONTENT)
        return;
    found = i = 0;
    pt.x = ev->h - wr.left;
    pt.y = ev->v - wr.top;
    for (; i < g_8C22 && found == 0; i++) {
        if (PointInRect(&pt, &fd_4EE5_0280[i].r)) {
            if (fd_4EE5_0280[i].id == 1) {
                prev = g_2E04[(g_2E24 - 1) & 0xf];
                if (prev) {
                    g_2E26 = prev;
                    win_DrawWindow(WIN_INFO);
                    g_2E24--;
                }
            } else if (fd_4EE5_0280[i].id > 0) {
                g_2E04[++g_2E24 & 0xf] = fd_4EE5_0280[i].id;
                g_2E26 = fd_4EE5_0280[i].id;
                g_2E04[(g_2E24 + 1) & 0xf] = 0;
                win_DrawWindow(WIN_INFO);
            } else {
                PopUpInfoWindow((fd_4EE5_0280[i].r.right - fd_4EE5_0280[i].r.left) / 2 + fd_4EE5_0280[i].r.left,
                                fd_4EE5_0280[i].r.top, fd_4EE5_0280[i].r.bottom, -fd_4EE5_0280[i].id);
            }
            found = 1;
        }
    }
    pt = *(struct Point far *)&ev->h;
    for (i = 0; i < g_8C24 && found == 0; i++) {
        if (PointInRect(&pt, &fd_4EE5_0000[i].r)) {
            PopUpInfoWindow((fd_4EE5_0000[i].r.right - fd_4EE5_0000[i].r.left) / 2 + fd_4EE5_0000[i].r.left - wr.left,
                            fd_4EE5_0000[i].r.top - wr.top, fd_4EE5_0000[i].r.bottom - wr.top, fd_4EE5_0000[i].id);
            found = 1;
        }
    }
}
