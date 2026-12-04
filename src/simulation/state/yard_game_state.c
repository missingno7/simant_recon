/*
 * Defines yard mode, current game tool, colony setup and outcome state. RandYard initializes the words and the yard simulation updates them during play.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

/* Normal play interaction tool.
 * -1 normal,10 life transfer,11 spider target. */
int far CurGameTool;
/* Count of non-current occupied patches satisfying house predicate during colony sweep.
 * Either colour qualifies: (x<2 || (x==3 && y<5)), tested only Full Game. */
int far HouseColonies;
/* Remaining red-strategy calls forced to attack.
 * 30..129 on StartAttack; GstrR decrements while nonzero. */
int far JustToBeMean;
/* Rotating index of automatic ant theme song.
 * 0..2; TryAntTheme preincrements and wraps above2, adds SONG_ANT_THEME_BASE to play. */
int far LastThemeSong;
/* Selected map view plane, distinct from MePlane.
 * 0 whole yard,1 surface,2 black nest,3 red nest. */
int far MapPlane;
/* Yard rendering/interaction selector.
 * 0 yard picture,1 house picture,2 strategic,3 graphic; SetYardMode(4) is restore-map COMMAND, never stored. */
int far YardMode;
/* Outcome of terminal game.
 * 0 loss,1 win; meaningful with IsGameOver. */
int far BlackWon;
/* Terminal-game marker.
 * Boolean; winner described by BlackWon. */
int far IsGameOver;

struct Pnt { int x; int y; };

struct Pnt far CurYardPnt;
int far CurGameType;
int far MigrateX;
int far MigrateY;
