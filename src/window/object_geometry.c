/*
 * Locates window records and objects and fixes up their pointers. It computes object rectangles,
 * automatic sizing and layout values.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 2505; complete original translation unit.
 * Windows: SIMTWO, from recorded function pairs in the Windows symbol inventory. Some pairs are
 * HIGH confidence, not confirmed.
 * Build profile: msc600ax; /AL /Os /Oe /Og /Gs /Zi.
 */

#include "events_ids.h"
#include "flags_ids.h"
#include "windows_ids.h"

extern void far Punt(char far *format, ...);
extern int far WinPrintf(char far *format, ...);
extern unsigned int far _fstrlen(char far *s);
extern int _fastcall win_IsWinLocked(int win);
extern void _fastcall win_LockWin(int win);
extern void _fastcall win_UnlockWin(int win);

#include "rect.h"

#include "pt.h"

#include "win.h"

extern struct Pt _fastcall win_StringSize(char far *text);
extern void far gr_BitMapSize(struct Pt far *size, int id);

extern int win_bypass_lock_format_checks;
extern int clip_window_z_order;
extern char far * far * near win_handles[];

/*
 * Returns the locked window resource pointer; unless checks are bypassed, an unlocked access is fatal. The recorded static call path contains no S/R draw or SaveRec write.
 */
char far * far win_locked_resource_ptr(int win)
{
    if (win_bypass_lock_format_checks == 0 && !win_IsWinLocked(win))
        Punt("\nWINDOW %x NOT LOCKED DURING CALL TO GETWINPTR!!", win);
    return *win_handles[win >> 8];
}

/*
 * Rebuilds each window object pointer from the packed variable-length object records in the loaded resource. The recorded static call path contains no S/R draw or SaveRec write.
 */
void _fastcall RepointObjects(int win)
{
    char far *w;
    int n;
    int i;
    char far *p;

    w = win_locked_resource_ptr(win);
    n = ((struct Win far *)w)->count;
    p = w + n * 4 + 0x2c;
    for (i = 0; i < n; i++) {
        ((struct Win far *)w)->objs[i] = p;
        p += *(int far *)(p + 0x22); /* Known Obj.record_bytes; earlier shared tag changes exact code or original declaration context is unresolved. */
    }
}

/*
 * Test the object types carrying inline text payloads; no caller is known.
 */
int _fastcall win_type_has_text_payload(int type)
{
    switch (type) {
    case 5:
    case 9:
    case 12:
    case 16:
    case 17:
    case 18:
        return 1;
    }
    return 0;
}

/*
 * Compute the variable object-record size in bytes from type and inline text length.
 */
int _fastcall win_object_record_size(char far *obj)
{
    int size;

    size = 0x28;
    switch (obj[0x21]) { /* Known Obj.type; earlier shared tag changes exact code or original declaration context is unresolved. */
    case 0:
    case 2:
    case 15:
    case 19:
    case 20:
    case 21:
    case 22:
        size = 0x29;
        break;
    case 4:
        size = 0x38;
        break;
    case 5:
    case 9:
    case 12:
        size = _fstrlen(obj + 0x2a) + 0x2d;
        break;
    case 6:
    case 7:
    case 8:
        size = 0x2a;
        break;
    case 13:
        size = 0x2c;
        break;
    case 16:
    case 17:
    case 18:
        size = _fstrlen(obj + 0x2e) + 0x31;
        break;
    }
    return size;
}

/*
 * Computes an object?s width and height from its kind: fixed rect, text metrics, or referenced bitmap dimensions. The recorded static call path contains no S/R draw or SaveRec write.
 */
struct Pt _fastcall win_AutoSize(char far *obj)
{
    static struct Pt size;

    switch (obj[0x21]) { /* Known Obj.type; earlier shared tag changes exact code or original declaration context is unresolved. */
    default:
        size.x = ((struct Rect far *)obj)->right - ((struct Rect far *)obj)->left;
        size.y = ((struct Rect far *)obj)->bottom - ((struct Rect far *)obj)->top;
        break;
    case 5:
    case 12:
        size = win_StringSize(obj + 0x28);
        size.x += 8;
        size.y += 8;
        break;
    case 6:
    case 13:
        gr_BitMapSize(&size, *(int far *)(obj + 0x28)); /* Known Obj.payload28 (bitmap id or linked object, according to type); earlier shared tag changes exact code or original declaration context is unresolved. */
        break;
    case 9:
        size = win_StringSize(obj + 0x28);
        break;
    case 16:
    case 18:
        size = win_StringSize(obj + 0x2c);
        break;
    case 17:
        size = win_StringSize(obj + 0x2c);
        size.x += 8;
        size.y += 8;
        break;
    }
    return size;
}

