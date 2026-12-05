/*
 * Maintains surface, black nest and red nest ant lists. It compacts, searches, adds and removes
 * entries and handles drowning or hole exits.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 0EC1; complete original translation unit.
 * Windows: SIMONE, from recorded function pairs in the Windows symbol inventory.
 */

#include "ant_ids.h"
extern int far ListIndexA;
/* Parallel list slots: T==0 is removed; M is behaviour; S is mode-dependent.
 * X/Y are tile coordinates. Compaction copies all five arrays, leaving stale tails. */
extern unsigned char far AlistT[];
extern unsigned char far AlistX[];
extern unsigned char far AlistY[];
extern unsigned char far AlistM[];
extern unsigned char far AlistS[];
extern int far ListIndexB;
extern unsigned char far BlistT[];
extern unsigned char far BlistX[];
extern unsigned char far BlistY[];
extern unsigned char far BlistM[];
extern unsigned char far BlistS[];
extern int far ListIndexR;
extern unsigned char far RlistT[];
extern unsigned char far RlistX[];
extern unsigned char far RlistY[];
extern unsigned char far RlistM[];
extern unsigned char far RlistS[];
extern unsigned char far LifeA[128][64];
extern void far BlockMove(unsigned char far *src, unsigned char far *dst, long count);
extern signed char far Dy8[8];
extern signed char far Dx8[8];
extern int far IsValidA(int x, int y);
extern unsigned char far MapA[128][64];
extern unsigned char far LifeB[64][64];
extern unsigned char far LifeR[64][64];
extern int far IsYellowAnt(int value);

/* Pack live surface entries stably across all five parallel arrays and lower ListIndexA;
 * stale tail bytes and Life occupancy are left as they were. */
void far CompactListA(void)
{
    int i;
    int shift;
    int j;

    shift = 0;
    for (i = 0; i < ListIndexA; i++) {
        if (AlistT[i]) {
            if (shift) {
                j = shift + i;
                AlistT[j] = AlistT[i];
                AlistX[j] = AlistX[i];
                AlistY[j] = AlistY[i];
                AlistM[j] = AlistM[i];
                AlistS[j] = AlistS[i];
            }
        } else
            shift--;
    }
    ListIndexA += shift;
}

/* Pack live black-nest entries stably across all five parallel arrays and lower
 * ListIndexB; stale tail bytes and Life occupancy are left as they were. */
void far CompactListB(void)
{
    int i;
    int shift;
    int j;

    shift = 0;
    for (i = 0; i < ListIndexB; i++) {
        if (BlistT[i]) {
            if (shift) {
                j = shift + i;
                BlistT[j] = BlistT[i];
                BlistX[j] = BlistX[i];
                BlistY[j] = BlistY[i];
                BlistM[j] = BlistM[i];
                BlistS[j] = BlistS[i];
            }
        } else
            shift--;
    }
    ListIndexB += shift;
}

/* Pack live red-nest entries stably across all five parallel arrays and lower
 * ListIndexR; stale tail bytes and Life occupancy are left as they were. */
void far CompactListR(void)
{
    int i;
    int shift;
    int j;

    shift = 0;
    for (i = 0; i < ListIndexR; i++) {
        if (RlistT[i]) {
            if (shift) {
                j = shift + i;
                RlistT[j] = RlistT[i];
                RlistX[j] = RlistX[i];
                RlistY[j] = RlistY[i];
                RlistM[j] = RlistM[i];
                RlistS[j] = RlistS[i];
            }
        } else
            shift--;
    }
    ListIndexR += shift;
}

/* Clear the indexed surface Life tile, decrement the list length and shift all five
 * following byte arrays down. The caller must supply a valid active index. */
void far RemoveFromAList(int index)
{
    long count;
    int next;

    LifeA[AlistX[index]][AlistY[index]] = 0;
    if (ListIndexA > 0)
        ListIndexA--;
    count = ListIndexA - index;
    next = index + 1;
    BlockMove(&AlistX[next], &AlistX[index], count);
    BlockMove(&AlistY[next], &AlistY[index], count);
    BlockMove(&AlistM[next], &AlistM[index], count);
    BlockMove(&AlistT[next], &AlistT[index], count);
    BlockMove(&AlistS[next], &AlistS[index], count);
}

/* Search surface entries backwards for a live ant at tile coordinates; return the last
 * matching slot or -1. */
int far FindInAList(int x, int y)
{
    int i;

    i = ListIndexA;
    while (i > 0) {
        i--;
        if (AlistX[i] == x && AlistY[i] == y && AlistT[i] != 0)
            return i;
    }
    return -1;
}

/* Search black-nest entries backwards for matching coordinates and exact attribute,
 * including zero if requested; return a slot or -1. */
int far FindInBList(int x, int y, int t)
{
    int i;

    i = ListIndexB;
    while (i > 0) {
        i--;
        if (BlistX[i] == x && BlistY[i] == y && BlistT[i] == t)
            return i;
    }
    return -1;
}

/* Search red-nest entries backwards for matching coordinates and exact attribute,
 * including zero if requested; return a slot or -1. */
int far FindInRList(int x, int y, int t)
{
    int i;

    i = ListIndexR;
    while (i > 0) {
        i--;
        if (RlistX[i] == x && RlistY[i] == y && RlistT[i] == t)
            return i;
    }
    return -1;
}

/* Assign drowning mode to live black-nest-list adults on row y; exclude eggs and
 * queen/fight castes and do not alter Life yet. */
