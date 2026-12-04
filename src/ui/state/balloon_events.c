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

/* Latest visible queen event offered by QueenBalloons, in map tiles.
 * DrawCurBalloons adopts it when QueenBalloonCnt is zero and both
 * coordinates are nonnegative; DoAntSim resets the pending point to (-1,-1)
 * when silly sounds equals 1.
 */
Pnt far LastQueenPnt;
/* Adopted queen balloon anchor in map tile coordinates, copied from
 * LastQueenPnt by DrawCurBalloons. QueenBalloons compares it with
 * new events to retain the current anchor while that event recurs.
 */
Pnt far CurQueenPnt;
/* Latest visible rest event offered by RestBalloons, in map tiles.
 * DrawCurBalloons adopts it when RestBalloonCnt is zero and both
 * coordinates are nonnegative; DoAntSim resets the pending point to (-1,-1)
 * when silly sounds equals 1.
 */
Pnt far LastRestPnt;
/* Adopted rest balloon anchor in map tile coordinates, copied from
 * LastRestPnt by DrawCurBalloons. RestBalloons compares it with
 * new events to retain the current anchor while that event recurs.
 */
Pnt far CurRestPnt;
/* Latest visible egg event offered by EggBalloons, in map tiles.
 * DrawCurBalloons adopts it when EggBalloonCnt is zero and both
 * coordinates are nonnegative; DoAntSim resets the pending point to (-1,-1)
 * when silly sounds equals 1.
 */
struct Pnt far LastEggPnt;
/* Adopted egg balloon anchor in map tile coordinates, copied from
 * LastEggPnt by DrawCurBalloons. EggBalloons compares it with
 * new events to retain the current anchor while that event recurs.
 */
struct Pnt far CurEggPnt;
/* Latest visible fight event offered by FightBalloons, in map tiles.
 * DrawCurBalloons adopts it when FightBalloonCnt is zero and both
 * coordinates are nonnegative; DoAntSim resets the pending point to (-1,-1)
 * when silly sounds equals 1.
 */
struct Pnt far LastFightPnt;
/* Adopted fight balloon anchor in map tile coordinates, copied from
 * LastFightPnt by DrawCurBalloons. FightBalloons compares it with
 * new events to retain the current anchor while that event recurs.
 */
struct Pnt far CurFightPnt;
/* Map plane accompanying LastEggPnt, stored by EggBalloons.
 * DrawCurBalloons copies it to CurEggPlane when adopting an event;
 * validity comes from the pending point, not a separate plane sentinel.
 */
int far LastEggPlane;
/* Map plane of CurEggPnt, copied from LastEggPlane by
 * DrawCurBalloons and passed to AddMsgBalloon for visibility/drawing.
 */
int far CurEggPlane;
/* Map plane accompanying LastFightPnt, stored by FightBalloons.
 * DrawCurBalloons copies it to CurFightPlane when adopting an event;
 * validity comes from the pending point, not a separate plane sentinel.
 */
int far LastFightPlane;
/* Map plane of CurFightPnt, copied from LastFightPlane by
 * DrawCurBalloons and passed to AddMsgBalloon for visibility/drawing.
 */
int far CurFightPlane;
/* Map plane accompanying LastQueenPnt, stored by QueenBalloons.
 * DrawCurBalloons copies it to CurQueenPlane when adopting an event;
 * validity comes from the pending point, not a separate plane sentinel.
 */
int far LastQueenPlane;
/* Map plane of CurQueenPnt, copied from LastQueenPlane by
 * DrawCurBalloons and passed to AddMsgBalloon for visibility/drawing.
 */
int far CurQueenPlane;
/* Map plane accompanying LastRestPnt, stored by RestBalloons.
 * DrawCurBalloons copies it to CurRestPlane when adopting an event;
 * validity comes from the pending point, not a separate plane sentinel.
 */
int far LastRestPlane;
/* Map plane of CurRestPnt, copied from LastRestPlane by
 * DrawCurBalloons and passed to AddMsgBalloon for visibility/drawing.
 */
