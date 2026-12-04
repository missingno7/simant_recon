/*
 * Defines per-window draw hooks and rectangle offsets. Window loading initializes them and
 * drawing, unlocking and resizing use their entries.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

#include "rect.h"
/* Per-window far draw callbacks, indexed by window ID high byte.
 * win_LoadAllWindows clears all 45 entries; win_SetWinDrawHook installs
 * a callback and win_DrawWindow invokes nonnull hooks around drawing.
 */
void (far * far win_drawHooks[45])(int phase);
/* Per-window saved object geometry, indexed by ID high byte.
 * win_LoadAllWindows seeds defaults/loads display resource geometry;
 * win_LoadWindow restores it or records resource geometry when left==0x8000.
 * Close/unlock/move paths retain geometry across resource discard/reload.
 */
struct Rect far win_offsets[45];
