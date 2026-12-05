/*
 * Runs the main ant simulation and the surface ant list. It advances scent, feeding,
 * reproduction, foraging, recruitment, combat and nest transitions.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 0894; complete original translation unit.
 * Windows: SIMANT1, from recorded function pairs in the Windows symbol inventory.
 *
 * Declaration order and count, including earlier locals, select /Og operand
 * order (for example tile ^ attribute); retain the verified declarations.
 */

#include "ant_ids.h"
extern int far SRand1(unsigned range);
extern int far SRand2(void);
extern int far SRand4(void);
extern int far SRand8(void);
extern int far SRand16(void);
extern int far SRand32(void);
extern int far SRand256(void);

extern int far Cycle;
extern unsigned long far GameTime;
extern int far SillySoundsOptionStorage;
extern int far FightBalloonCnt;
extern int far RestBalloonCnt;
extern int far QueenBalloonCnt;
extern int far EggBalloonCnt;
#include "point.h"
typedef struct Point Point;

extern Point far LastFightPnt;
extern Point far LastRestPnt;
extern Point far LastQueenPnt;
extern Point far LastEggPnt;
extern int far IsGameOver;
extern int far gGameNeedsSaving;
extern int far TemBModePop[20];
extern int far TemRModePop[20];
extern int far FlyAwayB;
extern int far FlyAwayR;
extern int far ModePopB[6];
extern int far ModePopR[6];
extern int far AlwaysHealthy;
extern int far HealthB;
extern int far HealthR;
extern int far CurGameType;
extern int far NextFeed;
extern int far FoodA;
extern int far ListIndexA;
extern int far Tindex;
extern unsigned char far AlistT[];
extern unsigned char far AlistY[];
extern unsigned char far AlistX[];
extern long far BAntsExpired;
extern unsigned char far AlistM[];
extern unsigned char far LifeA[128][64];
extern signed char far Dy8[8];
extern signed char far Dx8[8];
extern unsigned char far PherMapRN[64][32];
extern unsigned char far PherMapBN[64][32];
extern int far SwarmCntB;
extern int far SwarmCntR;
extern int far QueenStorageB;
extern int far QueenStorageR;
extern unsigned char far MapA[128][64];
extern int far Barrier;
extern unsigned char far AlistS[];
extern int far MeColor;
extern int far MeWantFood;
extern signed char far TurnTab[8][8];
extern unsigned char far PherMapA[64][32];
extern int far ListIndexB;
extern unsigned char far HoleMapB[];
extern int far ListIndexR;
extern unsigned char far HoleMapR[];
extern int far Invincible;
extern long far RAntsKilled;
extern int far BlackLost;
extern long far BAntsKilled;
extern int far RedLost;
extern int far DdPtr;
extern unsigned char far DeadX[100];
extern unsigned char far DeadY[100];
extern int far TERRAINset;
/* Sixteen little-endian word predicates in 32 stored bytes (tables.c),
 * true only for castes 1/3/5/7/9. UnCarryCaste is byte-indexed. */
extern int far IsCarryCaste[16];
extern signed char far UnCarryCaste[];

extern void far DoSimYard(void);
extern void far DoWater(void);
extern void far DoAntLions(void);
extern void far MoveSpider(void);
extern void far DoPillar(void);
extern void far GetStrategy(void);
extern void far DoAntSimB(void);
extern void far DoAntSimR(void);
extern void far DoAntSimY(void);
extern void far DoAntMoveY(void);
extern void far Feedback(void);
extern void far EndGameDialog(int a);
extern void far CompactListA(void);
extern void far FullCount(void);
extern void far HistUpdate(void);
extern void far SmoothAlarm(void);
extern void far CompactListB(void);
extern void far FillHolesBN(void);
extern void far ColonySmellBN(void);
extern void far ColonySmellBT(void);
extern void far CompactListR(void);
extern void far FillHolesRN(void);
extern void far ColonySmellRN(void);
extern void far ColonySmellRT(void);
extern void far MakeRedInitiator(void);
extern void far AddFood(int count, int sound);
extern void far DoRedInitiator(int index);
extern int far FindInAList(int x, int y);
extern void far RestBalloons(int x, int y, int a);
extern void far InvalQueenStorageDisp(void);
extern int far GetRandDir(int x, int y, int dir);
extern void far PickupFoodA(int x, int y);
extern void far JamScentRN(int x, int y, int level);
extern void far JamScentBN(int x, int y, int level);
extern void far DecTSmell(int x, int y, int colour);
extern int far IsYellowAnt(int value);
extern void far YellowFight(int a, int index);
extern void far DoTroph(int x, int y, int dir);
extern int far GetNewMode(int caste, int type);
extern int far Bounce(int x, int y);
extern int far GetNestDir(int x, int y, int dir, int attribute);
extern int far GetAlarmDir(int x, int y, int dir);
extern int far GetForageDir(int x, int y, int dir, int attribute);
extern int far GetRedDefendDir(int x, int y, int dir);
extern int far GetDefendDir(int x, int y, int dir);
extern void far AddAntToBList(int x, int y, int type, int mode, int state);
extern void far AddAntToRList(int x, int y, int type, int mode, int state);
extern void far DigTileB(int x, int y);
extern void far DigTileR(int x, int y);
extern void far AlarmHere2(int x, int y, int level);
extern int far RRand(int range);
extern void far FightBalloons(int x, int y, int plane);
extern int far IsValidA(int x, int y);

