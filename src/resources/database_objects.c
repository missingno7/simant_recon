/*
 * Provides the database object loading and lifetime API. It selects databases and connects
 * object handles to the cache, including purge, release and unhook operations.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 1A53; complete original translation unit.
 * Windows: SIMTWO, from recorded function pairs in the Windows symbol inventory.
 * Build profile: msc600ax; /AL /Os /Oeg /Gs /Zi.
 *
 * DOS memory handles are far pointers.
 */

extern int far sprintf(char far *buffer, char far *format, ...);
extern int far access(char far *path, int mode);
extern void far Punt(char far *format, ...);
extern int far WinPrintf(char far *format, ...);
extern int far OpenDB(char far *name);
extern void far res_cache_maintenance_noop(void);
extern void far * far ch_CreateTable(int size);
extern char far * far ch_LookUpId(int object, int kind, void far *table);
extern int far ch_AddEntry(int object, int kind, void far *table, char far *handle);
extern char far * far DBRecall(int db, int object, int kind, int far *size);
extern void far RallocSetType(char far * far * handle, int type);
extern void far RallocFree(char far * far * handle);
extern int far ch_LookUpHandle(char far *handle, void far *table, int far *object, int far *kind);
extern void far ch_DeleteEntry(int object, int kind, void far *table);
extern void far ch_RemoveEntry(int object, int kind, void far *table);
extern void far ch_PurgeCache(void far *table);
extern void far CloseDB(int db);
extern void far DBDelete(int db, int object, int kind);
extern void far DBAdd(int db, int a4, int a5, int a6, int object, int kind, int a3);
extern int far db_handles[];

int db_numOfHandles = 0;
void far *db_cacheTable = 0L;
int db_closed = 1;

/*
 * Tests whether the named DAT file can be found with access mode zero; it does not open or modify the database. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far db_Exists(char far *name)
{
    char path[100];

    sprintf(path, "%s.dat", name);
    if (access(path, 0) != -1)
        return 1;
    return 0;
}

/*
 * Opens the named database, records its slot in the active-handle list, and lazily creates the resource cache table. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far db_SetDataBase(char far *name)
{
    int handle;

    db_closed = 0;
    if (db_numOfHandles)
        res_cache_maintenance_noop();
    if (db_cacheTable == 0L)
        db_cacheTable = ch_CreateTable(0);
    db_handles[db_numOfHandles] = OpenDB(name);
    handle = db_handles[db_numOfHandles++];
    if (handle < 0)
        Punt("Cannot open database %s", name);
    return handle;
}

char far * far db_LoadObject(int object, int kind);

/*
 * Load the resource and mark a successful allocation firm.
 */
char far * far res_load_firm_object(int object, int kind)
{
    char far *handle;

    handle = db_LoadObject(object, kind);
    if (handle)
        RallocSetType(handle, 1);
    return handle;
}

/*
 * Loads a cached resource object and changes its allocator class only when a handle is returned. The recorded static call path contains no S/R draw or SaveRec write.
 */
char far * far res_load_with_alloc_type(int object, int kind, int type)
{
    char far *handle;

    handle = db_LoadObject(object, kind);
    if (handle)
        RallocSetType(handle, type);
    return handle;
}

/*
 * Returns a cached object when present or recalls it from the open databases and inserts it in the cache; a cache hit reclassifies the block as hard. The recorded static call path contains no S/R draw or SaveRec write.
 */
char far * far db_LoadObject(int object, int kind)
{
    char far *handle;
    int size;
    int i;

    if (db_numOfHandles <= 0)
        Punt("Load attempt with database closed");
    handle = ch_LookUpId(object, kind, db_cacheTable);
    if (!handle) {
        res_cache_maintenance_noop();
        for (i = 0; i < db_numOfHandles; i++) {
            if ((handle = DBRecall(db_handles[i], object, kind, &size)) != 0L) {
                if (!ch_AddEntry(object, kind, db_cacheTable, handle))
                    Punt("Cache table full, can't load object");
                return handle;
            }
        }
        WinPrintf("Memory full or object missing - cannot load object:id=%d, type=%d", object, kind);
        return 0L;
    }
    RallocSetType(handle, 0);
    return handle;
}

/*
 * Removes a matching object from the cache and frees its handle when the cache is active. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far db_PurgeObject(int object, int kind)
{
    char far *handle;

    if (db_numOfHandles < 0)
        Punt("Purge attempt with database closed");
    handle = ch_LookUpId(object, kind, db_cacheTable);
    if (handle) {
        ch_DeleteEntry(object, kind, db_cacheTable);
        RallocFree(handle);
    }
}

/*
 * Looks up a cached handle, removes its entry and frees it; an unknown handle only emits a diagnostic. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far db_PurgeHandle(char far *handle)
{
    int object;
    int kind;

    if (db_numOfHandles < 0)
        Punt("Purge attempt with database closed");
    if (ch_LookUpHandle(handle, db_cacheTable, &object, &kind)) {
        ch_DeleteEntry(object, kind, db_cacheTable);
        RallocFree(handle);
    } else
        WinPrintf("\a\nPurge handle - handle not found!! handle=%p", handle);
}

/*
 * Changes the handle?s allocator class to soft/discardable without removing its cache entry. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far db_ReleaseHandle(char far *handle)
{
    RallocSetType(handle, 3);
}

/*
 * For object ids below 30000, marks a cached object soft/discardable; a missing cached id faults. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far db_ReleaseObject(unsigned int object, int kind)
{
    char far *handle;

    if (object < 30000) {
        if (db_numOfHandles < 0)
            Punt("Purge attempt with database closed");
        handle = ch_LookUpId(object, kind, db_cacheTable);
        if (handle)
            RallocSetType(handle, 3);
        else
            Punt("Release %d not in cache! ");
    }
}

/*
 * Removes the object id and kind from the resource cache but leaves its movable block allocated. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far db_UnhookObject(int object, int kind)
{
    if (db_numOfHandles < 0)
        Punt("Unhook attempt with database closed");
    ch_RemoveEntry(object, kind, db_cacheTable);
}

/*
 * Closes open database handles in reverse order, purges the resource cache, and clears the cache-table pointer. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far db_CloseDataBase(void)
{
    while (db_numOfHandles > 0) {
        --db_numOfHandles;
        CloseDB(db_handles[db_numOfHandles]);
    }
    ch_PurgeCache(db_cacheTable);
    db_cacheTable = 0L;
}

/*
 * Runs the maintenance hook, deletes and unhooks the old record, then calls the unsupported add path with the replacement arguments. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far db_ReplaceObject(int object, int kind, int a3, int a4, int a5, int a6)
{
    res_cache_maintenance_noop();
    DBDelete(db_handles[0], object, kind);
    db_UnhookObject(object, kind);
    DBAdd(db_handles[0], a4, a5, a6, object, kind, a3);
}

/*
 * Runs the maintenance hook, unhooks the cached object, then calls the unsupported add path; the current build therefore faults on save. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far db_SaveObject(int object, int kind, int a3, int a4, int a5, int a6)
{
    res_cache_maintenance_noop();
    db_UnhookObject(object, kind);
    DBAdd(db_handles[0], a4, a5, a6, object, kind, a3);
}
