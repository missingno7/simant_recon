/*
 * Advances ants in the black colony nest. It includes nest entry and exit, fighting, feeding,
 * digging, eggs, the queen and recruitment.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: overlay section 25 (S25); segment 39C7; complete original translation unit.
 * Windows: SIMANT1, from recorded function pairs in the Windows symbol inventory.
 * Build profile: msc600a; /AL /Os /Oe /Og /Zi.
 *
 * Built /AL /Os /Oe /Og /Zi (like the sibling S25:3BA4): under /Zd 27 cross-function
 * relocation-order constraints are violated, under /Zi none.  Line layout: the seven
 * "map = list = value" stores are written as two statements (the file's own style, e.g.
 * "BlistT[..] = ..; LifeB[x][y] = BlistT[..];"); byte-identical either way, but the
 * extra /Zi line entries put the fourth 52-entry flush before GetBestDir's first GetDis
 * call, as its within-group relocation order requires (FORBID (0CDC,0D54]).
 * Worker resI: QueenMoveB (0DAF) writes its y<3 test as one condition (the nested form adds
 * references to dir, REG-3, and puts dir in SI); its final store is two statements like the
 * others, and TryMoveDirB (105B) tests its three trophallaxis conditions as nested ifs.  Both
 * are byte-identical to the one-line forms; their three extra /Zi line entries put the sixth
 * flush at 12FB (DoNestingB NEED (12E3,131E], FORBID (12FE,132D]) and the ninth outside
 * GetOutB's FORBID (1CFC,1DC0].  DoDigInB writes the DigTileThemB test as
 * "if (DigTileThemB(..)) {..} else {..; return;}" like its red twin DoDigInR (root:0F3F); the
 * negated early-return form compiles to the same instructions except that dir then loses DI
 * in the first region (allocation: the if/else form puts the GetEnterDirB result in DI and
 * spills it to [bp-4] after the y == 0x3f test, as the original does).
 */

#include "strings_ids.h"

#include "ant_ids.h"
extern int far ListIndexB;
extern int far Tindex;
extern unsigned char far BlistX[];
extern unsigned char far BlistY[];
extern unsigned char far BlistT[];
void far DoNestAntB(int x, int y, int attr);

void far DoAntSimB(void)
{
    int x;
    int y;
    int attr;

    Tindex = ListIndexB;
    while (Tindex > 0) {
        --Tindex;
        x = BlistX[Tindex];
        y = BlistY[Tindex] & 0xff;
        attr = BlistT[Tindex];
        if (attr != 0)
            DoNestAntB(x, y, attr);
    }
}

extern unsigned char far BlistM[];
extern int far TemBModePop[];
extern int far SRand256(void);
extern int far SRand32(void);
extern int far HealthB;
extern unsigned char far LifeB[64][64];
extern long far BAntsExpired;
void far DoRandB(int x, int y, int attr, int caste);
void far DoNestingB(int x, int y, int attr, int caste);
void far DoFoodInB(int x, int y, int attr);
void far DoDigInB(int x, int y, int attr, int caste);
void far DoRecruitN(int x, int y, int attr);
void far SimEggB(int x, int y);
void far SimQueenB(int x, int y, int caste, int attr);
void far DoNestFightB(int x, int y);
void far DoRestB(int x, int y, int attr);
extern int far FlyAwayB;
void far DoDigOutB(int x, int y, int attr);
void far DoDrownB(int x, int y, int attr);
extern int far TemRModePop[];
extern int far IsYellowAnt(int value);
extern int far MeColor;
extern void far YellowFight(int list, int index);
extern int far FindInBList(int x, int y, int life);
void far KillTailB(int index);
extern long far TotalEggsDiedB;
extern int far GetWinner(int a, int b);
extern unsigned char far BlistS[];
void far RaidInB(int x, int y, int attr);
void far RaidOutB(int x, int y, int attr);

