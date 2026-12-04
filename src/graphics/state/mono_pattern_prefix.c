/*
 * Defines the twenty four byte leading view of monochrome pattern storage. LoadMonoPats fills
 * this registered prefix.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 55B3. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 *
 * Symbol evidence notes (descriptive unless marked recovered):
 * mono_pattern_inverted_prefix: LoadMonoPats copies/inverts exactly 24 bytes after the first
 *   pattern resource header into this 24-byte near buffer.
 */

/* LoadMonoPats copies exactly 24 bytes after the first pattern resource
 * header and complements each byte here for monochrome minimap use.
 */
unsigned char near mono_pattern_inverted_prefix[24];
