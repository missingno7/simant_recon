/*
 * Three allocated strings decoded from the introduction block and displayed by scenario dialogs.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * customer_line1_handle: DOS ShowIntro allocates 40 bytes, copies/decodes 30 bytes from info
 *   block +80h; CustomerIDDialog displays this after Registered To. First of two
 *   registration text lines, content interpretation beyond display role unknown.
 * customer_line2_handle: DOS ShowIntro allocates 50 bytes, copies/decodes 30 bytes from info
 *   block +9Eh; CustomerIDDialog displays this as the second registration text line. No
 *   name/address-field guess.
 * customer_id_text_handle: DOS ShowIntro allocates 30 bytes and generates eight decimal
 *   digits plus NUL; CustomerIDDialog displays it after Customer ID. Global movable handle;
 *   no free of this handle is shown.
 */

typedef char far * far *Handle;

/* Handle to 40 allocated bytes; the intro decodes the first 30 bytes. */
Handle far customer_line1_handle;
/* Handle to 30 allocated bytes; the intro produces eight digits and a terminator. */
Handle far customer_id_text_handle;
/* Handle to 50 allocated bytes; the intro decodes the first 30 bytes. */
Handle far customer_line2_handle;
