/*
 * Advances ants in the red colony nest. It handles nest movement, fights, food, eggs, the queen,
 * tail following and digging.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 0F3F; complete original translation unit.
 * Windows: SIMANT1, from recorded function pairs in the Windows symbol inventory.
 */

#include "audio_ids.h"
#include "strings_ids.h"

#include "ant_ids.h"
extern int far Tindex;
extern int far ListIndexR;
extern unsigned char far RlistX[];
extern unsigned char far RlistY[];
extern unsigned char far RlistT[];
extern unsigned char far RlistM[];
extern int far TemRModePop[20];
extern int far SRand256(void);
extern int far SRand32(void);
extern int far HealthR;
extern unsigned char far LifeR[64][64];
extern long far RAntsExpired;
extern int far FlyAwayR;
extern int far TemBModePop[20];
extern int far FindInRList(int x, int y, int ant);
extern int far GetWinner(int a, int b);
extern unsigned char far RlistS[];
extern int far MePlane;
extern unsigned char far MapR[64][64];
extern int far SRand1(unsigned range);
extern int far GetEnterDirR(int x, int y, int dir);
extern int far GetExitDirR(int x, int y, int dir);
extern int far SRand8(void);
extern int far GetNewMode(int caste, int type);
extern int far SillySoundsOptionStorage;
extern void far RestBalloons(int x, int y, int plane);
extern int far GetNewModeR(int mode);
extern long far BAntsExpired;
extern int far SRand16(void);
extern void far FightBalloons(int x, int y, int plane);
extern int far IsYellowAnt(int value);
extern int far MeColor;
extern void far YellowFight(int a, int index);
extern int far FoodR;
extern int far RpopT;
extern int far Cycle;
extern signed char far CasteTabC[];
extern int far StrategicModeR;
extern void far EggBalloons(int x, int y, int plane);
extern int far SRand64(void);
extern void far PictStrnDialog(int a, int b, int c);
extern int far RedQueens;
extern void far QueenBalloons(int x, int y, int plane);
extern signed char far Dx8[8];
extern signed char far Dy8[8];
extern int far InNestBounds(int x, int y);
extern int far LastRedEgg[2];
extern int far SRand128(void);
extern void far PlaceEggR(int x, int y, int life);
extern int far GetBestDir(int kind, int x, int y, int tx, int ty);
extern int far TileMassXR;
extern int far TileMassYR;
extern void far AddAntToRList(int x, int y, int type, int mode, int state);
extern int far SRand4(void);
extern int far CastePopR[6];
extern int far EatCountR;
extern int far IsItDirt(int value);
extern int far DigTileThemR(int x, int y);
extern void far myBeginSound(int a, int b, int c);
extern void far FixExitMapR(int x, int y);
extern void far AddAntToBList(int x, int y, int type, int mode, int state);
extern unsigned char far LifeB[64][64];
extern int far RandTurn(int dir);
extern unsigned char far ExitMapR[64][64];
extern unsigned char far HoleMapR[];
extern void far MakeNewHoleR(int x);
extern int far ExitHole(int hole, int x, int type, int mode, int state);
extern int far SRand2(void);



void far DoNestAntR(int x, int y, int attr);
void far RaidInR(int x, int y, int dirHint);
void far StayInR(int x, int y, int dirHint);
void far RaidOutR(int x, int y, int attr);
void far DoRestR(int x, int y, int attacker);
void far DoDrownR(int x, int y, int attr);
void far DoRandR(int x, int y, int attr, int modeArg);
void far DoNestFightR(int x, int y);
int far CheckNestFightR(int x, int y, int attacker);
void far SimEggR(int x, int y);
void far SimQueenR(int x, int y, int caste, int attr);
void far MakeNewTailR(int index);
void far KillTailR(int index);
int far TryMoveDirR(int x, int y, int dir);
void far DoNestingR(int x, int y, int attr, int caste);
void far StealFoodR(int x, int y);
int far QueenMoveR(int x, int y, int dirHint);
int far LostHeadR(int x, int y, int attr);
int far LostTailR(int x, int y, int attr);
void far TryEatFoodR(int y, int x);
void far EatFoodR(int x, int y);
void far DecEatR(void);
int far DropFoodR(int x, int y);
int far GetOutR(int x);
void far DoFoodInR(int x, int y, int attr);
void far DoDigInR(int x, int y, int attr, int caste);
void far DoDigOutR(int x, int y, int attr);

