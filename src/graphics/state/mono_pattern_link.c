/*
 * Defines a minimal monochrome pattern linkage symbol for the supported VGA build. The current
 * functional domain performs no data access through it.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 55B3. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 *
 * Minimal linkage owner; the supported VGA8 domain performs no data access.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * mono_minimap_pattern_data: LoadMonoPats copies/inverts second pattern object 271Ah here;
 *   mono_minimap indexes it by resource colour. Current source owner declares only a one-byte
 *   linkage object, not proven full historical extent.
 */

/* LoadMonoPats copies/inverts the second monochrome pattern resource
 * 271A here; monochrome minimap code indexes by resource colour.
 * This one-byte linkage definition does not establish the full DOS extent.
 */
unsigned char near mono_minimap_pattern_data[1];
