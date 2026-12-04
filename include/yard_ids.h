/* Descriptive constants and grouping are ours; no original macro names claimed.
 * Evidence: DOS consumers cited below; literal-to-macro drafts are re-proven whole.
 */
#ifndef SIMANT_YARD_IDS_H
#define SIMANT_YARD_IDS_H

/* Spider idle execution state. src/simulation/spider.c:197 (MoveSpider). */
#define SPIDER_STATE_IDLE 0

/* Spider wander execution state. src/simulation/spider.c:214 (MoveSpider). */
#define SPIDER_STATE_WANDER 1

/* Spider pursue execution state. src/simulation/spider.c:239 (MoveSpider). */
#define SPIDER_STATE_PURSUE 2

/* Spider feed execution state. src/simulation/spider.c:303 (MoveSpider). */
#define SPIDER_STATE_FEED 3

/* Spider evade execution state. src/simulation/spider.c:363 (MoveSpider). */
#define SPIDER_STATE_EVADE 4

/* Spider dying execution state. src/simulation/spider.c:379 (MoveSpider). */
#define SPIDER_STATE_DYING 5

/* No spider prey. src/simulation/spider.c:50 (InitSpider). */
#define SPIDER_TARGET_NONE -2

/* Yellow player prey; nonnegative values select Alist. src/simulation/spider.c:463 (SFoundAnt). */
#define SPIDER_TARGET_PLAYER -1

/* No special spider command modifier. src/simulation/spider.c:49 (InitSpider). */
#define SPIDER_COMMAND_NORMAL 0

/* Target selected by click; cleared at completion/cancellation. src/simulation/spider.c:252 (MoveSpider). */
#define SPIDER_COMMAND_CLICKED_PREY 6

/* Search all surface ant slots within squared distance800, then player. src/simulation/spider.c:458 (SFoundAnt). */
#define SPIDER_COMMAND_LONG_HUNT 7

/* Run laser scan while moving/idle. src/simulation/spider.c:119 (MoveSpider). */
#define SPIDER_COMMAND_LASER 8

/* Modulo1024 animation phase. src/simulation/spider.c:105 (MoveSpider). */
#define SPIDER_PHASE_MASK 0x3ff

/* Compare high nibble of prey attribute; low four bits ignored. src/simulation/spider.c:241 (MoveSpider). */
#define SPIDER_PREY_IDENTITY_MASK 0xf0

/* Recenter view on controlled creature. src/simulation/spider.c:146 (MoveSpider). */
#define OPTION_AUTOTRACK 0

/* Enable optional spider burp. src/simulation/spider.c:350 (MoveSpider). */
#define OPTION_SILLY_SOUNDS 5

/* Tutorial lessons. src/startup/game_session.c:294 (NewGame). */
#define GAME_TYPE_TUTORIAL 0

/* Quick Game. src/startup/game_session.c:281 (NewGame). */
#define GAME_TYPE_QUICK 1

/* Full Game yard victory. src/startup/game_session.c:288 (NewGame). */
#define GAME_TYPE_FULL 2

/* Experimental tools. src/startup/game_session.c:291 (NewGame). */
#define GAME_TYPE_EXPERIMENT 3

/* Yard view selector yard. src/ui/view_commands.c:171 (SetYardMode). */
#define YARD_VIEW_YARD 0

/* Yard view selector house. src/ui/view_commands.c:171 (SetYardMode). */
#define YARD_VIEW_HOUSE 1

/* Yard view selector strategic. src/ui/view_commands.c:171 (SetYardMode). */
#define YARD_VIEW_STRATEGIC 2

/* Yard view selector graphic. src/ui/view_commands.c:171 (SetYardMode). */
#define YARD_VIEW_GRAPHIC 3

/* Yard patch columns, first YMapPop index. src/simulation/yard.c:1153 (SimColonies). */
#define YARD_COLUMNS 12