/* Visit red-nest list slots in descending shared Tindex order, dispatching only nonzero
 * attributes. Handlers update saved lists and live occupancy, and consume S or R on
 * their own paths. */
void far DoAntSimR(void)
{
    int x;
    int y;
    int attr;

    Tindex = ListIndexR;
    while (Tindex > 0) {
        --Tindex;
        x = RlistX[Tindex];
        y = RlistY[Tindex];
        attr = RlistT[Tindex];
        if (attr != 0)
            DoNestAntR(x, y, attr);
    }
}

/* Locals follow the accepted black twin S25 DoNestAntB (caste reused for the cell value, t for
   the mode and the fight winner).  The grouping of the DoDigOutR case labels is only partly
   decided by the bytes: 5/6/7 and 11/12 merged with 15 and 16 separate is one of several forms
   that give `mov bx,si` for the mode index; the fully merged 15/16 form gives `mov bx,ax`
   (worker resG, work/resG/v8.py: 108 of 406 groupings are exact). */
/* Tally/dispatch residents and black raiders in the red nest. Residents draw S(256),
 * then only on zero outside queen mode S(32) for starvation; black eggs are removed and
 * raiders can steal red eggs or replace a defender with a fight marker. Handlers/combat
 * add RNG and presentation effects. */
void far DoNestAntR(int x, int y, int attr)
{
    int caste;
    int task;
    int i;
    int t;

    caste = (attr & ANT_CASTE_MASK) >> 3;
    if (attr & ANT_COLONY_RED_BIT) {
        t = RlistM[Tindex];
        TemRModePop[t]++;
        if (SRand256() == 0 && t != 9 && SRand32() > HealthR) {
            RlistT[Tindex] = 0;
            LifeR[x][y] = 0;
            RAntsExpired++;
            return;
        }
        switch (t) {
        case ANT_MODE_RANDOM:
            DoRandR(x, y, attr, caste);
            break;
        case ANT_MODE_NEST:
            DoNestingR(x, y, attr, caste);
            break;
        case ANT_MODE_FORAGE:
            DoDigOutR(x, y, attr);
            break;
        case ANT_MODE_RETURN_FOOD:
            DoFoodInR(x, y, attr);
            break;
        case ANT_MODE_DIG_IN:
            DoDigInR(x, y, attr, caste);
            break;
        case ANT_MODE_DIG_OUT:
        case ANT_MODE_RECRUIT:
        case ANT_MODE_ATTACK:
            DoDigOutR(x, y, attr);
            break;
        case ANT_MODE_EGG:
            SimEggR(x, y);
            break;
        case ANT_MODE_QUEEN:
            SimQueenR(x, y, caste, attr);
            break;
        case ANT_MODE_FIGHT:
            DoNestFightR(x, y);
            break;
        case ANT_MODE_ALARM:
        case ANT_MODE_DEFEND:
            DoDigOutR(x, y, attr);
            break;
        case ANT_MODE_REST:
            DoRestR(x, y, attr);
            break;
        case ANT_MODE_REPRODUCTIVE_LOITER:
            DoRandR(x, y, attr, caste);
            if (FlyAwayR > 100)
                RlistM[Tindex] = ANT_MODE_REPRODUCTIVE_EXIT;
            break;
        case ANT_MODE_REPRODUCTIVE_EXIT:
            DoDigOutR(x, y, attr);
            break;
        case ANT_MODE_REPRODUCTIVE_FLY:
            DoDigOutR(x, y, attr);
            break;
        case ANT_MODE_DROWN:
            DoDrownR(x, y, attr);
            break;
        default:
            DoRandR(x, y, attr, caste);
            break;
        }
    } else {
        task = RlistM[Tindex];
        TemBModePop[task]++;
        if (attr < 8) {
            RlistT[Tindex] = 0;
            LifeR[RlistX[Tindex]][RlistY[Tindex]] = 0;
            return;
        }
        if (attr > 0x6f) {
            DoNestFightR(x, y);
            return;
        }
        caste = LifeR[x][y];
        if (caste > 0x80 && caste < 0xe8 && (i = FindInRList(x, y, caste)) >= 0) {
            if (caste > 0xdf)
                KillTailR(i);
            if (caste < 0x88) {
                RlistM[Tindex] = ANT_MODE_RETURN_FOOD;
                RlistT[Tindex] |= 8;
                LifeR[x][y] = RlistT[Tindex];
                RlistT[i] = 0;
            } else {
                t = GetWinner(RlistT[i], attr);
                RlistT[Tindex] = 0;
                RlistS[i] = t;
                LifeR[x][y] = RlistT[i] = (t & ANT_COLONY_RED_BIT) + 0x70;
                RlistM[i] = ANT_MODE_FIGHT;
            }
            return;
        }
        switch (task) {
        case ANT_MODE_RECRUIT:
            if (MePlane == 3)
                StayInR(x, y, attr);
            else
                RaidOutR(x, y, attr);
            break;
        case ANT_MODE_ATTACK:
            RaidInR(x, y, attr);
            break;
        default:
            RaidOutR(x, y, attr);
            break;
        }
    }
}

