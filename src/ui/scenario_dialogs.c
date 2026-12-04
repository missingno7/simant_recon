/*
 * Displays scenario, score, end game, help and picture dialogs. The file also computes the score
 * and draws caste and spider popups.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: overlay section 14 (S14); segment 384C; complete original translation unit.
 * Windows: SIMANT, from recorded function pairs in the Windows symbol inventory.
 *
 * Source-form evidence (worker resF):
 *  - Every font choice is written `if (gfx_screen_width_pixels == 320) font_SetFont(a); else font_SetFont(b);`
 *    (six sites).  The two calls are cross-jumped into the same bytes as a `?:` argument, but
 *    each if/else adds two /Zi line entries; with all six the 52-entry LINNUM flushes land where
 *    the oracle's relocation order needs record breaks (DrawCastePopUp, PictureDialog,
 *    SpiderDialog: 0 violations of 115 order constraints).
 *  - Identifier counts (symbol-table state, periodic mod 17) include local and prototype
 *    parameters. The forward prototypes of CalcScore/DoWinHelp/SetDefaultWindPrompt/
 *    PictStrnDialog are named (+6, CalcScore operand order), gfx_fill_rect_hook's and PictureDialog's forward
 *    declaration are unnamed (-5 before DrawCastePopUp, -4 before PictureDialog).
 *    CalcScore scopes its history index separately from the later matrix index; DialogWaitInit has an unnamed real prototype parameter.
 *    Alternative scopes and prototype-name removals also match; these forms are inferred.
 */


#include "game_ids.h"
#include "yard_ids.h"
#include "audio_ids.h"
#include "pictures_ids.h"
#include "strings_ids.h"
#include "windows_ids.h"

#include <stdio.h>
#include <string.h>
long far CalcScore(int far *scores);
int far DoScenario(void);
void far DoWinHelp(int win);
void far ScoreDialog(void);
void far DrawCastePopUp(void);
void far SetDefaultWindPrompt(int mode);
void far PictStrnDialog(int picture, int object, int force);
void far PictureDialog(char far * far *, int, int, int);
void far EndGameDialog(void);
void far SpiderDialog(void);
void far CustomerIDDialog(void);


extern int far HistStart;
extern int far HistCnt;
extern int far H_BHeal[64];
extern int far H_BFood[64];
extern int far H_RFood[64];
extern long far TotalEggsLaidB;
extern long far TotalEggsDiedB;
extern int far BlackLost;
extern int far RedLost;
extern int far CurGameType;
extern int far BColoniesStarted;
extern int far RColoniesStarted;
extern int far BColoniesKilled;
extern unsigned char far YMapPopB[12][16];
extern int far MeHealth;
extern long far GameTime;

static char weights[8] = { 13, 17, 19, 23, 29, 31, 37, 41 };

/*
 * Fill eight history/colony percentage components and return the time-weighted score plus
 * GameTime; compute without updating the saved OverallScore cache.
 */