int far CurRestPlane;
/* Per-step egg balloon occurrence latch/count. DoAntSim resets it
 * when silly sounds equals 1; EggBalloons increments for an event at the
 * current anchor, otherwise
 * offers LastEggPnt. DrawCurBalloons can set it to 1 on adoption
 * and queues text while positive; it is not a displayed-balloon total.
 */
int far EggBalloonCnt;
/* Per-step fight balloon occurrence latch/count. DoAntSim resets it
 * when silly sounds equals 1; FightBalloons increments for an event at the
 * current anchor, otherwise
 * offers LastFightPnt. DrawCurBalloons can set it to 1 on adoption
 * and queues text while positive; it is not a displayed-balloon total.
 */
int far FightBalloonCnt;
/* Per-step queen balloon occurrence latch/count. DoAntSim resets it
 * when silly sounds equals 1; QueenBalloons increments for an event at the
 * current anchor, otherwise
 * offers LastQueenPnt. DrawCurBalloons can set it to 1 on adoption
 * and queues text while positive; it is not a displayed-balloon total.
 */
int far QueenBalloonCnt;
/* Per-step rest balloon occurrence latch/count. DoAntSim resets it
 * when silly sounds equals 1; RestBalloons increments for an event at the
 * current anchor, otherwise
 * offers LastRestPnt. DrawCurBalloons can set it to 1 on adoption
 * and queues text while positive; it is not a displayed-balloon total.
 */
int far RestBalloonCnt;
/* Current zero-based BFightMsgs string index. DrawCurBalloons
 * preincrements it when choosing new text and wraps to zero on the
 * list's null pointer terminator; no startup initializer is established.
 */
int far BFightBalloonIndex;
/* Current zero-based RFightMsgs string index. DrawCurBalloons
 * preincrements it when choosing new text and wraps to zero on the
 * list's null pointer terminator; no startup initializer is established.
 */
int far RFightBalloonIndex;
/* Current zero-based RestMsgs string index. DrawCurBalloons
 * preincrements it when choosing new text and wraps to zero on the
 * list's null pointer terminator; no startup initializer is established.
 */
int far RestBalloonIndex;
/* Current zero-based QueenMsgs string index. DrawCurBalloons
 * preincrements it when choosing new text and wraps to zero on the
 * list's null pointer terminator; no startup initializer is established.
 */
int far QueenBalloonIndex;
/* Egg message-list index, advanced until a null entry and then reset to zero. */
int far egg_message_index;
/* 0/1 spider balloon choice set by DrawSpider after a deadline/RNG
 * check. A changed SMode clears it and delays the next selection; when
 * set and the mode is stable (<=4), the selected string is queued.
 */
int far WantSpiderBalloon;
/* Spider mode last observed by DrawSpider for speech scheduling. A
 * difference from SMode resets SpidBalloonTicks and WantSpiderBalloon;
 * this is presentation history, not the simulation mode owner.
 */
int far LastSMode;
/* 0/1 draw-time bfight balloon choice retained between deadline checks.
 * DrawCurBalloons sets it from its RNG decision and, when nonzero,
 * queues the selected string through AddMsgBalloon, including while paused.
 */
int far WantBFightBalloon;
/* 0/1 draw-time egg balloon choice retained between deadline checks.
 * DrawCurBalloons sets it from its RNG decision and, when nonzero,
 * queues the selected string through AddMsgBalloon, including while paused.
 */
int far WantEggBalloon;
/* 0/1 draw-time queen balloon choice retained between deadline checks.
 * DrawCurBalloons sets it from its RNG decision and, when nonzero,
 * queues the selected string through AddMsgBalloon, including while paused.
 */
int far WantQueenBalloon;
/* 0/1 draw-time rfight balloon choice retained between deadline checks.
 * DrawCurBalloons sets it from its RNG decision and, when nonzero,
 * queues the selected string through AddMsgBalloon, including while paused.
 */
int far WantRFightBalloon;
/* 0/1 draw-time rest balloon choice retained between deadline checks.
 * DrawCurBalloons sets it from its RNG decision and, when nonzero,
 * queues the selected string through AddMsgBalloon, including while paused.
 */
int far WantRestBalloon;
/*
 * Number of queued current message balloons, capped at six.
 */
int far message_balloon_count;
