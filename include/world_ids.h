/* Descriptive constants: names and grouping are ours, not recovered.
 * DOS source anchors are recorded in evidence/semantic/world-model/fields.json.
 */
#ifndef SIMANT_WORLD_IDS_H
#define SIMANT_WORLD_IDS_H

/* Surface x extent; IsValidA accepts 0..127. Evidence: src/simulation/life_tiles.c (IsValidA). */
#define WORLD_SURFACE_WIDTH 128

/* Terrain/life y extent for both surface and nests. Evidence: src/simulation/life_tiles.c (IsValidA). */
#define WORLD_MAP_HEIGHT 64

/* Nest x extent; IsValidB accepts 0..63. Evidence: src/simulation/life_tiles.c (IsValidB). */
#define WORLD_NEST_WIDTH 64

/* Scent-grid x extent, half surface width. Evidence: src/simulation/pheromones.c (SmoothAlarm). */
#define WORLD_SCENT_WIDTH 64

/* Scent-grid y extent, half surface height. Evidence: src/simulation/pheromones.c (SmoothAlarm). */
#define WORLD_SCENT_HEIGHT 32

/* Dx8/Dy8 compass heading N; positive y is downward. Evidence: src/simulation/tables.c. */
#define WORLD_DIR_N 0

/* Dx8/Dy8 compass heading NE; positive y is downward. Evidence: src/simulation/tables.c. */
#define WORLD_DIR_NE 1

/* Dx8/Dy8 compass heading E; positive y is downward. Evidence: src/simulation/tables.c. */
#define WORLD_DIR_E 2

/* Dx8/Dy8 compass heading SE; positive y is downward. Evidence: src/simulation/tables.c. */
#define WORLD_DIR_SE 3

/* Dx8/Dy8 compass heading S; positive y is downward. Evidence: src/simulation/tables.c. */
#define WORLD_DIR_S 4

/* Dx8/Dy8 compass heading SW; positive y is downward. Evidence: src/simulation/tables.c. */
#define WORLD_DIR_SW 5

/* Dx8/Dy8 compass heading W; positive y is downward. Evidence: src/simulation/tables.c. */
#define WORLD_DIR_W 6

/* Dx8/Dy8 compass heading NW; positive y is downward. Evidence: src/simulation/tables.c. */
#define WORLD_DIR_NW 7

/* Eight Dx8/Dy8 headings. Evidence: src/simulation/digging.c (HoleBorder). */
#define WORLD_DIR_COUNT 8

/* Yard surface encoding selected by OverlayTileSet. Evidence: src/ui/edit_view.c (OverlayTileSet). */
#define WORLD_TERRAIN_YARD 0

/* House surface encoding selected by OverlayTileSet. Evidence: src/ui/edit_view.c (OverlayTileSet). */
#define WORLD_TERRAIN_HOUSE 1

/* Yard surface open entrance tile. Evidence: src/simulation/digging.c (CreateNewHole). */
#define WORLD_YARD_HOLE 0x50

/* Surface pebble tile also used to block a recorded nest entrance; FillHoles tests exactly this value. Evidence: src/simulation/life_tiles.c (DropPebble). */
#define WORLD_SURFACE_PEBBLE_BLOCKED 0x51

/* Nest entrance tile at y=0; FixExitMap also recognizes it for any y<2. Evidence: src/simulation/digging.c (DigMyTile). */
#define WORLD_NEST_HOLE 0x18

/* Nest food tile with one unit; consuming it restores random floor 0..7. Evidence: src/simulation/life_tiles.c (IsItNFood). */
#define WORLD_NEST_FOOD_FIRST 0x10

/* Nest food tile with four units. Evidence: src/simulation/life_tiles.c (IsItNFood). */
#define WORLD_NEST_FOOD_LAST 0x13

/* First nest grass/top-row tile accepted by IsThisGrass and digging. Evidence: src/simulation/life_tiles.c (IsThisGrass). */
#define WORLD_NEST_GRASS_FIRST 0x1c