/*
 * Returns the window resource base after checking that its resource is locked. The recorded static call path contains no S/R draw or SaveRec write.
 */
char far * _fastcall win_WinRectAddr(int win)
{
    if (!win_IsWinLocked(win))
        Punt("\nWINDOW %x NOT LOCKED DURING CALL TO win_WinRectAddr!!", win);
    return win_locked_resource_ptr(win);
}

/*
 * Locks a window, copies an object?s current rectangle, and unlocks the resource. The recorded static call path contains no S/R draw or SaveRec write.
 */
void _fastcall win_GetObjRect(int obj, struct Rect far *rect)
{
    char far *w;

    win_LockWin(obj);
    w = win_locked_resource_ptr(obj);
    *rect = *(struct Rect far *)((struct Win far *)w)->objs[obj & OBJ_INDEX_MASK];
    win_UnlockWin(obj);
}

/*
 * Returns the selected object record pointer after validating window lock and object index. The recorded static call path contains no S/R draw or SaveRec write.
 */
char far * _fastcall win_ObjAddr(int obj)
{
    if (!win_IsWinLocked(obj))
        Punt("\nWINDOW %x NOT LOCKED DURING CALL TO win_ObjAddr!!", obj);
    if (((struct Win far *)win_locked_resource_ptr(obj))->count <= (unsigned char)obj)
        Punt("Attempt to get obj address outsize window");
    return ((struct Win far *)win_locked_resource_ptr(obj))->objs[obj & OBJ_INDEX_MASK];
}

/*
 * Resolves an object index relative to a window and returns that object record pointer. The recorded static call path contains no S/R draw or SaveRec write.
 */
char far * _fastcall win_WinObjAddr(int win, int obj)
{
    return win_ObjAddr((win & WIN_ID_MASK) + obj);
}

/*
 * Returns the window resource base; it prints a diagnostic if the resource is not locked. The recorded static call path contains no S/R draw or SaveRec write.
 */
char far * _fastcall win_WinAddr(int win)
{
    if (!win_IsWinLocked(win))
        WinPrintf("\nWINDOW %x NOT LOCKED DURING CALL TO win_WinAddr!!", win);
    return win_locked_resource_ptr(win);
}

/*
 * Return whether the window stacking list is nonempty.
 */
int far win_any_window_open(void)
{
    if (clip_window_z_order != (int)0x8000)
        return 1;
    return 0;
}

/*
 * Calculate a rectangle's integer center point.
 */
void _fastcall win_rect_center(struct Pt far *center, struct Rect far *rect)
{
    center->x = (rect->right + rect->left) / 2;
    center->y = (rect->top + rect->bottom) / 2;
}

extern void far kbd_read_key_code(void);
int _fastcall win_GetVal(int, int);
int _fastcall win_GetArg(int win, int idx);

/*
 * Evaluates one object rectangle coordinate from its layout mode, referenced value or window argument; unresolved references retain sentinel 8000h. The recorded static call path contains no S/R draw or SaveRec write.
 */
int _fastcall _win_CalcObjElement(int axis, int win, char far *obj)
{
    int v;
    int kind;

    switch (((int far *)(obj + 0x18))[axis]) { /* Known Obj.mode[axis]; earlier Obj tag changes exact code. */
    default:
        kbd_read_key_code();
        return 1;
    case 0:
        v = 0;
        break;
    case 1:
        kind = 0;
        goto get;
    case 2:
        kind = 1;
        goto get;
    case 3:
        kind = 2;
        goto get;
    case 4:
        kind = 3;
    get:
        v = win_GetVal(((int far *)(obj + 0x10))[axis], kind); /* Known Obj.operand[axis]; earlier Obj tag changes exact code. */
        break;
    case 5:
        v = win_GetArg(win, ((int far *)(obj + 0x10))[axis]); /* Known Obj.operand[axis]; earlier Obj tag changes exact code. */
        break;
    }
    if (v != (int)0x8000)
        return v + ((int far *)(obj + 8))[axis]; /* Known Obj x/y/width/height layout overlay; earlier shared tag changes exact code or original declaration context is unresolved. */
    return 0x8000;
}