/* A black raider steals red food underfoot and switches to return-food mode; otherwise
 * take S(3) for its first move, then seek decreasing exit potential with S tie breaks
 * and optional S(8) fallback. Failed movement changes to nest mode; writes list and
 * Life. */
void far RaidInR(int x, int y, int dirHint)
{
    int dir;

    if (MapR[x][y] >= 0x10 && MapR[x][y] <= 0x13) {
        StealFoodR(x, y);
        RlistM[Tindex] = ANT_MODE_RETURN_FOOD;
        RlistT[Tindex] |= 8;
        LifeR[x][y] = RlistT[Tindex];
        return;
    }
    if (TryMoveDirR(x, y, (SRand1(3) + dirHint - 2) & 7))
        return;
    dir = GetEnterDirR(x, y, dirHint & ANT_DIRECTION_MASK);
    if (dir < 0)
        dir = SRand1(8);
    if (TryMoveDirR(x, y, dir))
        return;
    RlistM[Tindex] = ANT_MODE_NEST;
    LifeR[x][y] = RlistT[Tindex];
}

/* Keep a black recruit in the red nest while its player is there: steal food or take
 * S(3) for a forward-biased move, then inward-gradient/S(8) fallback. Unlike RaidInR,
 * failure does not change mode; update facing and Life. */
void far StayInR(int x, int y, int dirHint)
{
    int dir;

    if (MapR[x][y] >= 0x10 && MapR[x][y] <= 0x13) {
        StealFoodR(x, y);
        RlistM[Tindex] = ANT_MODE_RETURN_FOOD;
        RlistT[Tindex] |= 8;
        LifeR[x][y] = RlistT[Tindex];
        return;
    }
    dir = (SRand1(3) + dirHint - 2) & 7;
    RlistT[Tindex] = (RlistT[Tindex] & ANT_TYPE_WITHOUT_DIRECTION_MASK) | dir;
    if (TryMoveDirR(x, y, dir))
        return;
    dir = GetEnterDirR(x, y, dirHint & ANT_DIRECTION_MASK);
    if (dir < 0)
        dir = SRand1(8);
    if (TryMoveDirR(x, y, dir))
        return;
    LifeR[x][y] = RlistT[Tindex];
}

/* Move a raider toward a red-nest exit, using S(8) if no exit gradient and another S(8)
 * if the first move fails. Exit selection and movement helpers may consume further S or
 * transfer to the surface. */
void far RaidOutR(int x, int y, int attr)
{
    int dir;

    dir = GetExitDirR(x, y, 8);
    if (dir == 0)
        dir = SRand8();
    else
        dir--;
    if (TryMoveDirR(x, y, dir) == 0) {
        if (TryMoveDirR(x, y, SRand8()) == 0)
            LifeR[x][y] = RlistT[Tindex];
    }
}

/* Check same-tile combat, refresh Life, then take S(20) to choose a new mode on zero;
 * otherwise nonzero silly-sounds storage admits a rest balloon and its additional S
 * draws. */
void far DoRestR(int x, int y, int attacker)
{
    int type;

    if (CheckNestFightR(x, y, attacker))
        return;
    LifeR[x][y] = RlistT[Tindex];
    if (SRand1(20) == 0) {
        type = RlistT[Tindex];
        RlistM[Tindex] = GetNewMode((type & ANT_CASTE_MASK) >> 3, type);
        return;
    }
    if (SillySoundsOptionStorage != 0)
        RestBalloons(x, y, 3);
}

/* Resume a caste mode on terrain below 0x14; otherwise draw S(3) for orientation and
 * S(100) for death. Update the current attribute/Life and the dead ant's colony
 * expiration counter. */
