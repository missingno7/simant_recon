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


/* gfx_select_driver_resources assigns the mono, Tandy or planar
 * scratch-to-buffer routine and editor composition calls the selected
 * function. DOS: root:0250:18E7 DrawSpider, root:0250:4C34 DrawBalloons,
 * root:205F:0004 gfx_select_driver_resources.
 */
void (far * far gfx_scratch_to_buffer_hook)();
/* driver_select installs mono, Tandy or planar mask-to-buffer routines;
 * animation and editor code invoke it with bitmap pixels and a target buffer.
 * DOS: root:0250:4C34 DrawBalloons, root:1CE2:05FB GPutPacked, root:205F:0004
 * gfx_select_driver_resources.
 */
void (far * far gfx_mask_to_buffer_hook)();
/* driver_select assigns mono, Tandy or planar buffer_intersection routines;
 * animation and spider compositing pass source and clipping rectangles. DOS:
 * root:0250:4C34 DrawBalloons, root:205F:0004 gfx_select_driver_resources,
 * root:2662:0262 anim_compose_object_range.
 */
void (far * far gfx_buffer_intersection_hook)();
/* driver_select installs mono, Tandy or planar copy-to-buffer; animation
 * invokes it with bitmap pixels and composition storage. DOS: root:205F:0004
 * gfx_select_driver_resources, root:2662:0CA2 hanim_RenderAnimSet,
 * root:2662:1120 anim_bitmap_to_buffer.
 */
void (far * far gfx_copy_to_buffer_hook)(char far *, char far *, int, int);
