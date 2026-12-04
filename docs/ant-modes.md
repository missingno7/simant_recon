# Ant modes and caste transitions

This is a compact rendering of the reviewed graph in [state-machines.json](../evidence/semantic/ant-model/state-machines.json). The graph has 362 source-scanned ant-state writes, including every mode and packed type assignment, plus 429 transfer-helper call sites. It records each write expression, local guard, and source location. `entry_paths` gives static routes from simulation or command roots; the guarded call sites along those routes are in `transfer_calls`. A static route does not prove that all of its guards can hold together.

`T` is one packed byte: direction or egg age in bits 0-2, caste in bits 3-6, colony in bit 7. `T==0` is a tombstone. `M` is dispatched using the list plane and colony, after the pre-dispatch tests described in the registry.

## Mode dispatch

| M | Name | Surface A black | Surface A red | Black nest B black | Black nest B red | Red nest R black | Red nest R red |
|---:|---|---|---|---|---|---|---|
| 0 | `ANT_MODE_RANDOM` | DoRandAntA | DoRandAntA | DoRandB | RaidOutB | RaidOutR | DoRandR |
| 1 | `ANT_MODE_NEST` | DoToNestAnt | DoToNestAnt | DoNestingB | RaidOutB | RaidOutR | DoNestingR |
| 2 | `ANT_MODE_FORAGE` | DoForageAnt | DoForageAnt | DoDigOutB | RaidOutB | RaidOutR | DoDigOutR |
| 3 | `ANT_MODE_RETURN_FOOD` | DoReturnFoodAnt | DoReturnFoodAnt | DoFoodInB | RaidOutB | RaidOutR | DoFoodInR |
| 4 | `ANT_MODE_DIG_IN` | DoToNestAnt | DoToNestAnt | DoDigInB | RaidOutB | RaidOutR | DoDigInR |
| 5 | `ANT_MODE_DIG_OUT` | DoDigOutAntA | DoDigOutAntA | DoDigOutB | RaidOutB | RaidOutR | DoDigOutR |
| 6 | `ANT_MODE_RECRUIT` | DoRecruitAnt | DoRecruitAnt | DoRecruitN | RaidOutB | StayInR if MePlane==3, else RaidOutR | DoDigOutR |
| 7 | `ANT_MODE_ATTACK` | DoAttackAnt | DoAttackAnt | DoDigOutB | RaidInB | RaidInR | DoDigOutR |
| 8 | `ANT_MODE_EGG` | SimEggA | SimEggA | SimEggB | RaidOutB | RaidOutR | SimEggR |
| 9 | `ANT_MODE_QUEEN` | SimQueenA | SimQueenA | SimQueenB | RaidOutB | RaidOutR | SimQueenR |
| 10 | `ANT_MODE_FIGHT` | DoFightA | DoFightA | DoNestFightB | RaidOutB | RaidOutR | DoNestFightR |
| 11 | `ANT_MODE_ALARM` | DoToAlarm | DoToAlarm | DoDigOutB | RaidOutB | RaidOutR | DoDigOutR |
| 12 | `ANT_MODE_DEFEND` | DoDefendNest | DoDefendNest | DoDigOutB | RaidOutB | RaidOutR | DoDigOutR |
| 13 | `ANT_MODE_REST` | DoRestAnt | DoRestAnt | DoRestB | RaidOutB | RaidOutR | DoRestR |
| 14 | `ANT_MODE_REPRODUCTIVE_LOITER` | DoRepoLoit | DoRepoLoit | DoRandB then M=15 if FlyAwayB>100 | RaidOutB | RaidOutR | DoRandR then M=15 if FlyAwayR>100 |
| 15 | `ANT_MODE_REPRODUCTIVE_EXIT` | DoRepoExit | DoRepoExit | DoDigOutB | RaidOutB | RaidOutR | DoDigOutR |
| 16 | `ANT_MODE_REPRODUCTIVE_FLY` | DoRepoFly | DoRepoFly | DoDigOutB | RaidOutB | RaidOutR | DoDigOutR |
| 17 | `ANT_MODE_DROWN` | no case | no case | DoDrownB | RaidOutB | RaidOutR | DoDrownR |
| 18 | `unnamed 18` | no case | no case | DoRandB | RaidOutB | RaidOutR | DoRandR |
| 19 | `ANT_MODE_RED_INITIATOR` | DoRedInitiator | DoRedInitiator | DoRandB | RaidOutB | RaidOutR | DoRandR |

Rows describe the mode switch after dispatch preconditions. For example, black and red nest residents can be removed or diverted before the switch based on health, `T`, and `Life`; invading ants use a separate raid/collision path. Mode 18 has no surface case and follows the nest defaults shown above.

## Caste values

| Caste | Meaning established from DOS |
|---:|---|
| 0 | egg age1..7 |
| 1 | worker carrying egg |
| 2 | worker |
| 3 | worker carrying food |
| 4 | male (DOS CasteStr[4]) |
| 5 | worker carrying dirt |
| 6 | soldier |
| 7 | soldier carrying food |
| 8 | new queen (DOS CasteStr[8]); queen-producing player birth exists |
| 9 | soldier carrying dirt |
| 10 | DOS label Replete; controlled egg-byte producer proven; ordinary-play reach remains open |
| 11 | DOS label ?; controlled egg-byte producer proven; ordinary-play reach remains open |
| 12 | queen head |
| 13 | queen tail |
| 14 | combat animation with winner in S |
| 15 | no established ordinary ant; 0xfe/0xff are yellow map markers; controlled egg-byte producer proven, ordinary-play reach remains open |