extern int far win_numOfWindows;

/*
 * Reads the requested value field from a referenced object, returning sentinel 8000h for invalid window/object references. The recorded static call path contains no S/R draw or SaveRec write.
 */
int _fastcall win_GetVal(int obj, int kind)
{
    int win;
    int idx;
    char far *w;
    int far *r;

    win = obj & WIN_ID_MASK;
    if ((win >> 8) < win_numOfWindows || win >= 0x2800) {
        win_LockWin(win);
        w = win_locked_resource_ptr(win);
        if (((struct Win far *)w)->count > (idx = obj & OBJ_INDEX_MASK)) {
            r = (int far *)((struct Win far *)w)->objs[idx];
            win_UnlockWin(win);
            return r[kind];
        }
        win_UnlockWin(win);
    }
    return 0x8000;
}

/*
 * Returns the selected word from a window?s argument area; the extent of this argument array remains unknown. The recorded static call path contains no S/R draw or SaveRec write.
 */
int _fastcall win_GetArg(int win, int idx)
{
    /* Declaration layout is inferred: both temporaries carry real values; together
     * with the unnamed win_GetVal prototype they preserve later code in this TU.
     * The original local identities and declaration spelling are unknown. */
    int windowIndex;
    int result;

    windowIndex = win >> 8;
    if (win_numOfWindows <= windowIndex && win < 0x2800)
        return 0x8000;
    result = ((int far *)(win_locked_resource_ptr(win) + 0x10))[idx]; /* Window argument words at +10; their extent and common owning member remain unknown. */
    return result;
}

/*
 * Orders each rectangle?s left/right and top/bottom coordinates from low to high in place. The recorded static call path contains no S/R draw or SaveRec write.
 */
void _fastcall win_sort_rect_coords(struct Rect far *r)
{
    int t;

    t = r->left;
    if (t > r->right) {
        r->left = r->right;
        r->right = t;
    }
    t = r->top;
    if (t > r->bottom) {
        r->top = r->bottom;
        r->bottom = t;
    }
}

void _fastcall win_Recalc(int win);
void _fastcall win_set_frame_hit_rects(int flag, char far *w);
void _fastcall win_activate_pointer_regions(int win);
extern char far * far mem_Lock(char far * far *handle);
extern char far * far * far mem_Unlock(char far * far * handle);

/*
 * Resolves object layout expressions, applies auto-sizing, sorts object rectangles and copies the first object rectangle to the window bounds. The recorded static call path contains no S/R draw or SaveRec write.
 */
void _fastcall win_Recalc(int win)
{
    char far * far *handle;
    char far *w;
    int n;
    int i;
    int changed;
    int unresolved;
    char far *obj;
    struct Pt size;
    int far *p;
    int k;
    int v;
    struct Rect far *r;

    handle = (char far * far *)win_handles[win >> 8];
    w = mem_Lock(handle);
    n = ((struct Win far *)w)->count;
    for (i = 0; i < n; i++) {
        r = (struct Rect far *)((struct Win far *)w)->objs[i];
        r->left = r->right = r->top = r->bottom = 0x8000;
    }
    changed = 1;
    while (changed) {
        unresolved = 0;
        changed = 0;
        for (i = 0; i < n; i++) {
            obj = ((struct Win far *)w)->objs[i];
            if (obj[0x24] & OBJ_FLAG_AUTO_SIZE) { /* Known Obj.flags; earlier shared tag changes exact code or original declaration context is unresolved. */
                size = win_AutoSize(obj);
                ((int far *)obj)[6] = size.x;
                ((int far *)obj)[7] = size.y;
            }
            p = (int far *)obj;
            for (k = 0; k < 4; k++, p++) {
                v = _win_CalcObjElement(k, win, obj);
                if (*p != v) {
                    *p = v;
                    changed++;
                }
                if (v == (int)0x8000)
                    unresolved++;
            }
        }
    }
    for (i = 0; i < n; i++)
        win_sort_rect_coords((struct Rect far *)((struct Win far *)w)->objs[i]);
    *(struct Rect far *)w = *(struct Rect far *)((struct Win far *)w)->objs[0];
    mem_Unlock(handle);
}

