/*
 * Defines ant-eating totals, the queen balloon deadline and game time. GameTime retains the signed and unsigned long views used by consumers.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

/* Ant losses attributed to creature feeding in current source; full attribution/lifetime not
 * reviewed. */
long far BAntsEaten;
/* Ant losses attributed to creature feeding in current source; full attribution/lifetime not
 * reviewed. */
long far RAntsEaten;
/* Next TickCount deadline for queen balloon selection. DrawCurBalloons resets0 on a newly
 * active queen balloon, then schedules TickCount()+SRand32()+180 when unpaused and
 * deadline<TickCount(). */
long far QueenBalloonTicks;

typedef union { long signed_view; unsigned long unsigned_view; } CountViews;

CountViews far GameTime;
