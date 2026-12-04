/*
 * Updates game menu entries and handles menu commands. It also manages pause state and the Pause
 * or Unpause label.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: overlay section 11 (S11); segment 35F5; complete original translation unit.
 * Windows: SIMANT, from recorded function pairs in the Windows symbol inventory.
 */


#include "game_ids.h"
#include "audio_ids.h"
#include "events_ids.h"
#include "windows_ids.h"

extern int far GameSpeed;
extern void far SetMenuItemState(int id, int state);
extern int far GamePaused;
extern void far SetMenuOptionText(int id, char far *text);
extern int far OptionStates[];

/*
 * Synchronize speed checks, pause text and option checks with the saved game settings.
 */
void far SetMenuEntries(void)
{
    int item;
    int i;

    for (item = MENU_CMD_SLOW; item <= MENU_CMD_ULTRA; item++)
        SetMenuItemState(item - 1, (GameSpeed == item - MENU_CMD_SLOW) ? 0x10 : 0x20);
    SetMenuOptionText(MENU_CMD_PAUSE, GamePaused ? " Unpause" : " Pause");
    for (i = 0, item = MENU_CMD_AUTOTRACK; item <= MENU_CMD_SILLY; i++, item++)
        SetMenuItemState(item - 1, OptionStates[i] ? 0x10 : 0x20);
}

void far SetPause(int value);

/*
 * Apply the ordinary pause transition, including special-tool exit when resuming.
 */
void far PauseGame(int value)
{
    SetPause(value);
}

extern int far CurGameTool;
extern void far EndLifeTransferMode(void);
extern void far EndTargetMode(void);
extern char far * far * far WindPromptStrs;
extern void far EditMessage(char far *, long, int);
extern void far clip_SetWin(int win);
extern void _fastcall win_SetObjSelectedState(int obj, int state);
extern void far clip_Off(void);

/* Unpause ends modal selection first; paused accepted walking still runs a full sim step. */
void far SetPause(int value)
{
    if (value == GAME_RUNNING) {
        if (CurGameTool == GAME_TOOL_LIFE_TRANSFER)
            EndLifeTransferMode();
        else if (CurGameTool == GAME_TOOL_SPIDER_TARGET)
            EndTargetMode();
    }
    GamePaused = value;
    if (value != GAME_RUNNING) {
        if (CurGameTool == GAME_TOOL_NORMAL)
            EditMessage(WindPromptStrs[PROMPT_PAUSED], -2L, 1);
        else if (CurGameTool == GAME_TOOL_LIFE_TRANSFER)
            EditMessage(WindPromptStrs[PROMPT_EXCHANGE_BODY], -2L, 1);
        else if (CurGameTool == GAME_TOOL_SPIDER_TARGET)
            EditMessage(WindPromptStrs[PROMPT_SELECT_SPIDER_PREY], -2L, 1);
    } else
        EditMessage(0L, -2L, 1);
    clip_SetWin(WIN_EDIT);
    win_SetObjSelectedState(0xf, value);
    clip_Off();
    SetMenuEntries();
}

#include "event.h"

extern void far AboutDialog(void);
extern void far myBeginSong(int id, int arg);
extern int far NewGame(int a);
extern int far ui_pending_menu_item;
extern void far OpenEditWindow(void);
extern void far OpenMapYard(void);
extern void far OpenModeWindow(void);
extern void far OpenCasteWindow(void);
extern void far OpenHistoryWindow(void);
extern void far OpenInfoWindow(void);
extern void far ScoreDialog(void);
extern int far YardMode;
extern void far SetYardMode(int newMode);
extern int far MapPlane;
extern void far SetMapPlane(int plane);
extern int _fastcall win_IsWinOpen(int win);
extern void far MapToYard(void);
extern void far StopSong(void);

/*
 * Dispatch game/menu commands, storing speed, pause, options and logical view changes;
 * defer file/quit actions through ui_pending_menu_item. New-game and redraw callees retain
 * their simulation/RNG effects.
 */
void far ProcMenu(struct Event far *ev)
{
    int item;
    int n;

    item = ev->code & 0xff;
    switch (item) {
    
    case MENU_CMD_ABOUT:
        AboutDialog();
        break;
    case MENU_CMD_NEW:
        myBeginSong(SONG_INTRO, 0x7e);
        NewGame(0);
        break;
    case MENU_CMD_LOAD:
    case MENU_CMD_SAVE:
    case MENU_CMD_SAVE_AS:
    case MENU_CMD_QUIT:
        ui_pending_menu_item = item;
        break;
    case MENU_CMD_EDIT:
        OpenEditWindow();
        break;
    case MENU_CMD_MAP:
        OpenMapYard();
        break;
    case MENU_CMD_BEHAVIOR:
        OpenModeWindow();
        break;
    case MENU_CMD_CASTE:
        OpenCasteWindow();
        break;
    case MENU_CMD_HISTORY:
        OpenHistoryWindow();
        break;
    case MENU_CMD_INFO:
        OpenInfoWindow();
        break;
    case MENU_CMD_STATUS:
        ScoreDialog();
        break;
    case MENU_CMD_YARD:
    case MENU_CMD_HOUSE:
    case MENU_CMD_STRATEGIC:
    case MENU_CMD_GRAPHIC:
        n = item - MENU_CMD_YARD;
        if (n != YardMode)
            SetYardMode(n);
        if (MapPlane != MAP_PLANE_YARD)
            SetMapPlane(MAP_PLANE_YARD);
        if (!win_IsWinOpen(WIN_YARD))
            MapToYard();
        break;
    case MENU_CMD_SURFACE:
        SetMapPlane(MAP_PLANE_SURFACE);
        break;
    case MENU_CMD_BLACK_NEST:
        SetMapPlane(MAP_PLANE_BLACK_NEST);
        break;
    case MENU_CMD_RED_NEST:
        SetMapPlane(MAP_PLANE_RED_NEST);
        break;
    case MENU_CMD_MUSIC:
        StopSong();
    toggle:
        OptionStates[item - MENU_CMD_AUTOTRACK] = !OptionStates[item - MENU_CMD_AUTOTRACK];
        SetMenuEntries();
        break;
    case MENU_CMD_PAUSE:
        GamePaused ^= 1;
        SetPause(GamePaused);
        break;
    case MENU_CMD_SLOW:
        n = GAME_SPEED_SLOW;
        goto speed;
    case MENU_CMD_NORMAL:
        n = GAME_SPEED_NORMAL;
        goto speed;
    case MENU_CMD_FAST:
        n = GAME_SPEED_FAST;
        goto speed;
    case MENU_CMD_ULTRA:
        n = GAME_SPEED_ULTRA;
    speed:
        GameSpeed = n;
        SetMenuEntries();
        break;
    default:
        if (item >= MENU_CMD_AUTOTRACK && item <= MENU_CMD_SILLY)
            goto toggle;
        break;
    }
}
