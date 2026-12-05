#include "yard_ids.h"
/*
 * Selects colony strategy, caste production and ant activity modes. It recruits ants and chooses
 * movement directions for foraging, defence, alarms and nest return.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 1383; complete original translation unit.
 * Windows: SIMTWO, from recorded function pairs in the Windows symbol inventory. Some pairs are
 * HIGH confidence, not confirmed.
 */

#include "audio_ids.h"

extern int far ChaseSpid;
extern int far MePlane;
extern int far SRand1(unsigned range);
extern int far MeLocX;
extern int far FuzLocX;
extern int far MeLocY;
extern int far FuzLocY;
extern int far SpidOn;
extern long far GetDis(int x1, int y1, int x2, int y2);
extern int far SpidX;
extern int far SpidY;
extern int far StrategicModeB;
extern int far StrategicModeR;
extern int far HealthB;
extern int far BpopT;
extern int far RedQueens;
extern int far TilesDugB;
extern int far CastePopB[6];
extern int far IdealCaste[4];
extern int far CasteTabB[4];
extern int far MakeMe;
extern int far ModePopB[6];
extern unsigned int far modeLevels[3];
extern int far ModeTabB[3];
extern int far ModeMe;
extern int far FlyAwayR;
extern int far CastePopR[6];
extern int far JustToBeMean;
extern int far HealthR;
extern int far BlkQueens;
extern int far TilesDugR;
extern int far RpopT;
extern int far SRand32(void);
extern int far SRand128(void);
extern void far myBeginSong(int id, int arg);
extern void far * far * far AdviceStrs;
extern void far EditMessage(char far *, long, int);
extern unsigned char far AlistT[];
extern unsigned char far AlistM[];
extern unsigned char far AlistS[];
extern unsigned char far AlistX[];
extern unsigned char far AlistY[];
extern unsigned char far MapA[128][64];
extern unsigned char far BlistT[];
extern unsigned char far BlistM[];
extern unsigned char far BlistS[];
extern int far ListIndexA;
extern int far ListIndexB;
extern int far TemBModePop[20];
extern int far ListIndexR;
extern unsigned char far RlistT[];
extern unsigned char far RlistM[];
extern int far ModeAuto;
extern int far SRand8(void);
extern signed char far ModeTabWB[][8];
extern signed char far ModeTabSB[][8];
extern signed char far CasteModeTabB[];
extern unsigned char far PherMapRT[64][32];
extern unsigned char far PherMapBT[64][32];
extern signed char far Dx8[8];
extern signed char far Dy8[8];
extern signed char far TurnTab[][8];
extern unsigned char far PherMapRN[64][32];
extern unsigned char far PherMapBN[64][32];
extern int far SRand2(void);
extern int far GetDir(int x1, int y1, int x2, int y2);
extern int far LastNewHoleR[2];
extern int far SRand4(void);
extern int far LastNewHoleB[2];
extern unsigned char far PherMapA[64][32];
extern int far RedPlane;
extern int far RedLocY;
extern int far RedLocX;
extern int far ModePopR[6];

int far GstrB(void);
void far SetCasteProd(void);
void far SetModeProd(void);
int far GstrR(void);
void far StartAttack(void);
int far GetNewModeB(int caste);
int far GetNewModeR(int caste);
int far GetNestDir(int x, int y, int dir, int type);
int far Bounce(int x, int y);

/* Refresh target/strategy/production state before ant dispatch. A surface player takes
 * two S(5) fuzz draws, even though FuzLocX is then overwritten with exact MeLocX; nearby
 * spider sets ChaseSpid. Red strategy may draw further S and start attack feedback. */
void far GetStrategy(void)
{
    int dis;

    ChaseSpid = 0;
    if (MePlane == 1) {
        FuzLocX = SRand1(5) + MeLocX - 2;
        FuzLocY = SRand1(5) + MeLocY - 2;
        if (FuzLocX < 0)
            FuzLocX = 0;
        if (FuzLocX > 127)
            FuzLocX = 127;
        if (FuzLocY < 0)
            FuzLocY = 0;
        if (FuzLocY > 63)
            FuzLocY = 63;
        if (SpidOn) {
            dis = (int)GetDis(SpidX >> 4, SpidY >> 4, MeLocX, MeLocY);
            if (dis < 100)
                ChaseSpid = 1;
        }
    }
    FuzLocX = MeLocX;
    StrategicModeB = GstrB();
    StrategicModeR = GstrR();
    SetCasteProd();
    SetModeProd();
}

/* Choose black strategy by ordered health, nest-size and population-advantage tests;
 * return the first applicable strategy without RNG or state writes. */
