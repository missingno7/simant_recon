/*
 * Opens and searches database index files. Create and write-side index operations are empty in
 * the read-only DOS game.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 1986; complete original translation unit.
 * Windows: SIMTWO, from recorded function pairs in the Windows symbol inventory. Some pairs are
 * HIGH confidence, not confirmed.
 * Build profile: msc600ax; /AL /Os /Oeg /Gs /Zi.
 * Steered functions: FindIndex.
 */

#include "hardware_ids.h"

typedef struct {
    char far *data;
    int id;
    unsigned char kind;
    unsigned char spare;
} IndexEntry;

typedef struct {
    int count;
    int spare;
    long stat1;
    long stat2;
    long stat3;
    int field8;
    int field9;
} IndexHeader;

typedef struct {
    char name[0x50];
    IndexEntry far *index;
    IndexHeader indexHeader;
    char dbHeader[14];
    int indexFile;
    int file;
    int dirty;
} OpenDBRec;

extern OpenDBRec far openDBData[];
extern int far db_index_lower_bound;
extern IndexEntry far * far db_index_search_entry;

extern int far sprintf(char far *buffer, char far *format, ...);
extern int far open(char far *path, int flags, ...);
extern int far read(int fd, void far *buffer, unsigned int count);
extern int far close(int fd);
extern void far Punt(char far *format, ...);
extern void far DosPunt(char far *message);
extern char far * far * far Ralloc(long size, int flags, char far * name);
extern void far free(void far *p);

/*
 * Opens the database?s NDX file, reads its 20-byte header and eight-byte index entries into movable memory, then closes the index descriptor. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far OpenIndex(char far *path, int db)
{
    char name[100];
    int fd;
    unsigned int size;
    IndexEntry far *index;

    sprintf(name, "%s.ndx", path);
    fd = openDBData[db].indexFile = open(name, DOS_OPEN_BINARY_RDWR);
    if (fd <= 0)
        DosPunt("Index file missing");
    read(fd, &openDBData[db].indexHeader, 20);
    size = openDBData[db].indexHeader.count << 3;
    index = openDBData[db].index = *Ralloc((long)size, 0, name);
    if (index == 0L)
        Punt("Not enough memory to read index file in.");
    read(fd, index, size);
    close(fd);
}

/*
 * The current DOS implementation returns without creating index contents; the caller invokes it on the new-database path, so the intended creation work is not present here. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far CreateIndex(char far *name, int db)
{
}

/*
 * Releases the in-memory index array when one is attached to the database record. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far CloseIndex(int db)
{
    if (openDBData[db].index)
        free(openDBData[db].index);
}


/*
 * Binary-searches the sorted index by resource kind and then id, storing the search bounds and candidate entry in shared scratch; it returns the matching entry or null. The recorded static call path contains no S/R draw or SaveRec write.
 */
IndexEntry far * far FindIndex(int db, int id, int kind)
{
    int mid;
    int top;

    db_index_lower_bound = 0;
    top = openDBData[db].indexHeader.count - 1;
    if (top == -1)
        return 0L;
    while (db_index_lower_bound <= top) {
        mid = (db_index_lower_bound + top) / 2;
        db_index_search_entry = &openDBData[db].index[mid];
        /* Steering (GOTO-1): a forward goto to the shared upper-bound store, with an
         * else after it, gives the original branch order; without the else, or as one
         * condition, the lower-bound store comes first. Original structure unknown. */
        if (db_index_search_entry->kind > kind)
            goto high;
        else if (db_index_search_entry->kind != kind || db_index_search_entry->id < id) {
            db_index_lower_bound = mid + 1;
            continue;
        }
high:
        top = mid - 1;
    }
    db_index_search_entry = &openDBData[db].index[db_index_lower_bound];
    if (db_index_search_entry->id == id && db_index_search_entry->kind == kind)
        return db_index_search_entry;
    return 0L;
}


/* The index module's remaining write-side entry points (Win16 order after FindIndex:
 * DeleteCurrentIndex, AddIndex, DeleteIndex) are empty in the read-only DOS build, like
 * CreateIndex: three unreferenced retf at 1986:0235-0237 ending the object at 19A98. */
void far f_1986_0235(void)
{
}

void far f_1986_0236(void)
{
}

void far f_1986_0237(void)
{
}
