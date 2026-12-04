#include "world_ids.h"
/*
 * Updates colony scent and alarm maps. It fills nest holes in the scent representation, smooths
 * alarms and decays pheromone levels.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 1496; complete original translation unit.
 * Windows: SIMANT1, from recorded function pairs in the Windows symbol inventory. Some pairs are
 * HIGH confidence, not confirmed.
 */

extern unsigned char far HoleMapB[];
extern unsigned char far MapA[WORLD_SURFACE_WIDTH][WORLD_MAP_HEIGHT];
extern unsigned char far PherMapBN[WORLD_SCENT_WIDTH][WORLD_SCENT_HEIGHT];
extern unsigned char far HoleMapR[];
extern unsigned char far PherMapRN[WORLD_SCENT_WIDTH][WORLD_SCENT_HEIGHT];
extern unsigned char far PherMapBT[WORLD_SCENT_WIDTH][WORLD_SCENT_HEIGHT];
extern unsigned char far PherMapRT[WORLD_SCENT_WIDTH][WORLD_SCENT_HEIGHT];
extern unsigned char far PherMapA[WORLD_SCENT_WIDTH][WORLD_SCENT_HEIGHT];
extern unsigned char far pheromone_diffusion_snapshot[WORLD_SCENT_WIDTH][WORLD_SCENT_HEIGHT];
extern signed char far Dy8[8];
extern signed char far Dx8[8];

void far FillHolesBN(void)
{
    int y;

    for (y = 0; y < 64; y++) {
        if (HoleMapB[y]) {
            if ((MapA[HoleMapB[y]][y] == WORLD_SURFACE_PEBBLE_BLOCKED) == 0)
                PherMapBN[HoleMapB[y] >> 1][y >> 1] = WORLD_SCENT_HOLE_LEVEL;
            else
                PherMapBN[HoleMapB[y] >> 1][y >> 1] = 0;
        }
    }
}

void far FillHolesRN(void)
{
    int y;

    for (y = 0; y < 64; y++) {
        if (HoleMapR[y]) {
            if ((MapA[HoleMapR[y]][y] == WORLD_SURFACE_PEBBLE_BLOCKED) == 0)
                PherMapRN[HoleMapR[y] >> 1][y >> 1] = WORLD_SCENT_HOLE_LEVEL;
            else
                PherMapRN[HoleMapR[y] >> 1][y >> 1] = 0;
        }
    }
}

void far ColonySmellBN(void)
{
    int x;
    int y;

    for (x = 0; x < WORLD_SCENT_WIDTH; x++) {
        for (y = 0; y < WORLD_SCENT_HEIGHT; y++) {
            if (PherMapBN[x][y] != 0)
                PherMapBN[x][y]--;
        }
    }
}

void far ColonySmellRN(void)
{
    int x;
    int y;

    for (x = 0; x < WORLD_SCENT_WIDTH; x++) {
        for (y = 0; y < WORLD_SCENT_HEIGHT; y++) {
            if (PherMapRN[x][y] != 0)
                PherMapRN[x][y]--;
        }
    }
}

void far ColonySmellBT(void)
{
    int x;
    int y;
    int smell;

    for (x = 0; x < WORLD_SCENT_WIDTH; x++) {
        for (y = 0; y < WORLD_SCENT_HEIGHT; y++) {
            smell = PherMapBT[x][y];
            if (smell < WORLD_TRAIL_DECAY_CUTOFF)
                PherMapBT[x][y] = 0;
            else
                PherMapBT[x][y] = smell - (smell >> 1);
        }
    }
}

void far ColonySmellRT(void)
{
    int x;
    int y;
    int smell;

    for (x = 0; x < WORLD_SCENT_WIDTH; x++) {
        for (y = 0; y < WORLD_SCENT_HEIGHT; y++) {
            smell = PherMapRT[x][y];
            if (smell <= 0)
                continue;
            if (smell < WORLD_TRAIL_DECAY_CUTOFF)
                PherMapRT[x][y] = 0;
            else
                PherMapRT[x][y] -= smell >> 1;
        }
    }
}