int far GstrB(void)
{
    if (HealthB < 10 && (BpopT >> 1) > RpopT && RpopT > 0 && RedQueens > 0)
        return STRATEGY_ATTACK;
    if (HealthB < 30)
        return STRATEGY_HEALTH_BELOW_30;
    if (HealthB < 50)
        return STRATEGY_HEALTH_BELOW_50;
    if (TilesDugB < BpopT)
        return STRATEGY_NEST_BELOW_POP;
    if (TilesDugB < BpopT * 2)
        return STRATEGY_NEST_BELOW_DOUBLE_POP;
    if (BpopT > 100 && RpopT > 0 && RedQueens > 0 && BpopT / 3 > RpopT)
        return STRATEGY_ATTACK;
    return STRATEGY_DEFAULT;
}

/* Set MakeMe to the caste with the largest deficit between current adult percentages and
 * IdealCaste percentages, using integer truncation and first strict deficit; defaults to
 * CasteTabB[0]. */
void far SetCasteProd(void)
{
    int i;
    int diff;
    int pct[5];
    int want[5];

    {
        int total;
        int ideal;

        total = 0;
        ideal = 0;
        for (i = 0; i < 4; i++) {
            total += CastePopB[i + 1];
            ideal += IdealCaste[i];
        }
        for (i = 0; i < 4; i++) {
            if (total <= 0)
                pct[i] = 0;
            else
                pct[i] = 100L * CastePopB[i + 1] / total;
            if (ideal <= 0)
                want[i] = 0;
            else
                want[i] = 100L * IdealCaste[i] / ideal;
        }
    }
    {
        int best;
        int chosen;

        best = 0;
        chosen = best;
        for (i = 0; i < 4; i++) {
            diff = pct[i] - want[i];
            if (diff < best) {
                best = diff;
                chosen = i;
            }
        }
        MakeMe = CasteTabB[chosen];
    }
}

/* Set ModeMe from the greatest positive deficit between modeLevels-scaled population
 * targets and current activity totals; normalize by 65535 and default to ModeTabB[0]. */
void far SetModeProd(void)
{
    int scaled[6];
    int diff[6];
    int total;
    int i;
    int best;
    int max;

    total = 0;
    for (i = 0; i < 3; i++)
        total += ModePopB[i];
    for (i = 0; i < 3; i++)
        scaled[i] = (unsigned long)modeLevels[i] * (long)total / 65535UL;
    for (i = 0; i < 3; i++)
        diff[i] = scaled[i] - ModePopB[i];
    max = 0;
    best = 0;
    for (i = 0; i < 3; i++) {
        if (diff[i] > max) {
            max = diff[i];
            best = i;
        }
    }
    ModeMe = ModeTabB[best];
}

/* Choose red strategy, arm reproductive flight above 20 reproductive adults and count
 * down forced aggression. Only the final opportunistic branch takes S(32), then
 * conditional S(128); starting an attack adds S(100), song and advice effects. */
int far GstrR(void)
{
    if (FlyAwayR == 0 && CastePopR[3] + CastePopR[4] > 20)
        FlyAwayR = 200;
    if (JustToBeMean) {
        JustToBeMean--;
        return STRATEGY_ATTACK;
    }
    if (HealthR < 10 && (RpopT >> 1) > BpopT && BpopT > 0 && BlkQueens > 0) {
        StartAttack();
        return STRATEGY_ATTACK;
    }
    if (HealthR < 30)
        return STRATEGY_HEALTH_BELOW_30;
    if (HealthR < 50)
        return STRATEGY_HEALTH_BELOW_50;
    if (TilesDugR < RpopT)
        return STRATEGY_NEST_BELOW_POP;
    if (TilesDugR < RpopT * 2)
        return STRATEGY_NEST_BELOW_DOUBLE_POP;
    if (RpopT > 100 && BpopT > 0 && BlkQueens > 0 && RpopT / 3 > BpopT) {
        StartAttack();
        return STRATEGY_ATTACK;
    }
    if (SRand32() == 0 && RpopT > 20 && RpopT > BpopT && SRand128() == 0) {
        StartAttack();
        return STRATEGY_ATTACK;
    }
    return STRATEGY_DEFAULT;
}

/* Set forced red aggression to S(100)+30 and request the attack song and a 120-tick
 * advice message; exactly one direct S draw. */
void far StartAttack(void)
{
    JustToBeMean = SRand1(100) + 30;
    myBeginSong(SONG_START_ATTACK, 0x3f);
    EditMessage(AdviceStrs[5], 120L, 0);
}

