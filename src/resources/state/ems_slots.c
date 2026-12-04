/*
 * Handle to database EMS cache slot records.
 * Logical grouping is ours, inferred from DOS consumers; historical TU ownership
 * and original allocation extents remain unproven. No initial values are added.
 * Per-object evidence: evidence/canonical/storage.json.
 * Windows: unknown; no historical storage-TU pairing is claimed.
 */

typedef struct { unsigned int age; int file; int page; } EmsSlot;

/*
 * Handle for database EMS page-cache slot records.
 */
EmsSlot far * far * far db_ems_slot_list_handle;