/* Yard patch rows, second YMapPop index. src/simulation/yard.c:1154 (SimColonies). */
#define YARD_ROWS 16

/* Sweep population saturation; reproduction may exceed transiently. src/simulation/yard.c:1146 (SimColonies). */
#define YARD_COLONY_LIMIT 250

/* Only phases divisible by32 advance colony sweep. src/simulation/yard.c:1134 (SimColonies). */
#define YARD_COLONY_PERIOD_MASK 0x1f

/* Yard cycle wraps at1024. src/simulation/yard.c:225 (DoSimYard). */
#define YARD_CYCLE_LIMIT 0x400

/* Strictly greater house count evicts humans. src/simulation/yard.c:1235 (SimColonies). */
#define YARD_HOUSE_EVICTION_THRESHOLD 24

/* Ant-lion wait state. src/simulation/yard_creatures.c:205 (DoAntLions). */
#define LION_STATE_WAIT 0

/* Ant-lion active state. src/simulation/yard_creatures.c:256 (DoAntLions). */
#define LION_STATE_ACTIVE 1

/* Ant-lion retract state. src/simulation/yard_creatures.c:278 (DoAntLions). */
#define LION_STATE_RETRACT 2

/* Insertion increments bound only below9; allocated tenth slot is not traversed. src/simulation/yard_creatures.c:181 (AddAntLion). */
#define LION_TRAVERSAL_LIMIT 9

/* Allocated/serialized slots; InitAntLions upper clamp. src/simulation/yard_creatures.c:139 (InitAntLions). */
#define LION_STORAGE_SLOTS 10

/* Active hold countdown after catching life. src/simulation/yard_creatures.c:249 (DoAntLions). */
#define LION_PREY_HOLD 0x32

/* Active hold countdown after displacing food/pebble. src/simulation/yard_creatures.c:220 (DoAntLions). */
#define LION_OBSTACLE_HOLD 0x19

/* Saved underlying-terrain ring slots. src/simulation/yard_creatures.c:467 (StorePillarMap). */
#define PILL_TERRAIN_RING_SIZE 6

/* Tutorial logic polls when counter low3bits zero. src/simulation/tutorial.c:76 (RunTutor). */
#define TUTOR_POLL_MASK 7

/* Inclusive counter maximum; wrap occurs only above1024. src/simulation/tutorial.c:74 (RunTutor). */
#define TUTOR_COUNTER_LAST 0x400

/* Reissue threshold in poll calls; additionally requires clock>TimeTemp. src/simulation/tutorial.c:86 (RunTutor). */
#define TUTOR_REISSUE_POLLS 15

/* Strategy row attack. src/simulation/strategy.c:129 (GstrB). */
#define STRATEGY_ATTACK 0

/* Strategy row default. src/simulation/strategy.c:140 (GstrB). */
#define STRATEGY_DEFAULT 1

/* Strategy row nest below double pop. src/simulation/strategy.c:137 (GstrB). */
#define STRATEGY_NEST_BELOW_DOUBLE_POP 2

/* Strategy row nest below pop. src/simulation/strategy.c:135 (GstrB). */
#define STRATEGY_NEST_BELOW_POP 3

/* Strategy row health below 50. src/simulation/strategy.c:133 (GstrB). */
#define STRATEGY_HEALTH_BELOW_50 4

/* Strategy row health below 30. src/simulation/strategy.c:131 (GstrB). */
#define STRATEGY_HEALTH_BELOW_30 5

/* Tutorial welcome. src/simulation/tutorial.c:106 (GiveLesson). */
#define LESSON_WELCOME 1

/* Tutorial you are yellow ant. src/simulation/tutorial.c:109 (GiveLesson). */
#define LESSON_YOU_ARE_YELLOW_ANT 2

/* Tutorial try digging. src/simulation/tutorial.c:112 (GiveLesson). */
#define LESSON_TRY_DIGGING 3

