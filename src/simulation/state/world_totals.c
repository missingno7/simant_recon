/*
 * Defines world food, water, queen and digging totals together with colony outcome flags. The
 * same bundle includes the editor message delay value.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

/* Cached red dig x mean; refreshed on positive dig counts, not on FillDirtR.
 * DOS source anchors and SaveRec membership: evidence/semantic/world-model/fields.json. */
int far TileMassXR;
/* Cached red dig y mean, in nest tiles; may be stale after fill.
 * DOS source anchors and SaveRec membership: evidence/semantic/world-model/fields.json. */
int far TileMassYR;
/* Signed dig counter, reset after initial entrance construction. DigTileThemB
 * counts accepted attempts; FillDirtB decrements only above 1. Not exact current area.
 * DOS source anchors and SaveRec membership: evidence/semantic/world-model/fields.json. */
int far TilesDugB;
/* Rain boundary row 4..64 through DoWater; 64 means no in-grid water row.
 * Rain decrements before AddWater; drying calls DropWater before incrementing.
 * DOS source anchors and SaveRec membership: evidence/semantic/world-model/fields.json. */
int far WaterTable;
int far BlkQueens;
int far RedQueens;
/* The source graph declares both long views; all four observed stores write zero. */
typedef union { long signed_view; unsigned long unsigned_view; } FAR_LONG_VIEWS;
FAR_LONG_VIEWS far EditMsgDelay;
int far BlackLost;
int far RedLost;
/* Incremental surface food-unit count, not food-cell count; RandWorld zeroes it.
 * DOS source anchors and SaveRec membership: evidence/semantic/world-model/fields.json. */
int far FoodA;
/* Signed long sum of counted black dig x coordinates; FillDirtB subtracts/clamps.
 * DOS source anchors and SaveRec membership: evidence/semantic/world-model/fields.json. */
long far TileTotXB;
/* Signed long sum of counted black dig y coordinates; FillDirtB subtracts/clamps.
 * DOS source anchors and SaveRec membership: evidence/semantic/world-model/fields.json. */
long far TileTotYB;
/* Signed long sum of counted red dig x coordinates; FillDirtR subtracts/clamps.
 * DOS source anchors and SaveRec membership: evidence/semantic/world-model/fields.json. */
long far TileTotXR;
/* Signed long sum of counted red dig y coordinates; FillDirtR subtracts/clamps.
 * DOS source anchors and SaveRec membership: evidence/semantic/world-model/fields.json. */
long far TileTotYR;
/* Cached black dig x mean; DigTileB/ThemB update iff signed count>0.
 * DOS source anchors and SaveRec membership: evidence/semantic/world-model/fields.json. */
int far TileMassXB;
/* Cached black dig y mean; FillDirtB does not refresh it.
 * DOS source anchors and SaveRec membership: evidence/semantic/world-model/fields.json. */
int far TileMassYB;