void far DoDrownR(int x, int y, int attr)
{
    if (MapR[x][y] < 0x14) {
        RlistM[Tindex] = GetNewModeR((attr & ANT_CASTE_MASK) >> 3);
        return;
    }
    attr = ((SRand1(3) + attr - 1) & 7) | (attr & ANT_TYPE_WITHOUT_DIRECTION_MASK);
    RlistT[Tindex] = attr;
    LifeR[x][y] = attr;
    if (SRand1(100) == 0) {
        RlistT[Tindex] = LifeR[x][y] = 0;
        if (attr & ANT_COLONY_RED_BIT)
            RAntsExpired++;
        else
            BAntsExpired++;
    }
}

/* Take S(32) once to reconsider a red resident's mode, then check combat and try its
 * current heading; failed movement takes S(8) for one retry. Helpers can fight or leave
 * the nest. */
void far DoRandR(int x, int y, int attr, int modeArg)
{
    if (SRand32() == 0)
        RlistM[Tindex] = GetNewModeR(modeArg);
    if (CheckNestFightR(x, y, attr))
        return;
    if (TryMoveDirR(x, y, attr & ANT_DIRECTION_MASK))
        return;
    TryMoveDirR(x, y, SRand8());
}

static unsigned char near nestFightMode[16] = {
    1, 1, 1, 3, 0, 5, 2, 3, 0, 5, 0, 0, 9, 9, 10, 0
};

/* Take S(7) for the fight marker and S(16) for completion each call. Restore saved
 * survivor and rebuild a queen tail if needed; black survivors attack, red survivors use
 * the fixed caste-mode table. Incomplete fights can request S-consuming balloons. */
void far DoNestFightR(int x, int y)
{
    RlistT[Tindex] = (RlistT[Tindex] & ANT_TYPE_WITHOUT_DIRECTION_MASK) + SRand1(7);
    LifeR[x][y] = RlistT[Tindex];
    if (SRand16() == 0) {
        RlistT[Tindex] = LifeR[x][y] = RlistS[Tindex];
        if ((RlistT[Tindex] & ANT_CASTE_MASK) == 0x60)
            MakeNewTailR(Tindex);
        if (!(RlistT[Tindex] & ANT_COLONY_RED_BIT))
            RlistM[Tindex] = ANT_MODE_ATTACK;
        else
            RlistM[Tindex] = nestFightMode[(RlistT[Tindex] & ANT_CASTE_MASK) >> 3];
    } else if (SillySoundsOptionStorage != 0)
        FightBalloons(x, y, 3);
}

/* Detect a black/player occupant on a red-nest tile. A found black defender gets a fight
 * marker, saved winner and fight mode through GetWinner (one R(10) unless invincible);
 * player encounters invoke YellowFight. Return whether combat was admitted. */
int far CheckNestFightR(int x, int y, int attacker)
{
    int ant;
    int index;
    int winner;

    ant = LifeR[x][y];
    if (ant > 7 && ant < 0x68) {
        index = FindInRList(x, y, ant);
        if (index >= 0) {
            winner = GetWinner(ant, attacker);
            RlistS[index] = winner;
            RlistT[index] = (winner & ANT_COLONY_RED_BIT) + 0x70;
            LifeR[x][y] = (winner & ANT_COLONY_RED_BIT) + 0x70;
            RlistM[index] = ANT_MODE_FIGHT;
            return 1;
        }
    } else if (IsYellowAnt(ant) && MeColor == 0) {
        YellowFight(3, Tindex);
        return 1;
    }
    return 0;
}

/* Try to create/increase a red-nest food tile through 0x13; always increment FoodR and
 * clear the current ant's carrying bit even if terrain placement fails. Return only
 * tile-placement success. */
int far DropFoodR(int x, int y)
{
    int level;
    int result;

    result = 0;
    level = MapR[x][y];
    if (level < 16) {
        MapR[x][y] = 16;
        result = 1;
    } else if (level < 19) {
        MapR[x][y]++;
        result = 1;
    }
    ++FoodR;
    if (RlistT[Tindex] & 8)
        RlistT[Tindex] -= 8;
    return result;
}

/* Age a red egg on Cycle mask 31 only at RpopT==1, otherwise 127. At hatch draw S(8)
 * into the strategy caste table and select its mode through GetNewModeR; clear S and
 * update list/Life. Nonhatching eggs may admit S-consuming balloons. */