/* Tutorial learned digging. src/simulation/tutorial.c:116 (GiveLesson). */
#define LESSON_LEARNED_DIGGING 4

/* Tutorial go outside. src/simulation/tutorial.c:120 (GiveLesson). */
#define LESSON_GO_OUTSIDE 5

/* Tutorial surface view. src/simulation/tutorial.c:123 (GiveLesson). */
#define LESSON_SURFACE_VIEW 6

/* Tutorial move on surface. src/simulation/tutorial.c:126 (GiveLesson). */
#define LESSON_MOVE_ON_SURFACE 7

/* Tutorial recenter on ant. src/simulation/tutorial.c:131 (GiveLesson). */
#define LESSON_RECENTER_ON_ANT 8

/* Tutorial scroll screen. src/simulation/tutorial.c:135 (GiveLesson). */
#define LESSON_SCROLL_SCREEN 9

/* Tutorial open map. src/simulation/tutorial.c:140 (GiveLesson). */
#define LESSON_OPEN_MAP 10

/* Tutorial map overview. src/simulation/tutorial.c:143 (GiveLesson). */
#define LESSON_MAP_OVERVIEW 11

/* Tutorial return to edit. src/simulation/tutorial.c:146 (GiveLesson). */
#define LESSON_RETURN_TO_EDIT 12

/* Tutorial reach food. src/simulation/tutorial.c:149 (GiveLesson). */
#define LESSON_REACH_FOOD 13

/* Tutorial eat food. src/simulation/tutorial.c:152 (GiveLesson). */
#define LESSON_EAT_FOOD 14

/* Tutorial health restored. src/simulation/tutorial.c:156 (GiveLesson). */
#define LESSON_HEALTH_RESTORED 15

/* Tutorial pick up food. src/simulation/tutorial.c:159 (GiveLesson). */
#define LESSON_PICK_UP_FOOD 16

/* Tutorial food health setpoint. src/simulation/tutorial.c:162 (GiveLesson). */
#define LESSON_FOOD_HEALTH_SETPOINT 17

/* Tutorial return to nest. src/simulation/tutorial.c:165 (GiveLesson). */
#define LESSON_RETURN_TO_NEST 18

/* Tutorial drop food. src/simulation/tutorial.c:168 (GiveLesson). */
#define LESSON_DROP_FOOD 19

/* Tutorial return to surface. src/simulation/tutorial.c:171 (GiveLesson). */
#define LESSON_RETURN_TO_SURFACE 20

/* Tutorial pick up rock. src/simulation/tutorial.c:174 (GiveLesson). */
#define LESSON_PICK_UP_ROCK 21

/* Tutorial drop rock. src/simulation/tutorial.c:177 (GiveLesson). */
#define LESSON_DROP_ROCK 22

/* Tutorial pebble walls. src/simulation/tutorial.c:180 (GiveLesson). */
#define LESSON_PEBBLE_WALLS 23

/* Tutorial recruit ten. src/simulation/tutorial.c:184 (GiveLesson). */
#define LESSON_RECRUIT_TEN 24

/* Tutorial recruited ants. src/simulation/tutorial.c:187 (GiveLesson). */
#define LESSON_RECRUITED_ANTS 25

/* Tutorial followers. src/simulation/tutorial.c:190 (GiveLesson). */
#define LESSON_FOLLOWERS 26

/* Tutorial move with alarm. src/simulation/tutorial.c:195 (GiveLesson). */
#define LESSON_MOVE_WITH_ALARM 27

/* Tutorial alarm scent. src/simulation/tutorial.c:199 (GiveLesson). */
#define LESSON_ALARM_SCENT 28

/* Tutorial exchange intro. src/simulation/tutorial.c:202 (GiveLesson). */
#define LESSON_EXCHANGE_INTRO 29

/* Tutorial select exchange. src/simulation/tutorial.c:205 (GiveLesson). */
#define LESSON_SELECT_EXCHANGE 30

