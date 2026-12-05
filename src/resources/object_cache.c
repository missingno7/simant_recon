/*
 * Maintains the resource object cache lookup table. It adds, finds, removes and ages entries and
 * invokes cache hooks.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 1A96; complete original translation unit.
 * Windows: SIMTWO, from recorded function pairs in the Windows symbol inventory. Some pairs are
 * HIGH confidence, not confirmed.
 * Build profile: msc600ax; /AL /Os /Oeg /Gs /Zi.
 *
 * A cache table handle is a far pointer to a far master pointer.
 */

#include <string.h>

typedef union {
    struct {
        int id;
        int type;
    } k;
    char far *h;
} CacheEntry;

typedef struct {
    int count;
    int used;
    CacheEntry e[1];
} CacheTable;

typedef CacheTable far * far *CacheHandle;

extern char far * far * far Ralloc(long size, int flags, char far * name);
extern void far RallocFree(char far * far * handle);
extern long far mem_handle_age_delta(char far * far * handle);
extern void far RallocFreshen(char far * far * handle);
extern int far RallocType(char far * far * handle);
extern int far RallocFreed(char far * far * handle);
extern int far mem_LockLevel(char far * far * handle);
extern void far * far malloc(unsigned size);
extern void far free(void far *p);
extern void far Punt(char far *format, ...);

char far * (far *g_3B7E)(int object, int type) = 0L;
char far * (far *g_3B82)(int object, int type) = 0L;
static int s_3B86 = 0;
static long s_3B88 = 0L;
static long s_3B8C = 0L;
static long s_3B90 = 0L;
static long s_3B94 = 0L;
static int s_8C7A;

int far ch_GetPrime(int n);
int far ch_CleanupTable(CacheHandle table);
int far ch_DumpOldest(CacheHandle table);
char far * far ch_LookUpId(int object, int type, CacheHandle table);

/*
 * Allocates a resource cache with the requested prime-sized capacity, or 503 entries for zero, and initializes its key and handle slots as empty. The recorded static call path contains no S/R draw or SaveRec write.
 */
CacheHandle far ch_CreateTable(int size)
{
    CacheHandle table;

    if (size == 0)
        size = 503;
    else
        size = ch_GetPrime(size);
    _fmemset(*(table = Ralloc((long)(size * 8 + 4), 0, "cachetable")), -1, (size + 1) * 4);
    (*table)->count = size;
    (*table)->used = 0;
    return table;
}

/*
 * Finds a matching key, marks its id empty, clears the paired handle and decrements the used count; returns whether an entry was removed. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far ch_RemoveEntry(int object, int type, CacheHandle table)
{
    if (ch_LookUpId(object, type, table)) {
        (*table)->e[s_3B86].k.id = -1;
        (*table)->e[(*table)->count + s_3B86].h = 0L;
        (*table)->used--;
        return 1;
    }
    return 0;
}

/*
 * Frees every resource handle still represented by a live cache key, then releases the cache table itself. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far ch_PurgeCache(CacheHandle table)
{
    int count;
    int i;
    CacheEntry far *p;

    count = (*table)->count;
    p = (*table)->e;
    for (i = 0; i < count; p++, i++) {
        if (p->k.id != -1)
            RallocFree((*table)->e[i + count].h);
    }
    RallocFree(table);
}

/*
 * Scans paired key/handle arrays for a live handle and returns its object id and kind through the output pointers. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far ch_LookUpHandle(char far *handle, CacheHandle table, int far *object, int far *type)
{
    int i;
    int count;
    CacheEntry far *key;
    CacheEntry far *hp;

    count = (*table)->count;
    key = (*table)->e;
    hp = &(*table)->e[count];
    for (i = 0; i < count; i++, key++, hp++) {
        if (key->k.id != -1 && hp->h == handle) {
            *object = key->k.id;
            *type = key->k.type;
            return 1;
        }
    }
    return 0;
}

/*
 * Uses the optional lookup hook, then probes the descending wrapped hash table for an id/kind pair; records probe counters and slot, refreshes the hit?s age, and removes stale discarded handles through cleanup. The recorded static call path contains no S/R draw or SaveRec write.
 */
