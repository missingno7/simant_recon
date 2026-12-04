/*
 * Defines prepared string list pointers for balloon messages, window prompts, menus and the boy.
 * PrepareStrings initializes each list before those interface routines use it.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

typedef char far * far *StrList;
/* PrepareStrings loads STR_BLACK_FIGHT_BALLOONS (kind 4): black-fight balloon
 * text
 * for DrawCurBalloons. LoadStringAnt returns a null-terminated array
 * of C-string pointers, or null on resource-load failure; indices are
 * zero-based.
 */
StrList far BFightMsgs;
/* PrepareStrings loads STR_RED_FIGHT_BALLOONS (kind 4): red-fight balloon text
 * for DrawCurBalloons. LoadStringAnt returns a null-terminated array
 * of C-string pointers, or null on resource-load failure; indices are
 * zero-based.
 */
StrList far RFightMsgs;
/* PrepareStrings loads STR_EGG_BALLOONS (kind 4): egg balloon text
 * for DrawCurBalloons. LoadStringAnt returns a null-terminated array
 * of C-string pointers, or null on resource-load failure; indices are
 * zero-based.
 */
StrList far EggMsgs;
/* PrepareStrings loads STR_QUEEN_BALLOONS (kind 4): queen balloon text
 * for DrawCurBalloons. LoadStringAnt returns a null-terminated array
 * of C-string pointers, or null on resource-load failure; indices are
 * zero-based.
 */
StrList far QueenMsgs;
/* PrepareStrings loads STR_REST_BALLOONS (kind 4): rest balloon text
 * for DrawCurBalloons. LoadStringAnt returns a null-terminated array
 * of C-string pointers, or null on resource-load failure; indices are
 * zero-based.
 */
StrList far RestMsgs;
StrList far WindPromptStrs;
/* PrepareStrings loads STR_WINDOW_TITLES (kind 4): map-window titles
 * for SetMapTitle. LoadStringAnt returns a null-terminated array
 * of C-string pointers, or null on resource-load failure; indices are
 * zero-based.
 */
StrList far MwinTitle;
/* PrepareStrings loads STR_EGG_STAGES (kind 4): egg-stage labels
 * for MagnifyMenu. LoadStringAnt returns a null-terminated array
 * of C-string pointers, or null on resource-load failure; indices are
 * zero-based.
 */
StrList far EggStr;
/* PrepareStrings loads STR_CASTE_NAMES (kind 4): caste labels
 * for MagnifyMenu. LoadStringAnt returns a null-terminated array
 * of C-string pointers, or null on resource-load failure; indices are
 * zero-based.
 */
StrList far CasteStr;
/* PrepareStrings loads STR_ACTIVITY_NAMES (kind 4): activity labels
 * for MagnifyMenu. LoadStringAnt returns a null-terminated array
 * of C-string pointers, or null on resource-load failure; indices are
 * zero-based.
 */
StrList far ModeStr;
/* PrepareStrings loads STR_CARRIED_LOAD_NAMES (kind 4): carried-load labels
 * for MagnifyMenu. LoadStringAnt returns a null-terminated array
 * of C-string pointers, or null on resource-load failure; indices are
 * zero-based.
 */
StrList far LoadStr;
/* PrepareStrings loads STR_HUMAN_BALLOONS (kind 4): human speech text
 * for DrawSimKid. LoadStringAnt returns a null-terminated array
 * of C-string pointers, or null on resource-load failure; indices are
 * zero-based.
 */
StrList far BoyMsgs;
/* PrepareStrings loads STR_SPIDER_BALLOONS (kind 4): spider balloon text
 * for DrawSpider. LoadStringAnt returns a null-terminated array
 * of C-string pointers, or null on resource-load failure; indices are
 * zero-based.
 */
StrList far SpiderMsgs;