extern void far input_set_bitmap_hit_rect(int x, int y, int id, int mode, int flag);

/*
 * Register or remove the window frame controls' bitmap-sized hit rectangles.
 */
void _fastcall win_set_frame_hit_rects(int flag, char far *w)
{
    int m;
    struct Pt size;
    struct Rect rect;

    rect = *(struct Rect far *)w;
    m = (*((struct Win far *)w)->objs)[0x28];
    rect.left += m;
    rect.right -= m;
    rect.top += m;
    rect.bottom -= m;
    if (((struct Win far *)w)->flags & 4) {
        input_set_bitmap_hit_rect(rect.left, rect.top, 0x64, EVENT_WINDOW_CLOSE, flag);
        gr_BitMapSize(&size, 0x64);
        rect.left += size.x;
    }
    if (((struct Win far *)w)->flags & 8) {
        gr_BitMapSize(&size, 0x70);
        input_set_bitmap_hit_rect(rect.right - size.x, rect.bottom - size.y, 0x70, EVENT_WINDOW_RESIZE, flag);
    }
    if (((struct Win far *)w)->flags & 0x100) {
        if (((struct Win far *)w)->flags & 0x80) {
            gr_BitMapSize(&size, 0x66);
            input_set_bitmap_hit_rect(rect.right -= size.x, rect.top, 0x66, EVENT_WINDOW_ZOOM, flag);
        } else {
            gr_BitMapSize(&size, 0x67);
            input_set_bitmap_hit_rect(rect.right -= size.x, rect.top, 0x67, EVENT_WINDOW_ZOOM, flag);
        }
    }
    if (((struct Win far *)w)->flags & 0x10)
        input_set_bitmap_hit_rect(rect.left, rect.top, 0x65, 0xf088, flag);
    if (((struct Win far *)w)->flags & 0x400) {
        gr_BitMapSize(&size, 0x69);
        input_set_bitmap_hit_rect(rect.right -= size.x, rect.top, 0x69, EVENT_WINDOW_LOWER, flag);
    }
}

extern void far input_register_object_rect(struct Rect far * obj, int objNum);
extern void far input_register_proximity_rect(struct Rect far * w, int id);
extern void far win_reset_proximity_object(void);

#include "obj.h"

/*
 * Registers selectable object hit rectangles and any proximity region for an open window, then resets proximity selection. The recorded static call path contains no S/R draw or SaveRec write.
 */
void _fastcall win_activate_pointer_regions(int win)
{
    struct Win far *w;
    char far *obj;
    int dirty;
    int n;
    int i;

    win &= WIN_ID_MASK;
    win_LockWin(win);
    w = (struct Win far *)win_locked_resource_ptr(win);
    n = w->count;
    dirty = 0;
    for (i = 0; i < n; i++) {
        obj = w->objs[i];
        if (*(unsigned char far *)&((struct Obj far *)obj)->flags & 2)
            input_register_object_rect(obj, win + i);
        if (*(unsigned char far *)&((struct Obj far *)obj)->flags & 0x10)
            dirty = 1;
    }
    win_set_frame_hit_rects(1, (char far *)w);
    if (dirty)
        input_register_proximity_rect((char far *)w, (win >> 8) - 0x500);
    win_reset_proximity_object();
    win_UnlockWin(win);
}

extern void far input_remove_object_rect(int objNum);
extern void far input_remove_proximity_rect(int id);

/*
 * Removes the window?s selectable and proximity hit regions from pointer dispatch. The recorded static call path contains no S/R draw or SaveRec write.
 */
void _fastcall win_deactivate_pointer_regions(int win)
{
    struct Win far *w;
    char far *obj;
    int dirty;
    int n;
    int i;

    win &= WIN_ID_MASK;
    win_LockWin(win);
    w = (struct Win far *)win_locked_resource_ptr(win);
    n = w->count;
    for (i = 0; i < n; i++) {
        obj = w->objs[i];
        if (*(unsigned char far *)&((struct Obj far *)obj)->flags & 2)
            input_remove_object_rect(win + i);
        if (*(unsigned char far *)&((struct Obj far *)obj)->flags & 0x10)
            dirty = 1;
    }
    win_set_frame_hit_rects(0, (char far *)w);
    if (dirty)
        input_remove_proximity_rect((win >> 8) - 0x500);
    win_UnlockWin(win);
}
