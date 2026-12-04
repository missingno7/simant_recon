/*
 * Scrolls the map view and clamps its origin to the view limits. It remembers the centre
 * separately for each map plane.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 004A; complete original translation unit.
 * Windows: SIMTWO, from recorded function pairs in the Windows symbol inventory.
 *
 * MapPnt is clamped to 0..hScrollMax/0F38; view centres are remembered per plane.
 */

#include "game_ids.h"
#include "point.h"
typedef struct Point Point;

int far goStepRight(int n);
int far goStepLeft(int n);
int far goStepDown(int n);
int far goStepUp(int n);
int far goStepNE(int step);
int far goStepSE(int step);
int far goStepSW(int step);
int far goStepNW(int step);
void far FinishDiagStep(void);
void far FinishHorzStep(void);
void far FinishVertStep(void);

extern int far hScrollMax;
extern Point far MapPnt;
extern void far ui_right_step_noop(void);

int far goStepRight(int n)
{
    register int moved;

    moved = 0;
    MapPnt.x += n;
    if (MapPnt.x > hScrollMax) {
        MapPnt.x = hScrollMax;
    } else {
        if (n == 1)
            ui_right_step_noop();
        moved = 1;
    }
    FinishHorzStep();
    return moved;
}

extern void far ui_left_step_noop(void);

int far goStepLeft(int n)
{
    register int moved;

    moved = 0;
    MapPnt.x -= n;
    if (MapPnt.x < 0) {
        MapPnt.x = 0;
    } else {
        if (n == 1)
            ui_left_step_noop();
        moved = 1;
    }
    FinishHorzStep();
    return moved;
}

extern int far vScrollMax;
extern void far ui_down_step_noop(void);

int far goStepDown(int n)
{
    register int moved;

    moved = 0;
    MapPnt.y += n;
    if (MapPnt.y > vScrollMax) {
        MapPnt.y = vScrollMax;
    } else {
        if (n == 1)
            ui_down_step_noop();
        moved = 1;
    }
    FinishVertStep();
    return moved;
}

extern void far ui_up_step_noop(void);

int far goStepUp(int n)
{
    register int moved;

    moved = 0;
    MapPnt.y -= n;
    if (MapPnt.y < 0) {
        MapPnt.y = 0;
    } else {
        if (n == 1)
            ui_up_step_noop();
        moved = 1;
    }
    FinishVertStep();
    return moved;
}

extern void far ui_ne_y_step_noop(void);
extern void far ui_diag_x_step_noop(void);

int far goStepNE(int step)
{
    register int moved;

    moved = 0;
    if (--MapPnt.y < 0) {
        MapPnt.y = 0;
    } else {
        if (step == 1)
            ui_ne_y_step_noop();
        moved = 1;
    }
    MapPnt.x++;
    if (MapPnt.x > hScrollMax) {
        MapPnt.x = hScrollMax;
    } else {
        if (step == 1)
            ui_diag_x_step_noop();
        moved = 1;
    }
    FinishDiagStep();
    return moved;
}

extern void far ui_diag_y_step_noop(void);

int far goStepSE(int step)
{
    register int moved;

    moved = 0;
    MapPnt.y++;
    if (MapPnt.y > vScrollMax) {
        MapPnt.y = vScrollMax;
    } else {
        if (step == 1)
            ui_diag_y_step_noop();
        moved = 1;
    }
    MapPnt.x++;
    if (MapPnt.x > hScrollMax) {
        MapPnt.x = hScrollMax;
    } else {
        if (step == 1)
            ui_diag_x_step_noop();
        moved = 1;
    }
    FinishDiagStep();
    return moved;
}

int far goStepSW(int step)
{
    register int moved;

    moved = 0;
    MapPnt.y++;
    if (MapPnt.y > vScrollMax) {
        MapPnt.y = vScrollMax;
    } else {
        if (step == 1)
            ui_diag_y_step_noop();
        moved = 1;
    }
    if (--MapPnt.x < 0) {
        MapPnt.x = 0;
    } else {
        if (step == 1)
            ui_diag_x_step_noop();
        moved = 1;
    }
    FinishDiagStep();
    return moved;
}

int far goStepNW(int step)
{
    register int moved;

    moved = 0;
    if (--MapPnt.y < 0) {
        MapPnt.y = 0;
    } else {
        if (step == 1)
            ui_diag_y_step_noop();
        moved = 1;
    }
    if (--MapPnt.x < 0) {
        MapPnt.x = 0;
    } else {
        if (step == 1)
            ui_diag_x_step_noop();
        moved = 1;
    }
    FinishDiagStep();
    return moved;
}

extern int far MapPlane;
extern int far EditColumns;
extern Point far AMapPnt;
extern int far EditRows;
extern Point far BMapPnt;
extern Point far RMapPnt;
extern void far UpdateEdit(void);
extern void far edit_post_update_noop(void);

void far FinishDiagStep(void)
{
    switch (MapPlane) {
    case MAP_PLANE_SURFACE:
        AMapPnt.x = EditColumns / 2 + MapPnt.x;
        AMapPnt.y = EditRows / 2 + MapPnt.y;
        break;
    case MAP_PLANE_BLACK_NEST:
        BMapPnt.x = EditColumns / 2 + MapPnt.x;
        BMapPnt.y = EditRows / 2 + MapPnt.y;
        break;
    case MAP_PLANE_RED_NEST:
        RMapPnt.x = EditColumns / 2 + MapPnt.x;
        RMapPnt.y = EditRows / 2 + MapPnt.y;
        break;
    }
    UpdateEdit();
    edit_post_update_noop();
}

void far FinishHorzStep(void)
{
    switch (MapPlane) {
    case MAP_PLANE_SURFACE:
        AMapPnt.x = EditColumns / 2 + MapPnt.x;
        break;
    case MAP_PLANE_BLACK_NEST:
        BMapPnt.x = EditColumns / 2 + MapPnt.x;
        break;
    case MAP_PLANE_RED_NEST:
        RMapPnt.x = EditColumns / 2 + MapPnt.x;
        break;
    }
    UpdateEdit();
    edit_post_update_noop();
}

void far FinishVertStep(void)
{
    switch (MapPlane) {
    case MAP_PLANE_SURFACE:
        AMapPnt.y = EditRows / 2 + MapPnt.y;
        break;
    case MAP_PLANE_BLACK_NEST:
        BMapPnt.y = EditRows / 2 + MapPnt.y;
        break;
    case MAP_PLANE_RED_NEST:
        RMapPnt.y = EditRows / 2 + MapPnt.y;
        break;
    }
    UpdateEdit();
    edit_post_update_noop();
}

int (far *g_1832[8])(int step) = {
    goStepUp, goStepNE, goStepRight, goStepSE,
    goStepDown, goStepSW, goStepLeft, goStepNW
};
