/*
 * Defines the house floor direction and current ant task index words. The terrain builder and
 * several ant simulation routines use them independently.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

/* Four-way FoodFall walk heading: 0 up, 1 right, 2 down, 3 left;
 * indexes food_walk_dx/dy, not Dx8/Dy8. Floor construction initializes it; saved. */
int far DROPdir;
/* Shared active ant-list cursor, not a terrain task. DoAntSimA/B/R
 * initialize it for per-ant calls; ant-model owns the complete list protocol. */
int far Tindex;
