#include "yard_ids.h"
/*
 * Runs tutorial lessons and advice feedback. It selects the next lesson and delivers the
 * corresponding instructions.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 0E2E; complete original translation unit.
 * Windows: SIMTWO, from recorded function pairs in the Windows symbol inventory.
 */

#include "pictures_ids.h"
#include "strings_ids.h"
#include "windows_ids.h"

#include "point.h"
typedef struct Point Point;

/* These prototypes appear here and again before the functions that use them.  Both copies
 * are kept: removing either one changes the code of RunTutor and LessonDone (declaration
 * numbers, docs/codegen-rules.md).  A header with the prototypes plus local ones would give
 * this shape; the original file structure is unknown. */
void far Feedback(void);
void far RunTutor(void);
void far GiveLesson(int lesson);
int far LessonDone(int lesson);

extern int far CurGameType;
void far RunTutor(void);
extern int far AdviceFeedbackEnabled;
extern int far MeMode;
extern int far MeHealth;
extern int far MeWarnHealth;
extern void far * far * far AdviceStrs;
extern void far EditMessage(char far *, long, int);
extern int far BlkWarnHealth;
extern int far HealthB;
extern int far TilesDugB;
extern int far BpopT;
extern int far MeNestStarted;
extern void far SetDefaultWindPrompt(int);

/* Poll tutorial rules when active, then choose advice in priority order: player hunger,
 * black health, nest crowding, default prompt. Tutorial descendants can mutate
 * simulation state and draw S; messages also update logical presentation state. */
void far Feedback(void)
{
    if (CurGameType == GAME_TYPE_TUTORIAL)
        RunTutor();
    if (AdviceFeedbackEnabled == 0)
        return;
    if (MeMode == 0 && (MeWarnHealth > MeHealth || MeHealth < 10)) {
        if (MeHealth < 10)
            EditMessage(AdviceStrs[0], 120L, 1);
        else
            EditMessage(AdviceStrs[1], 120L, 0);
    } else if (HealthB < BlkWarnHealth) {
        EditMessage(AdviceStrs[2], 120L, 0);
    } else if (BpopT > TilesDugB) {
        if (MeMode == 0 && MeNestStarted == 0 && TilesDugB == 0)
            EditMessage(AdviceStrs[3], 120L, 0);
        else
            EditMessage(AdviceStrs[4], 120L, 0);
    } else {
        SetDefaultWindPrompt(0);
    }
}

extern int far TutorCnt;
extern int far TutHowLong;
extern int far TutGiven;
extern int far TutLesson;
void far GiveLesson(int lesson);
int far LessonDone(int lesson);
extern long far MacTickCount(void);
extern long far TimeTemp;

/* Inclusive wrap 0..1024; polls at both 1024 and 0. TimeTemp is also a dug-tile
 * threshold in lessons 3/4. After lesson 56, no terminal case handles 57. */
void far RunTutor(void)
{
    if (++TutorCnt > TUTOR_COUNTER_LAST)
        TutorCnt = 0;
    if (TutorCnt & TUTOR_POLL_MASK)
        return;
    TutHowLong++;
    if (TutGiven == 0) {
        GiveLesson(TutLesson);
        TutGiven = 1;
        TutHowLong = 0;
    } else if (LessonDone(TutLesson)) {
        TutLesson++;
        TutGiven = 0;
    } else if (TutHowLong > TUTOR_REISSUE_POLLS && MacTickCount() > TimeTemp) {
        TutGiven = 0;
    }
}

extern void far PictStrnDialog(int picture, int object, int force);
extern int far MeLocY;
extern int far MeLocX;
extern int far LessonTemp;
extern Point far MapPnt;
extern void far SetMyHealth(int);
extern void far AddBlackAnts(int count);
extern unsigned int far modeLevels[3];
extern unsigned char far PherMapA[64][32];

/* Present the selected tutorial dialog and initialize its interaction markers/deadlines;
 * some lessons force player hunger, add black ants or clear all alarm scent. Added ants
 * draw two S values per accepted site; dialog redraw descendants can consume more RNG. */
