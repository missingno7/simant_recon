/*
 * Defines the active clipping-list pointer and head handle of saved clipping states.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 55B3 and 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

#include "rect.h"
/*
 * Offset of the active clip rectangle list; its far segment follows.
 */
struct Rect far * near clip_active_list_offset;

typedef char far * far *Handle;

/*
 * Head handle of the linked stack of saved clipping states.
 */
Handle far clip_saved_state_stack;
