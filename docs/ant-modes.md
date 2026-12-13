# Ant modes and caste transitions

**VERIFIED** from DOS source unless marked otherwise. This is a compact rendering of the reviewed graph in [state-machines.json](../evidence/semantic/ant-model/state-machines.json). The graph has 362 source-scanned ant-state writes, including every mode and packed type assignment, plus 429 transfer-helper call sites. It records each write expression, local guard, and source location. `entry_paths` gives static routes from simulation or command roots. `transfer_calls` records the guarded calls. Use `site.line` for current source locations. Nested guard line numbers come from the earlier review. The exported `raw-mode-dispatch.producer_contract` distinguishes new values from copies. Source lines below are in `src/simulation/` unless prefixed with `ui/`.

`T` is one packed byte: direction or egg age in bits 0-2, caste in bits 3-6, colony in bit 7. `T==0` is a tombstone. `M` is dispatched using the list plane and colony, after the pre-dispatch tests described in the registry.

## Reachability contract

**VERIFIED** for guarded source operations with valid storage, including normal player commands. The direct hidden-command overwrite is listed separately. Arbitrary effects after memory corruption are unknown. All rows can also be supplied by a save.

| Value | Earliest source of the unusual value | Dispatch consequence |
|---|---|---|
| Caste 10, 11, 15 | Ordinary exchange and egg drop, with 33–40, 25–32 or zero scent decrements respectively | M=8 even though T fails the egg predicate. Colony and plane matter. |
| M=12 | Import or constructed state only | Surface defence, resident dig-out, raw and summary counts |
| M=17 | Ordinary rising water in B or R, also transferable to A | Resident drowning, invader raid path, no surface case |
| M=18 | Import or constructed state only | Raw count, no surface case, resident random default |
| M=20–255 | Hidden `QEEN` can stamp 226 or 234 in A. Other high values require external state within this model. | Unchecked tally before the switch. No surface case. |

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
| 10 | DOS label Replete. Raw drop of 0x50–57 |
| 11 | DOS label `?`. Raw drop of 0x58–5f |
| 12 | queen head |
| 13 | queen tail |
| 14 | combat animation with winner in S |
| 15 | Raw drop of 0x78 or stale 0xfd. Life markers 0xfe/ff also decode to 15 if treated as T |

`T==0` is not a caste. Caste 14 is the fight animation; its winner is carried in `S`. The labels alone establish no adult task for 10, 11 or 15.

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

## How a carried egg becomes a different caste

**VERIFIED** conditional ordinary route, with no debug modifiers. Each step needs the stated guards. A count of moves means successful decrements, independent of how many simulation steps they take.