long far CalcScore(int far *scores)
{
    int i, j, k, n, t;
    int sum, sum2;
    long score, q;

    for (i = 0; i < 8; i++)
        scores[i] = 0;

    k = (HistStart - HistCnt) & 0x3f;
    sum = 0;
    for (i = 0; i < HistCnt; i++) {
        sum += H_BHeal[k];
        k = (k + 1) & 0x3f;
    }
    if (i > 0)
        scores[0] = sum / i;
    else
        scores[0] = 0;

    {
        int historyIndex;
        historyIndex = (HistStart - HistCnt) & 0x3f;
        sum = sum2 = 0;
        for (k = 0; k < HistCnt; k++) {
            sum += H_BFood[historyIndex];
            sum2 += H_RFood[historyIndex];
            historyIndex = (historyIndex + 1) & 0x3f;
        }
        historyIndex = sum2 + sum;
        if (historyIndex > 0)
            scores[1] = (long)sum * 100 / historyIndex;
        else
            scores[1] = 0;
    }

    if (TotalEggsLaidB > 0)
        scores[2] = (TotalEggsLaidB - TotalEggsDiedB) * 100 / TotalEggsLaidB;
    else
        scores[2] = 100;

    n = BlackLost + RedLost;
    if (n > 0)
        scores[3] = BlackLost * 100 / n;
    else
        scores[3] = 100;

    if (CurGameType == GAME_TYPE_FULL || CurGameType == GAME_TYPE_EXPERIMENT) {
        n = RColoniesStarted + BColoniesStarted;
        if (n > 0)
            scores[4] = (long)BColoniesStarted * 100 / n;
        else
            scores[4] = 100;
        n = BColoniesKilled + BColoniesStarted;
        if (n > 0)
            scores[5] = (long)BColoniesStarted * 100 / n;
        else
            scores[5] = 100;

        sum = 0;
        for (j = 0; j < 16; j++)
            for (k = j < 5 ? 3 : 2; k < 12; k++)
                if (YMapPopB[k][j])
                    sum++;
        if (sum > 0)
            scores[6] = (long)sum * 100 / 155;
        else
            scores[6] = 0;

        sum = 0;
        for (j = 0; j < 16; j++)
            for (k = 0; k < 2 || (j < 5 && k < 3); k++)
                if (YMapPopB[k][j])
                    sum++;
        if (sum > 0)
            scores[7] = (long)sum * 100 / 37;
        else
            scores[7] = 0;
    }

    score = MeHealth;
    for (k = 0; k < 8; k++)
        score += (long)scores[k] * weights[k] * 51;

    if (CurGameType != GAME_TYPE_FULL) {
        score = score * 29 / 10;
        if (GameTime < 4100) {
            q = GameTime / 100;
            if (q <= 0)
                q = 1;
            score = q * score / 41;
        }
    } else {
        if (GameTime < 8100) {
            q = GameTime / 100;
            if (q <= 0)
                q = 1;
            score = q * score / 81;
        }
        score *= 5;
    }
    return GameTime + score;
}


#include "event.h"

#include "rect.h"

#include "pt.h"

extern void far win_Open(int win, ...);
extern void far win_FlushEvents(void);
extern int _fastcall win_GetEvent(struct Event far *ev);
extern void far DialogClearWait(void);
extern int far DialogAbort(void);
extern void _fastcall win_Close(int win);
extern int far WinPrintf(char far * format, ...);

/*
 * Wait for a scenario-window event and return its object code; abort returns the cancel
 * object.
 */
int far DoScenario(void)
{
    struct Event ev;

    win_Open(WIN_SCENARIO);
    win_FlushEvents();
    do {
        if (win_GetEvent(&ev) && (ev.code >> 8) == 2) {
            win_Close(WIN_SCENARIO);
            WinPrintf("\nGOT Scenario %x", ev.code);
            return ev.code;
        }
        DialogClearWait();
    } while (!DialogAbort());
    win_Close(WIN_SCENARIO);
    return OBJ_SCENARIO_CANCEL;
}

extern void _fastcall win_LockWin(int win);
extern int _fastcall win_set_flag_0040(int win);
extern void far clip_SetWin(int win);
extern void _fastcall win_MakeObjVisible(int obj);
extern void _fastcall win_GetObjRect(int obj, struct Rect far *rect);
extern void _fastcall win_DrawObjectNum(int objNum);
extern void _fastcall win_deactivate_pointer_regions(int win);
extern void far ButtonHeldInit(void);
extern int far win_Events(void);
extern int _fastcall win_IsWinOpen(int win);
extern int far ButtonHeld(void);
extern void _fastcall win_MakeObjInvisible(int obj);
extern void _fastcall win_activate_pointer_regions(int win);
extern void far clip_SubInclude(struct Rect far *rect);
extern void (far * far win_state_change_hook)(int win);
extern void _fastcall win_DrawWindow(int win);
extern int _fastcall win_clear_flag_0040(int win);
extern void far clip_Off(void);
extern void _fastcall win_UnlockWin(int win);

/*
 * Temporarily expose a window's help object, suppress its pointer regions, and
 * restore/redraw the window on dismissal.
 */