/* Tutorial now control other ant. src/simulation/tutorial.c:209 (GiveLesson). */
#define LESSON_NOW_CONTROL_OTHER_ANT 31

/* Tutorial return to map. src/simulation/tutorial.c:212 (GiveLesson). */
#define LESSON_RETURN_TO_MAP 32

/* Tutorial open yard. src/simulation/tutorial.c:215 (GiveLesson). */
#define LESSON_OPEN_YARD 33

/* Tutorial current patch. src/simulation/tutorial.c:218 (GiveLesson). */
#define LESSON_CURRENT_PATCH 34

/* Tutorial yard reproduction. src/simulation/tutorial.c:221 (GiveLesson). */
#define LESSON_YARD_REPRODUCTION 35

/* Tutorial open house. src/simulation/tutorial.c:224 (GiveLesson). */
#define LESSON_OPEN_HOUSE 36

/* Tutorial house objective. src/simulation/tutorial.c:227 (GiveLesson). */
#define LESSON_HOUSE_OBJECTIVE 37

/* Tutorial return to patch. src/simulation/tutorial.c:230 (GiveLesson). */
#define LESSON_RETURN_TO_PATCH 38

/* Tutorial open behavior. src/simulation/tutorial.c:233 (GiveLesson). */
#define LESSON_OPEN_BEHAVIOR 39

/* Tutorial behavior window. src/simulation/tutorial.c:236 (GiveLesson). */
#define LESSON_BEHAVIOR_WINDOW 40

/* Tutorial drag behavior knob. src/simulation/tutorial.c:239 (GiveLesson). */
#define LESSON_DRAG_BEHAVIOR_KNOB 41

/* Tutorial return to map again. src/simulation/tutorial.c:243 (GiveLesson). */
#define LESSON_RETURN_TO_MAP_AGAIN 42

/* Tutorial open help. src/simulation/tutorial.c:246 (GiveLesson). */
#define LESSON_OPEN_HELP 43

/* Tutorial help buttons. src/simulation/tutorial.c:250 (GiveLesson). */
#define LESSON_HELP_BUTTONS 44

/* Tutorial colony bars. src/simulation/tutorial.c:253 (GiveLesson). */
#define LESSON_COLONY_BARS 45

/* Tutorial population breakdown. src/simulation/tutorial.c:256 (GiveLesson). */
#define LESSON_POPULATION_BREAKDOWN 46

/* Tutorial open caste. src/simulation/tutorial.c:260 (GiveLesson). */
#define LESSON_OPEN_CASTE 47

/* Tutorial caste window. src/simulation/tutorial.c:263 (GiveLesson). */
#define LESSON_CASTE_WINDOW 48

/* Tutorial return to edit again. src/simulation/tutorial.c:266 (GiveLesson). */
#define LESSON_RETURN_TO_EDIT_AGAIN 49

/* Tutorial center on yellow ant. src/simulation/tutorial.c:273 (GiveLesson). */
#define LESSON_CENTER_ON_YELLOW_ANT 50

/* Tutorial attack red colony. src/simulation/tutorial.c:277 (GiveLesson). */
#define LESSON_ATTACK_RED_COLONY 51

/* Tutorial recruit fifty. src/simulation/tutorial.c:280 (GiveLesson). */
#define LESSON_RECRUIT_FIFTY 52

/* Tutorial ready to attack. src/simulation/tutorial.c:283 (GiveLesson). */
#define LESSON_READY_TO_ATTACK 53

/* Tutorial find red nest. src/simulation/tutorial.c:286 (GiveLesson). */
#define LESSON_FIND_RED_NEST 54

/* Tutorial entered red nest. src/simulation/tutorial.c:289 (GiveLesson). */
#define LESSON_ENTERED_RED_NEST 55

/* Tutorial end. src/simulation/tutorial.c:295 (GiveLesson). */
#define LESSON_END 56

#endif
