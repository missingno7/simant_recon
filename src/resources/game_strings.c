/*
 * Loads startup resources and prepares game string lists. It provides the resource string lookup
 * used by the interface and simulation messages.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 075B; complete original translation unit.
 * Windows: SIMONE, from recorded function pairs in the Windows symbol inventory. Some pairs are
 * HIGH confidence, not confirmed.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * res_post_sine_load_noop: root:075B:00A6 is empty; initStuff calls it immediately after
 *   installing the word-flipped type-9 resource 1000 pointer.
 */

#include "strings_ids.h"

typedef char far * far *Handle;
typedef char far * far *StrList;

void far PrepareStrings(void);
extern char far * far db_LoadObject(int object, int kind);
extern int far WinPrintf(char far * format, ...);
extern void far app_cleanup_and_exit(char far *message, int code);
extern void far FlipHandleWords(unsigned far * far * h);
extern char far * far sine_quadrant_resource;
void far res_post_sine_load_noop(void);
extern void far ui_startup_hook_noop(void);
extern void far OverlayOutsideTiles(void);
extern void far ui_startup_query_empty_hook(void);
extern void far InitSimVars(void);
extern void far SeedSRand(void);
extern void far SeedRRand(void);
extern void far SetSimCursor(int cursor);

/*
 * Loads the startup strings and sine-quadrant resource, installs the outside-terrain barrier value, then initializes simulation variables and seeds S and R only when the startup hook returns zero. It seeds each stream once on that branch; it performs no random draws itself. It seeds both simulation random states once at this guarded startup point, consumes no random values, and writes no SaveRec field.
 */
void far initStuff(void)
{
    Handle handle;
    int resourceError;

    PrepareStrings();
    handle = db_LoadObject(1000, 9);
    if (handle == 0) {
        WinPrintf("Cannot GetResource (HEX, %d), ResErr %d\n", 1000, resourceError);
        app_cleanup_and_exit("MemDeath", 0);
    }
    FlipHandleWords(handle);
    sine_quadrant_resource = *handle;
    res_post_sine_load_noop();
    ui_startup_hook_noop();
    OverlayOutsideTiles();
    /* The original successful call returns AX=0; this gates simulation
     * initialization and both RNG seeds.
     */
    if (ui_startup_query_empty_hook() == 0) {
        InitSimVars();
        SeedSRand();
        SeedRRand();
    }
    SetSimCursor(0);
}

/*
 * Runs after the sine resource is installed but has an empty DOS body; it changes no state. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far res_post_sine_load_noop(void)
{
}

StrList far LoadStringAnt(int object);
extern StrList far MwinTitle;
extern StrList far ScenarioNameStrs;
extern StrList far WindPromptStrs;
extern StrList far AdviceStrs;
extern StrList far HistGraphStrs;
extern StrList far EggStr;
extern StrList far CasteStr;
extern StrList far ModeStr;
extern StrList far LoadStr;
extern StrList far BoyMsgs;
extern StrList far SpiderMsgs;
extern StrList far BFightMsgs;
extern StrList far RFightMsgs;
extern StrList far EggMsgs;
extern StrList far QueenMsgs;
extern StrList far RestMsgs;
extern StrList far EndGameRatingStrs;
extern StrList far MiscStrs;

/*
 * Loads the string-resource lists used for titles, prompts, tooltips, names, ant speech and end-game text into their shared pointers; it draws no RNG and does not edit simulation or SaveRec fields. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far PrepareStrings(void)
{
    MwinTitle = LoadStringAnt(STR_WINDOW_TITLES);
    ScenarioNameStrs = LoadStringAnt(STR_SCENARIO_NAMES);
    WindPromptStrs = LoadStringAnt(STR_WINDOW_PROMPTS);
    AdviceStrs = LoadStringAnt(STR_ADVICE);
    HistGraphStrs = LoadStringAnt(STR_HISTORY_GRAPH_LABELS);
    EggStr = LoadStringAnt(STR_EGG_STAGES);
    CasteStr = LoadStringAnt(STR_CASTE_NAMES);
    ModeStr = LoadStringAnt(STR_ACTIVITY_NAMES);
    LoadStr = LoadStringAnt(STR_CARRIED_LOAD_NAMES);
    BoyMsgs = LoadStringAnt(STR_HUMAN_BALLOONS);
    SpiderMsgs = LoadStringAnt(STR_SPIDER_BALLOONS);
    BFightMsgs = LoadStringAnt(STR_BLACK_FIGHT_BALLOONS);
    RFightMsgs = LoadStringAnt(STR_RED_FIGHT_BALLOONS);
    EggMsgs = LoadStringAnt(STR_EGG_BALLOONS);
    QueenMsgs = LoadStringAnt(STR_QUEEN_BALLOONS);
    RestMsgs = LoadStringAnt(STR_REST_BALLOONS);
    EndGameRatingStrs = LoadStringAnt(STR_END_GAME_RATINGS);
    MiscStrs = LoadStringAnt(STR_MISCELLANEOUS);
}

extern Handle far mem_Alloc(long size, int flags, char far *name);
extern char far * far mem_Lock(Handle h);
extern void far * far _fmemmove(void far *dst, void far *src, unsigned n);

/*
 * Loads one type-4 string object, expands its length-prefixed entries in place into zero-terminated strings, and returns a locked pointer list terminated by null; the result is resource heap state, not SaveRec state. The recorded static call path contains no S/R draw or SaveRec write.
 */
StrList far LoadStringAnt(int object)
{
    Handle h;
    unsigned char far *p;
    int count;
    StrList list;
    int i;
    int len;

    h = db_LoadObject(object, 4);
    if (h == 0) {
        WinPrintf("\n\aWarning: Can't load strings: %d", object);
        return 0;
    }
    p = (unsigned char far *)*h + 1;
    count = *p++;
    list = (StrList)mem_Lock(mem_Alloc((long)(count + 1) << 2, 0, "strptrs"));
    for (i = 0; i < count; i++) {
        list[i] = p;
        len = *p;
        _fmemmove(p, p + 1, len);
        p[len] = 0;
        p += len + 1;
    }
    list[i] = 0;
    return list;
}

void far f_075B_0334(void)
{
}