void far SimEggR(int x, int y)
{
    int attr;
    int mode;
    int mask;

    attr = RlistT[Tindex];
    mode = -1;
    if (RpopT == 1)
        mask = 0x1f;
    else
        mask = 0x7f;
    if (!(Cycle & mask)) {
        attr++;
        if ((attr & 0xf) == 8) {
            mode = CasteTabC[((StrategicModeR % 7) << 3) + SRand8()];
            attr = (mode << 3) + 0x82;
            RlistM[Tindex] = GetNewModeR(mode);
        }
    }
    if (SillySoundsOptionStorage != 0 && mode < 0)
        EggBalloons(x, y, 3);
    LifeR[x][y] = attr;
    RlistT[Tindex] = attr;
    RlistS[Tindex] = 0;
}

/* Advance red queen integrity, movement, starvation and egg laying. Head takes S(64)
 * once; eligible tail takes S(128) every 16 cycles against HealthR, then places an egg
 * and charges feeding. Writes queen/list/Life state and admits dialogs/balloons; helpers
 * add S. */
void far SimQueenR(int x, int y, int caste, int attr)
{
    int type;
    int nx;
    int ny;

    if (caste == ANT_CASTE_QUEEN_HEAD) {
        if (SRand64() == 0) {
            if (HealthR == 0) {
                LifeR[x][y] = RlistT[Tindex] = 0;
                PictStrnDialog(0, STR_RED_QUEEN_STARVED, 1);
                return;
            }
            if (QueenMoveR(x, y, attr))
                return;
        }
        type = RlistT[Tindex];
        if (LostTailR(x, y, type)) {
            type = 0;
            RlistT[Tindex] = 0;
            RedQueens--;
        }
        LifeR[x][y] = type;
        if (SillySoundsOptionStorage != 0)
            QueenBalloons(x, y, 3);
    } else if (caste == ANT_CASTE_QUEEN_TAIL) {
        type = RlistT[Tindex];
        LifeR[x][y] = type;
        if (RedQueens > 0 && LostHeadR(x, y, type)) {
            RedQueens--;
            LifeR[x][y] = RlistT[Tindex] = 0;
            return;
        }
        nx = x + Dx8[(attr ^ 0xfc) & 7];
        ny = y + Dy8[(attr ^ 0xfc) & 7];
        if (InNestBounds(nx, ny)) {
            LastRedEgg[0] = nx;
            LastRedEgg[1] = ny;
            if ((Cycle & 0xf) == 0 && SRand128() <= HealthR) {
                PlaceEggR(nx, ny, 0x81);
                DecEatR();
            }
        }
    }
}

/* Move a red queen head toward the dug-tile centroid and relocate its matching tail into
 * the old head tile. GetBestDir -2 takes S(8), -1 stops; reject northward headings near
 * the top. TryMoveDirR can transfer out of the nest. */
int far QueenMoveR(int x, int y, int dirHint)
{
    int dir;
    int newRow;
    int newCol;
    int opp;
    int index;

    dir = GetBestDir(3, x, y, TileMassXR, TileMassYR);
    if (dir < 0) {
        if (dir == -1)
            return 0;
        dir = SRand8();
    }
    if (y < 3 && (dir > 5 || dir < 3))
        return 0;
    if (TryMoveDirR(x, y, dir) != 0) {
        opp = (dirHint ^ 0xfc) & 7;
        newCol = x + Dx8[opp];
        newRow = y + Dy8[opp];
        LifeR[newCol][newRow] = 0;
        index = FindInRList(newCol, newRow, (dirHint & ANT_DIRECTION_MASK) + 0xe8);
        if (index >= 0 && RlistT[index] != 0) {
            RlistX[index] = x;
            RlistY[index] = y;
            RlistT[index] = dir - 0x18;
            LifeR[x][y] = dir - 0x18;
        }
        return 1;
    }
    return 0;
}

/* Append a queen-tail segment one tile behind the indexed red-nest head with attribute+8
 * and queen mode; the list-capacity helper may refuse it. */
void far MakeNewTailR(int index)
{
    unsigned char type;
    int direction;
    int life;
    int column;

    type = RlistT[index];
    direction = type & ANT_DIRECTION_MASK;
    direction ^= 4;
    life = RlistX[index] + Dx8[direction];
    column = RlistY[index] + Dy8[direction];
    AddAntToRList(life, column, type + 8, 9, 0);
}

/* Clear the indexed red-nest list attribute and its Life cell; no tail search or
 * population-counter update is performed here. */
void far KillTailR(int index)
{
    RlistT[index] = 0;
    LifeR[RlistX[index]][RlistY[index]] = 0;
}

/* Test for the expected queen head one step forward, accepting either the Life byte or
 * an exact-coordinate/attribute red-list match; return one if neither exists. */