void far DoSmells(void);
void far ClrModePop(void);
void far TallyModePop(void);
void far FeedAnts(void);
void far DoAntSimA(void);
void far SimEggA(int index);
void far SimQueenA(int index);
int far LostHeadA(int x, int y, int life);
void far DoRestAnt(int index);
void far DoRepoLoit(int index);
void far DoRepoExit(int index);
void far DoRepoFly(int index);
void far DoDefendNest(int index);
void far DoRandAntA(int index);
void far DoRandAntAA(int index);
void far DoDigOutAntA(int index);
void far DoToNestAnt(int index);
void far DoToAlarm(int index);
void far DoReturnFoodAnt(int index);
void far DoForageAnt(int index);
void far DoRecruitAnt(int index);
void far GoInNest(int x, int y, int index);
void far DoFightA(int index);
void far DeadAntHere(int x, int y, int type);
void far DoAttackAnt(int index);
int far IsItHole(int x, int y);
int far IsItFood(int tile);
int far RandTurn(int dir);
void far StartFightA(int index, int x, int y, int nx, int ny);
int far GetWinner(int a, int b);

/* Advance one game step: wrap Cycle after 4096 and increment GameTime; feed every 64
 * cycles and run the four scent phases every 32. Preserve yard/water/creatures/strategy,
 * surface/black/red/player, tally/movement/feedback order. Descendants consume S and R,
 * including sound and balloon paths; mark the game dirty after outcome handling. */
void far DoAntSim(void)
{
    if (++Cycle > 0x1000)
        Cycle = 0;
    GameTime++;
    if (SillySoundsOptionStorage == 1) {
        FightBalloonCnt = 0;
        RestBalloonCnt = 0;
        QueenBalloonCnt = 0;
        EggBalloonCnt = 0;
        LastFightPnt.y = -1;
        LastFightPnt.x = -1;
        LastRestPnt = LastFightPnt;
        LastQueenPnt = LastFightPnt;
        LastEggPnt = LastFightPnt;
    }
    if ((Cycle & 0x3f) == 0)
        FeedAnts();
    if ((Cycle & 0x1f) == 0)
        DoSmells();
    DoSimYard();
    DoWater();
    DoAntLions();
    MoveSpider();
    if (Cycle & 1)
        DoPillar();
    GetStrategy();
    ClrModePop();
    DoAntSimA();
    DoAntSimB();
    DoAntSimR();
    DoAntSimY();
    TallyModePop();
    DoAntMoveY();
    Feedback();
    if (IsGameOver)
        EndGameDialog(0);
    gGameNeedsSaving = 1;
}

/* Select one of four maintenance phases from Cycle bits 5..6: surface
 * compact/count/history/alarm, black compact/hole scent/decay, count/history/alarm, red
 * compact/hole scent/decay. Count/feedback descendants can change outcomes and consume
 * randomness; this is not only scent decay. */
void far DoSmells(void)
{
    switch ((Cycle & 0x60) >> 5) {
    case 0:
        CompactListA();
        FullCount();
        HistUpdate();
        SmoothAlarm();
        break;
    case 1:
        CompactListB();
        FillHolesBN();
        ColonySmellBN();
        ColonySmellBT();
        break;
    case 2:
        FullCount();
        HistUpdate();
        SmoothAlarm();
        break;
    case 3:
        CompactListR();
        FillHolesRN();
        ColonySmellRN();
        ColonySmellRT();
        break;
    }
}

/* Clear both 20-slot per-step mode tallies and decrement nonzero reproductive flight
 * countdowns before dispatch. */
void far ClrModePop(void)
{
    int i;

    for (i = 0; i < 20; i++) {
        TemBModePop[i] = 0;
        TemRModePop[i] = 0;
    }
    if (FlyAwayB)
        --FlyAwayB;
    if (FlyAwayR)
        --FlyAwayR;
}

/* Reduce this step's detailed mode tallies into six activity groups for each colony; if
 * no red initiator was counted, attempt conversion of a red surface ant. */
void far TallyModePop(void)
{
    ModePopB[0] = TemBModePop[2] + TemBModePop[3];
    ModePopB[1] = TemBModePop[4] + TemBModePop[5];
    ModePopB[2] = TemBModePop[1];
    ModePopB[3] = TemBModePop[7];
    ModePopB[4] = TemBModePop[12];
    ModePopB[5] = TemBModePop[6];
    ModePopR[0] = TemRModePop[2] + TemRModePop[3];
    ModePopR[1] = TemRModePop[4] + TemRModePop[5];
    ModePopR[2] = TemRModePop[1];
    ModePopR[3] = TemRModePop[7];
    ModePopR[4] = TemRModePop[12];
    ModePopR[5] = TemRModePop[6];
    if (TemRModePop[19] < 1)
        MakeRedInitiator();
}

/* Lower colony health once per feeding phase, honoring AlwaysHealthy only for black.
 * Outside experimental mode, replenish low surface stock through AddFood and then take
 * one S(50)+1 for NextFeed; AddFood has its own S draws and sound coupling. */
void far FeedAnts(void)
{
    if (AlwaysHealthy == 0) {
        if (--HealthB < 0)
            HealthB = 0;
    }
    if (--HealthR < 0)
        HealthR = 0;
    if (CurGameType == 3)
        return;
    if (FoodA >= NextFeed)
        return;
    AddFood(0x96, 1);
    NextFeed = SRand1(0x32) + 1;
}

/* Visit surface slots in descending Tindex order, including empty slots in the S(256)
 * mortality gate; a live gated slot draws S(32) against colony health. Dispatch
 * survivors by mode and tally them; surface deaths charge BAntsExpired even for red
 * ants. Handlers mutate lists, Life, terrain and scents and may draw both streams. */