void far DoNestAntB(int x, int y, int attr)
{
    int caste;
    int task;
    int i;
    int t;

    caste = (attr & ANT_CASTE_MASK) >> 3;
    if (!(attr & ANT_COLONY_RED_BIT)) {
        t = BlistM[Tindex];
        TemBModePop[t]++;
        if (SRand256() == 0 && t != 9 && SRand32() > HealthB) {
            BlistT[Tindex] = 0;
            LifeB[x][y] = 0;
            BAntsExpired++;
            return;
        }
        switch (t) {
        case ANT_MODE_RANDOM:
            DoRandB(x, y, attr, caste);
            break;
        case ANT_MODE_NEST:
            DoNestingB(x, y, attr, caste);
            break;
        case ANT_MODE_FORAGE:
            DoDigOutB(x, y, attr);
            break;
        case ANT_MODE_RETURN_FOOD:
            DoFoodInB(x, y, attr);
            break;
        case ANT_MODE_DIG_IN:
            DoDigInB(x, y, attr, caste);
            break;
        case ANT_MODE_DIG_OUT:
            DoDigOutB(x, y, attr);
            break;
        case ANT_MODE_RECRUIT:
            DoRecruitN(x, y, attr);
            break;
        case ANT_MODE_ATTACK:
            DoDigOutB(x, y, attr);
            break;
        case ANT_MODE_EGG:
            SimEggB(x, y);
            break;
        case ANT_MODE_QUEEN:
            SimQueenB(x, y, caste, attr);
            break;
        case ANT_MODE_FIGHT:
            DoNestFightB(x, y);
            break;
        case ANT_MODE_ALARM:
        case ANT_MODE_DEFEND:
            DoDigOutB(x, y, attr);
            break;
        case ANT_MODE_REST:
            DoRestB(x, y, attr);
            break;
        case ANT_MODE_REPRODUCTIVE_LOITER:
            DoRandB(x, y, attr, caste);
            if (FlyAwayB > 100)
                BlistM[Tindex] = ANT_MODE_REPRODUCTIVE_EXIT;
            break;
        case ANT_MODE_REPRODUCTIVE_EXIT:
        case ANT_MODE_REPRODUCTIVE_FLY:
            DoDigOutB(x, y, attr);
            break;
        case ANT_MODE_DROWN:
            DoDrownB(x, y, attr);
            break;
        default:
            DoRandB(x, y, attr, caste);
            break;
        }
    } else {
        task = BlistM[Tindex];
        TemRModePop[task]++;
        if (attr > 0xef) {
            DoNestFightB(x, y);
            return;
        }
        caste = LifeB[x][y];
        if (IsYellowAnt(caste) == 1 && MeColor == 0) {
            YellowFight(2, Tindex);
            return;
        }
        if (caste > 0 && caste < 0x68 && (i = FindInBList(x, y, caste)) >= 0) {
            if (caste > 0x5f)
                KillTailB(i);
            if (caste < 8) {
                BlistM[Tindex] = ANT_MODE_RETURN_FOOD;
                BlistT[Tindex] |= 8;
                LifeB[x][y] = BlistT[Tindex];
                BlistT[i] = 0;
                TotalEggsDiedB++;
            } else {
                t = GetWinner(BlistT[i], attr);
                BlistT[Tindex] = 0;
                BlistS[i] = t;
                BlistT[i] = (t & ANT_COLONY_RED_BIT) + 0x70;
                LifeB[x][y] = BlistT[i];
                BlistM[i] = ANT_MODE_FIGHT;
            }
            return;
        }
        switch (task) {
        case ANT_MODE_ATTACK:
            RaidInB(x, y, attr);
            break;
        default:
            RaidOutB(x, y, attr);
            break;
        }
    }
}

extern unsigned char far MapB[64][64];
void far StealFoodB(int x, int y);
extern int far SRand1(unsigned range);
int far TryMoveDirB(int x, int y, int dir);
extern int far GetEnterDirB(int x, int y, int dir);
extern int far GetExitDirB(int x, int y, int limit);
extern int far SRand8(void);
int far CheckNestFightB(int x, int y, int attacker);
extern int far GetNewMode(int caste, int type);
extern int far OptionStates[];
extern void far RestBalloons(int x, int y, int plane);

void far RaidInB(int x, int y, int dirHint)
{
    int dir;

    if (MapB[x][y] >= 0x10 && MapB[x][y] <= 0x13) {
        StealFoodB(x, y);
        BlistM[Tindex] = ANT_MODE_RETURN_FOOD;
        BlistT[Tindex] |= 8;
        LifeB[x][y] = BlistT[Tindex];
        return;
    }
    dir = (SRand1(3) + dirHint - 2) & 7;
    if (TryMoveDirB(x, y, dir) != 0)
        return;
    dir = GetEnterDirB(x, y, dirHint & ANT_DIRECTION_MASK);
    if (dir < 0)
        dir = SRand1(8);
    if (TryMoveDirB(x, y, dir) != 0)
        return;
    BlistM[Tindex] = ANT_MODE_NEST;
    LifeB[x][y] = BlistT[Tindex];
}