void far DoWinHelp(int win)
{
    int shown;
    struct Rect r;

    win_LockWin(win);
    shown = win_set_flag_0040(win);
    clip_SetWin(win);
    win_MakeObjVisible(win);
    win_GetObjRect(win, &r);
    win_DrawObjectNum(win);
    win_deactivate_pointer_regions(win);
    win_FlushEvents();
    ButtonHeldInit();
    while (!win_Events()) {
        if (!win_IsWinOpen(win) || !ButtonHeld())
            break;
    }
    win_FlushEvents();
    win_MakeObjInvisible(win);
    if (win_IsWinOpen(win)) {
        win_activate_pointer_regions(win);
        clip_SubInclude(&r);
        (*win_state_change_hook)(win);
        win_DrawWindow(win);
    }
    if (!shown)
        win_clear_flag_0040(win);
    clip_Off();
    win_UnlockWin(win);
}

extern long far OverallScore;
extern void far win_SetObjFormatStr(int obj, ...);
extern char far * far * far WindPromptStrs;
extern int near gfx_screen_width_pixels;
extern void far font_SetFont(int font);
extern void far win_PrintfAtObj(int obj, char far *format, ...);
extern char far * far * far MiscStrs;
extern char far * far * far ScenarioNameStrs;

/*
 * Recalculate and write the saved OverallScore on entry, then display component
 * percentages and wait for dismissal; opening this dialog changes persistent score state.
 */
void far ScoreDialog(void)
{
    int scores[8];
    struct Event ev;
    char title[80];
    int i;

    OverallScore = CalcScore(scores);
    win_LockWin(WIN_SCORE);
    for (i = 0; i < 4; i++)
        win_SetObjFormatStr(OBJ_SCORE_FIRST_PERCENT + i, scores[i]);
    win_SetObjFormatStr(OBJ_SCORE_CONTINUE, WindPromptStrs[PROMPT_CONTINUE]);
    win_FlushEvents();
    win_Open(WIN_SCORE);
    if (gfx_screen_width_pixels == 320)
        font_SetFont(0);
    else
        font_SetFont(4);
    if (CurGameType == GAME_TYPE_FULL) {
        for (i = 4; i < 8; i++)
            win_PrintfAtObj(OBJ_SCORE_FIRST_PERCENT + i, "%d%%", scores[i]);
    } else {
        for (i = 4; i < 8; i++)
            win_PrintfAtObj(OBJ_SCORE_FIRST_PERCENT + i, MiscStrs[16]);
    }
    if (gfx_screen_width_pixels == 320)
        font_SetFont(3);
    else
        font_SetFont(4);
    if (CurGameType == GAME_TYPE_EXPERIMENT) {
        win_PrintfAtObj(OBJ_SCORE_OVERALL_TITLE, MiscStrs[17]);
        win_PrintfAtObj(OBJ_SCORE_OVERALL_VALUE, MiscStrs[18]);
        ev.code = 0;
    } else {
        title[0] = 0;
        _fstrcat(title, MiscStrs[13]);
        _fstrcat(title, ScenarioNameStrs[CurGameType]);
        _fstrcat(title, MiscStrs[14]);
        win_PrintfAtObj(OBJ_SCORE_OVERALL_TITLE, title);
        win_PrintfAtObj(OBJ_SCORE_OVERALL_VALUE, "%ld", OverallScore);
        ev.code = 0;
    }
    font_SetFont(0);
    while (win_IsWinOpen(WIN_SCORE)) {
        if (win_GetEvent(&ev) && !(ev.code & 0x8000))
            break;
    }
    win_Close(WIN_SCORE);
    win_FlushEvents();
    win_UnlockWin(WIN_SCORE);
}

extern int far LessonTemp;
extern int far font_CharWidth(int c);
extern int far font_FontHeight(void);
extern int far CastePopB[];
extern int far CastePopR[];
extern void _fastcall win_SetColorFromObjNum(int obj);
extern void far font_PrintStr(int x, int y, char far *text);
extern int near _foreColor;
extern void (far * near gfx_fill_rect_hook)(int, int, int, int, int);

/*
 * Mark LessonTemp and show cached black/red caste populations and bars while held; this is
 * a tutorial observation, not a population recount.
 */