void far GiveLesson(int lesson)
{
    int row, col;

    switch (lesson) {
    case LESSON_WELCOME:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_WELCOME, 1);
        break;
    case LESSON_YOU_ARE_YELLOW_ANT:
        PictStrnDialog(PIC_TUTORIAL_YELLOW_ANT, STR_TUTORIAL_YOU_ARE_YELLOW_ANT, 1);
        break;
    case LESSON_TRY_DIGGING:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_TRY_DIGGING, 1);
        TimeTemp = TilesDugB + 2;
        break;
    case LESSON_LEARNED_DIGGING:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_LEARNED_DIGGING, 1);
        TimeTemp = TilesDugB + 10;
        break;
    case LESSON_GO_OUTSIDE:
        PictStrnDialog(PIC_TUTORIAL_GO_OUTSIDE, STR_TUTORIAL_GO_OUTSIDE, 1);
        break;
    case LESSON_SURFACE_VIEW:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_SURFACE_VIEW, 1);
        break;
    case LESSON_MOVE_ON_SURFACE:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_MOVE_ON_SURFACE, 1);
        LessonTemp = MeLocY + MeLocX;
        TimeTemp = MacTickCount() + 0x258L;
        break;
    case LESSON_RECENTER_ON_ANT:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_RECENTER_ON_ANT, 1);
        LessonTemp = 0;
        break;
    case LESSON_SCROLL_SCREEN:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_SCROLL_SCREEN, 1);
        LessonTemp = MapPnt.y + MapPnt.x;
        TimeTemp = MacTickCount() + 0x258L;
        break;
    case LESSON_OPEN_MAP:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_OPEN_MAP, 1);
        break;
    case LESSON_MAP_OVERVIEW:
        PictStrnDialog(PIC_TUTORIAL_MAP_OVERVIEW, STR_TUTORIAL_MAP_OVERVIEW, 1);
        break;
    case LESSON_RETURN_TO_EDIT:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_RETURN_TO_EDIT, 1);
        break;
    case LESSON_REACH_FOOD:
        PictStrnDialog(PIC_TUTORIAL_FOOD, STR_TUTORIAL_REACH_FOOD, 1);
        break;
    case LESSON_EAT_FOOD:
        PictStrnDialog(PIC_TUTORIAL_FOOD, STR_TUTORIAL_EAT_FOOD, 1);
        SetMyHealth(8);
        break;
    case LESSON_HEALTH_RESTORED:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_HEALTH_RESTORED, 1);
        break;
    case LESSON_PICK_UP_FOOD:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_PICK_UP_FOOD, 1);
        break;
    case LESSON_FOOD_HEALTH_SETPOINT:
        PictStrnDialog(PIC_TUTORIAL_HEALTH_SETPOINT, STR_TUTORIAL_FOOD_HEALTH_SETPOINT, 1);
        break;
    case LESSON_RETURN_TO_NEST:
        PictStrnDialog(PIC_TUTORIAL_RETURN_TO_NEST, STR_TUTORIAL_RETURN_TO_NEST, 1);
        break;
    case LESSON_DROP_FOOD:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_DROP_FOOD, 1);
        break;
    case LESSON_RETURN_TO_SURFACE:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_RETURN_TO_SURFACE, 1);
        break;
    case LESSON_PICK_UP_ROCK:
        PictStrnDialog(PIC_TUTORIAL_PICK_UP_ROCK, STR_TUTORIAL_PICK_UP_ROCK, 1);
        break;
    case LESSON_DROP_ROCK:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_DROP_ROCK, 1);
        break;
    case LESSON_PEBBLE_WALLS:
        AddBlackAnts(10);
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_PEBBLE_WALLS, 1);
        break;
    case LESSON_RECRUIT_TEN:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_RECRUIT_TEN, 1);
        break;
    case LESSON_RECRUITED_ANTS:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_RECRUITED_ANTS, 1);
        break;
    case LESSON_FOLLOWERS:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_FOLLOWERS, 1);
        LessonTemp = MeLocY + MeLocX;
        TimeTemp = MacTickCount() + 0x258L;
        break;
    case LESSON_MOVE_WITH_ALARM:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_MOVE_WITH_ALARM, 1);
        LessonTemp = MeLocY + MeLocX;
        break;
    case LESSON_ALARM_SCENT:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_ALARM_SCENT, 1);
        break;
    case LESSON_EXCHANGE_INTRO:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_EXCHANGE_INTRO, 1);
        break;
    case LESSON_SELECT_EXCHANGE:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_SELECT_EXCHANGE, 1);
        LessonTemp = 0;
        break;
    case LESSON_NOW_CONTROL_OTHER_ANT:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_NOW_CONTROL_OTHER_ANT, 1);
        break;
    case LESSON_RETURN_TO_MAP:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_RETURN_TO_MAP, 1);
        break;
    case LESSON_OPEN_YARD:
        PictStrnDialog(PIC_TUTORIAL_OPEN_YARD, STR_TUTORIAL_OPEN_YARD, 1);
        break;
    case LESSON_CURRENT_PATCH:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_CURRENT_PATCH, 1);
        break;
    case LESSON_YARD_REPRODUCTION:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_YARD_REPRODUCTION, 1);
        break;
    case LESSON_OPEN_HOUSE:
        PictStrnDialog(PIC_TUTORIAL_OPEN_HOUSE, STR_TUTORIAL_OPEN_HOUSE, 1);
        break;
    case LESSON_HOUSE_OBJECTIVE:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_HOUSE_OBJECTIVE, 1);
        break;
    case LESSON_RETURN_TO_PATCH:
        PictStrnDialog(PIC_TUTORIAL_RETURN_TO_PATCH, STR_TUTORIAL_RETURN_TO_PATCH, 1);
        break;
    case LESSON_OPEN_BEHAVIOR:
        PictStrnDialog(PIC_TUTORIAL_BEHAVIOR, STR_TUTORIAL_OPEN_BEHAVIOR, 1);
        break;
    case LESSON_BEHAVIOR_WINDOW:
        PictStrnDialog(PIC_TUTORIAL_BEHAVIOR, STR_TUTORIAL_BEHAVIOR_WINDOW, 1);
        break;
    case LESSON_DRAG_BEHAVIOR_KNOB:
        PictStrnDialog(PIC_TUTORIAL_BEHAVIOR, STR_TUTORIAL_DRAG_BEHAVIOR_KNOB, 1);
        LessonTemp = modeLevels[1] + modeLevels[0];
        break;
    case LESSON_RETURN_TO_MAP_AGAIN:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_RETURN_TO_MAP_AGAIN, 1);
        break;
    case LESSON_OPEN_HELP:
        PictStrnDialog(PIC_TUTORIAL_HELP, STR_TUTORIAL_OPEN_HELP, 1);
        LessonTemp = 0;
        break;
    case LESSON_HELP_BUTTONS:
        PictStrnDialog(PIC_TUTORIAL_HELP, STR_TUTORIAL_HELP_BUTTONS, 1);
        break;
    case LESSON_COLONY_BARS:
        PictStrnDialog(PIC_TUTORIAL_COLONY_BARS, STR_TUTORIAL_COLONY_BARS, 1);
        break;
    case LESSON_POPULATION_BREAKDOWN:
        PictStrnDialog(PIC_TUTORIAL_COLONY_BARS, STR_TUTORIAL_POPULATION_BREAKDOWN, 1);
        LessonTemp = 0;
        break;
    case LESSON_OPEN_CASTE:
        PictStrnDialog(PIC_TUTORIAL_CASTE, STR_TUTORIAL_OPEN_CASTE, 1);
        break;
    case LESSON_CASTE_WINDOW:
        PictStrnDialog(PIC_TUTORIAL_CASTE, STR_TUTORIAL_CASTE_WINDOW, 1);
        break;
    case LESSON_RETURN_TO_EDIT_AGAIN:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_RETURN_TO_EDIT_AGAIN, 1);
        AddBlackAnts(0x50);
        for (row = 0; row < 64; row++)
            for (col = 0; col < 32; col++)
                PherMapA[row][col] = 0;
        break;
    case LESSON_CENTER_ON_YELLOW_ANT:
        PictStrnDialog(PIC_TUTORIAL_CENTER_ON_ANT, STR_TUTORIAL_CENTER_ON_YELLOW_ANT, 1);
        LessonTemp = 0;
        break;
    case LESSON_ATTACK_RED_COLONY:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_ATTACK_RED_COLONY, 1);
        break;
    case LESSON_RECRUIT_FIFTY:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_RECRUIT_FIFTY, 1);
        break;
    case LESSON_READY_TO_ATTACK:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_READY_TO_ATTACK, 1);
        break;
    case LESSON_FIND_RED_NEST:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_FIND_RED_NEST, 1);
        break;
    case LESSON_ENTERED_RED_NEST:
        if (LessonTemp == 0)
            PictStrnDialog(PIC_NONE, STR_TUTORIAL_ENTERED_RED_NEST, 1);
        else
            PictStrnDialog(PIC_NONE, STR_TUTORIAL_ATTACK_FAILED, 1);
        break;
    case LESSON_END:
        PictStrnDialog(PIC_NONE, STR_TUTORIAL_END, 1);
        break;
    }
}

