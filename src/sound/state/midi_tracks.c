/*
 * Defines MIDI track scheduler flags and deadlines. Its ten track capacity is a functional
 * choice for the shipped resource domain.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 *
 * Functional scheduler storage for the immutable shipped SOUND corpus.
 * All initialized/current/best indices belong to 0..N-1, 2 <= N <= 10.
 * Capacity 10 is an operational allocation choice, not a historical COMDEF
 * capacity, original allocating translation unit or placement claim.
 * Resource/consumer proof: evidence/canonical/shipped-resource-domain/review.md.
 */

/* Per-track running MIDI status, initialized from the first event and
 * updated through midi_active_status_pointer. Meta type 0x2f is retained
 * as the ended sentinel; shipped songs use at most ten tracks.
 */
unsigned char far midi_track_status[10];
/* Absolute MIDI tick of each track's next event: initialization reads
 * the first variable-length delta, scheduling adds later deltas.
 * 0x7fffffff marks an ended track; shipped songs use at most ten tracks.
 */
long far midi_track_event_ticks[10];
