/* Descriptive constants and grouping are ours, not recovered macro names.
 * Values are proven by the DOS consumers below; game-model records the domains.
 */
#ifndef SIMANT_GAME_IDS_H
#define SIMANT_GAME_IDS_H

/* Normal click/movement control. Evidence: src/simulation/life_tiles.c (EndTargetMode). */
#define GAME_TOOL_NORMAL -1

/* Select another body; save pause and force pause. Evidence: src/simulation/life_tiles.c (StartLifeTransfer). */
#define GAME_TOOL_LIFE_TRANSFER 10

/* Select spider prey; save pause and force pause. Evidence: src/simulation/life_tiles.c (TargetAnt). */
#define GAME_TOOL_SPIDER_TARGET 11

/* Yard selection; local Life accessors may alias this to surface. Evidence: src/ui/view_commands.c (SetMapPlane). */
#define MAP_PLANE_YARD 0

/* Surface terrain and Life. Evidence: src/ui/view_commands.c (SetMapPlane). */
#define MAP_PLANE_SURFACE 1

/* Black nest terrain and Life. Evidence: src/ui/view_commands.c (SetMapPlane). */
#define MAP_PLANE_BLACK_NEST 2

/* Red nest terrain and Life. Evidence: src/ui/view_commands.c (SetMapPlane). */
#define MAP_PLANE_RED_NEST 3

/* Yard view. Evidence: src/ui/map_window.c (DrawMap). */
#define MAP_MODE_YARD 0

/* Surface terrain. Evidence: src/ui/map_window.c (DrawMap). */
#define MAP_MODE_SURFACE 1

/* Black nest terrain. Evidence: src/ui/map_window.c (DrawMap). */
#define MAP_MODE_BLACK_NEST 2

/* Red nest terrain. Evidence: src/ui/map_window.c (DrawMap). */
#define MAP_MODE_RED_NEST 3

/* PherMapBN scent. Evidence: src/ui/map_window.c (DrawMap). */
#define MAP_MODE_BLACK_NEST_SCENT 4

/* PherMapBT scent. Evidence: src/ui/map_window.c (DrawMap). */
#define MAP_MODE_BLACK_TRAIL_SCENT 5

/* PherMapRN scent. Evidence: src/ui/map_window.c (DrawMap). */
#define MAP_MODE_RED_NEST_SCENT 6

/* PherMapRT scent. Evidence: src/ui/map_window.c (DrawMap). */
#define MAP_MODE_RED_TRAIL_SCENT 7

/* PherMapA alarm scent. Evidence: src/ui/map_window.c (DrawMap). */
#define MAP_MODE_ALARM_SCENT 8

/* Table value for yard and surface; no gameplay reader found. Evidence: src/ui/view_commands.c (SetMapPlane). */
#define EDIT_MODE_SURFACE 0

/* Table value for black nest; no gameplay reader found. Evidence: src/ui/view_commands.c (SetMapPlane). */
#define EDIT_MODE_BLACK_NEST 1

/* Table value for red nest; no gameplay reader found. Evidence: src/ui/view_commands.c (SetMapPlane). */
#define EDIT_MODE_RED_NEST 2

/* Command restores OldMapPlane; never assigned to YardMode. Evidence: src/ui/view_commands.c (SetYardMode). */
#define YARD_VIEW_RESTORE_MAP 4

/* Delay 21 Mac ticks. Evidence: src/ui/game_menu.c (ProcMenu). */
#define GAME_SPEED_SLOW 0

/* Delay 7 Mac ticks; main startup default. Evidence: src/ui/game_menu.c (ProcMenu). */
#define GAME_SPEED_NORMAL 1

/* Delay 0 Mac ticks. Evidence: src/ui/game_menu.c (ProcMenu). */
#define GAME_SPEED_FAST 2

/* Delay -1 Mac tick; redraw only every fourth outer phase. Evidence: src/ui/game_menu.c (ProcMenu). */
#define GAME_SPEED_ULTRA 3

/* Unpause; ends transfer or target mode first. Evidence: src/ui/game_menu.c (SetPause). */
#define GAME_RUNNING 0

/* Pause simulation except accepted movement with tool below 10. Evidence: src/ui/game_menu.c (SetPause). */
#define GAME_PAUSED 1

/* Gate song start and completion service. Evidence: src/ui/game_menu.c (ProcMenu). */
#define OPTION_MUSIC 1

/* Gate configured effects. Evidence: src/ui/game_menu.c (ProcMenu). */
#define OPTION_SOUND_EFFECTS 2

/* Gate unforced picture and animation dialogs. Evidence: src/ui/game_menu.c (ProcMenu). */
#define OPTION_EVENTS 3

