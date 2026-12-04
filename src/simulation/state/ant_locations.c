/*
 * Defines yellow ant and red initiator positions and planes. Commands and movement use the two
 * location triples.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 *
 * These are six registered signed game words.
 */

/* Player yellow ant map location. Nest lists and surface use distinct coordinate systems;
 * plane disambiguates. */
int far MeLocX;
/* Player yellow ant map location. Nest lists and surface use distinct coordinate systems;
 * plane disambiguates. */
int far MeLocY;
/* Map/list selector:1 surface,2 black nest,3 red nest. Generic accessors also accept<=1 as
 * surface and >2 as red; that permissiveness is not a new game plane. */
int far MePlane;
/* Red initiator map location. Nest lists and surface use distinct coordinate systems; plane
 * disambiguates. */
int far RedLocX;
/* Red initiator map location. Nest lists and surface use distinct coordinate systems; plane
 * disambiguates. */
int far RedLocY;
/* Map/list selector:1 surface,2 black nest,3 red nest. Generic accessors also accept<=1 as
 * surface and >2 as red; that permissiveness is not a new game plane. */
int far RedPlane;