1. In Quick, start with a healthy black worker and an open shaft. World generation creates a B entrance at column 32 on successful placement, with surface X in 2–33 (`world_generation.c:321,351–360,557`, `digging.c:162–178,287,396–399`). An intact black queen tail lays T=1 when the site is interior, Cycle is divisible by 16, S(128) ≤ HealthB and B has room (`black_nest.c:505–522`, `food_water_counts.c:474–480`). Double-click an adjacent egg on open ground. At health ≥10, worker 0x10 removes the egg slot, takes its byte and becomes type 8. The list lookup can find a covered egg (`ui/yellow_commands.c:107–163`, `yellow_ant.c:147–162`, `life_tiles.c:1099–1120,1216–1231,1488–1516`).
2. Walk north from row 2 to row 1 under that opening. The last move sets direction 0 and only row 0 would exit (`yellow_ant.c:164–175,213–223`). Use X and click another listed black worker. With room in B the old body is appended at the shaft with **T=8, M=0, S=egg**. Exchange releases a nonqueen at M=0, irrespective of its old task (`ui/yellow_commands.c:166–168,990–993,1041,1067–1069`, `life_tiles.c:732–780`).
3. Survive the resident check with no intervening fight or displacement. With S(32) nonzero, `DoRandB` keeps M=0 and tries north. The top tile is 0x18. `GetOutB` removes the B entry and passes a fresh facing and the old M/S. Require A room and a valid neighbour with terrain below 0x50. On the black side **ExitHole replaces the egg with 120**. A already ran and the append writes no Life (`surface_ants.c:205–210`, `black_nest.c:99–112,312–321,699–710,1072–1084`, `ant_lists.c:225–263`).
4. For caste 15 first turn in place at a non-food barrier or a friendly nonplayer occupant. This stamps Life without spending scent. For 11 or 10 keep the carrier walking off holes over passable, empty destinations. Interior steering uses TurnTab and S(8), with no home-scent attraction in M=0. Each successful move stamps T and decrements S once. Caste 1 fails both the food pickup and forage reassignment tests (`strategy.c:664–670`, `surface_ants.c:579–639`). Thus S=120 gives 15, 95..88 gives 11 and 87..80 gives 10. **An unstamped exit slot alone cannot be selected.**
5. Before another change, X-click the matching black carrier with space to release the current body. `GetAntIndex` returns S through its last output. Exchange clears the target and takes all eight bits as `MeEggCarried`. Double-click adjacent empty clear ground. Command 1 reaches `DropMyEgg` via `TryMyDropOrLift` and `DropMyObject`. A successful placement appends **T=payload, M=8, S=0** on the current plane. This also works after carrying it into a nest. The normal drop returns the player to worker and resets the word to 0xfd. DOS Alt+Shift retains the load (`life_tiles.c:155–185,258–286,748–812,993–1034,1285–1296,1493–1495`, `yellow_ant.c:196–216,553–575`). The earlier controlled M=1 probe corroborates the byte conversion only. The worker's normal command path uses the double-click, since key 1 is queen-specific for dropping.

**VERIFIED alternate path.** Death tries a cargo drop, then searches B for an egg and B/A/R for black T=8..103, in descending order including the first inactive slot. If a carrier is the first replacement, the player receives type 8 without its S. A reset word still equal to 0xfd can therefore drop as red caste 15. This same search admits black 10 and 11, excludes 15 and discards the replacement's mode (`ui/yellow_commands.c:537–543,625–676,696–705`, `world_generation.c:546`). Direct selection of an already unusual body instead needs Alt+Shift and `fd_3D57_0798` (`life_tiles.c:716–762,785–799`).

### Readers of the result

**VERIFIED.** CountAnts records the raw bin T>>3 but omits all three castes from the six population groups. Combat level and fixed caste mode are zero for all three (`food_water_counts.c:116–172`, `surface_ants.c:1171–1196`, `tables.c:735–736`, `red_nest.c:383–402`). IsThisEgg requires low seven bits 1..7 (`life_tiles.c:390–397`). A dropped M=8 slot still dispatches as follows.

* A refreshes Life and clears Life/T on S(200)=0. No hatching (`surface_ants.c:402–415`).
* Residents keep T off the ageing step. With Cycle masked by 31 (B population ≤2 or R population exactly 1), otherwise 127, a zero result increments the **whole byte**. Only low nibble 8 after increment triggers hatch. B can kill on failed manual admission. Both clear S. Thus 0x57 reaches a hatch test, 0x5f becomes 0x60 and 0x7f becomes 0x80, changing colony on the next dispatch (`black_nest.c:429–455`, `red_nest.c:466–484`).
* Foreign 10/11 follow invasion checks. Foreign 15 exceeds the fight threshold irrespective of M. Combat animation changes low bits and restores T from S on S(16)=0, so a fresh drop with S=0 can disappear (`black_nest.c:166–204,347–360`, `red_nest.c:213–256,391–402`).

## Writer bounds

**VERIFIED.** The registry's `global_graph.transitions` gives each store and local guard. `transfer_calls` supplies the arguments. These are the value rules for following those edges.

