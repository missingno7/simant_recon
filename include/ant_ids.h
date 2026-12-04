/* Descriptive constants: names and grouping are ours. DOS source anchors are
 * expanded in evidence/semantic/ant-model/fields.json. */
#ifndef SIMANT_ANT_IDS_H
#define SIMANT_ANT_IDS_H

/* Adult direction bits 0..2; DoRandAntA/DoNestAntB separate them from caste and colony. */
#define ANT_DIRECTION_MASK 7

/* Caste bits 3..6; CountAnts and DoNestAntB extract the same four-bit index. */
#define ANT_CASTE_MASK 0x78

/* Bit 7 selects red colony, independent of which nest list contains the ant (DoNestAntB/R). */
#define ANT_COLONY_RED_BIT 0x80

/* Preserves colony and caste while replacing adult direction (DoRandAntA). */
#define ANT_TYPE_WITHOUT_DIRECTION_MASK 0xf8

/* Preserves colony and direction while replacing caste (DoAttackAnt). */
#define ANT_COLONY_AND_DIRECTION_MASK 0x87

/* AddAntToAList rejects count >=1000; storage has 1001 bytes, SaveRec saves only 1000. */
#define ANT_SURFACE_LIMIT 1000

/* AddAntToBList/RList reject count >=500; storage has 501 bytes, SaveRec saves only 500. */
#define ANT_NEST_LIMIT 500

/* BuildAntListA caps the count at 997 while continuing to overwrite slot 997. */
#define ANT_SURFACE_REBUILD_LIMIT 997

/* DeadAntHere increments DdPtr then wraps at 100; DeadX/Y each have 100 bytes. */
#define ANT_DEAD_RING_SIZE 100

/* DoRepoFly checks SwarmCntB/R <50 before removal; CurGameType==2 increments the selected count. */
#define ANT_SWARM_LIMIT 50

/* Type 1..7 increments as egg age in SimEggB/R; zero type is a removed slot, not a live egg. */
#define ANT_CASTE_EGG 0

/* DoNestingB/R changes caste 2 to 1 after removing a colocated egg, and places it before restoring 2. */
#define ANT_CASTE_WORKER_WITH_EGG 1

/* DoRandAntA picks up food as caste 2->3; CountAnts groups 1,2,3,5 as one population. */
#define ANT_CASTE_WORKER 2

/* DoRandAntA picks up food as 2->3; DropFoodB/R clears the added bit. */
#define ANT_CASTE_WORKER_WITH_FOOD 3

/* MagnifyMenu indexes CasteStr[caste]; DOS STR_CASTE_NAMES labels4 Male; CasteModeTabB selects mode14. */
#define ANT_CASTE_MALE 4

/* DoDigInB/R adds 0x18 to caste2; DoDigOutAntA removes that load and restores caste2. */
#define ANT_CASTE_WORKER_WITH_DIRT 5

/* CasteTabB maps population slot2 to caste6; food pickup creates caste7, dirt pickup creates9. */
#define ANT_CASTE_SOLDIER 6

/* Food pickup as caste6 adds bit3 in DoRandAntA; UnCarryCaste maps7 to6. */
#define ANT_CASTE_SOLDIER_WITH_FOOD 7

/* MagnifyMenu indexes CasteStr[caste]; DOS STR_CASTE_NAMES labels8 New Queen; YellowBirth converts her to a nest queen. */
#define ANT_CASTE_NEW_QUEEN 8

/* DoDigInB/R adds0x18 to caste6; DoDigOutAntA subtracts it; UnCarryCaste maps9 to6. */
#define ANT_CASTE_SOLDIER_WITH_DIRT 9

/* SimQueenB/R moves caste12; MakeNewTailB/R adds8 to the packed type to create caste13 behind it. */
#define ANT_CASTE_QUEEN_HEAD 12

/* SimQueenB/R checks head adjacency and lays eggs behind caste13; not an independent queen. */
#define ANT_CASTE_QUEEN_TAIL 13

/* StartFightA replaces the two ants with (winner&0x80)+0x70 and saves the winner in S. */
#define ANT_CASTE_FIGHT 14

/* DoAntSimA dispatches0 to DoRandAntA; DoNestAntB/R dispatches0 to DoRandB/R. */
#define ANT_MODE_RANDOM 0

/* Surface DoToNestAnt, underground DoNestingB/R; not a single plane-independent action. */
#define ANT_MODE_NEST 1

/* Surface DoForageAnt; underground DoDigOutB/R exits toward the surface. */
#define ANT_MODE_FORAGE 2

/* Surface DoReturnFoodAnt; underground DoFoodInB/R drops food and selects another mode. */
#define ANT_MODE_RETURN_FOOD 3

/* Surface DoToNestAnt; underground DoDigInB/R. */
#define ANT_MODE_DIG_IN 4

/* Surface DoDigOutAntA; underground DoDigOutB/R. */
#define ANT_MODE_DIG_OUT 5

/* DoRecruitAnt follows player/red-initiator scent on surface; underground handling depends on colony. */
#define ANT_MODE_RECRUIT 6

/* Surface DoAttackAnt; foreign-colony nest dispatches RaidInB/R. */
#define ANT_MODE_ATTACK 7

/* SimEggA/B/R; caste0 low bits are age, not adult direction. */
#define ANT_MODE_EGG 8

/* SimQueenA/B/R; nest general starvation excludes this mode, SimQueenB/R checks health separately. */
#define ANT_MODE_QUEEN 9

/* DoFightA/DoNestFightB/R animate a preselected winner held in S. */
#define ANT_MODE_FIGHT 10

/* Surface DoToAlarm; underground resident dispatches DoDigOutB/R. */
#define ANT_MODE_ALARM 11

/* Surface DoDefendNest; underground resident dispatches DoDigOutB/R. */
#define ANT_MODE_DEFEND 12

/* Surface DoRestAnt, underground DoRestB/R; recovery is probabilistic. */
#define ANT_MODE_REST 13

/* DoRepoLoit; changes to15 when colony FlyAway counter exceeds100. */
#define ANT_MODE_REPRODUCTIVE_LOITER 14

/* DoRepoExit; a nonzero FlyAway counter and its random test permit transition to16. */
#define ANT_MODE_REPRODUCTIVE_EXIT 15

/* DoRepoFly; removes an ant only if the colony swarm has space. */
#define ANT_MODE_REPRODUCTIVE_FLY 16

/* DrownBList/RList writes17 only for nonzero caste1..11 on the flooded row. */
#define ANT_MODE_DROWN 17

/* MakeRedInitiator converts the last red surface entry to type0xb0, mode19. */
#define ANT_MODE_RED_INITIATOR 19

/* DoRedInitiator invokes GetNewRedTask; failed movement resets to0 on SRand1(10)==0. */
#define ANT_RED_TASK_CHOOSE 0

/* GetNewRedTask targets LastFoodDrop with its documented offset and recruits a population fraction. */
#define ANT_RED_TASK_FOOD 1

/* GetNewRedTask recruits ModePopB[5]; DoRedInitiator updates its target to FuzLocX/Y while player is on surface. */
#define ANT_RED_TASK_PLAYER 2

#endif