/* Convert supported surface castes to the requested mode, discarding carried loads and
 * resetting S; food carriers may stamp surface food without adjusting FoodA. Surface
 * recruitment packs player coordinates into S. No RNG is drawn here. */
void far ForceModeA(int index, int caste, int mode)
{
    switch (caste) {
    case 1:
        AlistT[index] += 8;
        AlistM[index] = mode;
        AlistS[index] = 0;
        break;
    case 3:
    case 7:
        AlistT[index] -= 8;
        if (MapA[AlistX[index]][AlistY[index]] < 0x48)
            MapA[AlistX[index]][AlistY[index]] = 0x48;
    case 2:
    case 6:
        AlistM[index] = mode;
        AlistS[index] = 0;
        break;
    case 5:
    case 9:
        AlistT[index] -= 0x18;
        AlistM[index] = mode;
        AlistS[index] = 0;
        break;
    }
    if (mode == 6 && MePlane == 1)
        AlistS[index] = ((MeLocY & 0x3c) << 2) | (MeLocX >> 3);
}

/* Convert supported black-list castes to the requested mode, discarding carried loads
 * and resetting S; surface recruitment packs player coordinates into S even for this
 * nest list. Does not refresh Life or draw RNG. */
void far ForceModeB(int index, int caste, int mode)
{
    switch (caste) {
    case 1:
        BlistT[index] += 8;
        BlistM[index] = mode;
        BlistS[index] = 0;
        break;
    case 3:
    case 7:
        BlistT[index] -= 8;
    case 2:
    case 6:
        BlistM[index] = mode;
        BlistS[index] = 0;
        break;
    case 5:
    case 9:
        BlistT[index] -= 0x18;
        BlistM[index] = mode;
        BlistS[index] = 0;
        break;
    }
    if (mode == 6 && MePlane == 1)
        BlistS[index] = ((MeLocY & 0x3c) << 2) | (MeLocX >> 3);
}

/* Assign up to count idle worker/soldier recruits in descending surface-then-black-nest
 * list order, excluding red attributes and existing recruits; set mode 6 and S=0. */
void far Recruit(int count)
{
    int i;
    int type;
    int n;
    int caste;

    n = count;
    i = ListIndexA;
    while (i > 0) {
        if (n <= 0)
            break;
        i--;
        type = AlistT[i];
        if (type != 0 && !(type & 0x80)) {
            caste = (type & 0x78) >> 3;
            if (caste == 2 || caste == 6) {
                if (AlistM[i] != 6) {
                    AlistM[i] = 6;
                    AlistS[i] = 0;
                    n--;
                }
            }
        }
    }
    i = ListIndexB;
    while (i > 0) {
        if (n <= 0)
            break;
        i--;
        type = BlistT[i];
        if (type != 0 && !(type & 0x80)) {
            caste = (type & 0x78) >> 3;
            if (caste == 2 || caste == 6) {
                if (BlistM[i] != 6) {
                    BlistM[i] = 6;
                    BlistS[i] = 0;
                    n--;
                }
            }
        }
    }
}

/* Release half the temporary black recruit tally, or tally+100 when all is nonzero,
 * scanning surface then black then red nest backwards. Set mode 0 except in red nest,
 * where released black recruits become attackers. */
void far UnRecruit(int all)
{
    int n;
    int i;
    int type;

    n = TemBModePop[6];
    if (all == 0)
        n = n / 2;
    else
        n += 100;
    i = ListIndexA;
    while (i > 0) {
        if (n <= 0)
            break;
        i--;
        type = AlistT[i];
        if (type != 0 && !(type & 0x80) && AlistM[i] == 6) {
            AlistM[i] = 0;
            n--;
        }
    }
    i = ListIndexB;
    while (i > 0) {
        if (n <= 0)
            break;
        i--;
        type = BlistT[i];
        if (type != 0 && !(type & 0x80) && BlistM[i] == 6) {
            BlistM[i] = 0;
            n--;
        }
    }
    i = ListIndexR;
    while (i > 0) {
        if (n <= 0)
            break;
        i--;
        type = RlistT[i];
        if (type != 0 && !(type & 0x80) && RlistM[i] == 6) {
            RlistM[i] = 7;
            n--;
        }
    }
}

/* Assign up to count red surface workers/soldiers to mode 6 with S=0, scanning backwards
 * and excluding existing recruits and initiators. */
void far RecruitRed(int count)
{
    int cur;
    int need;
    int i;
    int type;
    int mode;

    need = count;
    i = ListIndexA;
    while (i > 0) {
        if (need <= 0)
            break;
        i--;
        type = AlistT[i];
        if (type != 0 && type > 0x7f) {
            cur = AlistM[i];
            mode = (type & 0x78) >> 3;
            if (mode == 2 || mode == 6) {
                if (cur != 0x13 && cur != 6) {
                    AlistM[i] = 6;
                    AlistS[i] = 0;
                    need--;
                }
            }
        }
    }
}

