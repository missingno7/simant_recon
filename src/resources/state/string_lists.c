/*
 * Defines advice, history and other prepared string list pointers. PrepareStrings binds them to
 * resources and the interface uses them for titles, scores and advice.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

typedef char far * far *StrList;
/* PrepareStrings loads STR_ADVICE (kind 4): advice text
 * for Feedback/StartAttack. LoadStringAnt returns a null-terminated array
 * of C-string pointers, or null on resource-load failure; indices are
 * zero-based.
 */
StrList far AdviceStrs;
/* PrepareStrings loads STR_HISTORY_GRAPH_LABELS (kind 4): history graph labels
 * for drawHistGraph. LoadStringAnt returns a null-terminated array
 * of C-string pointers, or null on resource-load failure; indices are
 * zero-based.
 */
StrList far HistGraphStrs;
/* PrepareStrings loads STR_SCENARIO_NAMES (kind 4): scenario names
 * for ScoreDialog/EndGameDialog/SetEditWinTitle. LoadStringAnt returns a
 * null-terminated array
 * of C-string pointers, or null on resource-load failure; indices are
 * zero-based.
 */
StrList far ScenarioNameStrs;
/* PrepareStrings loads STR_END_GAME_RATINGS (kind 4): end-game rating text
 * for EndGameDialog. LoadStringAnt returns a null-terminated array
 * of C-string pointers, or null on resource-load failure; indices are
 * zero-based.
 */
StrList far EndGameRatingStrs;
/* PrepareStrings loads STR_MISCELLANEOUS (kind 4): miscellaneous score/editor
 * labels
 * for ScoreDialog/SetEditWinTitle. LoadStringAnt returns a null-terminated
 * array
 * of C-string pointers, or null on resource-load failure; indices are
 * zero-based.
 */
StrList far MiscStrs;
