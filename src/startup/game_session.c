/*
 * Starts a new game and restores default windows, and handles quit and fatal exit paths. It also
 * loads monochrome patterns and checks the demo expiry date.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: overlay section 15 (S15); segment 384C; partial original translation unit.
 * Windows: SIMANT, from recorded function pairs in the Windows symbol inventory. Some pairs are
 * HIGH confidence, not confirmed.
 * Functions not yet exact: ui_prompt_save_discard_cancel.
 */

#include "game_ids.h"
#include "yard_ids.h"
#include "windows_ids.h"

typedef char far * far *Handle;

#include "event.h"

#include "rect.h"

void far app_cleanup_and_exit(char far *msg, int flag);

/*
 * Exit with the expired IBM demo diagnostic and status zero.
 */
void far app_exit_demo_expired(void)
{
    app_cleanup_and_exit("SimAnt IBM DEMO version has expired.  Please get an update.", 0);
}

extern char far * far db_LoadObject(int object, int kind);
extern void far Punt(char far *format, ...);
extern unsigned char near mono_pattern_inverted_prefix[];
extern void far db_PurgeObject(int object, int kind);
extern unsigned char near mono_minimap_pattern_data[];

/*
 * Load and invert the monochrome terrain/minimap pattern resources into shared buffers;
 * the second signed header controls its byte count, whose full destination extent remains
 * unproven.
 */
void far LoadMonoPats(void)
{
    Handle h;
    unsigned char far *src;
    unsigned char far *dst;
    int n;
    int i;

    h = db_LoadObject(0x2710, 0x16);
    if (h == 0 || **(int far * far *)h != 0x300)
        Punt("Cannot load monochrome patterns.");
    src = (unsigned char far *)*h + 2;
    dst = mono_pattern_inverted_prefix;
    n = 0x18;
    for (i = 0; i < n; i++)
        *dst++ = ~*src++;
    db_PurgeObject(0x2710, 0x16);
    h = db_LoadObject(0x271a, 0x16);
    if (h == 0)
        Punt("Cannot load monochrome patterns.");
    /* The original signed-header path writes 0..1016 bytes for header
     * values 0..127 and zero for 128..255; the DOS tail extent is unproven.
     */
    n = (*h)[1] << 3;
    src = (unsigned char far *)*h + 2;
    dst = mono_minimap_pattern_data;
    for (i = 0; i < n; i++)
        *dst++ = ~*src++;
    db_PurgeObject(0x271a, 0x16);
}

/*
 * Query BIOS disk status for drives 0x80..0x8B and reset each drive whose status call
 * clears carry.
 */
void far bios_probe_reset_disks(void)
{
    int drive;

    for (drive = 0; drive < 12; drive++) {
        _asm {
            mov dl, byte ptr drive
            or dl, 80h
            mov ah, 1
            int 13h
            jc skip
            mov ah, 0
            int 13h
        skip:
        }
    }
}

static int g_2BD4 = 1;

extern void far mem_debug_option_noop(int flag);
extern void far debug_message_noop(char far *msg);
extern void far mem_dump_heap(char far *msg);
extern int far snd_requested_driver_mode;
extern void far snd_shutdown_device_channels(void);
extern void far input_shutdown_hooks(void);
extern void far gfx_restore_text_mode(void);
extern int far puts(char far *s);
extern void far pascal app_exit_hook_noop(int code);
extern void far exit(int code);

/*
 * Advance a cleanup phase guard, optionally dump the heap, stop sound/input and restore
 * text mode, print the message and exit with DOS status zero.
 */
void far app_cleanup_and_exit(char far *msg, int flag)
{
    mem_debug_option_noop(0);
    switch (g_2BD4++) {
    case 0:
        g_2BD4 = 1;
        debug_message_noop(msg);
    case 1:
        g_2BD4 = 2;
        if (flag)
            mem_dump_heap(msg);
    case 2:
        g_2BD4 = 3;
        if (snd_requested_driver_mode)
            snd_shutdown_device_channels();
        input_shutdown_hooks();
        gfx_restore_text_mode();
        puts(msg);
    }
    if (flag)
        app_exit_hook_noop(1);
    exit(0);
}

extern int far gGameNeedsSaving;
int far ui_prompt_save_discard_cancel(int which);
extern int far SaveGame(int flag);

/*
 * Offer save/discard/cancel for a dirty game, retry a failed chosen save, and clean up on
 * acceptance; cancel returns zero.
 */
int far MenuQuit(void)
{
    int r;

    if (gGameNeedsSaving) {
        do {
            r = ui_prompt_save_discard_cancel(SAVE_PROMPT_BEFORE_QUIT);
            if (r == SAVE_PROMPT_CANCEL)
                return 0;
            if (r != SAVE_PROMPT_SAVE)
                break;
        } while (SaveGame(SAVE_CHOOSE_FILENAME) == 0);
    }
    app_cleanup_and_exit("SimAnt was brought to you by the people at MAXIS.  Thank you for playing.", 0);
}

extern void far win_Open(int win);
extern char far * far res_load_with_alloc_type(int object, int kind, int type);
extern char far * far mem_Lock(Handle h);
extern int near gfx_screen_width_pixels;
extern void far font_SetFont(int font);
extern char near gfx_display_mode;
extern void _fastcall win_GetObjRect(int obj, struct Rect far *rect);
extern void (far * near gfx_set_attributes_hook)(int a, int b, int c);
extern void far GRectOutline(struct Rect far *rect, int width);
extern void _fastcall win_SetColorFromObjNum(int obj);
extern void _fastcall win_PrintTextInRect(int first, char far *text, struct Rect far *rect);
extern int far kbd_poll_bios_key(void);
extern int far kbd_read_key_code(void);
extern int _fastcall win_GetEvent(struct Event far * ev);
extern Handle far mem_Unlock(Handle h);
extern void far db_ReleaseHandle(char far * handle);
extern void _fastcall win_Close(int win);