/* Gate non-forced ribbon messages. Evidence: src/ui/game_menu.c (ProcMenu). */
#define OPTION_MESSAGES 4

/* Short load marks partially modified game invalid. Evidence: src/ui/save_load.c (LoadGame). */
#define GAME_TYPE_INVALID -1

/* Inspect Life tile. Evidence: src/ui/experiment_tools.c (DoTool). */
#define EXP_TOOL_MAGNIFY 0

/* Surface wall or pebble stroke. Evidence: src/ui/experiment_tools.c (DoTool). */
#define EXP_TOOL_WALL 1

/* Dig/fill stroke. Evidence: src/ui/experiment_tools.c (DoTool). */
#define EXP_TOOL_DIG 2

/* Add worker with selected colony. Evidence: src/ui/experiment_tools.c (DoTool). */
#define EXP_TOOL_ANT 3

/* Add food at one tile or scattered area. Evidence: src/ui/experiment_tools.c (DoTool). */
#define EXP_TOOL_FOOD 4

/* Adjust selected surface scent. Evidence: src/ui/experiment_tools.c (DoTool). */
#define EXP_TOOL_SCENT 5

/* Kill selected tile or scattered area. Evidence: src/ui/experiment_tools.c (DoTool). */
#define EXP_TOOL_KILL 6

/* Menu action switches Experimental to Quick; DoTool has no case 7. Evidence: src/ui/editor_menus.c (EditToolsMenu). */
#define EXP_TOOL_RETURN_TO_ANT 7

/* Place connected wall 0x60; Alt removes walls. Evidence: src/ui/experiment_tools.c (DropWall). */
#define EXP_WALL_CONNECTED 0

/* Place random pebble 0x51..0x53. Evidence: src/ui/experiment_tools.c (DropWall). */
#define EXP_WALL_PEBBLES 1

/* Dig terrain; Alt XORs low bit. Evidence: src/ui/experiment_tools.c (ExpDig). */
#define EXP_DIG_OPEN 0

/* Fill underground terrain; surface rejects. Evidence: src/ui/experiment_tools.c (ExpDig). */
#define EXP_DIG_FILL 1

/* Worker type without colony bit. Evidence: src/ui/experiment_tools.c (ExpAddAnt). */
#define EXP_ANT_BLACK 0

/* Worker type with 0x80 colony bit. Evidence: src/ui/experiment_tools.c (ExpAddAnt). */
#define EXP_ANT_RED 1

/* Increment one tile. Evidence: src/ui/experiment_tools.c (ExpAddFood). */
#define EXP_FOOD_SINGLE 0

/* 20 random candidate tiles in 9x9 area. Evidence: src/ui/experiment_tools.c (ExpAddFood). */
#define EXP_FOOD_SCATTER 1

/* Eight random candidate tiles in 9x9 area. Evidence: src/ui/experiment_tools.c (ExpKillAnts). */
#define EXP_KILL_SCATTER 0

/* Eight attempts on the same selected tile. Evidence: src/ui/experiment_tools.c (ExpKillAnts). */
#define EXP_KILL_SINGLE 1

/* Select PherMapBN. Evidence: src/ui/experiment_tools.c (GetSM). */
#define EXP_SCENT_BLACK_NEST 0

/* Select PherMapBT. Evidence: src/ui/experiment_tools.c (GetSM). */
#define EXP_SCENT_BLACK_TRAIL 1

/* Select PherMapRN. Evidence: src/ui/experiment_tools.c (GetSM). */
#define EXP_SCENT_RED_NEST 2

/* Select PherMapRT. Evidence: src/ui/experiment_tools.c (GetSM). */
#define EXP_SCENT_RED_TRAIL 3

/* Select PherMapA. Evidence: src/ui/experiment_tools.c (GetSM). */
#define EXP_SCENT_ALARM 4

/* No remembered submenu selection; initialized byte FF in slots 0 and 7. Evidence: src/ui/experiment_menu.c (DoExpMenu). */
#define EXP_SUBMENU_NONE -1

/* Normal terrain; scent menu result zero minus one. Evidence: src/ui/edit_view.c (DoCalcTile). */
#define EDIT_SCENT_NONE -1

/* Overlay PherMapA. Evidence: src/ui/edit_view.c (DoCalcTile). */
#define EDIT_SCENT_ALARM 0

/* Overlay PherMapBN. Evidence: src/ui/edit_view.c (DoCalcTile). */
#define EDIT_SCENT_BLACK_NEST 1

/* Overlay PherMapBT. Evidence: src/ui/edit_view.c (DoCalcTile). */
#define EDIT_SCENT_BLACK_TRAIL 2