void far DrownBList(int y)
{
    int i;
    int caste;

    i = ListIndexB;
    while (i > 0) {
        i--;
        if (BlistY[i] != y)
            continue;
        if (BlistT[i] == 0)
            continue;
        caste = (BlistT[i] & ANT_CASTE_MASK) >> 3;
        if (caste <= ANT_CASTE_EGG || caste >= ANT_CASTE_QUEEN_HEAD)
            continue;
        BlistM[i] = ANT_MODE_DROWN;
    }
}

/* Assign drowning mode to live red-nest-list adults on row y; exclude eggs and
 * queen/fight castes and do not alter Life yet. */
void far DrownRList(int y)
{
    int i;
    int caste;

    i = ListIndexR;
    while (i > 0) {
        i--;
        if (RlistY[i] != y)
            continue;
        if (RlistT[i] == 0)
            continue;
        caste = (RlistT[i] & ANT_CASTE_MASK) >> 3;
        if (caste <= ANT_CASTE_EGG || caste >= ANT_CASTE_QUEEN_HEAD)
            continue;
        RlistM[i] = ANT_MODE_DROWN;
    }
}

/* Append beside a surface entrance using the first valid neighbour with terrain below
 * 0x50. Initialize mode-dependent S without setting Life; the capacity test follows the
 * slot write, and a still-full compacted list returns success without increasing its
 * length. */
int far ExitHole(int x, int y, int type, int mode, int stat)
{
    int i;
    int nx;
    int ny;

    for (i = 0; i < 8; i++) {
        nx = x + Dx8[i];
        if (IsValidA(nx, ny = y + Dy8[i]) == 1 && MapA[nx][ny] < 0x50)
            break;
    }
    if (i == 8)
        return 0;
    AlistX[ListIndexA] = nx;
    AlistY[ListIndexA] = ny;
    AlistT[ListIndexA] = type;
    AlistM[ListIndexA] = mode;
    if (mode == 6)
        AlistS[ListIndexA] = stat;
    else {
        AlistS[ListIndexA] = 0;
        if (mode != 3 && mode != 7) {
            if (type & ANT_COLONY_RED_BIT) {
                if (x > 0x40)
                    AlistS[ListIndexA] = 0x78;
            } else {
                if (x < 0x40)
                    AlistS[ListIndexA] = 0x78;
            }
        }
    }
    /* Slot 1000 is written before this capacity check; it is not saved by S09. */
    if (ListIndexA >= ANT_SURFACE_LIMIT) {
        CompactListA();
        if (ListIndexA >= ANT_SURFACE_LIMIT)
            return 1;
    }
    ListIndexA++;
    return 1;
}

/* Append coordinates, packed attribute, mode and S to the surface list and stamp Life,
 * unless the 1000-entry capacity is reached. */
void far AddAntToAList(int x, int y, int type, int mode, int stat)
{
    int n;

    if (ListIndexA >= ANT_SURFACE_LIMIT)
        return;
    n = ListIndexA;
    AlistX[n] = x;
    AlistY[n] = y;
    AlistM[n] = mode;
    AlistT[n] = type;
    AlistS[n] = stat;
    LifeA[x][y] = type;
    ListIndexA++;
}

/* Append coordinates, packed attribute, mode and S to the black nest list and stamp
 * Life, unless the 500-entry capacity is reached. */
void far AddAntToBList(int x, int y, int type, int mode, int stat)
{
    int n;

    if (ListIndexB >= ANT_NEST_LIMIT)
        return;
    n = ListIndexB;
    BlistX[n] = x;
    BlistY[n] = y;
    BlistM[n] = mode;
    BlistT[n] = type;
    BlistS[n] = stat;
    LifeB[x][y] = type;
    ListIndexB++;
}

/* Append coordinates, packed attribute, mode and S to the red nest list and stamp Life,
 * unless the 500-entry capacity is reached. */
void far AddAntToRList(int x, int y, int type, int mode, int stat)
{
    int n;

    if (ListIndexR >= ANT_NEST_LIMIT)
        return;
    n = ListIndexR;
    RlistX[n] = x;
    RlistY[n] = y;
    RlistM[n] = mode;
    RlistT[n] = type;
    RlistS[n] = stat;
    LifeR[x][y] = type;
    ListIndexR++;
}

/* Remove the last live surface ant of the requested colony using RemoveFromAList; the
 * DOS index test leaves a match at slot zero in place and reports failure. */
int far GetFromAlist(int colony)
{
    int i;
    int t;

    i = ListIndexA;
    while (i > 0) {
        i--;
        t = AlistT[i];
        if (t == 0)
            continue;
        if ((t >> 7) == colony)
            break;
    }
    /* DOS tests the index itself: a match at slot zero is not removed. */
    if (i) {
        RemoveFromAList(i);
        return 1;
    }
    return 0;
}

/* Rebuild the surface list from Life in x-major order, excluding player markers and
 * assigning forage mode/S=0. The count stops advancing at 996 while subsequent matches
 * overwrite that slot. */
void far BuildAntListA(void)
{
    int x;
    int y;
    int ant;

    ListIndexA = 0;
    for (x = 0; x < 128; x++) {
        for (y = 0; y < 64; y++) {
            ant = LifeA[x][y];
            if (ant && IsYellowAnt(ant) != 1) {
                AlistX[ListIndexA] = x;
                AlistY[ListIndexA] = y;
                AlistM[ListIndexA] = ANT_MODE_FORAGE;
                AlistT[ListIndexA] = ant;
                AlistS[ListIndexA] = 0;
                if (ListIndexA < ANT_SURFACE_REBUILD_LIMIT)
                    ListIndexA++;
            }
        }
    }
}

/* Reset only the black nest list length to zero; list storage and Life remain untouched. */
void far ClearListB(void)
{
    ListIndexB = 0;
}

/* Reset only the red nest list length to zero; list storage and Life remain untouched. */
void far ClearListR(void)
{
    ListIndexR = 0;
}