/* Read all neighbors from the snapshot. Missing edge neighbors contribute zero;
 * the neighbor sum is still divided by four, then averaged with self. Keep only >8.
 * DOS 1496:025E; no edge renormalization or diagonal diffusion. */
void far SmoothAlarm(void)
{
    int x;
    int y;
    int sum;
    int v;

    for (x = 0; x < WORLD_SCENT_WIDTH; x++)
        for (y = 0; y < WORLD_SCENT_HEIGHT; y++)
            pheromone_diffusion_snapshot[x][y] = PherMapA[x][y];
    for (x = 0; x < WORLD_SCENT_WIDTH; x++) {
        for (y = 0; y < WORLD_SCENT_HEIGHT; y++) {
            sum = 0;
            if (x > 0)
                sum += pheromone_diffusion_snapshot[x - 1][y];
            if (y > 0)
                sum += pheromone_diffusion_snapshot[x][y - 1];
            if (x < 63)
                sum += pheromone_diffusion_snapshot[x + 1][y];
            if (y < 31)
                sum += pheromone_diffusion_snapshot[x][y + 1];
            v = (pheromone_diffusion_snapshot[x][y] + (sum >> 2)) >> 1;
            if (v > WORLD_ALARM_KEEP_THRESHOLD)
                PherMapA[x][y] = v;
            else
                PherMapA[x][y] = 0;
        }
    }
}

void far AlarmHere(int x, int y, int level)
{
    int v;

    x >>= 1;
    y >>= 1;
    v = PherMapA[x][y] + level;
    if (v > WORLD_ALARM_ADD_CAP)
        v = WORLD_ALARM_ADD_CAP;
    PherMapA[x][y] = v;
}

void far AlarmHere2(int x, int y, int level)
{
    int v;

    x >>= 1;
    y >>= 1;
    v = PherMapA[x][y];
    if (v > level)
        return;
    PherMapA[x][y] = level;
}

void far JamScentBN(int x, int y, int scent)
{
    int v;

    v = PherMapBN[x >> 1][y >> 1];
    if (v < scent)
        PherMapBN[x >> 1][y >> 1] = scent;
}

void far JamScentRN(int x, int y, int scent)
{
    int v;

    v = PherMapRN[x >> 1][y >> 1];
    if (v < scent)
        PherMapRN[x >> 1][y >> 1] = scent;
}

void far JamScentBT(int x, int y, int scent)
{
    int v;

    v = PherMapBT[x >> 1][y >> 1];
    if (v < scent)
        PherMapBT[x >> 1][y >> 1] = scent;
}

void far JamScentRT(int x, int y, int scent)
{
    int v;

    v = PherMapRT[x >> 1][y >> 1];
    if (v < scent)
        PherMapRT[x >> 1][y >> 1] = scent;
}

void far DecTSmell(int x, int y, int red)
{
    int xh;
    int yh;

    xh = x >> 1;
    yh = y >> 1;
    if (red) {
        if (PherMapRT[xh][yh] != 0)
            PherMapRT[xh][yh]--;
    } else {
        if (PherMapBT[xh][yh] != 0)
            PherMapBT[xh][yh]--;
    }
}

/* Arguments x,y are already half-resolution scent coordinates, unlike JamScent
 * and AlarmHere surface coordinates. Out-of-grid neighbors return zero (DOS GetSmellT). */
int far GetSmellT(int x, int y, int dir, int red)
{
    int nx;
    int ny;

    nx = x + Dx8[dir];
    ny = y + Dy8[dir];
    if (nx < 0)
        return 0;
    if (nx > 63)
        return 0;
    if (ny < 0)
        return 0;
    if (ny > 31)
        return 0;
    if (red)
        return PherMapRT[nx][ny];
    return PherMapBT[nx][ny];
}