extern void far OpenCasteWindow(void);
extern void far OpenModeWindow(void);
extern void far SetEditWinTitle(char far *title);
extern int far MapPlane;
extern void far SetMapPlane(int plane);
extern int _fastcall win_IsWinOpen(int win);
extern void far YardToMap(void);
extern void far SetMapTitle(void);
extern void far OpenEditWindow(void);
extern int far DoScenario(int flag);
extern int far LoadGame(int a, int b);
extern int far CurGameType;
extern int far CurGameTool;
extern void far EndLifeTransferMode(void);
extern void far EndTargetMode(void);
extern void far SetDefaultWindPrompt(int);
extern int far JustXfered;
extern int far QueenStorageB;
extern void far RandYard(void);
extern int far MePlane;
extern int far WinPrintf(char far *format, ...);
extern int far TutLesson;
extern int far TutGiven;
extern int _fastcall win_is_zoomed(int);
extern void _fastcall win_toggle_zoom(int);
extern int far MeLocY;
extern int far MeLocX;
extern void far CenterEdit(int x, int y);
extern void far UpdateEdit(void);
/*
 * Show the context-specific unsaved-game prompt and return Save, Discard or Cancel from
 * mouse/keyboard input; Enter chooses Discard.
 */
int far ui_prompt_save_discard_cancel(int which)
{
    struct Event ev;
    struct Rect r;
    Handle h;
    char far *text;
    int result;

    win_Open(0x2100);
    h = res_load_with_alloc_type((0x41 - which) * 2, 10, 1);
    text = mem_Lock(h);
    font_SetFont(gfx_screen_width_pixels == 0x140 ? 2 : 4);
    if (gfx_display_mode & 1) {
        win_GetObjRect(0x2100, &r);
        (*gfx_set_attributes_hook)(0, 0, 0);
        GRectOutline(&r, 2);
    }
    win_GetObjRect(0x2101, &r);
    win_SetColorFromObjNum(0x2101);
    win_PrintTextInRect(0, text, &r);
    font_SetFont(0);
    for (;;) {
        if (kbd_poll_bios_key()) {
            switch (kbd_read_key_code()) {
            case 0x0d:
            case 'D':
            case 'd':
                result = SAVE_PROMPT_DISCARD;
                goto done;
            case 'S':
            case 's':
                result = SAVE_PROMPT_SAVE;
                goto done;
            case 0x1b:
            case 'C':
            case 'c':
                result = SAVE_PROMPT_CANCEL;
                goto done;
            }
        }
        if (win_GetEvent(&ev)) {
            switch (ev.code) {
            case 0x2103:
                result = SAVE_PROMPT_DISCARD;
                goto done;
            case 0x2104:
                result = SAVE_PROMPT_SAVE;
                goto done;
            case 0x2105:
                result = SAVE_PROMPT_CANCEL;
                goto done;
            }
        }
    }
done:
    mem_Unlock(h);
    db_ReleaseHandle(h);
    win_Close(0x2100);
    return result;
}


/*
 * Open colony controls and Edit, restore plane/title state and ensure Map is open;
 * delegated view updates retain their logical presentation effects.
 */
void far SetDefaultWindows(void)
{
    OpenCasteWindow();
    OpenModeWindow();
    SetEditWinTitle(0L);
    SetMapPlane(MapPlane);
    if (!win_IsWinOpen(WIN_MAP))
        YardToMap();
    SetMapTitle();
    OpenEditWindow();
}


/*
 * Choose or load a session, generate the selected mode through RandYard, establish
 * tutorial state and restore views; clear the dirty flag and return -1 on cancel.
 * Generation and redraw callees own RNG/state effects.
 */
int far NewGame(int flag)
{
    int r;

    gGameNeedsSaving = 0;
    for (;;) {
        r = DoScenario(flag);
        if (r == OBJ_SCENARIO_CANCEL)
            return -1;
        if (r == OBJ_SCENARIO_LOAD_GAME) {
            if (LoadGame(0, 0) == 0)
                continue;
            r = 1;
        } else {
            switch (r) {
            case OBJ_SCENARIO_QUICK_GAME:
                r = GAME_TYPE_QUICK;
                break;
            case OBJ_SCENARIO_FULL_GAME:
                r = GAME_TYPE_FULL;
                break;
            case OBJ_SCENARIO_EXPERIMENTAL:
                r = GAME_TYPE_EXPERIMENT;
                break;
            case OBJ_SCENARIO_TUTORIAL:
                r = GAME_TYPE_TUTORIAL;
                break;
            }
            if (r >= 0 && r < 4) {
                CurGameType = r;
                if (CurGameTool == GAME_TOOL_LIFE_TRANSFER)
                    EndLifeTransferMode();
                else if (CurGameTool == GAME_TOOL_SPIDER_TARGET)
                    EndTargetMode();
                SetDefaultWindPrompt(1);
                SetEditWinTitle(0L);
                JustXfered = 1;
                QueenStorageB = 0;
                RandYard();
                WinPrintf("MePLane=%d", MePlane);
                SetMapPlane(MePlane);
                if (CurGameType == GAME_TYPE_TUTORIAL) {
                    TutLesson = 1;
                    TutGiven = 0;
                    if (flag == 0)
                        win_Open(WIN_EDIT);
                }
            }
        }
        break;
    }
    SetDefaultWindows();
    SetMapPlane(MePlane);
    if (r == 0 && !win_is_zoomed())
        win_toggle_zoom();
    CenterEdit(MeLocX, MeLocY);
    UpdateEdit();
    gGameNeedsSaving = 0;
    return r;
}
