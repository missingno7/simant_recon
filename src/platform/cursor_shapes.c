/*
 * Loads mouse cursor pictures and masks from the resource database. It installs or changes the
 * selected cursor shape.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 1B28; complete original translation unit.
 * Windows: unknown; no confirmed function pair identifies a symbol group.
 * Build profile: msc600ax; /AL /Os /Oe /Og /Gs.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * res_cache_maintenance_noop: root:1B28:0068 is one RETF, called without arguments by
 *   db_SetDataBase/db_LoadObject/db_SaveObject paths; no cache writes.
 * ui_pre_event_hook_noop: root:1B28:0069 is one RETF; win_translate_pending_event invokes it
 *   before sound servicing and event dequeue.
 * mouse_load_alternate_cursor: root:1B28:01CB loads object kinds 8 and 7 (cursor image/mask),
 *   unhooks both, returns 0 if either handle is null.
 */

typedef char far * far *Handle;

Handle g_3D02 = 0;
Handle g_3D06 = 0;
int g_3D0A = -1;
int g_3D0C = 0;
int g_3D0E = 0;
/*
 * Custom cursor image handle loaded from resource kind eight.
 */
Handle cursor_custom_image_handle = 0;
/*
 * Custom cursor mask handle loaded from resource kind seven.
 */
Handle cursor_custom_mask_handle = 0;
/*
 * Second custom cursor image handle loaded from resource kind eight.
 */
Handle cursor_alternate_image_handle = 0;
/*
 * Mask paired with the second custom cursor image handle.
 */
Handle cursor_alternate_mask_handle = 0;

/*
 * Six resource-kind-seven cursor mask handles.
 */
Handle near cursor_mask_handles[6];
/*
 * Six resource-kind-eight cursor image handles.
 */
Handle near cursor_image_handles[6];

extern char far * far db_LoadObject(int object, int kind);
extern void far db_UnhookObject(int object, int kind);

/*
 * Load and unhook six built-in cursor image/mask pairs once.
 */
void far mouse_load_builtin_cursor_pairs(void)
{
    int i;

    if (g_3D0C == 0) {
        for (i = 0; i < 6; i++) {
            cursor_image_handles[i] = db_LoadObject(i, 8);
            cursor_mask_handles[i] = db_LoadObject(i, 7);
            db_UnhookObject(i, 8);
            db_UnhookObject(i, 7);
        }
        g_3D0C = 1;
    }
}

/*
 * Returns without running resource-cache maintenance; the DOS maintenance hook is empty. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far res_cache_maintenance_noop(void)
{
}

/*
 * Returns without preprocessing UI events; this DOS hook has an empty body. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far ui_pre_event_hook_noop(void)
{
}

extern int far gfx_driver_initialized;
/*
 * Most recent requested cursor shape other than shape one.
 */
int near cursor_nonwait_shape;
extern void far mouse_set_cursor_bitmaps(char far *image, char far *mask);
extern void far mouse_show_cursor(void);

/*
 * Select a cursor pair and show it; -1 reuses the current pair.
 */
int far mouse_select_cursor_shape(int shape)
{
    Handle mask;
    Handle image;

    if (g_3D0E != 0 || gfx_driver_initialized == 0)
        return 0;
    g_3D0E = 1;
    if (g_3D0A != shape) {
        if (shape != 1)
            cursor_nonwait_shape = shape;
        if (shape != -1) {
            mask = cursor_mask_handles[shape];
            image = cursor_image_handles[shape];
            if (image == 0 || mask == 0) {
                g_3D0E = 0;
                return 0;
            }
            g_3D0A = shape;
            g_3D02 = image;
            g_3D06 = mask;
        }
        mouse_set_cursor_bitmaps(*g_3D02, *g_3D06);
        mouse_show_cursor();
    }
    g_3D0E = 0;
    return 1;
}

extern void far RallocFree(Handle h);

/*
 * Loads the built-in cursor image and mask resources and stores their handles for the pointer renderer. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far mouse_load_cursor_resources(int object)
{
    Handle image;
    Handle mask;

    image = db_LoadObject(object, 8);
    mask = db_LoadObject(object, 7);
    if (image == 0 || mask == 0)
        return 0;
    db_UnhookObject(object, 8);
    db_UnhookObject(object, 7);
    if (cursor_custom_image_handle != 0) {
        RallocFree(cursor_custom_image_handle);
        RallocFree(cursor_custom_mask_handle);
    }
    cursor_custom_image_handle = image;
    cursor_custom_mask_handle = mask;
    return 1;
}

/*
 * Loads the alternate cursor image and mask resources and stores their handles for the pointer renderer. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far mouse_load_alternate_cursor(int object)
{
    Handle image;
    Handle mask;

    image = db_LoadObject(object, 8);
    mask = db_LoadObject(object, 7);
    db_UnhookObject(object, 8);
    db_UnhookObject(object, 7);
    if (image == 0 || mask == 0)
        return 0;
    if (cursor_alternate_image_handle != 0) {
        RallocFree(cursor_alternate_image_handle);
        RallocFree(cursor_alternate_mask_handle);
    }
    cursor_alternate_image_handle = image;
    cursor_alternate_mask_handle = mask;
    return 1;
}