int far LostHeadR(int x, int y, int attr)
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
    cell = LifeR[newX][newY];
    if (cell == headMarker)
        return 0;
    if (FindInRList(newX, newY, headMarker) >= 0)
        return 0;
    return 1;
}

/* Test for the expected queen tail one step backward, accepting either the Life byte or
 * an exact-coordinate/attribute red-list match; return one if neither exists. */
int far LostTailR(int x, int y, int attr)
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
    cell = LifeR[newX][newY];
    if (cell == tailMarker)
        return 0;
    if (FindInRList(newX, newY, tailMarker) >= 0)
        return 0;
    return 1;
}

/* Move current Tindex to a valid neighbour with terrain below 0x1c, overwriting
 * occupancy; a step above row one delegates to GetOutR. Write list coordinates/attribute
 * and Life; no direct RNG, but exits consume S. */
int far TryMoveDirR(int x, int y, int dir)
{
    int dx;
    int dy;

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
        return GetOutR(x);
    if (MapR[dx][dy] >= 0x1c)
        return 0;
    LifeR[dx][dy] = RlistT[Tindex] & ANT_TYPE_WITHOUT_DIRECTION_MASK | dir;
    LifeR[x][y] = 0;
    RlistX[Tindex] = dx;
    RlistY[Tindex] = dy;
    RlistT[Tindex] = LifeR[dx][dy];
    return 1;
}

/* Handle red egg carrying and nursing: S(4) gates egg deposition, inward steering and
 * pickup/feeding work, with S(8) random fallback. Deposits create attribute 0x82 rather
 * than preserving carried age; pickups remove the egg entry. Update list/Life/food;
 * helpers add S and excavation effects. */
void far DoNestingR(int x, int y, int attr, int caste)
{
    int dir;
    int ant;
    int index;

    dir = attr & ANT_DIRECTION_MASK;
    if (caste == ANT_CASTE_WORKER_WITH_EGG) {
        if (SRand4() == 0 && MapR[x][y] < 0x10) {
            RlistT[Tindex] += 8;
            LifeR[x][y] = RlistT[Tindex];
            PlaceEggR(x, y, 0x82);
            RlistS[Tindex] = 0;
            RlistM[Tindex] = GetNewModeR(caste);
            return;
        }
        if (SRand4() == 0 || (dir = GetEnterDirR(x, y, attr & ANT_DIRECTION_MASK)) < 0)
            dir = SRand8();
    } else if (caste == ANT_CASTE_WORKER) {
        if (SRand4() == 0) {
            ant = LifeR[x][y];
            if (ant != 0 && (ant & 0x7f) < 8) {
                if ((index = FindInRList(x, y, ant)) >= 0) {
                    RlistT[index] = 0;
                    RlistT[Tindex] -= 8;
                    return;
                }
            } else if (SRand1(100) > HealthR)
                TryEatFoodR(x, y);
            else
                RlistM[Tindex] = GetNewModeR(caste);
        }
        if (SRand4() != 0)
            dir = attr & ANT_DIRECTION_MASK;
        else
            dir = SRand8();
    } else
        RlistM[Tindex] = GetNewModeR(caste);
    if (TryMoveDirR(x, y, dir) == 0)
        TryMoveDirR(x, y, SRand8());
}

/* Consume only red food tiles 0x10..0x13, decrement positive FoodR and add five to
 * EatCountR; exceeding the population threshold raises HealthR up to 100. Exhaustion
 * takes S(8); parameter names y,x still index the first/second axes respectively. */
void far TryEatFoodR(int y, int x)
{
    int threshold;
    int level;

    level = MapR[y][x];
    if (level < 0x10 || level > 0x13)
        return;
    if (level == 0x10)
        MapR[y][x] = SRand8();
    else
        MapR[y][x]--;
    if (FoodR > 0)
        FoodR--;
    threshold = (RpopT + CastePopR[2]) >> 4;
    EatCountR += 5;
    if (threshold < EatCountR) {
        EatCountR = 0;
        if (HealthR < 100)
            HealthR++;
    }
}

/* Consume one assumed red food unit without checking the tile range; draw S(8) only at
 * 0x10. Decrement positive FoodR and use the EatCountR population threshold to increase
 * colony health. */
void far EatFoodR(int x, int y)
{
    if (MapR[x][y] == 0x10)
        MapR[x][y] = SRand8();
    else
        MapR[x][y]--;
    if (FoodR > 0)
        FoodR--;
    EatCountR += 5;
    if ((RpopT + CastePopR[2]) >> 4 < EatCountR) {
        EatCountR = 0;
        if (HealthR < 100)
            HealthR++;
    }
}

