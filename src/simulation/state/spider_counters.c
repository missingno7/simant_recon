/*
 * Defines spider feeding, corpse, cycle and reaction counters. Initialization and prey handling
 * update them while drawing reads the animation state.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

/* Spider dying-state countdown; expiry disables spider and drops three foods.
 * MoveSpider calls; KillSpider sets 500, decrements to 0. */
int far DeathCnt;
/* Spider feeding delay after consuming a target.
 * MoveSpider feeding calls; 50 normally, 11 when MeSMode >= 7, then down to 0. */
int far EatCnt;
/* Offset selecting corpse tile colour, also passed to DeadAntHere.
 * 0 black, 4 red; not the ordinary 0x80 ant colour bit. */
int far SCorpseBase;
/* Spider animation accumulator; reverse motion subtracts, drawing selects low phase bits.
 * 10-bit modulo 1024 in motion; idle=2; dying=0 then random 1..3. */
int far Scycle;
/* Spider update phase used to scan surrounding life once in four calls.
 * 0..1023, modulo 1024; scan when low two bits zero. */
int far Scycle2;
/* Counts completed feeding sequences between optional burp sounds.
 * 10 down to 1, reloads 10 on zero. */
int far SpidBurpCnt;
/* Escalation counter after a non-controlled spider is killed by surrounding ants.
 * Init 0; increment capped at 5; >=3 selects long-range hunt, >=5 laser. */
int far SpidRevenge;