char far * far ch_LookUpId(int object, int type, CacheHandle table)
{
    char far *handle;
    int probes;
    int count;
    int start;
    int i;
    CacheEntry far *base;
    CacheEntry far *p;

    probes = 0;
    if (g_3B7E) {
        handle = (*g_3B7E)(object, type);
        if (handle)
            return handle;
    }
    count = (*table)->count;
    base = (*table)->e;
    i = start = (object + (object >> 8) + type * 7) % count;
    p = base + i;
    for (; i >= 0; i--, p--, probes++) {
        if (p->k.id == object && p->k.type == type)
            goto found;
        if (p->k.id == -1)
            goto missing;
    }
    for (i = count - 1, p = base + i; i >= start; i--, p--) {
        if (p->k.id == object && p->k.type == type)
            goto found;
        if (p->k.id == -1)
            goto missing;
        probes++;
    }
    goto missing;
found:
    s_3B90 += probes;
    s_3B88++;
    s_3B86 = i;
    handle = (*table)->e[count + i].h;
    if (RallocFreed(handle)) {
        ch_CleanupTable(table);
        goto missing;
    }
    RallocFreshen(handle);
    return handle;
missing:
    s_3B86 = i;
    s_3B94 += probes;
    s_3B8C++;
    return 0L;
}

/*
 * Cleans stale entries or discards the oldest unlocked soft object when capacity or the maintenance threshold is reached, then stores a unique id/kind/handle pair. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far ch_AddEntry(int object, int type, CacheHandle table, char far *handle)
{
    register int used;
    int count;

    count = (*table)->count;
    used = (*table)->used;
    s_8C7A++;
    if (used == count || s_8C7A > 30) {
        s_8C7A = 0;
        if (ch_CleanupTable(table) == count && ch_DumpOldest(table) == count)
            return 0;
    }
    if (ch_LookUpId(object, type, table))
        Punt("Attemp to add ID already present in lookup table");
    (*table)->e[s_3B86].k.id = object;
    (*table)->e[s_3B86].k.type = type;
    (*table)->e[count + s_3B86].h = handle;
    (*table)->used++;
    return 1;
}

/*
 * Marks a found key empty, clears its paired handle and decrements the used count; returns whether the key existed. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far ch_DeleteEntry(int object, int type, CacheHandle table)
{
    if (ch_LookUpId(object, type, table)) {
        (*table)->e[s_3B86].k.id = -1;
        (*table)->e[(*table)->count + s_3B86].h = 0L;
        (*table)->used--;
        return 1;
    }
    return 0;
}

/*
 * Removes cache entries whose blocks were discarded and are no longer locked, freeing their stale handles and updating the used count. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far ch_CleanupTable(CacheHandle table)
{
    int count;
    CacheEntry far *hp;
    CacheEntry far *kp;

    count = (*table)->count;
    hp = &(*table)->e[count];
    kp = (*table)->e;
    while (count--) {
        if (kp->k.id != -1 && hp->h && RallocFreed(hp->h) && !mem_LockLevel(hp->h)) {
            RallocFree(hp->h);
            kp->k.id = -1;
            (*table)->used--;
        }
        kp++;
        hp++;
    }
    return (*table)->used;
}

/*
 * Finds the oldest unlocked soft block represented in the table, frees it and clears its cache entry; faults if live entries exist but no positive-age candidate is found. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far ch_DumpOldest(CacheHandle table)
{
    unsigned long oldest;
    unsigned long age;
    int count;
    CacheEntry far *hp;
    CacheEntry far *kp;
    CacheEntry far *oldH;
    CacheEntry far *oldK;
    CacheTable far *tp;

    oldest = 0L;
    count = (*table)->count;
    hp = &(*table)->e[count];
    tp = *table;
    kp = tp->e;
    if (tp->used) {
        while (count--) {
            if (kp->k.id != -1) {
                age = mem_handle_age_delta(hp->h);
                if (age > oldest && RallocType(hp->h) == 3 && !mem_LockLevel(hp->h)) {
                    oldest = age;
                    oldH = hp;
                    oldK = kp;
                }
            }
            hp++;
            kp++;
        }
        if (oldest == 0L)
            Punt("no memory over 0 in age!");
        RallocFree(oldH->h);
        oldK->k.id = -1;
        oldH->h = 0L;
        (*table)->used--;
    }
    return (*table)->used;
}

/*
 * Finds the first prime at least as large as the requested capacity by trial division, using a temporary array of up to 400 primes. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far ch_GetPrime(int n)
{
    int prime;
    int cand;
    int far *primes;
    int j;
    int nprimes;

    prime = 1;
    cand = 2;
    nprimes = 0;
    primes = malloc(800);
    for (; prime < n; cand++) {
        if (nprimes >= 400)
            break;
        for (j = 0; j < nprimes; j++)
            if (cand % primes[j] == 0)
                goto next;
        primes[nprimes++] = prime = cand;
next:   ;
    }
    free(primes);
    return prime;
}

/*
 * Installs optional object-lookup and release callbacks used by the resource cache. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far ch_SetCacheHooks(char far * (far *cache)(int object, int type),
                     char far * (far *release)(int object, int type))
{
    g_3B7E = cache;
    g_3B82 = release;
}