/* Set every red surface recruit to random mode, scanning backwards; leave S and
 * occupancy unchanged. */
void far UnRecruitRed(void)
{
    int i;
    int type;

    i = ListIndexA;
    while (i > 0) {
        i--;
        type = AlistT[i];
        if (type != 0 && type > 0x7f && AlistM[i] == 6)
            AlistM[i] = 0;
    }
}

/* Choose the caste-mode policy by the attribute's colony bit; delegated worker/soldier
 * choices may take one S(8). */
int far GetNewMode(int caste, int type)
{
    if (type & 0x80)
        return GetNewModeR(caste);
    return GetNewModeB(caste);
}

/* In automatic mode choose a worker/soldier task from the strategy row using one S(8);
 * manual mode returns ModeMe for those castes. Other castes use a fixed table without a
 * draw. */
int far GetNewModeB(int caste)
{
    if (ModeAuto == 1) {
        if (caste == 2)
            return ModeTabWB[StrategicModeB][SRand8()];
        if (caste == 6)
            return ModeTabSB[StrategicModeB][SRand8()];
        return CasteModeTabB[caste];
    }
    if (caste == 2 || caste == 6)
        return ModeMe;
    return CasteModeTabB[caste];
}

/* Choose red worker/soldier tasks from the current strategy row with one S(8); other
 * castes use the fixed caste-mode table without a draw. */
int far GetNewModeR(int caste)
{
    if (caste == 2)
        return ModeTabWB[StrategicModeR][SRand8()];
    if (caste == 6)
        return ModeTabSB[StrategicModeR][SRand8()];
    return CasteModeTabB[caste];
}

/* Steer toward the colony trail maximum through TurnTab, returning -1 if the current
 * scent exceeds all neighbours. Edges take S(3) except fixed corner returns; scent-free
 * interior takes S(8). Neighbour lookup wraps half-resolution coordinates; no state
 * writes except S. */
int far GetForageDir(int x, int y, int dir, int attribute)
{
    int xCell;
    int yCell;
    int plane;
    int best;
    int bestDir;
    int i;
    int nx;
    int ny;
    int current;
    int value;

    if (x == 0) {
        if (y == 0) return 3;
        if (y == 63) return 1;
        return SRand1(3) + 1;
    }
    if (y == 0) {
        if (x == 127) return 5;
        return SRand1(3) + 3;
    }
    if (x == 127) {
        if (y == 63) return 7;
        return SRand1(3) + 5;
    }
    if (y == 63) return (SRand1(3) - 1) & 7;

    xCell = x >> 1;
    yCell = y >> 1;
    plane = attribute & 0x80;
    if (plane)
        current = PherMapRT[xCell][yCell];
    else
        current = PherMapBT[xCell][yCell];

    best = 0;
    bestDir = SRand8();
    for (i = 0; i < 8; ++i) {
        nx = xCell + Dx8[i];
        nx &= 0x3f;
        ny = yCell + Dy8[i];
        ny &= 0x1f;
        if (plane)
            value = PherMapRT[nx][ny];
        else
            value = PherMapBT[nx][ny];
        if (value > best) {
            best = value;
            bestDir = i;
        }
    }
    if (best > 0) {
        if (current > best) return -1;
        return TurnTab[dir][bestDir];
    }
    return TurnTab[dir][SRand8()];
}

/* Follow own entrance scent, otherwise the latest hole, using Bounce first. Scent
 * present takes S(2) once for turn smoothing; absent scent conditionally takes S(4) and
 * fallback S(8). Bounce takes its own edge draw. Return zero-based direction without map
 * writes. */
int far GetNestDir(int x, int y, int dir, int type)
{
    int xCell;
    int yCell;
    int plane;
    int best;
    int bestDir;
    int i;
    int nx;
    int ny;
    int current;
    int value;

    xCell = x >> 1;
    yCell = y >> 1;
    plane = type >> 7;
    nx = Bounce(x, y);
    if (nx) return (nx - 1) & 7;
    if (plane)
        current = PherMapRN[xCell][yCell];
    else
        current = PherMapBN[xCell][yCell];
    if (current) {
        best = 0;
        bestDir = 0;
        for (i = 0; i < 8; ++i) {
            nx = xCell + Dx8[i];
            nx &= 0x3f;
            ny = yCell + Dy8[i];
            ny &= 0x1f;
            if (plane)
                value = PherMapRN[nx][ny];
            else
                value = PherMapBN[nx][ny];
            if (value > best) {
                best = value;
                bestDir = i;
            }
        }
        if (SRand2())
            value = TurnTab[dir][bestDir];
        else
            value = dir;
        return TurnTab[value][bestDir];
    }
    if (plane) {
        nx = GetDir(x, y, LastNewHoleR[0], LastNewHoleR[1]);
        if (nx && SRand4()) return TurnTab[dir][nx - 1];
    } else {
        nx = GetDir(x, y, LastNewHoleB[0], LastNewHoleB[1]);
        if (nx == 0 || SRand4() == 0) return TurnTab[dir][SRand8()];
        return TurnTab[dir][nx - 1];
    }
    return TurnTab[dir][SRand8()];
}