/* Last nest grass/top-row tile accepted by IsThisGrass. Evidence: src/simulation/life_tiles.c (IsThisGrass). */
#define WORLD_NEST_GRASS_LAST 0x1f

/* First dry dirt tile in IsItDirt. Evidence: src/simulation/food_water_counts.c (IsItDirt). */
#define WORLD_NEST_DIRT_FIRST 0x20

/* Last dry dirt tile in IsItDirt; RandWorld fills both nest grids with it. Evidence: src/simulation/food_water_counts.c (IsItDirt). */
#define WORLD_NEST_DIRT_LAST 0x2e

/* Upper end of dry-family range accepted by smoothing RIsItDirt, one beyond IsItDirt. Evidence: src/simulation/digging.c (RIsItDirt). */
#define WORLD_NEST_SMOOTH_DRY_LAST 0x2f

/* Nest pebble away from an entrance. Evidence: src/simulation/life_tiles.c (DropPebble). */
#define WORLD_NEST_PEBBLE 0x30

/* Nest pebble at an entrance; pickup restores hole. Evidence: src/simulation/life_tiles.c (DropPebble). */
#define WORLD_NEST_PEBBLE_HOLE 0x31

/* Rain AddWater converts all tiles below 0x20 to this water tile; DropWater restores random floor. Evidence: src/simulation/food_water_counts.c (AddWater). */
#define WORLD_NEST_WATER_OPEN 0x4e

/* Rain AddWater offsets non-open tile IDs by 47; DropWater reverses the offset. Evidence: src/simulation/food_water_counts.c (AddWater). */
#define WORLD_WATER_TILE_OFFSET 0x2f

/* FixExitMap near-top hole potential; RandWorld initially seeds all y=0 cells to 255. Evidence: src/simulation/digging.c (FixExitMapB). */
#define WORLD_EXIT_HOLE_SEED 0xff

/* FixExitMap near-top non-hole potential. Evidence: src/simulation/digging.c (FixExitMapB). */
#define WORLD_EXIT_TOP_SEED 0xfe

/* FillHoles nest-scent deposit at an unblocked recorded surface hole. Evidence: src/simulation/pheromones.c (FillHolesBN). */
#define WORLD_SCENT_HOLE_LEVEL 255

/* AlarmHere cap on its additive result; not a universal maximum for the array. Evidence: src/simulation/pheromones.c (AlarmHere). */
#define WORLD_ALARM_ADD_CAP 200

/* Trail levels below 8 decay directly to zero; larger levels become ceil(level/2). Evidence: src/simulation/pheromones.c (ColonySmellBT). */
#define WORLD_TRAIL_DECAY_CUTOFF 8

/* SmoothAlarm retains computed levels strictly above 8. Evidence: src/simulation/pheromones.c (SmoothAlarm). */
#define WORLD_ALARM_KEEP_THRESHOLD 8

/* Smoothing stores base plus N/E/S/W solid-neighbor bit sum, plus optional wet offset. Evidence: src/simulation/digging.c (SmoothEdgesB). */
#define WORLD_SMOOTH_DIRT_BASE 0x1f

/* Additional smoothing tile-family offset for input v>0x4d. Evidence: src/simulation/digging.c (SmoothEdgesB). */
#define WORLD_SMOOTH_WET_OFFSET 0x2f

/* Tunnel smoothing mask bit for solid neighbor above or corresponding map boundary. Evidence: src/simulation/digging.c (SmoothEdgesB). */
#define WORLD_SOLID_N 1

/* Tunnel smoothing mask bit for solid neighbor right or corresponding map boundary. Evidence: src/simulation/digging.c (SmoothEdgesB). */
#define WORLD_SOLID_E 2

/* Tunnel smoothing mask bit for solid neighbor below or corresponding map boundary. Evidence: src/simulation/digging.c (SmoothEdgesB). */
#define WORLD_SOLID_S 4

/* Tunnel smoothing mask bit for solid neighbor left or corresponding map boundary. Evidence: src/simulation/digging.c (SmoothEdgesB). */
#define WORLD_SOLID_W 8

#endif