void far DoAntSimA(void)
{
    int t;
    int mode;

    Tindex = ListIndexA;
    while (Tindex > 0) {
        Tindex--;
        if (SRand256() == 0) {
            t = AlistT[Tindex];
            if (t) {
                if (t & ANT_COLONY_RED_BIT)
                    t = HealthR;
                else
                    t = HealthB;
                if (SRand32() > t) {
                    DeadAntHere(AlistX[Tindex], AlistY[Tindex],
                                AlistT[Tindex] & ANT_COLONY_RED_BIT);
                    AlistT[Tindex] = 0;
                    /* DOS charges surface expiration to black even for a red ant. */
                    BAntsExpired++;
                }
            }
        }
        t = AlistT[Tindex];
        if (t == 0)
            continue;
        mode = AlistM[Tindex];
        if (t & ANT_COLONY_RED_BIT)
            TemRModePop[mode]++;
        else
            TemBModePop[mode]++;
        switch (mode) {
        case ANT_MODE_RANDOM:
            DoRandAntA(Tindex);
            break;
        case ANT_MODE_NEST:
        case ANT_MODE_DIG_IN:
            DoToNestAnt(Tindex);
            break;
        case ANT_MODE_FORAGE:
            DoForageAnt(Tindex);
            break;
        case ANT_MODE_RETURN_FOOD:
            DoReturnFoodAnt(Tindex);
            break;
        case ANT_MODE_DIG_OUT:
            DoDigOutAntA(Tindex);
            break;
        case ANT_MODE_RECRUIT:
            DoRecruitAnt(Tindex);
            break;
        case ANT_MODE_ATTACK:
            DoAttackAnt(Tindex);
            break;
        case ANT_MODE_EGG:
            SimEggA(Tindex);
            break;
        case ANT_MODE_QUEEN:
            SimQueenA(Tindex);
            break;
        case ANT_MODE_FIGHT:
            DoFightA(Tindex);
            break;
        case ANT_MODE_ALARM:
            DoToAlarm(Tindex);
            break;
        case ANT_MODE_DEFEND:
            DoDefendNest(Tindex);
            break;
        case ANT_MODE_REST:
            DoRestAnt(Tindex);
            break;
        case ANT_MODE_REPRODUCTIVE_LOITER:
            DoRepoLoit(Tindex);
            break;
        case ANT_MODE_REPRODUCTIVE_EXIT:
            DoRepoExit(Tindex);
            break;
        case ANT_MODE_REPRODUCTIVE_FLY:
            DoRepoFly(Tindex);
            break;
        case ANT_MODE_RED_INITIATOR:
            DoRedInitiator(Tindex);
            break;
        }
    }
}

/* Refresh surface egg occupancy and draw S(200) once; zero removes both the list
 * attribute and Life marker. Surface eggs do not hatch here. */
void far SimEggA(int index)
{
    int x;
    int y;
    unsigned char type;

    x = AlistX[index];
    y = AlistY[index];
    type = AlistT[index];
    LifeA[x][y] = type;
    if (SRand1(200) == 0) {
        AlistT[index] = 0;
        LifeA[x][y] = 0;
    }
}

/* Refresh a surface queen segment's Life marker; remove a tail if its forward head is
 * absent from both occupancy and the surface list. */
void far SimQueenA(int index)
{
    int x;
    int y;
    int type;

    x = AlistX[index];
    y = AlistY[index];
    type = AlistT[index];
    LifeA[x][y] = type;
    if ((type & 0x7f) > 0x67) {
        if (LostHeadA(x, y, type)) {
            LifeA[x][y] = 0;
            AlistT[index] = 0;
        }
    }
}

/* Return whether the forward queen head is absent; the DOS fallback accepts any live
 * surface-list entry at that tile, without requiring the expected head attribute. */
int far LostHeadA(int x, int y, int life)
{
    int row;
    int column;

    row = x + Dx8[life & ANT_DIRECTION_MASK];
    column = y + Dy8[life & ANT_DIRECTION_MASK];
    if (LifeA[row][column] - life == -8)
        return 0;
    if (FindInAList(row, column) >= 0)
        return 0;
    return 1;
}

/* Enter a hole immediately; otherwise draw S(4) once to resume foraging on zero, or
 * request a rest balloon when silly sounds equals one. Balloon admission may consume
 * additional S. */
void far DoRestAnt(int index)
{
    int x;
    int y;

    x = AlistX[index];
    y = AlistY[index];
    if (IsItHole(x, y) == 1)
        GoInNest(x, y, index);
    else if (SRand4() == 0)
        AlistM[index] = ANT_MODE_FORAGE;
    else if (SillySoundsOptionStorage == 1)
        RestBalloons(x, y, 1);
}

/* Draw S(2) once to choose plain wandering or nestward movement, then switch the current
 * Tindex to reproductive exit when its colony's flight countdown exceeds 100. Movement
 * helpers consume further S. */
void far DoRepoLoit(int index)
{
    if (SRand2())
        DoRandAntAA(index);
    else
        DoToNestAnt(index);
    if (AlistT[index] & ANT_COLONY_RED_BIT) {
        if (FlyAwayR > 100)
            AlistM[Tindex] = ANT_MODE_REPRODUCTIVE_EXIT;
    } else {
        if (FlyAwayB > 100)
            AlistM[Tindex] = ANT_MODE_REPRODUCTIVE_EXIT;
    }
}

/* Wander when home scent is at least 100, otherwise move nestward. A nonzero colony
 * flight countdown admits flight immediately at one, or on one S(countdown)==0; movement
 * helpers consume S first. */