void far RaidOutB(int x, int y, int attr)
{
    int dir;

    dir = GetExitDirB(x, y, 8);
    if (dir == 0)
        dir = SRand8();
    else
        dir--;
    if (TryMoveDirB(x, y, dir) == 0) {
        if (TryMoveDirB(x, y, SRand8()) == 0)
            LifeB[x][y] = BlistT[Tindex];
    }
}

void far DoRestB(int x, int y, int attacker)
{
    int type;

    if (CheckNestFightB(x, y, attacker) == 1)
        return;
    LifeB[x][y] = BlistT[Tindex];
    if (SRand1(20) == 0) {
        type = BlistT[Tindex];
        BlistM[Tindex] = GetNewMode((type & ANT_CASTE_MASK) >> 3, type);
        return;
    }
    if (OptionStates[5] == 1)
        RestBalloons(x, y, 2);
}

extern int far GetNewModeB(int caste);
extern long far RAntsExpired;
extern int far MePlane;

void far DoDrownB(int x, int y, int attr)
{
    if (MapB[x][y] < 0x14) {
        BlistM[Tindex] = GetNewModeB((attr & ANT_CASTE_MASK) >> 3);
        return;
    }
    attr = ((SRand1(3) + attr - 1) & 7) | (attr & ANT_TYPE_WITHOUT_DIRECTION_MASK);
    BlistT[Tindex] = attr;
    LifeB[x][y] = BlistT[Tindex];
    if (SRand1(100) == 0) {
        LifeB[x][y] = 0;
        BlistT[Tindex] = LifeB[x][y];
        if (attr & ANT_COLONY_RED_BIT)
            RAntsExpired++;
        else
            BAntsExpired++;
    }
}

void far DoRandB(int x, int y, int attr, int caste)
{
    if (SRand32() == 0)
        BlistM[Tindex] = GetNewModeB(caste);
    if (CheckNestFightB(x, y, attr) == 1)
        return;
    if (TryMoveDirB(x, y, attr & ANT_DIRECTION_MASK) != 0)
        return;
    TryMoveDirB(x, y, SRand8());
}

void far DoRecruitN(int x, int y, int attr)
{
    if (MePlane != 2) {
        DoDigOutB(x, y, attr);
        return;
    }
    if (CheckNestFightB(x, y, attr) == 1)
        return;
    if (TryMoveDirB(x, y, attr & ANT_DIRECTION_MASK) != 0)
        return;
    TryMoveDirB(x, y, SRand8());
}

extern int far SRand16(void);
void far MakeNewTailB(int index);
extern void far FightBalloons(int x, int y, int plane);
extern int far FoodB;

void far DoNestFightB(int x, int y)
{
    BlistT[Tindex] = (BlistT[Tindex] & ANT_TYPE_WITHOUT_DIRECTION_MASK) + SRand1(7);
    LifeB[x][y] = BlistT[Tindex];
    if (SRand16() == 0) {
        LifeB[x][y] = BlistS[Tindex];
        BlistT[Tindex] = LifeB[x][y];
        if ((BlistT[Tindex] & ANT_CASTE_MASK) == 0x60)
            MakeNewTailB(Tindex);
        if (BlistT[Tindex] & ANT_COLONY_RED_BIT)
            BlistM[Tindex] = ANT_MODE_ATTACK;
        else
            BlistM[Tindex] = GetNewMode((BlistT[Tindex] & ANT_CASTE_MASK) >> 3, BlistT[Tindex]);
    } else if (OptionStates[5] == 1)
        FightBalloons(x, y, 2);
}

