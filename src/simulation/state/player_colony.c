/*
 * Defines player and colony strategy, health, eating and flight state with fuzzy location and the red digging count.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

/* Player target for strategic reactions; while on surface initially perturbed by random
 * -2..2 and clamped. GetStrategy then unconditionally restores FuzLocX=MeLocX; only Y
 * retains fuzz. */
int far FuzLocX;
/* Player target for strategic reactions; while on surface initially perturbed by random
 * -2..2 and clamped. GetStrategy then unconditionally restores FuzLocX=MeLocX; only Y
 * retains fuzz. */
int far FuzLocY;
/* Player health/nutrition, independent of colony health. Decreases when (Cycle&63)==0, every
 * other successful movement step and on flooded nest tiles; laying costs5. */
int far MeHealth;
/* Black-colony allocation selector:1 automatic strategy tables,0/manual chooses ModeMe for
 * workers/soldiers. Black egg-survival test treats any nonzero as automatic. */
int far ModeAuto;
/* Strategy table row:0 attack opportunity,1 default,2 nest area<2*population,3
 * area<population,4 health<50,5 health<30; first matching Gstr branch wins. */
int far StrategicModeB;
/* Red nest excavated-tile counter; strategy compares it to adult population for allocation.
 * World family owns tile interpretation. */
int far TilesDugR;


int far StrategicModeR;
int far EatCountB;
int far EatCountR;
int far FlyAwayB;
int far FlyAwayR;
