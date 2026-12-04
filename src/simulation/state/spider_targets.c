/*
 * Defines spider mode, user coordinates and target state. Spider commands and hunting logic
 * update these six control words.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

/* Black defenders steer toward spider rather than the fuzzy player location.
 * Boolean; surface and active spider and GetDis < 100. */
int far ChaseSpid;
/* Spider autonomous execution state; see spider state machine.
 * 0 idle, 1 wandering, 2 pursuit, 3 feeding, 4 evasion, 5 dying. */
int far SMode;
/* Spider user movement destination, also reused by FootFall as its hit-test position.
 * Surface tile coordinates nominal x=0..127,y=0..63; InitSpider sets BOTH to 64 (initial y outside nominal surface). */
int far SuserX;
/* Spider user movement destination, also reused by FootFall as its hit-test position.
 * Surface tile coordinates nominal x=0..127,y=0..63; InitSpider sets BOTH to 64 (initial y outside nominal surface). */
int far SuserY;
/* Spider prey selector.
 * -2 no prey, -1 player-controlled yellow ant, >=0 surface Alist index. */
int far Starg;
/* Snapshot of prey attribute byte used to detect changed target identity.
 * AlistT snapshot or 0xff for player; InitSpider=-1; compare uses XOR & 0xf0 only. */
int far StargLife;