int far CheckNestFightB(int x, int y, int attacker)
{
    int ant;
    int index;
    int winner;

    ant = LifeB[x][y];
    if (IsYellowAnt(ant) == 1 && MeColor != 0) {
        YellowFight(2, Tindex);
        return 1;
    }
    if (ant > 0x87 && ant < 0xe8 && (index = FindInBList(x, y, ant)) >= 0) {
        winner = GetWinner(ant, attacker);
        BlistS[index] = winner;
        BlistT[index] = (winner & ANT_COLONY_RED_BIT) + 0x70;
        LifeB[x][y] = BlistT[index];
        BlistM[index] = ANT_MODE_FIGHT;
        return 1;
    }
    return 0;
}

int far DropFoodB(int x, int y)
{
    int result;
    int food;

    result = 0;
    food = MapB[x][y];
    if (food < 0x10) {
        MapB[x][y] = 0x10;
        result = 1;
    } else if (food < 0x13) {
        MapB[x][y]++;
        result = 1;
    }
    FoodB++;
    if (BlistT[Tindex] & 8)
        BlistT[Tindex] -= 8;
    return result;
}

extern int far BpopT;
extern int far Cycle;
extern int far ModeAuto;
extern int far SGRand(int range);
extern unsigned int far modeLevels[3];
extern int far MakeMe;
extern void far EggBalloons(int x, int y, int plane);

void far SimEggB(int x, int y)
{
    int attr;
    int mode;
    int mask;

    attr = BlistT[Tindex];
    mode = -1;
    if (BpopT <= 2)
        mask = 0x1f;
    else
        mask = 0x7f;
    if (!(Cycle & mask)) {
        attr++;
        if ((attr & 0xf) == 8) {
            if (ModeAuto != 0 || (int)(modeLevels[2] >> 7) >= SGRand(255)) {
                mode = MakeMe;
                attr = (mode << 3) + 2;
                if (mode == 2)
                    BlistM[Tindex] = ANT_MODE_NEST;
                else
                    BlistM[Tindex] = GetNewModeB(mode);
            } else {
                attr = 0;
                TotalEggsDiedB++;
            }
        }
    }
    if (OptionStates[5] != 0 && mode < 0)
        EggBalloons(x, y, 2);
    LifeB[x][y] = attr;
    BlistT[Tindex] = attr;
    BlistS[Tindex] = 0;
}

extern int far SRand64(void);
extern void far PictStrnDialog(int a, int b, int c);
int far QueenMoveB(int x, int y, int dirHint);
int far LostTailB(int x, int y, int attr);
extern int far BlkQueens;
extern void far QueenBalloons(int x, int y, int plane);
int far LostHeadB(int x, int y, int attr);
extern signed char far Dy8[];
extern signed char far Dx8[];
extern int far InNestBounds(int x, int y);
extern int far LastBlackEgg[2];
extern int far SRand128(void);
extern void far PlaceEggB(int x, int y, int type);
void far DecEatB(void);
extern long far TotalEggsLaidB;

void far SimQueenB(int x, int y, int caste, int attr)
{
    int t;
    int nx;
    int ny;

    if (caste == ANT_CASTE_QUEEN_HEAD) {
        if (SRand64() == 0) {
            if (HealthB == 0) {
                BlistT[Tindex] = 0;
                LifeB[x][y] = BlistT[Tindex];
                PictStrnDialog(0, STR_BLACK_QUEEN_STARVED, 1);
                return;
            }
            if (QueenMoveB(x, y, attr) != 0)
                return;
        }
        t = BlistT[Tindex];
        if (LostTailB(x, y, t) != 0) {
            t = 0;
            BlistT[Tindex] = 0;
            BlkQueens--;
        }
        LifeB[x][y] = t;
        if (OptionStates[5] != 0)
            QueenBalloons(x, y, 2);
    } else if (caste == ANT_CASTE_QUEEN_TAIL) {
        t = BlistT[Tindex];
        LifeB[x][y] = t;
        if (BlkQueens > 0 && LostHeadB(x, y, t) != 0) {
            BlkQueens--;
            BlistT[Tindex] = 0;
            LifeB[x][y] = BlistT[Tindex];
            return;
        }
        nx = Dx8[(attr ^ 4) & 7] + x;
        ny = Dy8[(attr ^ 4) & 7] + y;
        if (InNestBounds(nx, ny)) {
            LastBlackEgg[0] = nx;
            LastBlackEgg[1] = ny;
            if (!(Cycle & 0xf) && SRand128() <= HealthB) {
                PlaceEggB(nx, ny, 1);
                DecEatB();
                TotalEggsLaidB++;
            }
        }
    }
}

