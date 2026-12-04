/*
 * Defines yellow ant movement, modes, health progression, appearance and target state.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

/* Player adult facing direction, separate from MeType; egg age uses MeEgg instead. */
int far MeDir;
/* Player caste bits only (packed type&0x78), separate from MeDir/MeColor. SetMyLife writes
 * yellow marker into Life map instead of ordinary packed type. */
int far MeType;
/* Player surface trail level when carrying food as type0x18/0x38; JamScentBT/RT consumes it. */
int far MeScent;
/* Player colony bit, not display palette index; separates active yellow marker from colony
 * membership. */
int far MeColor;
/* Target list slot for commands3/4, invalidated by bounds or class/colony change; compaction
 * can retarget slots. */
int far MeTargIndex;
/* Snapshot target packed type; movement compares (snapshot^current)&0xf0, not full byte. */
int far MeTargLife;
/* Target list/plane selector for GetAntIndex. */
int far MeTargLifePlane;
/* Last successfully observed target x copied into goal. */
int far MeTargLifeX;
/* Last successfully observed target y copied into goal. */
int far MeTargLifeY;
/* Player x immediately before a successful movement; reset to current on ResetYellowVars. */
int far MeLastX;
/* Player y immediately before a successful movement; reset to current on ResetYellowVars. */
int far MeLastY;
/* Requested destination x; updated to moving target for commands>=3. */
int far MeGoalX;
/* Requested destination y; updated to moving target for commands>=3. */
int far MeGoalY;
/* Destination plane, distinct from present and target plane; SetGoalsY maps plane0 to1. */
int far MeGoalPlane;
/* Player alarm-deposit enabled state; movement deposits level50, entering nest disables via
 * SetAlarmDropState. */
int far MeDropAlarm;
/* Transient flag distinguishing command-initiated player fight from collision fight. */
int far MeStartedFight;


int far MeMode;
int far MeCrazyCnt;
int far MeCrazyDir;
int far MeCrazyRot;
int far RebornX;
int far RebornY;
int far YellowDied;
int far MeEgg;
int far MeSMode;
int far MeHealthCntDwn;
int far MeWantFood;
int far MeBase;