`T==0` is not a caste. Caste 14 is the fight animation; its winner is carried in `S`. Caste 15 has no established ordinary ant role; `0xfe/0xff` are yellow map markers.

## Transition routes

| Transition family | Static route and writers | Trigger or guard summary |
|---|---|---|
| Startup, world rebuild, tutorial | `NewGame` / `XferPatch` -> `RandYard` -> `RandWorld`; `BuildAntListA`, `MakeBlkQueen`, `MakeRedQueen`, `AddAntTo*List`, tutorial `AddBlackAnts` | Nonzero Life creates surface entries; world generation, placements and tutorial batches pass explicit caste, mode and scratch values. |
| Mode selection and surface AI | `DoAntSim` -> `DoAntSimA` -> surface handler; `GetNewMode` -> `GetNewModeB/R` | Surface workers/soldiers use strategy tables or `ModeMe`; other castes use caste tables. Handler writes depend on movement, food, alarm, combat, rest and reproductive tests. |
| Recruitment | command `YellowCommand` 1-3 -> `Recruit`; commands 4-5 or `YellowDeath` -> `UnRecruit`; `DoAntSimA` -> `DoRedInitiator` -> `GetNewRedTask` -> `RecruitRed` / `UnRecruitRed` | Black recruitment selects live worker/soldier entries; red recruitment selects red surface workers/soldiers, excluding red modes 6 and 19. Per-site loop and budget guards are in the graph. |
| Nest movement and transfer | `DoAntSimA` -> `GoInNest` -> `AddAntToBList/RList`; `DoAntSimB/R` -> nest handler -> `GetOutB/R` -> `ExitHole` | Enter/exit conditions, nest link tiles, slot bounds, and preservation or reset of M/S are recorded per call and write. Surface-to-nest list changes carry the packed type and state. |
| Nest tasks, queens, eggs, combat | `DoNestAntB/R` -> `DoNesting`, `DoDigIn/Out`, `DoFoodIn`, `SimEgg`, `SimQueen`, `DoNestFight`; surface fight through `StartFightA` / `DoFightA` | Egg phases, queen head/tail pairing, winner recovery, and task changes have exact site guards. `PlaceEgg*`, `MakeNewTail*`, and queen constructors add typed entries through list helpers. |
| Water and swarm | `DoAntSim` -> `DoWater` -> `AddWater` -> `DrownBList/RList`; surface mode 16 -> `DoRepoFly` | Newly flooded matching rows assign mode 17 to live castes 1-11. A successful swarm removes its surface slot; no caste, mode or S is stored in the swarm. |
| Player/editor exchange and movement | `processEdit` -> `ExchangeLives` -> `DoLifeExchange`; `DoAntMoveY` -> `GetAntIndex` / `SetAntIndex`; `YellowCommand` -> drop/pickup helpers | Editor tool 10 exchanges bodies; command movement can copy target X/Y/T/M/S back into the player list. Player birth/death and egg pickup/drop bridge `MeType`, `MeMode`, `MeEggCarried` and list entries. |
| Copy, compaction, persistence | `CompactListA/B/R`, `RemoveFromAList`, `SetAntIndex`, `LoadGame` -> `DoLoadInitializations` | List copies carry M/T/S; removals may leave stale bytes outside the live bound. Load replaces saved extents with raw file bytes, then reconstructs Life. |
| No established root path | `ForceModeA`, `ForceModeB`, `LeaveNestB` | The original call graph has no incoming classified call edge for these bodies. Their writes are registered, but no normal simulation or command route is established. |

### Scratch byte `S`

| Lifetime | Meaning while consumed |
|---|---|
| Transport/residue | Add/set writes supplied S; compaction, removal shifts, save/load, `GoInNest`, and player target copies can preserve it. |
| Surface scent strength | Homing or food-trail countdown; successful moves can decrement and write pheromone. Pickup and exit paths seed or reset it. |
| Fight winner | Packed winning `T` saved during combat; fight handlers may restore it. |
| Black egg age/phase | `DoNestingB` reads age in low bits and phase from upper bits; red egg placement does not preserve that age. |
| Forced recruitment coordinate | `ForceModeA/B` can pack player `(x/8,y/4)` into S for mode 6. No reviewed reader decodes it; transport is not consumption. The functions have no static caller path. |

### Carried-egg path for castes 10, 11 and 15

On the original, a controlled probe seeded a black caste-1/mode-1 nest slot, made `DoNestingB` exit it through `ExitHole`, then drove 0, 25 or 33 successful `DoToNestAnt` moves. The nest exit set S to 120; movement left it at 120, 95 or 87. `DoLifeExchange` copied S into the player egg byte, and `DropMyEgg` wrote that byte back to T with mode 8, producing caste 15, 11 or 10 respectively. The probe seeds state and stubs movement/random helpers; it does not establish ordinary-play reachability. The normal source routes for exchange and drop are recorded above.

## Verification and limits

`python evidence/semantic/ant-model/verify.py` scans C lvalues, recognized pointer aliases, `BlockMove` destinations, transfer calls and SaveRec records against this graph. It separately checks every mode-field and packed-caste assignment site. Three source writer bodies have no static route from the reviewed roots; malformed saves and arbitrary corrupted memory remain outside finite ordinary-play closure.