extern long far GetDis(int x1, int y1, int x2, int y2);
extern int far GetMap(int plane, int x, int y);
extern int far IsNotObstacle(int plane, int x, int y);
extern int far IsThisPebble(int plane, int tile);
extern int far GetLife(int plane, int x, int y);
extern int far IsClearTile(int plane, int x, int y);
extern int far TileMassYB;
extern int far TileMassXB;

int far GetBestDir(int plane, int x, int y, int a, int b)
{
    int fallback;
    int best;
    int threshold;
    int dir;
    int nx;
    int ny;
    int tile;
    int dis;

    best = -1;
    threshold = GetDis(x, y, a, b);
    if (threshold <= 0)
        goto done;
    fallback = -2;
    for (dir = 0; dir < 8; dir++) {
        nx = Dx8[dir] + x;
        ny = Dy8[dir] + y;
        tile = GetMap(plane, nx, ny);
        if (IsNotObstacle(plane, nx, ny) != 1)
            continue;
        if (IsThisPebble(plane, tile) != 0)
            continue;
        dis = GetDis(nx, ny, a, b);
        if (dis >= threshold)
            continue;
        if (GetLife(plane, nx, ny) <= 0 && IsClearTile(plane, nx, ny) == 1)
            best = dir;
        else
            fallback = dir;
        threshold = dis;
    }
    if (best < 0)
        best = fallback;
done:
    return best;
}

int far QueenMoveB(int x, int y, int dirHint)
{
    int newRow;
    int newCol;
    int opp;
    int index;
    int dir;

    dir = GetBestDir(2, x, y, TileMassXB, TileMassYB);
    if (dir < 0) {
        if (dir == -1)
            return 0;
        dir = SRand8();
    }
    if (y < 3 && (dir > 5 || dir < 3))
        return 0;
    if (TryMoveDirB(x, y, dir) != 0) {
        opp = (dirHint ^ 0xfc) & 7;
        newCol = x + Dx8[opp];
        newRow = y + Dy8[opp];
        LifeB[newCol][newRow] = 0;
        index = FindInBList(newCol, newRow, (dirHint & ANT_DIRECTION_MASK) + 0x68);
        if (index >= 0 && BlistT[index] != 0) {
            BlistX[index] = x;
            BlistY[index] = y;
            BlistT[index] = dir + 0x68;
            LifeB[x][y] = BlistT[index];
        }
        return 1;
    }
    return 0;
}

extern void far AddAntToBList(int x, int y, int type, int mode, int flag);

void far MakeNewTailB(int index)
{
    unsigned char type;
    int direction;
    int life;
    int column;

    type = BlistT[index];
    direction = type & ANT_DIRECTION_MASK;
    direction ^= 4;
    life = BlistX[index] + Dx8[direction];
    column = BlistY[index] + Dy8[direction];
    AddAntToBList(life, column, type + 8, 9, 0);
}

void far KillTailB(int index)
{
    LifeB[BlistX[index]][BlistY[index]] = BlistT[index] = 0;
}

int far LostHeadB(int x, int y, int attr)
{
    int dir;
    int newY;
    int headMarker;
    int newX;
    unsigned char cell;

    dir = attr & ANT_DIRECTION_MASK;
    newY = Dy8[dir];
    newX = x + Dx8[dir];
    newY += y;
    headMarker = attr - 8;
    cell = LifeB[newX][newY];
    if (cell == headMarker)
        return 0;
    if (FindInBList(newX, newY, headMarker) >= 0)
        return 0;
    return 1;
}

int far LostTailB(int x, int y, int attr)
{
    int dir;
    int newY;
    int tailMarker;
    int newX;
    unsigned char cell;

    dir = (attr ^ 0xfc) & 7;
    newY = Dy8[dir];
    newX = x + Dx8[dir];
    newY += y;
    tailMarker = attr + 8;
    cell = LifeB[newX][newY];
    if (cell == tailMarker)
        return 0;
    if (FindInBList(newX, newY, tailMarker) >= 0)
        return 0;
    return 1;
}

int far GetOutB(int x);
extern int far MeWantFood;
extern void far DoTroph(int x, int y, int dir);