/* Overlay PherMapRN. Evidence: src/ui/edit_view.c (DoCalcTile). */
#define EDIT_SCENT_RED_NEST 3

/* Overlay PherMapRT. Evidence: src/ui/edit_view.c (DoCalcTile). */
#define EDIT_SCENT_RED_TRAIL 4

/* Black fight text; tile-coordinate origin. Evidence: src/ui/edit_view.c (AddMsgBalloon). */
#define BALLOON_BLACK_FIGHT 0

/* Red fight text; tile-coordinate origin. Evidence: src/ui/edit_view.c (AddMsgBalloon). */
#define BALLOON_RED_FIGHT 1

/* Shared egg/queen/rest text style; tile-coordinate origin. Evidence: src/ui/edit_view.c (AddMsgBalloon). */
#define BALLOON_EGG_QUEEN_REST 2

/* Spider pixel-coordinate origin; bypass tile multiplication. Evidence: src/ui/edit_view.c (AddMsgBalloon). */
#define BALLOON_SPIDER_PIXELS 10

/* D/Enter or discard object. Evidence: src/startup/game_session.c (ui_prompt_save_discard_cancel). */
#define SAVE_PROMPT_DISCARD 0

/* S or save object. Evidence: src/startup/game_session.c (ui_prompt_save_discard_cancel). */
#define SAVE_PROMPT_SAVE 1

/* C/Escape or cancel object. Evidence: src/startup/game_session.c (ui_prompt_save_discard_cancel). */
#define SAVE_PROMPT_CANCEL 2

/* Load replacement prompt text. Evidence: src/startup/game_session.c (MenuQuit). */
#define SAVE_PROMPT_BEFORE_LOAD 0

/* Quit prompt text. Evidence: src/startup/game_session.c (MenuQuit). */
#define SAVE_PROMPT_BEFORE_QUIT 1

/* Cancel or detected file error; not necessarily unchanged game. Evidence: src/ui/save_load.c (SaveGame). */
#define GAME_FILE_UNSUCCESSFUL 0

/* Normal completion; SaveGame checks -1 writes, not short writes. Evidence: src/ui/save_load.c (SaveGame). */
#define GAME_FILE_SUCCESS 1

/* Load file selector; hides editable filename group. Evidence: src/ui/save_load.c (FileSelect). */
#define FILE_SELECT_LOAD 0

/* Save file selector; exposes editable filename group. Evidence: src/ui/save_load.c (FileSelect). */
#define FILE_SELECT_SAVE 1

/* Always show filename selector. Evidence: src/ui/save_load.c (SaveGame). */
#define SAVE_CHOOSE_FILENAME 0

/* Reuse remembered nonempty filename, otherwise select. Evidence: src/ui/save_load.c (SaveGame). */
#define SAVE_REUSE_FILENAME 1

/* Yes/No labels; zero means Yes. Evidence: src/window/alerts.c (ui_choice_prompt). */
#define CHOICE_SET_YES_NO 0

/* Yes/No/Cancel labels. Evidence: src/window/alerts.c (ui_choice_prompt). */
#define CHOICE_SET_YES_NO_CANCEL 1

/* Retry/Cancel labels. Evidence: src/window/alerts.c (ui_choice_prompt). */
#define CHOICE_SET_RETRY_CANCEL 2

/* First button: Yes or Retry, depending on set. Evidence: src/window/alerts.c (ui_choice_prompt). */
#define CHOICE_FIRST 0

/* Second button: No or Cancel, depending on set. Evidence: src/window/alerts.c (ui_choice_prompt). */
#define CHOICE_SECOND 1

/* Third button: Cancel, only in three-button set. Evidence: src/window/alerts.c (ui_choice_prompt). */
#define CHOICE_THIRD 2

/* Cancelled proximity menu; not a valid item index. Evidence: src/ui/editor_menus.c (EditScentMenu). */
#define PROX_MENU_CANCEL -1

/* Show context help. Evidence: src/ui/yellow_commands.c (YellowCommand). */
#define YELLOW_CMD_HELP 0

/* Recruit five. Evidence: src/ui/yellow_commands.c (YellowCommand). */
#define YELLOW_CMD_RECRUIT_FIVE 1

/* Recruit ten. Evidence: src/ui/yellow_commands.c (YellowCommand). */
#define YELLOW_CMD_RECRUIT_TEN 2

/* Recruit thousand. Evidence: src/ui/yellow_commands.c (YellowCommand). */
#define YELLOW_CMD_RECRUIT_THOUSAND 3

/* UnRecruit(0). Evidence: src/ui/yellow_commands.c (YellowCommand). */
#define YELLOW_CMD_RELEASE 4

