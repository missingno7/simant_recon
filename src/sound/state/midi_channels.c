/*
 * Active MIDI song handle, timing conversion and per-channel instrument and priority views.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Handle for the active song data used by the MIDI decoder.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 */

/* Active song-data handle copied from snd_active_song_record->data by
 * snd_load_and_start_song. Due-event service obtains its segment again
 * before decoding; mem_Size supplies midi_song_data_bytes.
 */
char far * far * far midi_song_data_handle;
/*
 * Size reported by mem_Size for the active song handle.
 */
int far midi_song_data_bytes;
/* Big-endian MIDI division at byte 12, read by snd_song_initialize_tracks;
 * snd_song_dispatch_meta_event passes it with tempo meta-event values
 * to snd_song_set_tempo. Stored as a DOS word.
 */
int far midi_header_division;
/*
 * Fixed-point scale multiplied by track tick delta, then shifted eight.
 */
long far midi_tick_delay_scale;
/* Fourteen channel instrument selectors copied from the Song record at
 * start, changed by program events via snd_song_set_channel_instrument,
 * and used for note-on/off dispatch. Malformed channel bounds are unchecked.
 */
int far midi_channel_instruments[14];
/* Fourteen per-channel note-allocation priorities copied from the Song
 * record at start. snd_song_dispatch_note forwards the selected word to
 * snd_start_instrument_note; no later priority writer is established.
 */
int far midi_channel_priorities[14];