/* Remove an assumed red food unit without improving health; decrement positive FoodR and
 * take S(8) only when exposing floor from tile 0x10. */
void far StealFoodR(int x, int y)
{
    if (MapR[x][y] == 0x10)
        MapR[x][y] = SRand8();
    else
        MapR[x][y]--;
    if (FoodR > 0)
        FoodR--;
}

/* Charge one EatCountR unit; on underflow reload RpopT>>5 and reduce positive HealthR.
 * No RNG draw or AlwaysHealthy exemption. */
void far DecEatR(void)
{
    --EatCountR;
    if (EatCountR < 0) {
        EatCountR = RpopT >> 5;
        if (HealthR > 0)
            --HealthR;
    }
}

/* Carry food down decreasing red exit potential, with S tie breaks and one S(16) if a
 * direction exists. Otherwise deposit, take S(100) against HealthR for eating and select
 * a mode. Movement can fight or leave the nest; update list/Life/food and delegated RNG. */
void far DoFoodInR(int x, int y, int attr)
{
    int dir;
    int newattr;
    int nx;
    int ny;

    dir = GetEnterDirR(x, y, attr & ANT_DIRECTION_MASK);
    if (dir < 0 || SRand16() == 0) {
        DropFoodR(x, y);
        if (SRand1(100) > HealthR)
            EatFoodR(x, y);
        RlistM[Tindex] = GetNewModeR((attr & ANT_CASTE_MASK) >> 3);
        return;
    }
    newattr = (attr & ANT_TYPE_WITHOUT_DIRECTION_MASK) | dir;
    LifeR[x][y] = newattr;
    RlistT[Tindex] = newattr;
    nx = x + Dx8[dir];
    ny = y + Dy8[dir];
    if (nx > 0x3f || nx < 0 || ny > 0x3f)
        return;
    if (ny < 1) {
        GetOutR(x);
        return;
    }
    if (MapR[nx][ny] >= 0x30)
        return;
    LifeR[x][y] = 0;
    if (CheckNestFightR(nx, ny, newattr))
        return;
    newattr = (RlistT[Tindex] & ANT_TYPE_WITHOUT_DIRECTION_MASK) | dir;
    RlistT[Tindex] = newattr;
    LifeR[nx][ny] = newattr;
    RlistX[Tindex] = nx;
    RlistY[Tindex] = ny;
}

/* Steer workers/soldiers inward, excavate dirt into a carried load and switch to dig-out
 * mode. A move draws S(64) for feeding at the OLD tile and S(4) for exit-potential
 * refresh; tile 0x14 transfers into the black list with one S(8) facing.
 * Steering/digging/combat add RNG; saved lists and terrain change. */
void far DoDigInR(int x, int y, int attr, int caste)
{
    int dir;
    int newattr;
    int nx;
    int ny;

    if (caste != ANT_CASTE_WORKER && caste != ANT_CASTE_SOLDIER) {
        RlistM[Tindex] = GetNewModeR(caste);
        return;
    }
    dir = GetEnterDirR(x, y, attr & ANT_DIRECTION_MASK);
    if (dir < 0)
        dir = SRand8();
    newattr = (attr & ANT_TYPE_WITHOUT_DIRECTION_MASK) | dir;
    LifeR[x][y] = newattr;
    RlistT[Tindex] = newattr;
    if (y == 0x3f) {
        RlistM[Tindex] = GetNewModeR(caste);
        return;
    }
    ny = y + Dy8[dir];
    nx = x + Dx8[dir];
    if (nx > 0x3f || nx < 0 || ny > 0x3f)
        return;
    if (ny < 1) {
        GetOutR(x);
        return;
    }
    if (MapR[nx][ny] >= 0x30)
        return;
    if (IsItDirt(MapR[nx][ny])) {
        if (DigTileThemR(nx, ny)) {
            RlistT[Tindex] += 0x18;
            RlistM[Tindex] = ANT_MODE_DIG_OUT;
            myBeginSound(SND_NEST_ENTRANCE, 0, 0);
        } else {
            RlistM[Tindex] = ANT_MODE_RANDOM;
            return;
        }
    }
    LifeR[x][y] = 0;
    if (CheckNestFightR(nx, ny, newattr))
        return;
    newattr = (RlistT[Tindex] & ANT_TYPE_WITHOUT_DIRECTION_MASK) | dir;
    RlistT[Tindex] = newattr;
    LifeR[nx][ny] = newattr;
    RlistX[Tindex] = nx;
    RlistY[Tindex] = ny;
    if (SRand64() > HealthR)
        TryEatFoodR(x, y);
    if (SRand4() == 0)
        FixExitMapR(nx, ny);
    if (MapR[nx][ny] == 0x14) {
        LifeR[nx][ny] = RlistT[Tindex] = 0;
        /* constant-left comparison: `(newattr & 0x7f) < 0x30 ? ...` lays the 0xb0 arm out first
           (jl), `0x30 > (newattr & 0x7f)` gives the original jge / 0x90-arm-first layout */
        AddAntToBList(nx, ny, newattr = 0x30 > (newattr & 0x7f) ? SRand8() + 0x90 : SRand8() + 0xb0, 3, 0);
        LifeB[nx][ny] = newattr;
    }
}

