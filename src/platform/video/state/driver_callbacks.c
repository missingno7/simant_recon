/*
 * Defines the near display-dispatch table and separate far bitmap-buffer callback cells.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: original segment and resident/overlay assignment are unknown. Source-owned storage;
 * original placement, owning file and completeness are unproven. Some storage addresses remain
 * unregistered.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

void (far * near driver_callback_table[25])();


void (far * far gfx_scratch_to_buffer_hook)();
void (far * far gfx_mask_to_buffer_hook)();
void (far * far gfx_buffer_intersection_hook)();
void (far * far gfx_copy_to_buffer_hook)(char far *, char far *, int, int);
