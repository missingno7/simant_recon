/*
 * Allocates MIDI voices and maps instruments to channels. It sends melodic and percussion events
 * through the MPU-401 output interface.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 295C; complete original translation unit.
 * Windows: none (DOS only), based on the platform-specific code or DOS release data.
 * Build profile: msc600ax; /AL /Os /Oe /Og /Gs /Zi.
 * Steered functions: snd_stop_assigned_voices.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * snd_program_change_noop: root:295C:0577 is one RETF, selected by instrument-program dispatch
 *   entries 1,3,4,5,7.
 */

#include "hardware_ids.h"

#include "chan.h"

struct Drv {
    int count;
    int far *info;
};

struct Slot {
    long busy;
    int w4;
    int w6;
    int w8;
    int wA;
    int wC;
    struct Snd far *snd;
    int w12;
};

struct Snd {
    int w0;
    int w2;
    int w4;
    int w6;
    int w8;
    int wA;
    int state;
};

#include "effect_note.h"

void far snd_midi_note_on(int dev, int a, int b, int c);
void far snd_midi_percussion_on(int dev, int a, int b);
void far snd_midi_note_off(int a, int b, int dev);
void far snd_midi_percussion_off(int a, int b, int dev);
void far snd_program_change_noop(void);
void far snd_midi_select_program(int dev, int a);
extern void far snd_start_sample_note(int, int, int, int);
extern void far snd_opl_set_note_level(int, int, unsigned, int);
extern void far snd_ps1_set_note(int, int, int, int);
extern void far snd_regchip_set_note(int, int, int, int);
extern void far snd_tandy_set_note(int, int, int, int);
extern void far snd_stop_sample_voice(int, int);
extern void far snd_opl_clear_voice_pitch(int, int);
extern void far snd_ps1_silence_voice(int, int);
extern void far snd_regchip_silence_voice(int, int);
extern void far snd_tandy_silence_voice(int, int);
extern void far snd_opl_select_instrument(int, int);

unsigned g_7502 = 0x7f;
void (far *g_7504[8])() = {
    0, snd_start_sample_note, snd_opl_set_note_level, snd_ps1_set_note, snd_regchip_set_note, snd_tandy_set_note, snd_midi_note_on, snd_midi_percussion_on
};
void (far *g_7524[8])() = {
    0, snd_stop_sample_voice, snd_opl_clear_voice_pitch, snd_ps1_silence_voice, snd_regchip_silence_voice, snd_tandy_silence_voice, snd_midi_note_off, snd_midi_percussion_off
};
void (far *g_7544[8])() = {
    0, snd_program_change_noop, snd_opl_select_instrument, snd_program_change_noop, snd_program_change_noop, snd_program_change_noop, snd_midi_select_program, snd_program_change_noop
};

/*
 * Set the voice velocity scale; 128 represents unity.
 */
void far snd_set_voice_volume_scale(int volume)
{
    g_7502 = volume;
}

extern struct Chan far snd_voice_slots[];
extern struct Slot far snd_sample_voice_status_views[];
extern void far snd_queue_sample_release(struct Snd far *snd);
int far snd_choose_voice_by_priority(int type, int prio);

/*
 * Release finished sampled voices and queue their unpinned sample resources.
 */
void far snd_reap_finished_sample_voices(void)
{
    int i;
    struct Chan far *c;
    struct Snd far *s;

    for (i = 0; (c = &snd_voice_slots[i])->type; i++) {
        if (c->type == 1 && snd_sample_voice_status_views[c->num].busy == 0) {
            c->priority = 0;
            s = snd_sample_voice_status_views[c->num].snd;
            if (s && s->state == 1)
                snd_queue_sample_release(s);
            snd_sample_voice_status_views[c->num].snd = 0;
        }
    }
}

/*
 * Choose a voice by priority then age, reaping completed sampled voices during the scan.
 */
int far snd_choose_voice_by_priority(int type, int prio)
{
    int i;
    int bestIdx;
    int bestAge;
    struct Chan far *c;
    int best;
    struct Snd far *s;

    best = 15;
    bestAge = bestIdx = i = 0;
    if (prio < 1)
        return -1;
    for (c = snd_voice_slots; c->type; c = &snd_voice_slots[++i]) {
        if (c->type == 1 && snd_sample_voice_status_views[c->num].busy == 0) {
            c->priority = 0;
            s = snd_sample_voice_status_views[c->num].snd;
            if (s && s->state == 1)
                snd_queue_sample_release(s);
            snd_sample_voice_status_views[c->num].snd = 0;
        }
        if (c->type == type) {
            if (c->priority < best || (c->priority == best && c->age > bestAge)) {
                best = c->priority;
                bestIdx = i;
                bestAge = c->age;
            }
        }
        c->age++;
    }
    if (prio >= best)
        return bestIdx;
    return -1;
}

extern struct Drv far snd_instrument_descriptors[];

/*
 * Allocate a voice, update its instrument and start the requested note.
 */
