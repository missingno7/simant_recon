/*
 * Contains BlockMove, a debug byte swap dump and barrier level setters. These unrelated small
 * helpers remain together because they share one original code module.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 0244; complete original translation unit.
 * Windows: SIMTWO, from recorded function pairs in the Windows symbol inventory.
 * Build profile: msc600ax; /AL /Os /Oe /Zi.
 */

extern void far * far _fmemcpy(void far *dest, void far *src, unsigned n);

/*
 * Copies n bytes from the far source to the far destination; this is a memory helper and does not change game state. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far BlockMove(void far *src, void far *dst, unsigned n)
{
    _fmemcpy(dst, src, n);
}

extern long far RallocSize(char far * far * h);
extern int far WinPrintf(char far *format, ...);

/*
 * Byte-swaps every 16-bit word in the movable block in place, converting the loaded resource?s word order; it writes resource bytes only. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far FlipHandleWords(unsigned far * far *h)
{
    unsigned far *p;
    int n;
    int i;
    unsigned w;

    n = RallocSize(h) / 2L;
    p = *h;
    for (i = 0; i < n; i++, p++) {
        w = *p;
        WinPrintf("\ni=%d, j=%x", i, w);
        *p = (w >> 8) | (w << 8);
        WinPrintf("  = %x", *p);
    }
}

extern int far Barrier;

/*
 * Selects the outside-yard terrain barrier value 50h used by terrain traversal; it writes Barrier and does not draw or consume RNG. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far OverlayOutsideTiles(void)
{
    Barrier = 0x50;
}

/*
 * Selects the inside/house terrain barrier value 90h used by terrain traversal; it writes Barrier and does not draw or consume RNG. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far OverlayInsideTiles(void)
{
    Barrier = 0x90;
}