extern int far MeMoveMe;
extern int far MePlane;
extern int far MeDis;
extern unsigned char far MapA[128][64];
extern int _fastcall win_IsWinInFront(int);
extern int far MeType;
extern int far ModePopB[6];
extern int far MeDropAlarm;
extern void far SetAlarmDropState(int state, int quiet);
extern int far MapPlane;
extern int far YardMode;


/* Tests the condition for the selected tutorial step; case 30 also clears the drop alarm.
 * MSC 6.00AX is sensitive to the newline after a case label: keep each first statement
 * on its label's line. This reproduces duplicate-body selection, not original formatting.
 * The marker test returns both outcomes here; other conditional cases share the final zero.
 */
int far LessonDone(int lesson)
{
    switch (lesson) {
    case LESSON_WELCOME: return 1;
    case LESSON_YOU_ARE_YELLOW_ANT: return 1;
    case LESSON_TRY_DIGGING: if (TilesDugB > TimeTemp && MeMoveMe == 0)
            return 1;
        break;
    case LESSON_LEARNED_DIGGING: if (TilesDugB > TimeTemp && MeMoveMe == 0)
            return 1;
        break;
    case LESSON_GO_OUTSIDE: if (MePlane == 1)
            return 1;
        break;
    case LESSON_SURFACE_VIEW: return 1;
    case LESSON_MOVE_ON_SURFACE: if (MeLocY + MeLocX != LessonTemp && MeDis == 0 && MacTickCount() > TimeTemp)
            return 1;
        break;
    case LESSON_SCROLL_SCREEN: if (MapPnt.y + MapPnt.x != LessonTemp || MacTickCount() > TimeTemp)
            return 1;
        break;
    case LESSON_OPEN_MAP: if (win_IsWinInFront(WIN_MAP) != 0)
            return 1;
        break;
    case LESSON_MAP_OVERVIEW: return 1;
    case LESSON_RETURN_TO_EDIT: if (win_IsWinInFront(WIN_EDIT) != 0)
            return 1;
        break;
    case LESSON_REACH_FOOD: if (MePlane == 1 && MapA[MeLocX][MeLocY] > 0x47)
            return 1;
        break;
    case LESSON_EAT_FOOD: if (MeHealth > 0x5a)
            return 1;
        break;
    case LESSON_HEALTH_RESTORED: return 1;
    case LESSON_PICK_UP_FOOD: if (MeType == 0x18)
            return 1;
        break;
    case LESSON_FOOD_HEALTH_SETPOINT: return 1;
    case LESSON_RETURN_TO_NEST: if (MePlane == 2)
            return 1;
        break;
    case LESSON_DROP_FOOD: if (MeType == 0x10)
            return 1;
        break;
    case LESSON_RETURN_TO_SURFACE: if (MePlane == 1)
            return 1;
        break;
    case LESSON_PICK_UP_ROCK: if (MeType == 0x28)
            return 1;
        break;
    case LESSON_DROP_ROCK: if (MeType == 0x10)
            return 1;
        break;
    case LESSON_PEBBLE_WALLS: return 1;
    case LESSON_RECRUIT_TEN: if (ModePopB[5] > 1)
            return 1;
        break;
    case LESSON_RECRUITED_ANTS: return 1;
    case LESSON_FOLLOWERS: if (MeLocY + MeLocX != LessonTemp && MeDis == 0 && MacTickCount() > TimeTemp)
            return 1;
        break;
    case LESSON_MOVE_WITH_ALARM: if (MeLocY + MeLocX != LessonTemp && MeDropAlarm != 0 && MeDis == 0)
            return 1;
        break;
    case LESSON_ALARM_SCENT: return 1;
    case LESSON_EXCHANGE_INTRO: return 1;
    case LESSON_SELECT_EXCHANGE: if (MeDropAlarm != 0)
            SetAlarmDropState(0, 1);
    case LESSON_RECENTER_ON_ANT: case LESSON_OPEN_HELP: case LESSON_POPULATION_BREAKDOWN: case LESSON_CENTER_ON_YELLOW_ANT: if (LessonTemp != 0)
            return 1;
        return 0;
    case LESSON_NOW_CONTROL_OTHER_ANT: return 1;
    case LESSON_RETURN_TO_MAP: if (win_IsWinInFront(WIN_MAP) != 0)
            return 1;
        break;
    case LESSON_OPEN_YARD: if (MapPlane == 0)
            return 1;
        break;
    case LESSON_CURRENT_PATCH: return 1;
    case LESSON_YARD_REPRODUCTION: return 1;
    case LESSON_OPEN_HOUSE: if (YardMode == 1)
            return 1;
        break;
    case LESSON_HOUSE_OBJECTIVE: return 1;
    case LESSON_RETURN_TO_PATCH: if (MapPlane == 1)
            return 1;
        break;
    case LESSON_OPEN_BEHAVIOR: if (win_IsWinInFront(WIN_BEHAVIOR) != 0)
            return 1;
        break;
    case LESSON_BEHAVIOR_WINDOW: return 1;
    case LESSON_DRAG_BEHAVIOR_KNOB: if (modeLevels[1] + modeLevels[0] != LessonTemp)
            return 1;
        break;
    case LESSON_RETURN_TO_MAP_AGAIN: if (win_IsWinInFront(WIN_MAP) != 0)
            return 1;
        break;
    case LESSON_HELP_BUTTONS: return 1;
    case LESSON_COLONY_BARS: return 1;
    case LESSON_OPEN_CASTE: if (win_IsWinInFront(WIN_CASTE) != 0)
            return 1;
        break;
    case LESSON_CASTE_WINDOW: return 1;
    case LESSON_RETURN_TO_EDIT_AGAIN: if (win_IsWinInFront(WIN_EDIT) != 0)
            return 1;
        break;
    case LESSON_ATTACK_RED_COLONY: return 1;
    case LESSON_RECRUIT_FIFTY: if (ModePopB[5] > 0x28)
            return 1;
        break;
    case LESSON_READY_TO_ATTACK: return 1;
    case LESSON_FIND_RED_NEST: if (MePlane == 3) {
            LessonTemp = 0;
            return 1;
        }
        if (MePlane == 2) {
            LessonTemp = 1;
            return 1;
        }
        break;
    case LESSON_ENTERED_RED_NEST: return 1;
    case LESSON_END: return 1;
    }
    return 0;
}