void far DrawCastePopUp(void)
{
    struct Rect r;
    char buf[30];
    int half, rem, acc, gap, lineh, width, left, maxw, h, top;
    int i, w, y, max, a, b;

    LessonTemp = 1;
    half = gfx_screen_width_pixels == 320 ? 1 : 2;
    win_Open(WIN_CASTE_POPULATION);
    ButtonHeldInit();
    win_GetObjRect(OBJ_CASTE_POPULATION_CONTENT, &r);
    clip_SubInclude(&r);
    if (gfx_screen_width_pixels == 320)
        font_SetFont(0);
    else
        font_SetFont(2);
    maxw = 0;
    for (i = '0'; i <= '9'; i++) {
        w = font_CharWidth(i);
        if (w > maxw)
            maxw = w;
    }
    left = maxw * 4 + r.left + 2;
    width = r.right - left;
    lineh = font_FontHeight();
    if (gfx_screen_width_pixels == 320)
        lineh--;
    gap = r.bottom - lineh * 12 - r.top;
    if (gfx_screen_width_pixels != 320)
        gap += 3;
    rem = gap % 5;
    acc = 0;
    gap /= 5;
    h = lineh;
    y = top = r.top;
    max = 1;
    for (i = 1; i < 6; i++) {
        if (CastePopB[i] > max)
            max = CastePopB[i];
        if (CastePopR[i] > max)
            max = CastePopR[i];
    }
    for (i = 0; i < 6; i++, y += lineh * 2 + gap) {
        acc += rem;
        if (acc > 5) {
            y++;
            acc -= 5;
        }
        if (i == 5)
            y--;
        a = CastePopB[i] * (long)width / max;
        b = CastePopR[i] * (long)width / max;
        win_SetColorFromObjNum(OBJ_CASTE_POPULATION_BLACK_COLOR);
        sprintf(buf, "%d", CastePopB[i]);
        font_PrintStr(r.left, y, buf);
        if (i)
            (*gfx_fill_rect_hook)(left, half / 2 + y, left + a, h - half + y, _foreColor);
        win_SetColorFromObjNum(OBJ_CASTE_POPULATION_RED_COLOR);
        sprintf(buf, "%d", CastePopR[i]);
        font_PrintStr(r.left, h + y, buf);
        if (i)
            (*gfx_fill_rect_hook)(left, half / 2 + h + y, left + b, h * 2 - half + y, _foreColor);
    }
    font_SetFont(0);
    ButtonHeldInit();
    do
        win_Events();
    while (win_IsWinOpen(WIN_CASTE_POPULATION) && ButtonHeld());
    win_Close(WIN_CASTE_POPULATION);
}


extern int far GamePaused;
extern int far CurGameTool;
extern void far EditMessage(char far * text, long pos, int mode);

/*
 * Restore the ribbon text for running, paused, body-exchange or spider-target mode,
 * passing the caller's redraw flag to EditMessage.
 */
void far SetDefaultWindPrompt(int mode)
{
    if (GamePaused == GAME_RUNNING)
        EditMessage(0L, -2L, mode);
    else if (CurGameTool == GAME_TOOL_NORMAL)
        EditMessage(WindPromptStrs[PROMPT_PAUSED], -2L, mode);
    else if (CurGameTool == GAME_TOOL_LIFE_TRANSFER)
        EditMessage(WindPromptStrs[PROMPT_EXCHANGE_BODY], -2L, mode);
    else if (CurGameTool == GAME_TOOL_SPIDER_TARGET)
        EditMessage(WindPromptStrs[PROMPT_SELECT_SPIDER_PREY], -2L, mode);
}

extern int far OptionStates[];
extern char far * far * far LoadStringAnt(int object);
extern void far free(void far * block);
extern void far db_PurgeObject(int object, int kind);

/*
 * Load a string list and show its picture/text dialog when forced or Events is enabled,
 * then release the strings and resource.
 */
void far PictStrnDialog(int picture, int object, int force)
{
    int count;
    char far * far *strings;

    WinPrintf("StrnID=%d", object);
    if (force || OptionStates[OPTION_EVENTS]) {
        count = 0;
        strings = LoadStringAnt(object);
        if (strings)
            while (strings[count])
                count++;
        PictureDialog(strings, count, picture, force);
        if (strings) {
            free(strings);
            db_PurgeObject(object, 4);
        }
    }
}

