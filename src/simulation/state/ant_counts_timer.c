/*
 * Defines ant-eating totals, the queen balloon deadline and game time. GameTime retains the signed and unsigned long views used by consumers.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

long far BAntsEaten;
long far RAntsEaten;
long far QueenBalloonTicks;

typedef union { long signed_view; unsigned long unsigned_view; } CountViews;

CountViews far GameTime;