/* UnRecruit(1). Evidence: src/ui/yellow_commands.c (YellowCommand). */
#define YELLOW_CMD_RELEASE_ALL 5

/* Start/toggle life transfer. Evidence: src/ui/yellow_commands.c (YellowCommand). */
#define YELLOW_CMD_EXCHANGE_BODY 6

/* Toggle alarm dropping. Evidence: src/ui/yellow_commands.c (YellowCommand). */
#define YELLOW_CMD_TOGGLE_ALARM 7

/* Surface queen drop/lift action. Evidence: src/ui/yellow_commands.c (YellowCommand). */
#define YELLOW_CMD_QUEEN_DROP_OR_LIFT 8

/* Underground queen creates worker via YellowBirth. Evidence: src/ui/yellow_commands.c (YellowCommand). */
#define YELLOW_CMD_QUEEN_BECOME_WORKER 9

/* Start/toggle spider target selection. Evidence: src/ui/yellow_commands.c (YellowCommand). */
#define YELLOW_CMD_SPIDER_TARGET 10

/* Toggle MeSMode 7. Evidence: src/ui/yellow_commands.c (YellowCommand). */
#define YELLOW_CMD_SPIDER_HUNT 11

/* Toggle MeSMode 8. Evidence: src/ui/yellow_commands.c (YellowCommand). */
#define YELLOW_CMD_SPIDER_LASER 12

/* Subject to messages option and current message. Evidence: src/ui/ribbon_messages.c (EditMessage). */
#define MESSAGE_OPTIONAL 0

/* Bypass optional-message guard. Evidence: src/ui/ribbon_messages.c (EditMessage). */
#define MESSAGE_FORCED 1

/* First offset from SONG_ANT_THEME_BASE; reset default. Evidence: src/simulation/food_water_counts.c (TryAntTheme). */
#define THEME_VARIANT_FIRST 0

/* Third offset; next selection wraps to zero. Evidence: src/simulation/food_water_counts.c (TryAntTheme). */
#define THEME_VARIANT_LAST 2

/* Window prompt index 0: pause label. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_PAUSE_LABEL 0

/* Window prompt index 1: unpause label. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_UNPAUSE_LABEL 1

/* Window prompt index 2: paused. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_PAUSED 2

/* Window prompt index 3: exchange body. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_EXCHANGE_BODY 3

/* Window prompt index 4: entered red nest. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_ENTERED_RED_NEST 4

/* Window prompt index 5: need reproductives. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_NEED_REPRODUCTIVES 5

/* Window prompt index 6: mating started. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_MATING_STARTED 6

/* Window prompt index 7: no new queens. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_NO_NEW_QUEENS 7

/* Window prompt index 8: place queen. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_PLACE_QUEEN 8

/* Window prompt index 9: colony started. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_COLONY_STARTED 9

/* Window prompt index 10: out of bounds. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_OUT_OF_BOUNDS 10

/* Window prompt index 11: health restored. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_HEALTH_RESTORED 11

/* Window prompt index 12: food donation. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_FOOD_DONATION 12

/* Window prompt index 13: cannibal health. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_CANNIBAL_HEALTH 13

/* Window prompt index 14: continue. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_CONTINUE 14

/* Window prompt index 15: fertilize full only. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_FERTILIZE_FULL_ONLY 15

/* Window prompt index 16: place queen full only. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_PLACE_QUEEN_FULL_ONLY 16

/* Window prompt index 17: select spider prey. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_SELECT_SPIDER_PREY 17

/* Window prompt index 18: continue alternate. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_CONTINUE_ALTERNATE 18

/* Window prompt index 19: no black colony. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_NO_BLACK_COLONY 19

/* Window prompt index 20: select black colony. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_SELECT_BLACK_COLONY 20

/* Window prompt index 21: no surface fill. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_NO_SURFACE_FILL 21

/* Window prompt index 22: hole no room. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_HOLE_NO_ROOM 22

/* Window prompt index 23: ant killed. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_ANT_KILLED 23

/* Window prompt index 24: ant reborn. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_ANT_REBORN 24

/* Window prompt index 25: ant became worker. Evidence: src/resources/game_strings.c (PrepareStrings). */
#define PROMPT_ANT_BECAME_WORKER 25

/* WindPromptStrs[23]. Evidence: src/ui/yellow_commands.c (YellowDialog). */
#define ANIMATION_PROMPT_KILLED 0

/* WindPromptStrs[24]. Evidence: src/ui/yellow_commands.c (YellowDialog). */
#define ANIMATION_PROMPT_REBORN 1

/* WindPromptStrs[25]. Evidence: src/ui/yellow_commands.c (YellowDialog). */
#define ANIMATION_PROMPT_WORKER 2

#endif
