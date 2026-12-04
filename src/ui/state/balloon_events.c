/*
 * Pending and current message-balloon locations, plane selectors, counts and message indices used by edit_view.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * egg_message_index: DOS DrawCurBalloons preincrements this index, wraps to zero on the
 *   EggMsgs null pointer sentinel and selects the egg balloon string.
 */

struct Pnt { int x; int y; };
typedef struct { int x; int y; } Pnt;

Pnt far LastQueenPnt;
Pnt far CurQueenPnt;
Pnt far LastRestPnt;
Pnt far CurRestPnt;
struct Pnt far LastEggPnt;
struct Pnt far CurEggPnt;
struct Pnt far LastFightPnt;
struct Pnt far CurFightPnt;
int far LastEggPlane;
int far CurEggPlane;
int far LastFightPlane;
int far CurFightPlane;
int far LastQueenPlane;
int far CurQueenPlane;
int far LastRestPlane;
int far CurRestPlane;
int far EggBalloonCnt;
int far FightBalloonCnt;
int far QueenBalloonCnt;
int far RestBalloonCnt;
int far BFightBalloonIndex;
int far RFightBalloonIndex;
int far RestBalloonIndex;
int far QueenBalloonIndex;
/* Egg message-list index, advanced until a null entry and then reset to zero. */
int far egg_message_index;
int far WantSpiderBalloon;
int far LastSMode;
int far WantBFightBalloon;
int far WantEggBalloon;
int far WantQueenBalloon;
int far WantRFightBalloon;
int far WantRestBalloon;
/*
 * Number of queued current message balloons, capped at six.
 */
int far message_balloon_count;