extern void far gr_BitMapSize(struct Pt far *size, int id);
extern int far font_StringWidth(char far *text);
extern int near gfx_screen_height_pixels;
extern int _fastcall win_DrawBitMap(int x, int y, int id);
extern void far gr_CenterStrInRect(struct Rect far *rect, char far *text);
extern void far DialogWaitInit(int);
extern int far DialogAbortOrCont(void);

/*
 * Size and center a modal from its picture and text lines, then wait for input or the
 * 15-second dialog timeout.
 */
void far PictureDialog(char far * far *strings, int count, int picture, int force)
{
    struct Pt size;
    int lineh, h, maxw, i, w;
    struct Rect r;
    struct Event ev;

    if (gfx_screen_width_pixels == 320)
        font_SetFont(3);
    else
        font_SetFont(4);
    lineh = font_FontHeight();
    if (picture)
        gr_BitMapSize(&size, picture);
    h = (picture ? size.y + 2 : 0) + count * lineh + 8;
    maxw = 50;
    for (i = 0; i < count; i++) {
        w = font_StringWidth(strings[i]);
        if (w > maxw)
            maxw = w;
    }
    maxw += 8;
    r.top = (gfx_screen_height_pixels - h) / 2;
    r.bottom = r.top + h;
    r.left = (gfx_screen_width_pixels - maxw) / 2;
    r.right = r.left + maxw;
    win_Open(WIN_PICTURE_TEXT_DIALOG, r.left, r.top, r.right, r.bottom);
    WinPrintf("Pict=%d", picture);
    if (picture) {
        win_DrawBitMap((r.left + r.right - size.x) / 2, r.top, picture);
        r.top += size.y + 2;
    }
    if (gfx_screen_width_pixels == 320)
        font_SetFont(3);
    else
        font_SetFont(4);
    win_SetColorFromObjNum(OBJ_PICTURE_TEXT_DIALOG_TEXT_COLOR);
    for (i = 0; i < count; i++) {
        r.bottom = r.top + lineh;
        gr_CenterStrInRect(&r, strings[i]);
        WinPrintf("line %d:%s", i, strings[i]);
        r.top += lineh;
    }
    DialogWaitInit(15);
    while (!DialogAbortOrCont() && win_IsWinOpen(WIN_PICTURE_TEXT_DIALOG)) {
        if (win_GetEvent(&ev) && !(ev.code & 0x8000))
            break;
    }
    win_Close(WIN_PICTURE_TEXT_DIALOG);
    WinPrintf("PictStrnDialog: %d", picture);
    font_SetFont(0);
}


extern int far BlackWon;
extern void far myBeginSong(int id, int arg);
extern char far * far * far EndGameRatingStrs;
extern int far mySongIsDone(void);
extern int far SRand2(void);
extern int far NewGame(int a);
extern int far MenuQuit(void);

/*
 * Display the calculated result/rating and start a new game or quit. Once the current song
 * completes, take at most one S SRand2 draw for a theme; NewGame owns subsequent RNG/state
 * changes.
 */
void far EndGameDialog(void)
{
    int scores[8];
    long score, s;
    int level, played;

    if (OptionStates[OPTION_MUSIC]) {
        if (BlackWon == 0)
            myBeginSong(SONG_END_GAME_LOSS, 0x7e);
        else if (CurGameType == GAME_TYPE_FULL)
            myBeginSong(SONG_END_GAME_WIN, 0x7e);
        else
            myBeginSong(SONG_END_GAME_WIN, 0x7e);
    }
    score = CalcScore(scores);
    s = CurGameType == GAME_TYPE_FULL ? score / 5 : score;
    if (s < 214220L)
        level = 0;
    else if (s < 428440L)
        level = 1;
    else if (s < 642660L)
        level = 2;
    else if (s < 856880L)
        level = 3;
    else
        level = 4;
    if (BlackWon == 0)
        level += 5;
    win_Open(WIN_END_GAME);
    if (gfx_screen_width_pixels == 320)
        font_SetFont(2);
    else
        font_SetFont(4);
    win_PrintfAtObj(OBJ_END_GAME_GAME_TYPE, ScenarioNameStrs[CurGameType]);
    win_PrintfAtObj(OBJ_END_GAME_SCORE, "%ld", score);
    win_PrintfAtObj(OBJ_END_GAME_RATING, EndGameRatingStrs[level]);
    played = 0;
    font_SetFont(0);
    DialogWaitInit(100);
    while (win_IsWinOpen(WIN_END_GAME)) {
        if (win_Events() || DialogAbortOrCont())
            win_Close(WIN_END_GAME);
        if (mySongIsDone() && !played) {
            played++;
            myBeginSong(SRand2() + SONG_ANT_THEME_BASE, 0x7e);
        }
    }
    if (NewGame(0) < 0)
        MenuQuit();
}