void far DoRepoExit(int index)
{
    int scent;

    if (AlistT[index] & ANT_COLONY_RED_BIT)
        scent = PherMapRN[AlistX[index] >> 1][AlistY[index] >> 1];
    else
        scent = PherMapBN[AlistX[index] >> 1][AlistY[index] >> 1];
    if (scent < 100)
        DoToNestAnt(index);
    else
        DoRandAntAA(index);
    if (AlistT[index] & ANT_COLONY_RED_BIT) {
        if (FlyAwayR != 0 && (FlyAwayR == 1 || SRand1(FlyAwayR) == 0))
            AlistM[Tindex] = ANT_MODE_REPRODUCTIVE_FLY;
    } else {
        if (FlyAwayB != 0 && (FlyAwayB == 1 || SRand1(FlyAwayB) == 0))
            AlistM[Tindex] = ANT_MODE_REPRODUCTIVE_FLY;
    }
}

/* Draw S(32) once to remove an airborne reproductive when swarm capacity permits. In
 * Full Game increment the colony swarm and draw S(16) once for queen storage; black
 * storage also invalidates its display. */
void far DoRepoFly(int index)
{
    int red;

    red = AlistT[index] & ANT_COLONY_RED_BIT;
    if (SRand32() == 0) {
        if ((red == 0 && SwarmCntB < ANT_SWARM_LIMIT) || (red != 0 && SwarmCntR < ANT_SWARM_LIMIT)) {
            AlistT[index] = 0;
            LifeA[AlistX[index]][AlistY[index]] = 0;
            if (CurGameType == 2) {
                if (red == 0)
                    SwarmCntB++;
                else
                    SwarmCntR++;
                if (SRand16() == 0) {
                    if (red == 0) {
                        QueenStorageB++;
                        InvalQueenStorageDisp();
                    } else
                        QueenStorageR++;
                }
            }
        }
    }
}

/* Keep the ant near its own entrance scent: nestward below 110, plain wandering
 * otherwise. Delegated movement changes list/Life and consumes S. */
void far DoDefendNest(int index)
{
    int scent;

    if (AlistT[index] & ANT_COLONY_RED_BIT)
        scent = PherMapRN[AlistX[index] >> 1][AlistY[index] >> 1];
    else
        scent = PherMapBN[AlistX[index] >> 1][AlistY[index] >> 1];
    if (scent < 0x6e)
        DoToNestAnt(index);
    else
        DoRandAntAA(index);
}


/* Wander with food pickup, home-scent deposition, trail decay and colony/player
 * encounters. Direction/turn/mode helpers consume S; a successful move draws S(8) before
 * the worker/soldier forage test. Encounters can resolve combat with R and invoke player
 * animations. */
