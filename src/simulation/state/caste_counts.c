/*
 * Defines the black and red colony caste population work vectors. The simulation, caste display
 * and saved game code read these independently saved arrays.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 *
 * The two caste vectors are saved independently.
 */

/* Census groups: [0] eggs, [1] worker forms1/2/3/5, [2] soldier forms6/7/9, [3] caste4, [4]
 * caste8, [5] queen heads12; excludes queen tails13 and fight14. */
int far CastePopB[6];
/* Census groups: [0] eggs, [1] worker forms1/2/3/5, [2] soldier forms6/7/9, [3] caste4, [4]
 * caste8, [5] queen heads12; excludes queen tails13 and fight14. */
int far CastePopR[6];
