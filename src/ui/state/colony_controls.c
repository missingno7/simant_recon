/*
 * Defines mode and caste triangle geometry, values, animation sets and knob object indices.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 *
 * The functional ownership and OMF/runtime probes do not establish an
 * original object boundary, address, segment order or initial bytes.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * caste_knob_anim_object_id: DOS win_DrawCasteWindow stores hanim_AddAnimObject result and
 *   uses it to update the caste knob within casteAnimHandle. Animation-set-local id, not a
 *   resource number.
 */

struct TriLevel {
    unsigned frac;
    unsigned mid;
    unsigned weight;
};

#include "pt.h"

struct TriPoints {
    int apexX;
    int apexY;
    int leftX;
    int leftY;
    int rightX;
    int rightY;
};

/* Current caste triangle fractions, each unsigned 0..65535; initControls
 * loads defaults, ProcCasteEvent edits/restores them. cvtLevels2IdealCaste
 * converts mid/weight to workers/soldiers and splits frac between sexes.
 * Saved as six bytes; GetTriLatDist normally makes their sum 65535.
 */
struct TriLevel far casteLevels;
struct TriLevel far modeLevels;

/* root:0798 initControls loads the bitmap dimensions; InitTriVars writes the
 * four dimensions and the associated mode/caste triangle geometry. */
struct Pt far knobSize;
/* Current triangle height in pixels, overwritten by InitTriVars from
 * the selected object rectangle. GetTriLatDist and SetTriLatPoint use
 * this shared geometry when converting pixels and 0..65535 fractions.
 */
unsigned far triHeight;
/* Current triangle width in pixels, overwritten by InitTriVars from
 * the selected object rectangle. GetTriLatDist and SetTriLatPoint use
 * this shared geometry when converting pixels and 0..65535 fractions.
 */
unsigned far triWidth;
/* InitTriVars stores floor(triangle pixel width/2), the left half-width.
 * Fraction/point conversion reads this shared value.
 */
unsigned far triWidthL;
/* InitTriVars stores floor(triangle pixel width/2), the right half-width.
 * No independent DOS reader of this copy is established.
 */
unsigned far triWidthR;
/* Six screen-pixel coordinates of the activity triangle: apex, left
 * base, right base. InitTriVars fills it through a pointer; control
 * drag/knob conversions use the same record through pointer parameters.
 */
struct TriPoints far modeVerts;
/* Six screen-pixel coordinates of the caste triangle: apex, left
 * base, right base. InitTriVars fills it through a pointer; control
 * drag/knob conversions use the same record through pointer parameters.
 */
struct TriPoints far casteVerts;
/* InitTriVars stores floor((triangle half-width<<8)/height), a
 * fixed-point pixel slope with eight fractional bits. No independent
 * DOS reader of this retained geometry value is established.
 */
long far leftYSlope;
/*
 * Mode triangle point before subtracting half the knob dimensions.
 */
struct Pt far mode_knob_center;
/*
 * Caste triangle point before subtracting half the knob dimensions.
 */
struct Pt far caste_knob_center;

typedef char far * far *Handle;

/* Animation-set handle for the caste triangle knob. The draw hook
 * creates it lazily with hanim_MakeAnimSet and updates its object;
 * the window close hook frees the handle and clears this cell.
 */
Handle far casteAnimHandle;
/* Animation-set handle for the activity triangle knob. The draw hook
 * creates it lazily with hanim_MakeAnimSet and updates its object;
 * the window close hook frees the handle and clears this cell.
 */
Handle far modeAnimHandle;
/* Caste knob animation object index returned by hanim_AddAnimObject. */
int far caste_knob_anim_object_id;
/*
 * Animation object index used to move the mode triangle knob.
 */
int far mode_knob_anim_index;