void far DoRandAntA(int index)
{
    int x;
    int y;
    int attribute;
    int tile;
    int flags;
    int caste;
    int dir;
    int nx;
    int ny;

    x = AlistX[index];
    y = AlistY[index];
    attribute = AlistT[index];
    if (IsItHole(x, y)) {
        GoInNest(x, y, index);
        return;
    }
    flags = attribute & ANT_TYPE_WITHOUT_DIRECTION_MASK;
    caste = (attribute & ANT_CASTE_MASK) >> 3;
    dir = GetRandDir(x, y, attribute & ANT_DIRECTION_MASK);
    nx = x + Dx8[dir];
    ny = y + Dy8[dir];
    tile = MapA[nx][ny];
    if (IsItFood(tile) == 1) {
        if (caste == ANT_CASTE_SOLDIER || caste == ANT_CASTE_WORKER) {
            AlistT[index] = dir | flags | 8;
            LifeA[x][y] = AlistT[index];
            AlistM[index] = ANT_MODE_RETURN_FOOD;
            PickupFoodA(nx, ny);
            AlistS[index] = 200;
            return;
        }
    } else if (tile > Barrier) {
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    tile = LifeA[nx][ny];
    if (tile == 0) {
        AlistT[index] = LifeA[nx][ny] = dir | flags;
        LifeA[x][y] = 0;
        AlistX[index] = nx;
        AlistY[index] = ny;
        if (AlistS[index] != 0) {
            AlistS[index]--;
            if (attribute & ANT_COLONY_RED_BIT)
                JamScentRN(nx, ny, AlistS[index]);
            else
                JamScentBN(nx, ny, AlistS[index]);
        }
        DecTSmell(nx, ny, attribute & ANT_COLONY_RED_BIT);
        if (SRand8() == 0 && (caste == ANT_CASTE_SOLDIER || caste == ANT_CASTE_WORKER))
            AlistM[index] = ANT_MODE_FORAGE;
        return;
    }
    if (IsYellowAnt(tile) == 1) {
        if ((MeColor ^ attribute) & ANT_COLONY_RED_BIT) {
            YellowFight(1, index);
            return;
        }
        if (MeWantFood == 1) {
            AlistT[index] = dir | flags;
            LifeA[x][y] = AlistT[index];
            DoTroph(x, y, dir);
        }
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    if (((tile ^ attribute) & ANT_COLONY_RED_BIT) == 0) {
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        AlistM[index] = GetNewMode(caste, attribute);
        return;
    }
    StartFightA(index, x, y, nx, ny);
}


/* Wander without food pickup or scent updates; enter holes, turn at barriers or allies
 * and fight enemies. Direction and blocked turns consume S through helpers; combat can
 * consume R and run player animations. */
void far DoRandAntAA(int index)
{
    int x;
    int y;
    int tile;
    int attribute;
    int flags;
    int dir;
    int nx;
    int ny;


    x = AlistX[index];
    y = AlistY[index];
    attribute = AlistT[index];
    if (IsItHole(x, y)) {
        GoInNest(x, y, index);
        return;
    }
    flags = attribute & ANT_TYPE_WITHOUT_DIRECTION_MASK;
    dir = GetRandDir(x, y, attribute & ANT_DIRECTION_MASK);
    nx = x + Dx8[dir];
    ny = y + Dy8[dir];
    if (MapA[nx][ny] > Barrier) {
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    tile = LifeA[nx][ny];
    if (tile == 0) {
        AlistT[index] = LifeA[nx][ny] = dir | flags;
        LifeA[x][y] = 0;
        AlistX[index] = nx;
        AlistY[index] = ny;
        return;
    }
    if (IsYellowAnt(tile) == 1) {
        if ((MeColor ^ attribute) & ANT_COLONY_RED_BIT) {
            YellowFight(1, index);
            return;
        }
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    if (((attribute ^ tile) & ANT_COLONY_RED_BIT) == 0) {
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    StartFightA(index, x, y, nx, ny);
}


/* Move a surface dirt carrier while laying home scent. Draw S(8) for steering before
 * Bounce, then another S(8) to discard dirt for eligible carriers; invalid castes change
 * mode. Barriers and occupants invoke S-based turns; list, Life and scent are updated. */
void far DoDigOutAntA(int index)
{
    int x;
    int y;
    int attribute;
    int flags;
    int digmode;
    int dirindex;
    int bdir;
    int nx;
    int ny;

    x = AlistX[index];
    y = AlistY[index];
    attribute = AlistT[index];
    flags = attribute & ANT_TYPE_WITHOUT_DIRECTION_MASK;
    digmode = (attribute & ANT_CASTE_MASK) >> 3;
    dirindex = TurnTab[attribute & ANT_DIRECTION_MASK][SRand8()];
    bdir = Bounce(x, y);
    if (bdir != 0)
        dirindex = (bdir - 1) & 7;
    nx = x + Dx8[dirindex];
    ny = y + Dy8[dirindex];
    if (digmode != 5 && digmode != 9) {
        AlistM[index] = GetNewMode(digmode, attribute);
        AlistS[index] = 0;
        return;
    }
    if (SRand8() == 0) {
        AlistT[index] -= 0x18;
        AlistM[index] = GetNewMode(digmode, attribute);
        AlistS[index] = 0;
        LifeA[x][y] = AlistT[index];
        return;
    }
    if (MapA[nx][ny] > Barrier) {
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    if (LifeA[nx][ny] == 0) {
        AlistT[index] = LifeA[nx][ny] = dirindex | flags;
        LifeA[x][y] = 0;
        AlistX[index] = nx;
        AlistY[index] = ny;
    } else {
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    if (AlistS[index] != 0) {
        AlistS[index]--;
        if (attribute & ANT_COLONY_RED_BIT)
            JamScentRN(nx, ny, AlistS[index]);
        else
            JamScentBN(nx, ny, AlistS[index]);
    }
}


/* Follow own-colony entrance scent, entering holes and taking food opportunistically.
 * Moves update list/Life and home scent; S is consumed by steering, pickup and collision
 * helpers, and enemy encounters can consume R or invoke player combat. */
void far DoToNestAnt(int index)
{
    int x;
    int y;
    int attribute;
    int tile;
    int flags;
    int caste;
    int dir;
    int nx;
    int ny;

    x = AlistX[index];
    y = AlistY[index];
    attribute = AlistT[index];
    if (IsItHole(x, y)) {
        GoInNest(x, y, index);
        return;
    }
    flags = attribute & ANT_TYPE_WITHOUT_DIRECTION_MASK;
    caste = (attribute & ANT_CASTE_MASK) >> 3;
    dir = GetNestDir(x, y, attribute & ANT_DIRECTION_MASK, attribute);
    nx = x + Dx8[dir];
    ny = y + Dy8[dir];
    tile = MapA[nx][ny];
    if (IsItFood(tile) == 1) {
        if (caste == ANT_CASTE_SOLDIER || caste == ANT_CASTE_WORKER) {
            AlistT[index] = dir | flags | 8;
            LifeA[x][y] = AlistT[index];
            AlistM[index] = ANT_MODE_RETURN_FOOD;
            PickupFoodA(nx, ny);
            AlistS[index] = 200;
            return;
        }
    } else if (tile > Barrier) {
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    tile = LifeA[nx][ny];
    if (tile == 0) {
        AlistT[index] = LifeA[nx][ny] = dir | flags;
        LifeA[x][y] = 0;
        AlistX[index] = nx;
        AlistY[index] = ny;
        if (AlistS[index] != 0) {
            AlistS[index]--;
            if (attribute & ANT_COLONY_RED_BIT)
                JamScentRN(nx, ny, AlistS[index]);
            else
                JamScentBN(nx, ny, AlistS[index]);
        }
        return;
    }
    if (IsYellowAnt(tile) == 1) {
        if ((MeColor ^ attribute) & ANT_COLONY_RED_BIT) {
            YellowFight(1, index);
            return;
        }
        if (MeWantFood == 1) {
            AlistT[index] = dir | flags;
            LifeA[x][y] = AlistT[index];
            DoTroph(x, y, dir);
        }
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    if (((tile ^ attribute) & ANT_COLONY_RED_BIT) == 0) {
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    StartFightA(index, x, y, nx, ny);
}


/* Follow alarm scent, enter holes and fight enemies. When the current alarm cell is zero
 * draw S(4) to reconsider mode; steering and turns draw further S, and combat can draw
 * R. Update list and Life on movement. */
void far DoToAlarm(int index)
{
    int x;
    int y;
    int tile;
    int attribute;
    int flags;
    int dir;
    int nx;
    int ny;

    x = AlistX[index];
    y = AlistY[index];
    attribute = AlistT[index];
    if (IsItHole(x, y)) {
        GoInNest(x, y, index);
        return;
    }
    flags = attribute & ANT_TYPE_WITHOUT_DIRECTION_MASK;
    if (PherMapA[x >> 1][y >> 1] == 0 && SRand4() == 0) {
        LifeA[x][y] = AlistT[index];
        AlistM[index] = GetNewMode((attribute & ANT_CASTE_MASK) >> 3, attribute);
        return;
    }
    dir = GetAlarmDir(x, y, attribute & ANT_DIRECTION_MASK);
    nx = x + Dx8[dir];
    ny = y + Dy8[dir];
    if (MapA[nx][ny] > Barrier) {
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    tile = LifeA[nx][ny];
    if (tile == 0) {
        AlistT[index] = LifeA[nx][ny] = dir | flags;
        LifeA[x][y] = 0;
        AlistX[index] = nx;
        AlistY[index] = ny;
        return;
    }
    if (IsYellowAnt(tile) == 1) {
        if ((MeColor ^ attribute) & ANT_COLONY_RED_BIT) {
            YellowFight(1, index);
            return;
        }
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    if (((tile ^ attribute) & ANT_COLONY_RED_BIT) == 0) {
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    StartFightA(index, x, y, nx, ny);
}


extern void far JamScentRT(int x, int y, int level);
extern void far JamScentBT(int x, int y, int level);

/* Carry food toward home and deposit decreasing trail scent. After S-based nest
 * steering, a nonbarrier destination overwrites Life without an occupancy check; update
 * surface coordinates and trail strength, or enter a nest hole. */
void far DoReturnFoodAnt(int index)
{
    int x;
    int y;
    int attribute;
    int flags;
    int ndir;
    int nx;
    int ny;

    x = AlistX[index];
    y = AlistY[index];
    attribute = AlistT[index];
    if (IsItHole(x, y)) {
        GoInNest(x, y, index);
        return;
    }
    flags = attribute & ANT_TYPE_WITHOUT_DIRECTION_MASK;
    ndir = GetNestDir(x, y, attribute & ANT_DIRECTION_MASK, attribute);
    nx = x + Dx8[ndir];
    ny = y + Dy8[ndir];
    if (MapA[nx][ny] > Barrier) {
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    AlistT[index] = LifeA[nx][ny] = ndir | flags;
    LifeA[x][y] = 0;
    AlistX[index] = nx;
    AlistY[index] = ny;
    if (AlistS[index] != 0) {
        AlistS[index]--;
        if (attribute & ANT_COLONY_RED_BIT)
            JamScentRT(nx, ny, AlistS[index]);
        else
            JamScentBT(nx, ny, AlistS[index]);
    }
}

/* After hole entry checks draw S(32) once for rest, then prioritize alarm and caste
 * correction before trail following. Pickups, turns and mode changes draw S on their
 * reached paths; collisions may draw R. Writes list/Life, food and scents; the failed-
 * gradient path passes already-halved coordinates to DecTSmell. */
void far DoForageAnt(int index)
{
    int x;
    int y;
    int attribute;
    int tile;
    int flags;
    int caste;
    int dir;
    int nx;
    int ny;

    x = AlistX[index];
    y = AlistY[index];
    attribute = AlistT[index];
    if (IsItHole(x, y)) {
        GoInNest(x, y, index);
        return;
    }
    if (SRand32() == 0) {
        AlistM[index] = ANT_MODE_REST;
        return;
    }
    flags = attribute & ANT_TYPE_WITHOUT_DIRECTION_MASK;
    caste = (attribute & ANT_CASTE_MASK) >> 3;
    if (PherMapA[x >> 1][y >> 1] != 0) {
        AlistM[index] = ANT_MODE_ALARM;
        return;
    }
    if (caste != ANT_CASTE_SOLDIER && caste != ANT_CASTE_WORKER) {
        AlistM[index] = GetNewMode(caste, attribute);
        AlistS[index] = 0;
        return;
    }
    dir = GetForageDir(x, y, attribute & ANT_DIRECTION_MASK, attribute);
    if (dir < 0) {
        if (SRand8())
            AlistM[index] = ANT_MODE_RANDOM;
        else
            AlistM[index] = GetNewMode(caste, attribute);
        AlistS[index] = 0;
        DecTSmell(x >> 1, y >> 1, attribute & ANT_COLONY_RED_BIT);
        return;
    }
    nx = x + Dx8[dir];
    ny = y + Dy8[dir];
    tile = MapA[nx][ny];
    if (IsItFood(tile) == 1) {
        AlistT[index] = dir | flags | 8;
        LifeA[x][y] = AlistT[index];
        AlistM[index] = ANT_MODE_RETURN_FOOD;
        PickupFoodA(nx, ny);
        AlistS[index] = 200;
        return;
    }
    if (tile > Barrier) {
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        if (SRand16() == 0) {
            AlistM[index] = GetNewMode(caste, attribute);
            AlistS[index] = 0;
        }
        return;
    }
    tile = LifeA[nx][ny];
    if (tile == 0) {
        AlistT[index] = LifeA[nx][ny] = dir | flags;
        LifeA[x][y] = 0;
        AlistX[index] = nx;
        AlistY[index] = ny;
        if (AlistS[index] != 0) {
            AlistS[index]--;
            if (attribute & ANT_COLONY_RED_BIT)
                JamScentRN(nx, ny, AlistS[index]);
            else
                JamScentBN(nx, ny, AlistS[index]);
        }
        DecTSmell(nx, ny, attribute & ANT_COLONY_RED_BIT);
        return;
    }
    if (IsYellowAnt(tile) == 1) {
        if ((MeColor ^ attribute) & ANT_COLONY_RED_BIT) {
            YellowFight(1, index);
            return;
        }
        if (MeWantFood == 1) {
            AlistT[index] = dir | flags;
            LifeA[x][y] = AlistT[index];
            DoTroph(x, y, dir);
        }
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    if (((tile ^ attribute) & ANT_COLONY_RED_BIT) == 0) {
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    StartFightA(index, x, y, nx, ny);
}

/* Move a recruit toward alarm, otherwise its colony leader's defence target. A barrier
 * takes one S(8); steering/turn helpers add S. Update list/Life or resolve enemy combat
 * with R/player animation; friendly hungry-player encounters request food sharing. */
void far DoRecruitAnt(int index)
{
    int x;
    int y;
    int tile;
    int attribute;
    int flags;
    int dir;
    int nx;
    int ny;

    x = AlistX[index];
    y = AlistY[index];
    attribute = AlistT[index];
    if (IsItHole(x, y)) {
        GoInNest(x, y, index);
        return;
    }
    flags = attribute & ANT_TYPE_WITHOUT_DIRECTION_MASK;
    if (PherMapA[x >> 1][y >> 1] != 0)
        dir = GetAlarmDir(x, y, attribute & ANT_DIRECTION_MASK);
    else if (attribute > 0x7f)
        dir = GetRedDefendDir(x, y, attribute & ANT_DIRECTION_MASK);
    else
        dir = GetDefendDir(x, y, attribute & ANT_DIRECTION_MASK);
    nx = x + Dx8[dir];
    ny = y + Dy8[dir];
    if (MapA[nx][ny] > Barrier) {
        AlistT[index] = SRand8() | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    tile = LifeA[nx][ny];
    if (tile == 0) {
        AlistT[index] = LifeA[nx][ny] = dir | flags;
        LifeA[x][y] = 0;
        AlistX[index] = nx;
        AlistY[index] = ny;
        return;
    }
    if (IsYellowAnt(tile)) {
        if ((MeColor ^ attribute) & ANT_COLONY_RED_BIT) {
            YellowFight(1, index);
            return;
        }
        if (MeWantFood) {
            AlistT[index] = dir | flags;
            LifeA[x][y] = AlistT[index];
            DoTroph(x, y, dir);
        }
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    if (((tile ^ attribute) & ANT_COLONY_RED_BIT) == 0) {
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    StartFightA(index, x, y, nx, ny);
}

/* Transfer a surface entry to black or red nest by surface X, using nest coordinates
 * (surfaceY,1) and direction 4. Compact at capacity and retain the surface entry if
 * still full; otherwise clear it and its Life marker. Entrance excavation can consume S. */
void far GoInNest(int x, int y, int index)
{
    if (x < 0x40) {
        if (ListIndexB >= ANT_NEST_LIMIT)
            CompactListB();
        if (ListIndexB >= ANT_NEST_LIMIT)
            return;
        AddAntToBList(y, 1, (AlistT[index] & ANT_TYPE_WITHOUT_DIRECTION_MASK) + 4, AlistM[index], AlistS[index]);
        if (HoleMapB[y] != 0)
            DigTileB(y, 1);
    } else {
        if (ListIndexR >= ANT_NEST_LIMIT)
            CompactListR();
        if (ListIndexR >= ANT_NEST_LIMIT)
            return;
        AddAntToRList(y, 1, (AlistT[index] & ANT_TYPE_WITHOUT_DIRECTION_MASK) + 4, AlistM[index], AlistS[index]);
        if (HoleMapR[y] != 0)
            DigTileR(y, 1);
    }
    AlistT[index] = 0;
    LifeA[x][y] = 0;
}

/* Remove the attacking surface entry first; if a defender is found, resolve GetWinner,
 * store its attribute in S, replace it with a fight marker and raise local alarm to at
 * least 40. GetWinner consumes one R(10) unless invincibility bypasses it. */
void far StartFightA(int ant, int x, int y, int nx, int ny)
{
    int loser;
    int type;
    int winner;

    type = AlistT[ant];
    AlistT[ant] = 0;
    LifeA[x][y] = 0;
    loser = FindInAList(nx, ny);
    if (loser >= 0) {
        winner = GetWinner(AlistT[loser], type);
        AlistT[loser] = (winner & ANT_COLONY_RED_BIT) + 0x70;
        LifeA[nx][ny] = (winner & ANT_COLONY_RED_BIT) + 0x70;
        AlistM[loser] = ANT_MODE_FIGHT;
        AlistS[loser] = winner;
        AlarmHere2(nx, ny, 0x28);
    }
}

static unsigned char near combatLevel[16] = {
    0, 0, 0, 0, 2, 0, 1, 1, 2, 1, 0, 0, 3, 3, 0, 0
};
static unsigned char near combatOdds[16] = {
    5, 2, 7, 3, 8, 5, 9, 4, 3, 1, 5, 2, 7, 6, 8, 5
};

/* Select a combat survivor from caste strength and odds tables using one R(10), updating
 * the losing colony's loss/kill counters. Invincible instead chooses the black
 * participant without a draw and increments RAntsKilled. */
int far GetWinner(int a, int b)
{
    int levelA;
    int levelB;
    int threshold;

    if (Invincible == 1) {
        RAntsKilled++;
        if (a & ANT_COLONY_RED_BIT)
            return b;
        return a;
    }
    levelA = combatLevel[(a & ANT_CASTE_MASK) >> 3];
    levelB = combatLevel[(b & ANT_CASTE_MASK) >> 3];
    threshold = combatOdds[(levelA << 2) + levelB];
    if (RRand(10) < threshold) {
        if (a & ANT_COLONY_RED_BIT) {
            BlackLost++;
            BAntsKilled++;
        } else {
            RedLost++;
            RAntsKilled++;
        }
        return a;
    }
    if (b & ANT_COLONY_RED_BIT) {
        BlackLost++;
        BAntsKilled++;
    } else {
        RedLost++;
        RAntsKilled++;
    }
    return b;
}

/* Draw S(7) for the fight marker and S(16) for completion each call. Completion restores
 * the saved survivor, chooses a mode, clears S and writes a corpse through DeadAntHere,
 * which also clears Life. Otherwise silly-sound balloons can draw additional S. */
void far DoFightA(int index)
{
    int x;
    int y;

    x = AlistX[index];
    y = AlistY[index];
    AlistT[index] = (AlistT[index] & ANT_TYPE_WITHOUT_DIRECTION_MASK) + SRand1(7);
    LifeA[x][y] = AlistT[index];
    if (SRand16() == 0) {
        LifeA[x][y] = AlistS[index];
        AlistT[index] = LifeA[x][y];
        AlistM[Tindex] = GetNewMode((AlistT[index] & ANT_CASTE_MASK) >> 3, AlistT[index]);
        AlistS[index] = 0;
        DeadAntHere(x, y, AlistT[index] & ANT_COLONY_RED_BIT);
    } else if (SillySoundsOptionStorage == 1)
        FightBalloons(x, y, 1);
}

/* Advance the 100-entry corpse ring, restore its previous terrain and stamp a new corpse
 * only on eligible ground; always clear Life at the new tile. Yard restoration draws
 * S(16), eligible yard corpses S(4), eligible house corpses S(2), each only on that
 * branch. */
void far DeadAntHere(int x, int y, int type)
{
    int oldX;
    int oldY;
    int otile;

    if (++DdPtr >= ANT_DEAD_RING_SIZE)
        DdPtr = 0;
    oldX = DeadX[DdPtr];
    oldY = DeadY[DdPtr];
    otile = MapA[oldX][oldY];
    if (TERRAINset == 0) {
        if (otile >= 0x10 && otile < 0x18)
            MapA[oldX][oldY] = SRand16();
        DeadX[DdPtr] = x;
        DeadY[DdPtr] = y;
        if (MapA[x][y] < 0x18) {
            if (type != 0)
                MapA[x][y] = SRand4() + 0x14;
            else
                MapA[x][y] = SRand4() + 0x10;
        }
    } else {
        if (otile >= 8 && otile < 0x18)
            MapA[oldX][oldY] = (otile - 8) >> 2;
        DeadX[DdPtr] = x;
        DeadY[DdPtr] = y;
        otile = MapA[x][y];
        if (otile < 4) {
            if (type != 0)
                MapA[x][y] = SRand1(2) + otile * 4 + 0xa;
            else
                MapA[x][y] = SRand1(2) + (otile + 2) * 4;
        }
    }
    LifeA[x][y] = 0;
}

/* Return TurnTab[dir] indexed by one S(8) draw; direction is zero-based and only the S
 * stream changes. */
int far RandTurn(int dir)
{
    return TurnTab[dir][SRand8()];
}

/* Strip carrying caste locally and steer toward the opposite colony's entrance scent.
 * Update list/Life on movement or turn on allies/barriers; S comes from steering/turn
 * helpers, R from combat, and player encounters can run combat animation. */
void far DoAttackAnt(int index)
{
    int x;
    int y;
    int tile;
    int attribute;
    int caste;
    int flags;
    int dir;
    int nx;
    int ny;

    x = AlistX[index];
    y = AlistY[index];
    attribute = AlistT[index];
    if (IsItHole(x, y)) {
        GoInNest(x, y, index);
        return;
    }
    caste = (attribute & ANT_CASTE_MASK) >> 3;
    if (IsCarryCaste[caste] == 1)
        attribute = (UnCarryCaste[caste] << 3) | (attribute & ANT_COLONY_AND_DIRECTION_MASK);
    flags = attribute & ANT_TYPE_WITHOUT_DIRECTION_MASK;
    dir = GetNestDir(x, y, attribute & ANT_DIRECTION_MASK, attribute ^ 0x80);
    nx = x + Dx8[dir];
    ny = y + Dy8[dir];
    if (MapA[nx][ny] > Barrier) {
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    tile = LifeA[nx][ny];
    if (tile == 0) {
        AlistT[index] = LifeA[nx][ny] = dir | flags;
        LifeA[x][y] = 0;
        AlistX[index] = nx;
        AlistY[index] = ny;
        return;
    }
    if (IsYellowAnt(tile) == 1) {
        if ((MeColor ^ attribute) & ANT_COLONY_RED_BIT) {
            YellowFight(1, index);
            return;
        }
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    if (((tile ^ attribute) & ANT_COLONY_RED_BIT) == 0) {
        AlistT[index] = RandTurn(attribute & ANT_DIRECTION_MASK) | flags;
        LifeA[x][y] = AlistT[index];
        return;
    }
    StartFightA(index, x, y, nx, ny);
}

/* Test a valid surface tile for a yard entrance (0x50) or house entrance (0x80..0x8f),
 * according to TERRAINset. */
int far IsItHole(int x, int y)
{
    int tile;

    if (IsValidA(x, y) == 0)
        return 0;
    if (TERRAINset == 0) {
        if (MapA[x][y] == 0x50)
            return 1;
        return 0;
    }
    tile = MapA[x][y];
    if (tile < 0x80)
        return 0;
    if (tile > 0x8f)
        return 0;
    return 1;
}

/* Classify a surface terrain byte as food using the active yard (0x48..0x4b) or house
 * (0x18..0x27) tile set. */
int far IsItFood(int tile)
{
    if (TERRAINset == 0) {
        if (tile < 0x48 || tile > 0x4b)
            return 0;
        return 1;
    }
    if (tile < 0x18 || tile > 0x27)
        return 0;
    return 1;
}