extern void _fastcall win_SetObjBitmap(int obj, int bitmap);
extern void far myBeginSound(int sound, int a, int b);
extern long far MacTickCount(void);
extern int far AnTab[];
extern void far myDelay(long ticks);
extern int far SRand1(unsigned range);

/*
 * Animate the spider death panel until dismissal, then take one S(2) draw for the death
 * text; this modal consumes the shared simulation stream.
 */
void far SpiderDialog(void)
{
    struct Rect r;
    long t;
    int bmp, frame;

    win_LockWin(WIN_ANIMATION_DIALOG);
    bmp = PIC_SPIDER_DIALOG_BACKGROUND;
    win_SetObjBitmap(OBJ_ANIMATION_DIALOG_PICTURE, bmp);
    win_Open(WIN_ANIMATION_DIALOG);
    win_GetObjRect(OBJ_ANIMATION_DIALOG_PICTURE, &r);
    frame = 0;
    myBeginSound(SND_SPIDER_DIALOG_EFFECT, frame, 0x7e);
    MacTickCount();
    t = MacTickCount() + 8;
    DialogWaitInit(8);
    if (gfx_screen_width_pixels != 320) {
        r.left += 0x2e;
        r.top += 0x4d;
    }
    while (!DialogAbortOrCont()) {
        if (win_Events())
            break;
        if (MacTickCount() >= t) {
            t = MacTickCount() + 8;
            frame++;
            if (frame > 3) {
                frame = 0;
                myBeginSound(SND_SPIDER_DIALOG_EFFECT, frame, 0x7e);
            }
            bmp = AnTab[frame] + PIC_SPIDER_DIALOG_FRAME_BASE;
            win_DrawBitMap(r.left, r.top, bmp);
        }
        myDelay(1L);
    }
    frame = SRand1(2) ? STR_DEATH_SPIDER_VENOM : STR_DEATH_SPIDER_DRAINED;
    if (bmp)
        win_DrawBitMap(r.left, r.top, bmp);
    PictStrnDialog(PIC_NONE, frame, 1);
    win_FlushEvents();
    win_UnlockWin(WIN_ANIMATION_DIALOG);
    win_Close(WIN_ANIMATION_DIALOG);
}


extern char far * far db_LoadObject(int object, int kind);
extern char far * far mem_Lock(char far * far *handle);
extern char far * far * far customer_line1_handle;
extern char far * far * far customer_line2_handle;
extern char far * far * far customer_id_text_handle;
extern int far kbd_poll_bios_key(void);
extern void far kbd_read_key_code(void);
extern char far * far * far mem_Unlock(char far * far * handle);
extern void far db_ReleaseHandle(char far * handle);

/*
 * Lock customer/registration text resources, display six lines, then perform the DOS
 * unlock/release sequence.
 */
void far CustomerIDDialog(void)
{
    char far * far *h83;
    char far * far *h84;
    char far *strings[6];

    h83 = db_LoadObject(TEXT_REGISTERED_TO, 10);
    h84 = db_LoadObject(TEXT_CUSTOMER_ID, 10);
    strings[0] = mem_Lock(h83);
    strings[1] = mem_Lock(customer_line1_handle);
    strings[2] = mem_Lock(customer_line2_handle);
    strings[3] = " ";
    strings[4] = mem_Lock(h84);
    strings[5] = mem_Lock(customer_id_text_handle);
    win_FlushEvents();
    while (kbd_poll_bios_key())
        kbd_read_key_code();
    PictureDialog(strings, 6, PIC_NONE, 1);
    mem_Unlock(h83);
    mem_Unlock(h84);
    mem_Unlock(customer_line1_handle);
    mem_Unlock(customer_id_text_handle);
    db_ReleaseHandle(h83);
    db_ReleaseHandle(h84);
}