/* After Bounce, turn toward the strongest wrapped half-resolution alarm neighbour; with
 * no alarm take S(8) once. Bounce can draw S at edges; return zero-based direction. */
int far GetAlarmDir(int x, int y, int dir)
{
    int xc;
    int yc;
    int r;
    int i;
    int best;
    int bestDir;
    int value;

    xc = x >> 1;
    yc = y >> 1;
    r = Bounce(x, y);
    if (r) return (r - 1) & 7;
    best = 0;
    bestDir = 0;
    for (i = 0; i < 8; i++) {
        value = PherMapA[(xc + Dx8[i]) & 0x3f][(yc + Dy8[i]) & 0x1f];
        if (value > best) {
            best = value;
            bestDir = i;
        }
    }
    if (best != 0) return TurnTab[dir][bestDir];
    return TurnTab[dir][SRand8()];
}

/* After Bounce's edge correction, choose TurnTab[dir][S(8)] in the interior. Each
 * reached helper consumes only S; return a zero-based direction. */
int far GetRandDir(int x, int y, int dir)
{
    int r;

    r = Bounce(x, y);
    if (r) return (r - 1) & 7;
    return TurnTab[dir][SRand8()];
}

/* After Bounce, steer recruits toward a nearby spider or the fuzzed player position, or
 * toward its nest entrance. Close surface followers draw S(8)+1 once; nested steering
 * delegates S draws. Return the TurnTab-adjusted zero-based heading. */
int far GetDefendDir(int x, int y, int dir)
{
    int r;

    r = Bounce(x, y);
    if (r) return (r - 1) & 7;
    switch (MePlane) {
    case 1:
        if (ChaseSpid == 1)
            r = GetDir(x, y, SpidX >> 4, SpidY >> 4);
        else {
            r = GetDis(x, y, FuzLocX, FuzLocY);
            if (ModePopB[5] >> 1 < r)
                r = GetDir(x, y, FuzLocX, FuzLocY);
            else
                r = SRand1(8) + 1;
        }
        break;
    case 2:
        return GetNestDir(x, y, dir, 0);
    case 3:
        return GetNestDir(x, y, dir, 0x80);
    }
    if (r) return TurnTab[dir][r - 1];
    return dir;
}

/* After Bounce, steer red recruits toward RedLoc on the surface or the selected nest
 * entrance. Nearby surface recruits draw S(8)+1 once; nested steering delegates S draws.
 * Return the TurnTab-adjusted zero-based heading. */
int far GetRedDefendDir(int x, int y, int dir)
{
    int r;

    r = Bounce(x, y);
    if (r) return (r - 1) & 7;
    switch (RedPlane) {
    case 1:
        r = GetDis(x, y, RedLocX, RedLocY);
        if (ModePopR[5] >> 1 < r)
            r = GetDir(x, y, RedLocX, RedLocY);
        else
            r = SRand1(8) + 1;
        break;
    case 2:
        return GetNestDir(x, y, dir, 0);
    case 3:
        return GetNestDir(x, y, dir, 0x80);
    }
    if (r) return TurnTab[dir][r - 1];
    return dir;
}

/* Return an inward edge heading numbered from one, or zero in the interior. Exactly one
 * S(3) at corners or S(5) at other edges; callers mask the returned heading to eight
 * directions. */
int far Bounce(int x, int y)
{
    if (x == 0) {
        if (y == 0) return SRand1(3) + 3;
        if (y == 0x3f) return SRand1(3) + 1;
        return SRand1(5) + 1;
    }
    if (y == 0) {
        if (x == 0x7f) return SRand1(3) + 5;
        return SRand1(5) + 3;
    }
    if (x == 0x7f) {
        if (y == 0x3f) return SRand1(3) + 7;
        return SRand1(5) + 5;
    }
    if (y == 0x3f) return SRand1(5) + 7;
    return 0;
}
