/*
 * Active MIDI song handle, timing conversion and per-channel instrument and priority views.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Handle for the active song data used by the MIDI decoder.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 */

char far * far * far midi_song_data_handle;
/*
 * Size reported by mem_Size for the active song handle.
 */
int far midi_song_data_bytes;
/*
 * Big-endian division field read at song offset 12.
 */
int far midi_header_division;
/*
 * Fixed-point scale multiplied by track tick delta, then shifted eight.
 */
long far midi_tick_delay_scale;
/*
 * Instrument descriptor index selected for each MIDI channel.
 */
int far midi_channel_instruments[14];
/*
 * Voice-allocation priority supplied by each MIDI channel's note-on call.
 */
int far midi_channel_priorities[14];