/* Follow red exit potential or use RandTurn when absent. A blocked wet/obstacle tile
 * weakens nonzero potential and resets eligible castes to digging. Successful movement
 * takes S(64) for feeding at the OLD tile; exit, steering and combat helpers add RNG. */
void far DoDigOutR(int x, int y, int attr)
{
    int dir;
    int newattr;
    int nx;
    int ny;
    int caste;

    dir = GetExitDirR(x, y, attr & ANT_DIRECTION_MASK);
    if (dir > 0)
        dir--;
    else
        dir = RandTurn(attr & ANT_DIRECTION_MASK);
    newattr = (attr & ANT_TYPE_WITHOUT_DIRECTION_MASK) | dir;
    LifeR[x][y] = newattr;
    RlistT[Tindex] = newattr;
    nx = x + Dx8[dir];
    ny = y + Dy8[dir];
    if (nx < 0 || nx > 0x3f || ny > 0x3f)
        return;
    if (ny < 1) {
        GetOutR(x);
        return;
    }
    if (MapR[nx][ny] >= 0x30) {
        if (ExitMapR[x][y] != 0)
            ExitMapR[x][y]--;
        caste = (attr & ANT_CASTE_MASK) >> 3;
        if (caste == ANT_CASTE_WORKER_WITH_DIRT || caste == ANT_CASTE_SOLDIER_WITH_DIRT) {
            RlistT[Tindex] -= 0x18;
            RlistM[Tindex] = ANT_MODE_DIG_IN;
        }
        if (caste == ANT_CASTE_WORKER || caste == ANT_CASTE_SOLDIER)
            RlistM[Tindex] = ANT_MODE_DIG_IN;
        return;
    }
    if (IsItDirt(MapR[nx][ny]))
        return;
    LifeR[x][y] = 0;
    if (CheckNestFightR(nx, ny, newattr))
        return;
    RlistT[Tindex] = LifeR[nx][ny] = (RlistT[Tindex] & ANT_TYPE_WITHOUT_DIRECTION_MASK) | dir;
    RlistX[Tindex] = nx;
    RlistY[Tindex] = ny;
    if (SRand64() > HealthR)
        TryEatFoodR(x, y);
}

/* At a top-row hole transfer current ant to surface with one S(8), creating missing hole
 * correspondence if needed. Otherwise weaken top exit potential, take S(2) for a side
 * dig and S(8) for movement retry; digging/exits add S. Return success only for a
 * completed surface transfer. */
int far GetOutR(int x)
{
    int raw;

    if (MapR[x][0] == 0x18) {
        raw = RlistT[Tindex];
        RlistT[Tindex] = 0;
        if (HoleMapR[x] == 0)
            MakeNewHoleR(x);
        if (ExitHole(HoleMapR[x], x, SRand8() + (raw & ANT_TYPE_WITHOUT_DIRECTION_MASK),
                        RlistM[Tindex], RlistS[Tindex]) != 0) {
            LifeR[x][1] = 0;
            return 1;
        }
        RlistT[Tindex] = raw;
        RlistM[Tindex] = ANT_MODE_RANDOM;
        return 0;
    }
    if (ExitMapR[x][0] != 0)
        ExitMapR[x][0]--;
    if (SRand2() != 0) {
        if (x > 0 && IsItDirt(MapR[x - 1][1]) != 0)
            DigTileThemR(x - 1, 1);
    } else {
        if (x < 0x3f && IsItDirt(MapR[x + 1][1]) != 0)
            DigTileThemR(x + 1, 1);
    }
    TryMoveDirR(x, 1, SRand8());
    return 0;
}
