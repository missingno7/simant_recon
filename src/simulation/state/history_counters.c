/*
 * Defines history position, colony outcome counters and overall score. It also stores ant deaths
 * and black colony egg totals used by scoring and history displays.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 *
 * The fields are independent scalars, not a history struct.
 */

/* Next history ring write index.
 * 0..63; ClearHistory=63; HistUpdate advances modulo64 AFTER writing. */
int far HistStart;
/* Recorded colour-patch creation counter with starting baseline.
 * 16-bit int; ClearHistory(newGame==1)=1; Reproduce increments when destination byte was0; cheats can increment even already-occupied cells. */
int far BColoniesStarted;
/* Count of colony-byte extinction events recorded by yard simulation.
 * 16-bit int; reset0 only by ClearHistory(newGame==1). */
int far BColoniesKilled;
/* Recorded colour-patch creation counter with starting baseline.
 * 16-bit int; ClearHistory(newGame==1)=1; Reproduce increments when destination byte was0; cheats can increment even already-occupied cells. */
int far RColoniesStarted;
/* Count of colony-byte extinction events recorded by yard simulation.
 * 16-bit int; reset0 only by ClearHistory(newGame==1). */
int far RColoniesKilled;
/* Cached score returned by CalcScore for dialogs.
 * signed long score units. */
long far OverallScore;
/* Black/red fight and event-death counters.
 * signed32 counters; black includes several YellowDeath causes; low16 sampled for H_FDead. */
long far BAntsKilled;
/* Black/red expiry/starvation counters.
 * signed32 counters; low16 black sampled in H_ADead. */
long far BAntsExpired;
/* Black/red fight and event-death counters.
 * signed32 counters; black includes several YellowDeath causes; low16 sampled for H_FDead. */
long far RAntsKilled;
/* Black/red expiry/starvation counters.
 * signed32 counters; low16 black sampled in H_ADead. */
long far RAntsExpired;
/* Black egg production/death counters feeding egg-survival score.
 * signed32 counters; score2=(laid-died)*100/laid, or100 when laid<=0. */
long far TotalEggsLaidB;
/* Black egg production/death counters feeding egg-survival score.
 * signed32 counters; score2=(laid-died)*100/laid, or100 when laid<=0. */
long far TotalEggsDiedB;