int far TryMoveDirB(int x, int y, int dir)
{
    int dy;
    int dx;

    if (dir < 0)
        return 0;
    dx = Dx8[dir] + x;
    dy = Dy8[dir] + y;
    if (dx > 0x3f)
        return 0;
    if (dx < 0)
        return 0;
    if (dy > 0x3f)
        return 0;
    if (dy < 1)
        return GetOutB(x);
    if (MapB[dx][dy] >= 0x1c)
        return 0;
    if (LifeB[dx][dy] == 0xff)
        if (MeWantFood)
            if (BlistX[Tindex] < 0x80) {
                LifeB[x][y] = BlistT[Tindex] & ANT_TYPE_WITHOUT_DIRECTION_MASK | (unsigned char)dir;
                DoTroph(x, y, dir);
            }
    LifeB[dx][dy] = BlistT[Tindex] & ANT_TYPE_WITHOUT_DIRECTION_MASK | (unsigned char)dir;
    LifeB[x][y] = 0;
    BlistX[Tindex] = (unsigned char)dx;
    BlistY[Tindex] = (unsigned char)dy;
    BlistT[Tindex] = LifeB[dx][dy];
    return 1;
}

void far TryEatFoodB(int x, int y);

/* autosearch: exact after rules IF-NEG */
void far DoNestingB(int x, int y, int attr, int caste)
{
    int dir;
    unsigned char food;
    int load;
    unsigned char cell;
    int index;

    dir = attr & ANT_DIRECTION_MASK;
    /* Here S low bits hold carried egg age; S>>3 is a placement phase. */
    load = BlistS[Tindex] & 7;
    cell = LifeB[x][y];
    food = BlistS[Tindex] >> 3;
    switch (caste) {
    case 1:
        if (food == 0) {
            if ((dir = GetEnterDirB(x, y, attr & ANT_DIRECTION_MASK)) < 0)
                BlistS[Tindex] = load | 8;
            break;
        }
        if (cell == 0 || cell > 8) {
            BlistT[Tindex] += 8;
            PlaceEggB(x, y, load);
            LifeB[x][y] = BlistT[Tindex];
            BlistS[Tindex] = 8;
            BlistM[Tindex] = GetNewModeB(caste);
        }
        if ((dir = GetExitDirB(x, y, attr & ANT_DIRECTION_MASK)) == 0)
            dir = SRand8();
        else
            dir--;
        break;
    case 2:
        if (food != 0) {
            if (SRand8() == 0)
                BlistS[Tindex] = 0;
            if ((dir = GetExitDirB(x, y, attr & ANT_DIRECTION_MASK)) == 0)
                dir = SRand8();
            else
                dir--;
            break;
        }
        if (cell != 0 && cell < 8) {
            if ((index = FindInBList(x, y, cell)) >= 0) {
                BlistT[index] = 0;
                BlistT[Tindex] -= 8;
                BlistS[Tindex] = cell;
                return;
            }
        } else if (SRand1(100) > HealthB)
            TryEatFoodB(x, y);
        else if (SRand16() == 0)
            BlistM[Tindex] = GetNewModeB(caste);
        dir = attr & ANT_DIRECTION_MASK;
        break;
    default:
        if (SRand1(100) > HealthB)
            TryEatFoodB(x, y);
        if (SRand8() == 0)
            BlistM[Tindex] = GetNewModeB(caste);
        break;
    }
    if (TryMoveDirB(x, y, dir) == 0)
        TryMoveDirB(x, y, SRand8());
}

extern int far CastePopB[6];
extern int far EatCountB;
extern int far AlwaysHealthy;

void far TryEatFoodB(int x, int y)
{
    int threshold;
    int level;

    level = MapB[x][y];
    if (level < 0x10 || level > 0x13)
        return;
    if (level == 0x10)
        MapB[x][y] = SRand8();
    else
        MapB[x][y]--;
    if (FoodB > 0)
        FoodB--;
    threshold = (BpopT + CastePopB[2]) >> 4;
    EatCountB += 5;
    if (threshold < EatCountB) {
        EatCountB = 0;
        if (HealthB < 100)
            HealthB++;
    }
}

void far EatFoodB(int x, int y)
{
    if (MapB[x][y] == 0x10)
        MapB[x][y] = SRand8();
    else
        MapB[x][y]--;
    if (FoodB > 0)
        FoodB--;
    EatCountB += 5;
    if ((BpopT + CastePopB[2]) >> 4 < EatCountB) {
        EatCountB = 0;
        if (HealthB < 100)
            HealthB++;
    }
}

