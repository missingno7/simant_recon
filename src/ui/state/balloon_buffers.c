/*
 * Defines six message balloon buffers and their positions and attributes. AddMsgBalloon fills
 * these tables for later rendering.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

#include "point.h"
typedef struct Point Pnt;
/* Up to six borrowed string pointers queued by AddMsgBalloon and read
 * by DrawBalloons. message_balloon_count bounds the live entries;
 * DrawBalloons stops at a null string and renders at most one visible entry.
 */
char far * far CurBalloonMsgs[6];
/* Per-queued-balloon world pixel anchor (x,y), written by AddMsgBalloon:
 * spider coordinates pass through, other styles use tile size*x/y+8.
 * DrawBalloons divides by tile size for its visibility check; six slots.
 */
Pnt far CurBalloonPnts[6];
int far CurBalloonFlags[6];
/* Six queued map-plane selectors, parallel to CurBalloonPnts/Msgs.
 * AddMsgBalloon stores the admitted plane; DrawBalloons checks it again
 * through BalloonIsVisible before rendering.
 */
int far CurBalloonPlane[6];
