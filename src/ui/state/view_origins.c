/*
 * Defines active and remembered map origins and the previous non-yard map plane.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 *
 * Consumers use signed 16-bit x/y pairs; SaveRec stores four bytes at each
 * registered base. Original COMMON order, padding and values remain unproven.
 */

#include "point.h"
typedef struct Point Point;

/* Active editor top-left map tile coordinate (x,y), saved. Plane
 * changes restore a remembered origin; scrolling/centering clamp and
 * update it. Rendering and input conversion subtract/add this origin.
 */
Point far MapPnt;
/* Saved editor top-left tile coordinate for the surface plane.
 * SetMapPlane restores it to MapPnt; completed scroll steps save the
 * new MapPnt here. RandWorld/RandYard initialize the remembered positions.
 */
Point far AMapPnt;
/* Saved editor top-left tile coordinate for the black nest plane.
 * SetMapPlane restores it to MapPnt; completed scroll steps save the
 * new MapPnt here. RandWorld/RandYard initialize the remembered positions.
 */
Point far BMapPnt;
/* Saved editor top-left tile coordinate for the red nest plane.
 * SetMapPlane restores it to MapPnt; completed scroll steps save the
 * new MapPnt here. RandWorld/RandYard initialize the remembered positions.
 */
Point far RMapPnt;
/* Selected yard patch (x=0..11,y=0..15 for YardArea mouse input), saved.
 * RandYard starts it at (11,8); yard and transfer commands change it.
 * XferPatch compares it with CurYardPnt before changing the active patch.
 */
Point far YMapPnt;


int far OldMapPlane;