void far StealFoodB(int x, int y)
{
    if (MapB[x][y] == 0x10)
        MapB[x][y] = SRand8();
    else
        MapB[x][y]--;
    if (FoodB > 0)
        FoodB--;
}

void far DecEatB(void)
{
    --EatCountB;
    if (EatCountB < 0) {
        EatCountB = BpopT >> 5;
        if (HealthB > 0 && !AlwaysHealthy)
            --HealthB;
    }
}


void far DoFoodInB(int x, int y, int attr)
{
    int nx;
    int dir;
    int newattr;
    int ny;

    if ((dir = GetEnterDirB(x, y, attr & ANT_DIRECTION_MASK)) >= 0 && SRand16() != 0) {
        newattr = (attr & ANT_TYPE_WITHOUT_DIRECTION_MASK) | dir;
        BlistT[Tindex] = LifeB[x][y] = newattr;
        nx = Dx8[dir] + x;
        ny = Dy8[dir] + y;
        if (nx > 0x3f || nx < 0 || ny > 0x3f)
            return;
        if (ny < 1) {
            GetOutB(x);
            return;
        }
        if (MapB[nx][ny] >= 0x30)
            return;
        LifeB[x][y] = 0;
        if ((LifeB[nx][ny] & ANT_COLONY_RED_BIT)
            && (!IsYellowAnt(LifeB[nx][ny]) || MeColor != 0)
            && CheckNestFightB(nx, ny, newattr))
            return;
        newattr = (BlistT[Tindex] & ANT_TYPE_WITHOUT_DIRECTION_MASK) | dir;
        BlistT[Tindex] = newattr;
        LifeB[nx][ny] = newattr;
        BlistX[Tindex] = nx;
        BlistY[Tindex] = ny;
        return;
    }
    DropFoodB(x, y);
    if (SRand1(100) > HealthB)
        EatFoodB(x, y);
    BlistM[Tindex] = GetNewModeB((attr & ANT_CASTE_MASK) >> 3);
}

extern int far IsItDirt(int value);
extern int far DigTileThemB(int x, int y);
extern void far myBeginSound(int sound, int a, int b);
extern void far FixExitMapB(int x, int y);
extern int far SRand4(void);

void far DoDigInB(int x, int y, int attr, int caste)
{
    int dir;
    int newattr;
    int nx;
    int ny;
    int tile;

    if (caste != ANT_CASTE_WORKER && caste != ANT_CASTE_SOLDIER) {
        BlistM[Tindex] = GetNewModeB(caste);
        return;
    }
    if ((dir = GetEnterDirB(x, y, attr & ANT_DIRECTION_MASK)) < 0)
        dir = SRand8();
    newattr = (attr & ANT_TYPE_WITHOUT_DIRECTION_MASK) | dir;
    BlistT[Tindex] = LifeB[x][y] = newattr;
    if (y == 0x3f) {
        BlistM[Tindex] = GetNewModeB(caste);
        return;
    }
    nx = Dx8[dir] + x;
    ny = Dy8[dir] + y;
    if (nx > 0x3f || nx < 0 || ny > 0x3f)
        return;
    if (ny < 1) {
        GetOutB(x);
        return;
    }
    tile = MapB[nx][ny];
    if (tile >= 0x30)
        return;
    if (IsItDirt(tile)) {
        if (DigTileThemB(nx, ny)) {
            BlistT[Tindex] += 0x18;
            BlistM[Tindex] = ANT_MODE_DIG_OUT;
            myBeginSound(0x11, 0, 0);
        } else {
            BlistM[Tindex] = GetNewModeB(caste);
            return;
        }
    }
    LifeB[x][y] = 0;
    if ((LifeB[nx][ny] & ANT_COLONY_RED_BIT)
        && (!IsYellowAnt(LifeB[nx][ny]) || MeColor != 0)
        && CheckNestFightB(nx, ny, newattr))
        return;
    newattr = (BlistT[Tindex] & ANT_TYPE_WITHOUT_DIRECTION_MASK) | dir;
    BlistT[Tindex] = newattr;
    LifeB[nx][ny] = newattr;
    BlistX[Tindex] = nx;
    BlistY[Tindex] = ny;
    if (SRand64() > HealthB)
        TryEatFoodB(nx, ny);
    if (SRand4() == 0)
        FixExitMapB(nx, ny);
}