void far snd_start_instrument_note(int prio, int dev, int note, int vel)
{
    int v;

    v = snd_choose_voice_by_priority(snd_instrument_descriptors[dev].count, prio);
    if (v < 0)
        return;
    vel = (unsigned)vel * g_7502 >> 7;
    (*g_7524[snd_voice_slots[v].type])(snd_voice_slots[v].note, snd_voice_slots[v].num, dev);
    if (snd_voice_slots[v].instrument != dev)
        (*g_7544[snd_voice_slots[v].type])(dev, snd_voice_slots[v].num);
    (*g_7504[snd_voice_slots[v].type])(dev, note, vel, snd_voice_slots[v].num);
    snd_voice_slots[v].priority = prio;
    snd_voice_slots[v].instrument = dev;
    snd_voice_slots[v].note = note;
    snd_voice_slots[v].age = 0;
}

/*
 * Stop every voice assigned to the given instrument and note.
 */
void far snd_stop_instrument_note(int dev, int note)
{
    int i;

    for (i = 0; snd_voice_slots[i].type; i++) {
        if (snd_voice_slots[i].note == note && snd_voice_slots[i].instrument == dev) {
            (*g_7524[snd_instrument_descriptors[dev].count])(note, snd_voice_slots[i].num, dev);
            snd_voice_slots[i].note = 0;
            snd_voice_slots[i].priority = 0;
            snd_voice_slots[i].age = 15;
        }
    }
}

extern struct EffectNote far snd_effect_note_table[];

/*
 * Starts the effect selected by the configured sound-effect identifier when the audio driver is available. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far snd_start_configured_effect(int n)
{
    snd_start_instrument_note(snd_effect_note_table[n].priority, snd_effect_note_table[n].instrument, snd_effect_note_table[n].note, snd_effect_note_table[n].volume);
}

extern unsigned char far snd_port_read_byte(int port);
extern void far snd_port_write_byte(int port, int value);

/*
 * Stop the note of every voice whose instrument is assigned and whose priority is set.
 * `instrument >= 0` tests the -1 'unassigned' sentinel that snd_reset_channel_tables
 * stores (0xFF); the field is an unsigned byte, so the test is always true and MSC
 * folds it late, keeping a byte CSE temporary and index spill (CSE-1). The sentinel
 * reading is a hypothesis: the bytes show only the folded test.
 */
void far snd_stop_assigned_voices(void)
{
    int i;
    for (i = 0; snd_voice_slots[i].type; i++) {
        if (snd_voice_slots[i].instrument >= 0 && snd_voice_slots[i].priority)
            snd_stop_instrument_note(snd_voice_slots[i].instrument, snd_voice_slots[i].note);
    }
}

/*
 * Wait for MPU output readiness and send one data byte.
 */
void far snd_mpu_write_data(int value)
{
    while (snd_port_read_byte(PORT_MPU_STATUS_COMMAND) & 0x40)
        ;
    snd_port_write_byte(PORT_MPU_DATA, value);
}

/*
 * Send an MPU command and wait without a timeout for FEh acknowledgement.
 */
void far snd_mpu_write_command(int value)
{
    while (snd_port_read_byte(PORT_MPU_STATUS_COMMAND) & 0x40)
        ;
    snd_port_write_byte(PORT_MPU_STATUS_COMMAND, value);
    do {
        while (snd_port_read_byte(PORT_MPU_STATUS_COMMAND) & 0x80)
            ;
    } while (snd_port_read_byte(PORT_MPU_DATA) != 0xfe);
}

/*
 * Send a melodic MIDI note-on with instrument pitch and velocity offsets.
 */
void far snd_midi_note_on(int dev, int a, int b, int c)
{
    int far *info;

    if (*(info = snd_instrument_descriptors[dev].info) != -1) {
        b += info[1];
        snd_mpu_write_command(0xd7);
        snd_mpu_write_data(c + 0x90);
        snd_mpu_write_data(snd_instrument_descriptors[dev].info[2] + a);
        snd_mpu_write_data(b);
    }
}

/*
 * Send a MIDI channel-10 percussion note-on using the instrument key.
 */
void far snd_midi_percussion_on(int dev, int a, int b)
{
    int far *info;

    info = snd_instrument_descriptors[dev].info;
    snd_mpu_write_command(0xd7);
    b += info[1];
    snd_mpu_write_data(0x99);
    snd_mpu_write_data(info[0]);
    snd_mpu_write_data(b);
}

/*
 * Send a melodic MIDI note-off with the instrument pitch offset.
 */
void far snd_midi_note_off(int a, int b, int dev)
{
    snd_mpu_write_command(0xd7);
    snd_mpu_write_data(b + 0x80);
    snd_mpu_write_data(snd_instrument_descriptors[dev].info[2] + a);
    snd_mpu_write_data(0);
}

/*
 * Send a MIDI channel-10 percussion note-off using the instrument key.
 */
void far snd_midi_percussion_off(int a, int b, int dev)
{
    snd_mpu_write_command(0xd7);
    snd_mpu_write_data(0x89);
    snd_mpu_write_data(snd_instrument_descriptors[dev].info[0]);
    snd_mpu_write_data(0);
}

/*
 * Returns without handling MIDI program changes; this backend hook is empty. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far snd_program_change_noop(void)
{
}

/*
 * Send the instrument program change unless its program is -1.
 */
void far snd_midi_select_program(int dev, int a)
{
    int far *info;

    info = snd_instrument_descriptors[dev].info;
    if (*info != -1) {
        snd_mpu_write_command(0xd7);
        snd_mpu_write_data(a + 0xc0);
        snd_mpu_write_data(*info);
    }
}
