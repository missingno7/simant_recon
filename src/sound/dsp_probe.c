/*
 * Resets and probes the sound card DSP. It waits for the device acknowledgement and reports
 * whether the probe succeeded.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 29B8; complete original translation unit.
 * Windows: none (DOS only), based on the platform-specific code or DOS release data.
 * Build profile: msc600ax; /AL /Os /Oe /Og /Gs /Zi.
 */

#include "hardware_ids.h"

/*
 * Sound Blaster base address used for DSP reset and detection.
 */
unsigned snd_sb_io_base = 0;

extern void far snd_port_write_byte(int port, char value);
extern unsigned char far snd_port_read_byte(int port);

/*
 * Pulse DSP reset and test for AAh; the first status test uses an uninitialized local.
 */
int far snd_probe_dsp_reset_ack(void)
{
    int i;
    unsigned char c;

    snd_port_write_byte(snd_sb_io_base + SND_BLASTER_RESET_OFFSET, 1);
    for (i = 0; i < 9999; i++)
        ;
    snd_port_write_byte(snd_sb_io_base + SND_BLASTER_RESET_OFFSET, 0);
    for (i = 0; i < 9999; i++)
        ;
    for (i = 0; i < 200 && !(c & 0x80); i++)
        c = snd_port_read_byte(snd_sb_io_base + SND_BLASTER_STATUS_OFFSET);
    if (snd_port_read_byte(snd_sb_io_base + SND_BLASTER_READ_OFFSET) == 0xaa)
        return 1;
    return 0;
}
