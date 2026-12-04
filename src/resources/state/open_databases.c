/*
 * Defines the four functional open database records and handle slots. The records share typed
 * views of index data, file handles and record headers.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

typedef union IndexKey {
    char far *data;               /* m1986 view of the first four index bytes */
    long offset;                  /* m19A9 view used for the .DAT record offset */
} IndexKey;

typedef struct IndexEntry {
    IndexKey key;
    int id;
    unsigned char kind;
    unsigned char flags;
} IndexEntry;

typedef struct IndexHeader {
    int count;
    int spare;
    long stat1;
    long stat2;
    long stat3;
    int field8;
    int field9;
} IndexHeader;

typedef struct DBHeader {
    long magic;
    int count;
    long freeBytes;
    long wastedBytes;
} DBHeader;

typedef struct OpenDBIndexView {
    IndexEntry far *index;
    IndexHeader header;
} OpenDBIndexView;

typedef union OpenDBIndexArea {
    OpenDBIndexView typed;
    char bytes[0x18];           /* m1A28/m19A9 raw 24-byte view */
} OpenDBIndexArea;

typedef union OpenDBIndexFileView {
    int indexFile;
    char bytes[2];               /* m1A28's pad[2] view */
} OpenDBIndexFileView;

typedef struct OpenDBRec {
    char name[0x50];
    OpenDBIndexArea indexArea;
    DBHeader dbHeader;
    OpenDBIndexFileView indexFileArea;
    int file;
    int dirty;
} OpenDBRec;

/* Four database slots, addressed by OpenDB/FindIndex/DBRecall.
 * GetFreeHandle initially clears name[0]; an empty name marks a free slot,
 * and CloseDB clears it again. Each live slot retains the root path, loaded
 * index, file descriptors, data header and dirty flag (124 DOS bytes).
 */
OpenDBRec far openDBData[4];
/* Database-slot numbers in resource search order: db_SetDataBase appends
 * an OpenDB result, db_LoadObject probes entries 0..db_numOfHandles-1.
 * The backing view has four words; this array is not a DOS file-handle table.
 */
int far db_handles[4];