| Origin | Guarded output |
|---|---|
| Start and additions | Zero fills and removals create no live caste. RandWorld seeds 2/4/6/8 of either colour with random facing, rebuilt at M=2. Batches choose 6/M2 on S(10)<4, else 2/M4. Experimental adds 2/M2 or invading 2/M7. Queen pairs are 12/13 M9. Generation uses direction 2. Founding in B uses MeDir (`ui/yellow_commands.c:452-460,1077-1083`). A new tail is head+8, including the winning colony (`black_nest.c:352-355,625-630`, `red_nest.c:396-398,582-587`). The initiator replaces any selected red A entry by 0xb0/M19 (`world_generation.c:276–311,632–633,674–675,773–828,866–909`, `ant_lists.c:347–367`, `ui/experiment_tools.c:371–400`, `red_initiator.c:27–39`). |
| Eggs | PlaceEgg checks interior and space, overwriting Life. Queen B/R supply 1/0x81, player queen 1 even in R. Nurses drop S&7 in B (zero possible) or 0x82 in R. Hidden `eggs`/`EGGS` supply 1..6/0x81..86. All M8. Hatch makes 2/4/6/8 facing 2 via MakeMe or CasteTabC (`food_water_counts.c:474–492`, `black_nest.c:435–448,744–781`, `red_nest.c:472–478,529–531,685–703`, `yellow_ant.c:307–318`, `ui/cheats.c:120–127`). |
| Cargo | Nest nurses change 2↔1 by ±8. Surface pickup maps 2/6 to 3/7, M3, S200. Raid theft simply ORs 8, including for unexpected castes. Nest food drop clears bit 3 if set even on failed placement. Digging adds 24 only to 2/6 and discards it only from 5/9 (`surface_ants.c:589–596,728–737,793–800,984–1008`, `black_nest.c:181–185,228–232,406–409,934–960,1012–1020`, `red_nest.c:229–233,268–296,451–454,841–868,924–932`). |
| Movement and combat | Heading writes keep T&0xf8 after any local cargo change. Surface attack turns and moves map 1/3/5 to 2 and 7/9 to 6. Hole entry and fight setup use the original T (`tables.c:60–66`, `surface_ants.c:1304–1343`). Fight setup stores a selected participant in S, writes 0x70 or 0xf0 and M10. Completion restores S, clears S only in A and chooses a mode from restored T. Nest invader winners take M7. Red resident winners use nestFightMode (`surface_ants.c:1157–1167,1226–1233`, `black_nest.c:349–384`, `red_nest.c:391–424`). |
| Transfer and identity | A entry keeps M/S and upper T, facing 4. Exit keeps M and upper T, rolls facing, preserves S only for M6, otherwise zero except 120 on the home side (black X<64 or red X>64, excluding M3/7). Failed exit restores T with M0. R dig link 0x14 instead removes the original and writes a new red 2 or 6 into B with M3/S0 if space permits. Compaction and removal shifts copy bytes. Command 4 can paste target M/S and refaced T at the same numerical index after only a high-nibble identity test (`surface_ants.c:1125–1145`, `ant_lists.c:42–132,231–263`, `red_nest.c:887–892,954–967`, `yellow_ant.c:124–145,255–262`). |
| Exchange | Releasing a body strips dirt, keeps food and copies the egg word only for caste 1. It uses player colour for spider release but target colour for ant exchange. Exact player type 0x60 adds a queen pair M9, others use M0. Clearing precedes replacement and failure need not roll back (`life_tiles.c:678–809`). |

**VERIFIED mode closure.** Before A/B/R, GetStrategy replaces both strategies (0..5), MakeMe and ModeMe. Automatic worker outputs are {1,2,4,7,13}, soldier {1,2,4,7}. Manual black 2/6 use {2,4,1}. **The 12 in ModeTabB is word 4. SetModeProd scans only words 0–2.** Other castes use CasteModeTabB. Use the actual argument, including the old caste after a drop. The direct literals by list are in `producer_contract.literal_mode_stores`. Including append arguments and selections gives 0..11, 13..17 and 19 across lists. M copies cannot enlarge that set. ForceModeA/B have no DOS entry route (`strategy.c:124–146,185–257,272–329,475–507`, `tables.c:712–739`, `surface_ants.c:205–211`).

