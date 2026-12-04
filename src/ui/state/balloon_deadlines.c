/*
 * Defines four long deadlines checked while drawing current speech balloons. The display code
 * compares them with TickCount to manage message timing.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

/* Next bfight balloon selection deadline in TickCount units.
 * DrawCurBalloons resets it to zero on adoption, then while running
 * updates it to TickCount()+SRand32()+60 after a strict less-than test.
 */
long far BFightBalloonTicks;
/* Next egg balloon selection deadline in TickCount units.
 * DrawCurBalloons resets it to zero on adoption, then while running
 * updates it to TickCount()+SRand32()+170 after a strict less-than test.
 */
long far EggBalloonTicks;
/* Next rfight balloon selection deadline in TickCount units.
 * DrawCurBalloons resets it to zero on adoption, then while running
 * updates it to TickCount()+SRand32()+60 after a strict less-than test.
 */
long far RFightBalloonTicks;
/* Next rest balloon selection deadline in TickCount units.
 * DrawCurBalloons resets it to zero on adoption, then while running
 * updates it to TickCount()+SRand64()+120 after a strict less-than test.
 */
long far RestBalloonTicks;
