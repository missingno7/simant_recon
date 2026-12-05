/*
 * Opens and closes the database data files and manages file handles. It also formats DOS file
 * errors for the application.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 1A28; complete original translation unit.
 * Windows: SIMTWO, from recorded function pairs in the Windows symbol inventory.
 * Build profile: msc600ax; /AL /Os /Oeg /Gs /Zi.
 */

#include "hardware_ids.h"

typedef struct {
    long magic;
    int count;
    long freeBytes;
    long wastedBytes;
} DBHeader;

typedef struct {
    char name[0x50];
    char index[0x18];
    DBHeader header;
    char pad[2];
    int file;
    int dirty;
} OpenDBRec;

extern OpenDBRec far openDBData[];
extern int near errno;
extern char far * near sys_errlist[];

extern int far sprintf(char far *buffer, char far *format, ...);
extern int far open(char far *path, int flags, ...);
extern int far read(int fd, void far *buffer, unsigned int count);
extern int far write(int fd, void far *buffer, unsigned int count);
extern int far close(int fd);
extern long far lseek(int fd, long offset, int origin);
extern char far * far _fstrncpy(char far *dst, char far *src, unsigned int n);
extern char far * far _fstrrchr(char far *s, int c);
extern void far Punt(char far *format, ...);
extern void far OpenIndex(char far *name, int db);
extern void far CreateIndex(char far *name, int db);
extern void far CloseIndex(int db);

static int s_394E = 0;

int far GetFreeHandle(void);
void far CopyRootName(char far *dst, char far *src);
void far DosPunt(char far *message);

/*
 * Claims one of four database slots, normalizes its root name, opens or creates the DAT file, and reads its header plus NDX index on the existing-file path. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far OpenDB(char far *name)
{
    char path[100];
    int db;

    db = GetFreeHandle();
    if (db == -1) Punt("Out of handles.");
    CopyRootName(openDBData[db].name, name);
    sprintf(path, "%s.dat", openDBData[db].name);
    if ((openDBData[db].file = open(path, DOS_OPEN_BINARY_RDWR)) <= 0) {
        if ((openDBData[db].file = open(path, DOS_OPEN_BINARY_CREATE_RDWR, DOS_CREATE_OWNER_READ_WRITE)) <= 0)
            DosPunt("Cannot create data file.");
        openDBData[db].header.magic = 0x12345678L;
        openDBData[db].header.freeBytes = 0L;
        openDBData[db].header.wastedBytes = 0L;
        CreateIndex(openDBData[db].name, db);
        openDBData[db].dirty = 1;
    } else {
        read(openDBData[db].file, &openDBData[db].header, 14);
        OpenIndex(openDBData[db].name, db);
        openDBData[db].dirty = 0;
    }
    return db;
}

void far f_1A28_0148(void)
{
}

/*
 * Writes the 14-byte database header when marked dirty, closes its file and index, then clears the slot?s root name. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far CloseDB(int db)
{
    int file;

    file = openDBData[db].file;
    if (openDBData[db].dirty) {
        lseek(file, 0L, 0);
        write(file, &openDBData[db].header, 14);
    }
    close(file);
    CloseIndex(db);
    openDBData[db].name[0] = 0;
}

/*
 * Copies a database path into the 80-byte root field, removes leading dots, and strips an extension after the last backslash-delimited component. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far CopyRootName(char far *dst, char far *src)
{
    char far *dot;

    _fstrncpy(dst, src, 79);
    dst[79] = 0;
    while (*dst == '.')
        dst++;
    if ((dot = _fstrrchr(dst, '.')) != 0L && _fstrrchr(dst, '\\') < dot)
        *dot = 0;
}

/*
 * Initializes the four database-slot names on first use, then returns the first slot whose root name is empty or -1 when all are occupied. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far GetFreeHandle(void)
{
    int i;

    if (!s_394E) {
        s_394E = 1;
        for (i = 0; i < 4; i++)
            openDBData[i].name[0] = 0;
    }
    for (i = 0; i < 4; i++)
        if (openDBData[i].name[0] == 0)
            return i;
    return -1;
}

/*
 * Formats DOS file errors for Punt, with a specific message for error 24 (too many open files); it terminates the current operation. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far DosPunt(char far *message)
{
    if (errno == 24)
        Punt("Too many files open.  You need a statement 'FILES=12' in\nyour config.sys file.  Please refer to your dos manual\nfor more information.");
    Punt("%s\nDos error: %d: %s", message, errno, sys_errlist[errno]);
}
