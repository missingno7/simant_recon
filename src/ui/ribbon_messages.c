/*
 * Draws centred ribbon text and sets game messages. It forwards the selected message to the
 * ribbon or yard display with its duration.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 15D9; complete original translation unit.
 * Windows: SIMANT, from recorded function pairs in the Windows symbol inventory.
 */

#include "game_ids.h"
#include "rect.h"

#include "pt.h"

extern int near gfx_screen_width_pixels;
extern void far font_SetFont(int font);
extern struct Pt _fastcall win_StringSize(char far *text);
extern void far font_PrintStr(int x, int y, char far *text);
extern void far clip_SubExclude(struct Rect far *rect);

/*
 * Print centered text at pixel y, exclude its bounds from clipping and restore font zero.
 */
void far ui_draw_centered_clipped_text(char far *text, struct Rect far *r, int y)
{
    struct Rect rc;
    struct Pt size;

    font_SetFont(gfx_screen_width_pixels == 0x140 ? 0 : 2);
    size = win_StringSize(text);
    rc.top = y;
    rc.left = (r->right - size.x + r->left) / 2;
    rc.right = rc.left + size.x;
    rc.bottom = y + size.y;
    font_PrintStr(rc.left, y, text);
    clip_SubExclude(&rc);
    font_SetFont(0);
}

extern int far OptionStates[];
extern char far * editMessage;
extern long far editMessageRemoveTime;
extern long far TickCount(void);
extern int far editForce;
extern long far mapMessageRemoveTime;
extern char far * far mapMessage;
extern int far mapForce;

/*
 * Post the same ribbon to Edit and Map, honoring non-forced message suppression;
 * nonnegative duration sets software deadlines to TickCount()+duration*3/2, negative
 * duration makes them indefinite. Changed pointers mark redraw state.
 */
void far EditMessage(char far *message, long duration, int mode)
{
    if (mode == 0 && (OptionStates[OPTION_MESSAGES] == 0 || editMessage != 0L)) {
        if (message != 0L || editMessageRemoveTime != 0x7fffffffL)
            return;
    }
    if (duration >= 0L)
        editMessageRemoveTime = TickCount() + (duration * 3L) / 2L;
    else
        editMessageRemoveTime = 0x7fffffffL;
    if (message != editMessage) {
        editMessage = message;
        editForce = 1;
    }
    if (duration >= 0L)
        mapMessageRemoveTime = TickCount() + (duration * 3L) / 2L;
    else
        mapMessageRemoveTime = 0x7fffffffL;
    if (message != mapMessage) {
        mapMessage = message;
        mapForce = 1;
    }
}