* **12** chooses DoToNestAnt below own scent 110 and DoRandAntAA otherwise. In either nest residents dig out. It contributes to ModePop[4]. **18** uses the resident random default, reconsidering on S(32)=0. It has no summary bucket or surface case (`surface_ants.c:272–285,338–396,545–557`, `black_nest.c:143–164,312–321`, `red_nest.c:188–211,373–382`).
* **17** starts with yard rain. With rain off, R(32)=0 then R(128)=0 starts 150+S(150) steps. GlobalKey 0xa8 bypasses both tests. Before list dispatch, RainOn with TERRAINset zero, S(10)=0 and WaterTable>4 floods the newly decremented row (63 down to 4). Both lists mark live castes 1..11 there, regardless of tile, colony and old M, before terrain changes. A surviving resident on terrain below 0x14 reselects its mode. Otherwise it turns by S(3)−1 and dies on S(100)=0, clearing Life/T and charging its colony. Unopposed invaders raid out and can exit with M17. A tallies it without movement. No summary bucket (`yard.c:229–243,263–283`, `food_water_counts.c:203–210,283–305`, `ant_lists.c:181–219`, `black_nest.c:196–204,251–264,290–307`, `red_nest.c:243–256,315–327,352–367`).

## Special writes and import

**VERIFIED.** Hidden `qeen` and `QEEN` request ordinary M9 pairs without checking nest coordinates. For the red command each successful append also stamps LifeR at player X+2 (226) or X+1 (234), same Y. Let k=64*x+y−6098. At 0..1000 this overwrites AlistM[k], at 1001..2001 AlistT[k−1001]. Player (93,18) or (94,18) hits mode slot zero. Black LifeB cannot reach A modes at these player bounds. Only live iterated slots dispatch (`ui/cheats.c:114–119`, `world_generation.c:624–635,666–677`, `ant_lists.c:290–317`, `maps_lists.c:47–53`, [DoAntSimA.high-mode](../evidence/semantic/adjacency/classification.json)).

**VERIFIED.** SaveRec accepts any T/M/S byte in A's first 1000 and B/R's first 500 slots. A short read can partially mutate memory. Successful reconstruction stamps Life from each bound through zero **inclusive**, then restores the player marker. T=0 skips dispatch, even with stale M. Surviving A slots and all live nest slots increment the colony's raw 20-word tally before the switch, nests even before starvation. M≥20 increments adjacent memory. If execution continues normally, dispatch follows the M18 defaults including invasion gates (`ui/save_load.c:142–151,608–616,930–944`, `state/mode_counts.c:19–22`, `black_nest.c:99–109,167–170`, `red_nest.c:148–158,214–220`).

**INFERRED D15 recommendation.** Preserve safe unusual slot bytes, including independent M and egg payload. Mark imported 12/18 as historical. Validate bounds and coordinates before rebuilding occupancy. Reject unsafe special placement and quarantine live high modes before tallying. Preserve transfer order and targeting separately from stable identity. Egg pickup removes a slot, exchange loses its task, and drop creates a new slot without an egg identity.

**VERIFIED Windows cross-check** in `src/recovered/` of the matched edition. The reviewed units `tu_simone_2A16_2B42_CompactListA_17` lines 204–235,261–270, `tu_simone_56DA_9C26_IsValidLocation_57` lines 778–791,827,1059–1064, `tu_simant1_0000_DoAntSim_31` lines 563–575,628 and `tu_simtwo_0000_12EC_GetStrategy_22` lines 206–220 agree on the flood filter, exit scent, S copy, raw drop, defence, decrement and three-word selection. Windows tests OptionDown/ShiftDown where DOS reads keyboard flags.

## Verification

`python evidence/semantic/ant-model/verify.py` checks source sites and body tokens, helper arguments, table images, the carrier intervals, flood filter, spill layout and SaveRec coverage. These are guarded source results. No frequency or particular seeded full-game replay is claimed.
