/*
 * Contains main and the main game loop. It processes command line options, checks configuration
 * and resources, initializes the game and performs shutdown.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 15F8; complete original translation unit.
 * Windows: SIMANT, from recorded function pairs in the Windows symbol inventory.
 * Build profile: msc600ax; /AL /Os /Oe /Og.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * app_iteration_hook_noop: root:15F8:0313 is empty; main calls it once per loop after
 *   incrementing main_iteration_count and before testing pause/simulation.
 */

#include "windows_ids.h"

/*
 * Resource suffix followed by startup diagnostic and config-path pointers.
 */
char far *startup_config_strings[] = {
    "nt",
    "Sorry, not enough memory to run.  Please see your SimAnt addendum for\nmore information on how to free up memory on your system.",
    "\nBAD SWITCH\nUSAGE: SimAnt [/d{EeTHMm2V}] [/s{NABCI}]",
    "SimAnt configuration file missing",
    "simant.cfg"
};
char g_1CE8 = 0;

extern int far db_ems_reserved_page_count;
extern int far open(char far *name, int mode, ...);
extern int near errno;
/*
 * Diagnostic giving the required increase to CONFIG.SYS FILES.
 */
char far dos_files_shortage_format[] =
    "\nSimAnt cannot open enough files to run.  Please increase the 'FILES=n'\n"
    "statement in the CONFIG.SYS file on your boot drive by %d.  If there \n"
    "is no 'FILES=n' (where n is some number) in your CONFIG.SYS file, or \n"
    "you have no CONFIG.SYS file, please refer to your DOS manual about   \n"
    "how to edit/create one.";
extern int far printf(char far *format, ...);
extern void far exit(int code);
extern char far * near sys_errlist[];
extern int far close(int fh);
extern int far startup_executable_fd;
extern void (far * far signal(int sig, void (far *func)(int)))(int);
extern void far res_install_cache_hook(void);
extern void far bios_probe_reset_disks(void);
extern void far IBMInitStuff(int argc, char far * far *argv);
extern int far db_SetDataBase(char far * name);
extern void far snd_init_driver_once(void);
extern char near gfx_display_mode;
extern void far LoadMonoPats(void);
extern void far ShowIntro(void);
extern void far CustomerIDDialog(void);
extern int far NewGame(int a);
extern void far app_cleanup_and_exit(char far *message, int code);
extern int far main_cycle_phase;
extern int far map_background_redraw_phase;
extern long far MacTickCount(void);
extern int far GameSpeed;
extern void far win_NoWindowsShouldBeLocked(void);
extern void far snd_service_pending(void);
extern long far main_iteration_count;
void far app_iteration_hook_noop(void);
extern int far GamePaused;
extern int far MeMoveMe;
extern int far CurGameTool;
extern int far game_speed_delay_table[];
extern void far DoAntSim(void);
extern int _fastcall win_IsWinOpen(int win);
extern int _fastcall win_IsWinInFront(int win);
extern int far map_background_redraw_blocked;
extern void far DrawMap(void);
extern void far MakeDMap(int a);
extern int far WaitedEnough(long far * stamp, int delay);
extern int far YardMode;
extern void far yard_refresh_message_area(void);
extern void far UpdateYard(void);
extern void far UpdateEdit(void);
extern void far edit_post_update_noop(void);
extern void far ui_pump_events_edge_scroll(void);

/*
 * Initialize DOS/resources/audio and choose a session, then service sound, step
 * simulation, redraw Map/Yard/Edit and pump input in that order. Pause admits a full step
 * for a moving player with a normal tool; Ultra redraws one pass in four. Tick-based waits
 * and redraw RNG/state effects are part of this schedule.
 */
void main(int argc, char far * far *argv)
{
    long i;
    int last;
    long stamp;
    int fh[5];
    register unsigned frames;

    g_1CE8 = 1;
    db_ems_reserved_page_count = 8;
    for (i = 0; i < 5; i++) {
        if ((fh[i] = open("install.exe", 0)) <= 0) {
            if (errno == 24) {
                printf(dos_files_shortage_format, 5 - i);
                exit(1);
            } else {
                printf("DOS Error %d: %s", errno, sys_errlist[errno]);
                exit(2);
            }
        }
    }
    for (i = 0; i < 5; i++)
        close(fh[i]);
    startup_executable_fd = fh[0];
    signal(0x15, (void (far *)(int))1L);
    signal(2, (void (far *)(int))1L);
    res_install_cache_hook();
    bios_probe_reset_disks();
    IBMInitStuff(argc, argv);
    db_SetDataBase("sound");
    snd_init_driver_once();
    if (gfx_display_mode & 1)
        LoadMonoPats();
    ShowIntro();
    CustomerIDDialog();
    if (NewGame(1) < 0)
        app_cleanup_and_exit("SimAnt cancelled.", 0);
    main_cycle_phase = 0;
    map_background_redraw_phase = 0;
    frames = 0;
    MacTickCount();
    GameSpeed = 1;
    for (;;) {
        win_NoWindowsShouldBeLocked();
        frames++;
        snd_service_pending();
        main_iteration_count++;
        app_iteration_hook_noop();
        i = MacTickCount();
        if (GamePaused == 0 || (MeMoveMe != 0 && CurGameTool < 10)) {
            i += game_speed_delay_table[GameSpeed];
            DoAntSim();
        }
        if (GameSpeed != 3 || (main_cycle_phase & 3) == 0) {
            if (win_IsWinOpen(WIN_MAP)) {
                if (map_background_redraw_phase >= 0 && !win_IsWinInFront(WIN_MAP) && GameSpeed != 3) {
                    if (map_background_redraw_blocked == 0) {
                        if (map_background_redraw_phase & 1)
                            DrawMap();
                        map_background_redraw_phase ^= 1;
                    }
                } else {
                    MakeDMap(0);
                    DrawMap();
                    map_background_redraw_phase = 0;
                }
            }
            if (win_IsWinOpen(WIN_YARD)) {
                if (WaitedEnough(&stamp, 0x48) || YardMode <= 2)
                    UpdateYard();
                else if (YardMode > 1)
                    yard_refresh_message_area();
            }
            if (win_IsWinOpen(WIN_EDIT)) {
                UpdateEdit();
                edit_post_update_noop();
            }
            last = frames;
            do
                ui_pump_events_edge_scroll();
            while (MacTickCount() < i);
        }
        ui_pump_events_edge_scroll();
        main_cycle_phase = (main_cycle_phase + 1) & 0x3f;
    }
}

/*
 * Empty DOS outer-loop hook; performs no state update or random draw.
 */
void far app_iteration_hook_noop(void)
{
}
