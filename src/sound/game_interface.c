/*
 * Provides the game facing sound and song interface. It initializes the sound driver shell and
 * forwards start, reverse, completion and control requests.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 00DF; complete original translation unit.
 * Windows: GR, from recorded function pairs in the Windows symbol inventory. Some pairs are HIGH
 * confidence, not confirmed.
 * Guards one-time sound setup and later sound/music requests.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * snd_cheat_request_noop: root:00DF:00E0 is empty; CheatKeys and MysteryButton pass 0 or 1.
 * snd_yellow_ant_hook_noop: root:00DF:015C is empty and called by
 *   AnimYellowFight/AnimYellowInsane; no parameters consumed or sound state changed.
 * snd_antlion_effect_noop: root:00DF:0164 is empty; DoAntLions calls it with 26h,0,0,0,6000L,10.
 */
#include "game_ids.h"


/* One-time sound setup latch: 0 initially; snd_init_driver_once sets 1
 * after driver setup, but mode 0 leaves it clear. myBeginSong, myBeginSound
 * and completion/effect wrappers use it to admit requests.
 */
int snd_interface_initialized = 0;

extern int far snd_requested_driver_mode;
extern int far snd_probe_preferred_device(void);
extern int far snd_initialize_device_channels(int mode, int flag);
extern int far WinPrintf(char far * fmt, ...);
extern int far * snd_capabilities_pointer;

/*
 * Chooses the requested or probed sound driver, prints its reported channel counts, and sets the initialization latch after setup; mode zero returns without initializing. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far snd_init_driver_once(void)
{
    if (snd_interface_initialized)
        return;
    if (snd_requested_driver_mode == -1)
        snd_initialize_device_channels(snd_probe_preferred_device(), 0);
    else if (snd_requested_driver_mode == 0)
        return;
    else
        snd_initialize_device_channels(snd_requested_driver_mode, 0);
    WinPrintf("Sound Driver Shell (c) 1991  -- LIB link version\n");
    WinPrintf("Sound Driver reports driver: %d\n%d DAC channels\n%d FM channels\n%d TANDY PSG channels\n%d PS1 PSG channels\n%d COVOX PSG channels\nand %d MIDI channels\n",
              snd_capabilities_pointer[0], snd_capabilities_pointer[1], snd_capabilities_pointer[2], snd_capabilities_pointer[4],
              snd_capabilities_pointer[3], snd_capabilities_pointer[5], snd_capabilities_pointer[6]);
    snd_interface_initialized = 1;
}

/*
 * Emit the music-init diagnostic through WinPrintf.
 */
void far snd_log_music_init(void)
{
    WinPrintf("MUSIC INIT!");
}

/*
 * Emit the BEEP diagnostic through WinPrintf.
 */
void far snd_log_beep(void)
{
    WinPrintf("BEEP");
}

extern int far OptionStates[];
extern void far edit_release_life_tiles(void);
extern void far snd_load_and_start_song(int song);

/*
 * Starts the requested song only when music is initialized and enabled; it first releases cached Life-tile images, with no simulation or SaveRec writes. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far myBeginSong(int song)
{
    if (snd_interface_initialized && OptionStates[OPTION_MUSIC]) {
        edit_release_life_tiles();
        snd_load_and_start_song(song);
    }
}

/*
 * Returns without handling cheat sound requests; the DOS hook has no audio or game-state effect. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far snd_cheat_request_noop(void)
{
}

extern void far snd_start_configured_effect(int sound);

/*
 * Starts the configured effect in argument a only when the sound driver is initialized and sound effects are enabled; arguments b and c do not affect this body. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far myBeginSound(int a, int b, int c)
{
    if (snd_interface_initialized && OptionStates[OPTION_SOUND_EFFECTS])
        snd_start_configured_effect(a);
}

/*
 * Forwards the same three arguments to the ordinary sound-effect gate; it selects no separate reverse playback state. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far myBeginSoundReverse(int a, int b, int c)
{
    myBeginSound(a, b, c);
}

/*
 * Always reports completion for the game-facing one-shot sound query; it does not inspect a voice or mutate game state. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far mySoundIsDone(void)
{
    return 1;
}

extern int far snd_service_and_test_stopped(void);

/*
 * Services MIDI playback and reports its stopped state when music is enabled; otherwise it reports completion. A caller may use completion to choose a theme, whose separate selection path can draw RNG.
 */
int far mySongIsDone(void)
{
    if (snd_interface_initialized && OptionStates[OPTION_MUSIC])
        return snd_service_and_test_stopped();
    return 1;
}

/*
 * Returns without sound work when the yellow-ant animation invokes this hook. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far snd_yellow_ant_hook_noop(void)
{
}

/*
 * Returns without sound work when the antlion simulation requests this hook. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far snd_antlion_effect_noop(void)
{
}

/*
 * Start configured effect 1 when sound is initialized and the music option is enabled.
 */
void far snd_start_effect_one_if_music(void)
{
    if (snd_interface_initialized && OptionStates[OPTION_MUSIC])
        snd_start_configured_effect(1);
}
