/*
 * Defines sound device selection and channel control words. The common sound layer and device
 * backends read or update these six values.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 *
 * Historical COMDEF identity remains unknown.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * snd_regchip_base_plus_two: snd_init_regchip_channels stores snd_device_io_base+2; no
 *   registered-source read is found.
 * snd_tandy_dac_enabled: snd_init_tandy_channels clears it twice then tests it to choose based
 *   DAC vs speaker output and instrument table.
 */

/* snd_init_regchip_channels stores snd_device_io_base+2 (I/O port).
 * No independent DOS reader is established; no additional purpose claimed.
 */
int far snd_regchip_base_plus_two;
/*
 * Number of sample channels configured before other voice types.
 */
int far snd_sample_channel_count;
/* Tandy DAC/speaker selector tested by snd_init_tandy_channels. That
 * routine clears it both before and after the BIOS query, so its established
 * path selects speaker output; no nonzero producer is established.
 */
int far snd_tandy_dac_enabled;
/*
 * Next voice-table slot while configuring driver channels.
 */
int far snd_voice_build_index;
/*
 * Configured I/O base shared by the selected PSG/register-chip path.
 */
int far snd_device_io_base;
/*
 * Signed volume adjustment added before OPL attenuation calculation.
 */
int far snd_opl_volume_bias;