extern int far RandTurn(int dir);
extern unsigned char far ExitMapB[64][64];

void far DoDigOutB(int x, int y, int attr)
{
    int ny;
    int nx;
    int newattr;
    int dir;
    int caste;

    if ((dir = GetExitDirB(x, y, attr & ANT_DIRECTION_MASK)) > 0)
        dir--;
    else
        dir = RandTurn(attr & ANT_DIRECTION_MASK);
    newattr = (attr & ANT_TYPE_WITHOUT_DIRECTION_MASK) | dir;
    BlistT[Tindex] = LifeB[x][y] = newattr;
    nx = Dx8[dir] + x;
    ny = Dy8[dir] + y;
    if (nx < 0 || nx > 0x3f || ny > 0x3f)
        return;
    if (ny < 1) {
        GetOutB(x);
        return;
    }
    if (MapB[nx][ny] >= 0x30) {
        ExitMapB[x][y]--;
        caste = (attr & ANT_CASTE_MASK) >> 3;
        if (caste == ANT_CASTE_WORKER_WITH_DIRT || caste == ANT_CASTE_SOLDIER_WITH_DIRT) {
            BlistT[Tindex] -= 0x18;
            BlistM[Tindex] = ANT_MODE_DIG_IN;
        }
        if (caste == ANT_CASTE_WORKER || caste == ANT_CASTE_SOLDIER)
            BlistM[Tindex] = ANT_MODE_DIG_IN;
        return;
    }
    if (IsItDirt(MapB[nx][ny]))
        return;
    LifeB[x][y] = 0;
    if ((LifeB[nx][ny] & ANT_COLONY_RED_BIT)
        && (!IsYellowAnt(LifeB[nx][ny]) || MeColor != 0)
        && CheckNestFightB(nx, ny, newattr))
        return;
    BlistT[Tindex] = LifeB[nx][ny] = (BlistT[Tindex] & ANT_TYPE_WITHOUT_DIRECTION_MASK) | dir;
    BlistX[Tindex] = nx;
    BlistY[Tindex] = ny;
    if (SRand64() > HealthB)
        TryEatFoodB(nx, ny);
}

extern unsigned char far HoleMapB[];
extern void far MakeNewHoleB(int x);
extern int far ExitHole(int hole, int x, int dir, int mode, int state);
extern int far SRand2(void);

int far LeaveNestB(int x, int y)
{
    int dir;

    dir = BlistT[Tindex];
    BlistT[Tindex] = 0;
    if (HoleMapB[x] == 0)
        MakeNewHoleB(x);
    if (ExitHole(HoleMapB[x], x, SRand8() + (dir & ANT_TYPE_WITHOUT_DIRECTION_MASK),
                    BlistM[Tindex], BlistS[Tindex])) {
        LifeB[x][y] = 0;
        return 1;
    }
    BlistT[Tindex] = dir;
    BlistM[Tindex] = ANT_MODE_RANDOM;
    return 0;
}


int far GetOutB(int x)
{
    int raw;

    if (MapB[x][0] == 0x18) {
        raw = BlistT[Tindex];
        BlistT[Tindex] = 0;
        if (HoleMapB[x] == 0)
            MakeNewHoleB(x);
        if (ExitHole(HoleMapB[x], x, SRand8() + (raw & ANT_TYPE_WITHOUT_DIRECTION_MASK),
                        BlistM[Tindex], BlistS[Tindex]) != 0) {
            LifeB[x][1] = 0;
            return 1;
        }
        BlistT[Tindex] = raw;
        BlistM[Tindex] = ANT_MODE_RANDOM;
        return 0;
    }
    if (ExitMapB[x][0] != 0)
        ExitMapB[x][0]--;
    if (SRand2() != 0) {
        if (x > 0 && IsItDirt(MapB[x - 1][1]) != 0)
            DigTileThemB(x - 1, 1);
    } else {
        if (x < 0x3f && IsItDirt(MapB[x + 1][1]) != 0)
            DigTileThemB(x + 1, 1);
    }
    TryMoveDirB(x, 1, SRand8());
    return 0;
}


