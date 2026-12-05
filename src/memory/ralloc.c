/*
 * Implements the relocatable memory manager and its handle, lock and allocation APIs. It also
 * provides malloc style wrappers, discardable blocks and memory diagnostics.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS: resident code; segment 171C; complete original translation unit.
 * Statement layout is inferred from /Zi relocation order, not recovered or unique.
 * Windows: GR, from recorded function pairs in the Windows symbol inventory.
 * Build profile: msc600ax; /AL /Oeg /Gs /Zi.
 * Steered functions: RallocSetType, mem_compact_region.
 *
 * Blocks are paragraph aligned with a 32-byte header; a handle is a far pointer
 * to a far master pointer (the block data, header segment + 2).  Handles may also
 * be passed as indexes encoded as 0F0F:index.
 *
 * Descriptive symbol notes from DOS (names are ours):
 * mem_debug_option_noop: root:171C:0676 is a RETF with alignment NOP; IBMInitStuff passes the /!
 *   option boolean and cleanup passes 0.
 * mem_find_handle_tag_legacy: root:171C:1F52 scans downward from s_2F46-1, compares 13 tag
 *   bytes, and returns matching handle or null when g_2F44 starts zero. Legacy faults preserved:
 *   n never decrements, and comparison pointer is the sign-extended first byte of *name, not
 *   name. No callers found; a safe general tag-search contract is not established.
 */

#include "hardware_ids.h"

#include <dos.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <io.h>
#include <fcntl.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <stdarg.h>

#define SEG(p) ((unsigned long)(p) >> 16)
#define OFF(p) ((unsigned)(p))

typedef struct Block {
    int handle;                 /* +00 offset of the master pointer */
    long size;                  /* +02 requested size in bytes */
    unsigned paras;             /* +06 size in paragraphs incl. header */
    unsigned char type;         /* +08 */
    unsigned char lock;         /* +09 */
    long age;                   /* +0A */
    unsigned next;              /* +0E free list: next block segment */
    unsigned prev;              /* +10 free list: previous block segment */
    unsigned char attr;         /* +12 */
    char name[13];              /* +13 */
} Block;

typedef char far * far *Handle;

#define BLK(s) ((Block far *)((unsigned long)(s) << 16))
#define HDR(h) BLK(SEG(*(h)) - 2)
#define NEXTBLK(p) BLK((p)->paras + SEG(p))

#define CHECKH(h) \
    if (SEG(h) == 0xF0F) { \
        int i = OFF(h); \
        if (i >= 0 && i < g_2F42) \
            h = s_2F46 - i - 1; \
        else \
            Punt("RL5: Invalid handle index"); \
    }

#define INIT() if (!s_2F34) mem_init_movable_heap()

extern signed char far ems_version;
extern int far ems_free_page_count;
extern char far * far ems_page_frame_pointer;
extern unsigned far mem_ems_arena_start_segment;
extern unsigned far mem_ems_arena_paragraphs;
extern unsigned far mem_ems_boundary_segment;
extern char far * far mem_discard_entry_template;
extern unsigned near mem_conventional_paragraphs;
extern unsigned near mem_arena_start_segment;
extern Block far * near mem_arena_first_block;
extern Block far * near mem_arena_end_pointer;
extern Block far * near mem_free_list_cursor;

extern void far Punt(char far *format, ...);
extern int far WinPrintf(char far * format, ...);
extern void far ems_query_page_frame(void);
extern void far ems_query_page_counts(void);
extern int far ems_allocate_pages(int pages);
extern void far ems_map_page(int handle, int logical, int physical);
extern void far ems_free_handle(int handle);
extern void far ems_set_handle_name(int handle, char far *name);
extern int far ems_initialize(void);
extern void far mem_copy_paragraphs(void far *dst, void far *src, unsigned paras);

extern int g_2F44;
extern int g_2F42;

static char b_8C62[14];
static unsigned s_8C70;
static unsigned s_8C72;

static int s_2F2A = 0;
static int s_2F2C = 0;
static int s_2F2E = 0;
static long s_2F30 = 0L;
static int s_2F34 = 0;
static unsigned s_2F36 = 0;
static unsigned s_2F38 = 0;
static unsigned s_2F3A = 0;
static unsigned s_2F3C = 0;
static unsigned s_2F3E = 0;
static unsigned s_2F40 = 0;
int g_2F42 = 0;
int g_2F44 = 0;
static Handle s_2F46 = 0L;
static int s_2F4A = 300;
static int s_2F4C = 0;
static Block s_2F4E = { 0, 0L, 0, 5 };
static int s_2F6E = 0;

void far mem_init_movable_heap(void);
Block far * far mem_free_and_coalesce(Block far *b, int merge);
void far mem_carve_free_block(Block far *b, unsigned paras, int type);
Block far * far mem_find_free_block(unsigned paras, int type, char far *name, int noems);
Block far * far mem_allocate_high_block(unsigned paras, int type);
void far mem_find_free_list_neighbors(Block far *b);
void far mem_release_handle_slot(Handle h);
Handle far Ralloc(long size, int flags, char far *name);
void far RallocFree(Handle h);
void far RallocSetType(Handle h, int flags);
void far mem_discard_handle(Handle h);
Handle far RallocRealloc(Handle h, long size, int flags);
Handle far mem_lock_handle(Handle h);
Handle far mem_unlock_encoded_handle(Handle h);
Handle far mem_handle_from_pointer(char far *p);
char far * far mem_malloc_bridge(unsigned size);

/*
 * Abort with a location and the last allocation tag.
 */
void far mem_abort_with_alloc_context(char far *where)
{
    Punt("MemPunt @%s after %s", where, (char far *)b_8C62);
}

void far f_171C_001E(void)
{
}

/*
 * Release the allocator's EMS handle when present.
 */
void far mem_free_ems_heap(void)
{
    if (s_2F6E)
        ems_free_handle(s_2F6E);
}

/*
 * Allocate and map three EMS pages for the movable heap.
 */
int far mem_init_ems_heap(void)
{
    if (s_2F6E)
        return 1;
    if (ems_initialize()) {
        if (ems_version >= 0x40) {
            ems_query_page_counts();
            if (ems_free_page_count >= 3) {
                ems_query_page_frame();
                mem_ems_arena_start_segment = FP_SEG(ems_page_frame_pointer) + 1;
                s_2F6E = ems_allocate_pages(3);
                mem_ems_arena_paragraphs = 0xBF8;
                ems_set_handle_name(s_2F6E, "RALLOCXX");
                ems_map_page(s_2F6E, 0, 0);
                ems_map_page(s_2F6E, 1, 1);
                ems_map_page(s_2F6E, 2, 2);
                atexit(mem_free_ems_heap);
                return 1;
            }
        }
    }
    return 0;
}

/*
 * Return the diagnostic label for a block type.
 */
char far * far mem_type_name(int type)
{
    switch (type) {
    case 3:
        return "SOFT";
    case 1:
        return "FIRM";
    case 0:
        return "HARD";
    case 5:
        return "DISCARDED";
    case 0x80:
        return "FREE";
    case 2:
        return "SYSTEM";
    }
    return "BAD";
}

/*
 * Returns a paragraph block to the free chain, merges adjacent neighbours when requested, and updates free and per-type paragraph counts. It changes allocator metadata only; it draws no game RNG and writes no simulation or SaveRec state. The recorded static call path contains no S/R draw or SaveRec write.
 */
Block far * far mem_free_and_coalesce(Block far *b, int merge)
{
    unsigned paras;
    Block far *next;
    Block far *prev;

    paras = b->paras;
    switch (b->type) {
    case 0:
        s_2F36 -= paras;
        break;
    case 1:
        s_2F3A -= paras;
        break;
    case 3:
        s_2F38 -= paras;
        break;
    case 5:
        break;
    default:
        Punt("Free illegal type");
        break;
    }
    s_2F3E += paras;
    s_2F3C -= paras;
    if (mem_free_list_cursor == 0L) {
        mem_free_list_cursor = b;
        b->next = b->prev = 0;
    } else {
        mem_find_free_list_neighbors(b);
        next = BLK(b->next);
        prev = BLK(b->prev);
        b->type = 0x80;
        if (prev)
            prev->next = SEG(b);
        if (merge && prev && NEXTBLK(prev) == b) {
            prev->paras += b->paras;
            prev->next = b->next;
            b = prev;
        }
        if (next)
            next->prev = SEG(b);
        if (BLK((unsigned)SEG(b) + (unsigned long)b->paras) == next) {
            b->next = next->next;
            b->paras += next->paras;
            next = BLK(next->next);
            if (next)
                next->prev = SEG(b);
        }
        if (b->prev == 0)
            mem_free_list_cursor = b;
    }
    return b;
}

/*
 * Write formatted heap-dump text to a file descriptor.
 */
void far mem_dump_printf(int fd, char far *format, ...)
{
    char buffer[300];

    vsprintf(buffer, format, (char far *)(&format + 1));
    write(fd, buffer, _fstrlen(buffer));
}

/*
 * Append allocation counters and per-handle/per-location details to ralloc.dmp.
 */
void far mem_dump_heap(char far *where)
{
    int x;
    int y;
    int n;
    int fd;
    Handle h;
    Block far *b;
    long now;
    char name[30];

    if (s_2F2A)
        return;
    fd = open("ralloc.dmp", DOS_OPEN_APPEND_CREATE_WRONLY, DOS_CREATE_OWNER_READ_WRITE);
    time(&now);
    mem_dump_printf(fd, "\n\nRalloc dump at %s, %s", where, asctime(localtime(&now)));
    mem_dump_printf(fd, "\nFree Space:  %ld,  Used Space:  %ld, Total Space: %ld \n",
                (unsigned long)s_2F3E << 4, (unsigned long)s_2F3C << 4, (unsigned long)s_2F40 << 4);
    mem_dump_printf(fd, "Hard space:  %ld,  Firm space:  %ld, Soft Space : %ld\n",
                (unsigned long)s_2F36 << 4, (unsigned long)s_2F3A << 4, (unsigned long)s_2F38 << 4);
    mem_dump_printf(fd, "Handles allocated: %d,  handles used: %d max: %d", g_2F42, g_2F44, s_2F4C);
    h = s_2F46 - 1;
    n = g_2F44;
    mem_dump_printf(fd, "\nBy handles: \n");
    while (n) {
        if (*h) {
            _fstrncpy(name, HDR(h)->name, 29);
            name[29] = 0;
            b = HDR(h);
            mem_dump_printf(fd, "%p->%p: size=%ld, type=%c%s age=%5ld name=%s\n",
                        h, *h, (unsigned long)b->paras << 4, b->lock ? '*' : ' ',
                        mem_type_name(b->type), s_2F30 - b->age, (char far *)name);
            n--;
        }
        h--;
    }
    mem_dump_printf(fd, "\n\nBy location:\n");
    for (b = mem_arena_first_block; SEG(b) < SEG(mem_arena_end_pointer); b = BLK(SEG(b) + b->paras)) {
        _fstrncpy(name, b->name, 13);
        name[13] = 0;
        h = (Handle)((char far *)s_2F46 + b->handle);
        switch (b->type) {
        case 2:
        case 5:
        case 0x80:
            mem_dump_printf(fd, "----:----->%p:", (char far *)((long)b + 0x20000L));
            break;
        default:
            mem_dump_printf(fd, "%p->%p:", h, *h);
            break;
        }
        mem_dump_printf(fd, "size=%x, %ld, type=%c%s", b->paras, (unsigned long)b->paras << 4,
                    HDR(h)->lock ? '*' : ' ', mem_type_name(b->type));
        mem_dump_printf(fd, " age=%5ld name=%s\n", s_2F30 - b->age, (char far *)name);
    }
    close(fd);
}

void far f_171C_0674(void)
{
}

/*
 * Accepts the allocator debug-option hook without changing allocator or game state; the DOS body is empty. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far mem_debug_option_noop(void)
{
}

/*
 * Release the DOS heap segment and clear the initialized flag.
 */
void far mem_release_dos_heap(void)
{
    _dos_freemem(mem_arena_start_segment);
    s_2F34 = 0;
}

/*
 * Splits a free paragraph block when space remains, marks the requested prefix with its allocation type, and updates free and per-type paragraph totals. The sizes are 16-byte paragraphs; no game RNG or simulation state is involved. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far mem_carve_free_block(Block far *b, unsigned paras, int type)
{
    unsigned seg;
    Block far *next;
    Block far *prev;
    Block far *nb;

    next = BLK(b->next);
    prev = BLK(b->prev);
    if (b->paras - 2 > paras) {
        seg = SEG(b) + paras;
        if (prev)
            prev->next = seg;
        else
            mem_free_list_cursor = BLK(seg);
        if (next)
            next->prev = seg;
        nb = BLK(seg);
        *nb = *b;
        nb->type = 0x80;
        nb->paras = b->paras - paras;
    } else {
        if (prev)
            prev->next = SEG(next);
        else
            mem_free_list_cursor = next;
        if (next)
            next->prev = SEG(prev);
        paras = b->paras;
    }
    b->type = type;
    b->paras = paras;
    b->age = 0;
    s_2F3E -= paras;
    s_2F3C += paras;
    switch (type) {
    case 0:
        s_2F36 += paras;
        break;
    case 1:
        s_2F3A += paras;
        break;
    case 3:
        s_2F38 += paras;
        break;
    case 2:
        break;
    default:
        Punt("RallocSetSpace to illegal type");
        break;
    }
}

/*
 * Reserves the conventional-memory arena, optionally maps three EMS pages, and seeds the free-list boundaries and allocator counters. This initializes storage only; it draws no game RNG and does not initialize saved or simulation fields. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far mem_init_movable_heap(void)
{
    Block far *b;

    if (s_2F34)
        return;
    s_2F34 = 1;
    if (_dos_allocmem(0xFF00, &mem_conventional_paragraphs)) {
        mem_conventional_paragraphs -= 0x10;
        _dos_allocmem(mem_conventional_paragraphs, &mem_arena_start_segment);
        mem_conventional_paragraphs -= 0x10;
    } else
        exit(1);
    s_8C72 = (s_2F4A * 4 + 15) / 16;
    s_2F46 = (Handle)(((unsigned long)s_8C72 + mem_arena_start_segment - 0x1000) << 16);
    mem_conventional_paragraphs -= s_8C72 + 1;
    mem_arena_start_segment += s_8C72 + 1;
    mem_arena_first_block = BLK(mem_arena_start_segment);
    mem_free_list_cursor = mem_arena_first_block;
    mem_free_list_cursor->type = 0x80;
    mem_free_list_cursor->next = 0;
    mem_free_list_cursor->prev = 0;
    if (mem_init_ems_heap()) {
        s_2F3E = mem_ems_arena_paragraphs + mem_ems_arena_start_segment - mem_arena_start_segment;
        s_2F40 = s_2F3E;
        mem_free_list_cursor->paras = s_2F40;
        mem_arena_end_pointer = BLK(s_2F3E + SEG(BLK(mem_arena_start_segment)));
        s_8C70 = SEG(mem_arena_end_pointer);
        mem_ems_boundary_segment = SEG(BLK(mem_arena_start_segment)) + mem_conventional_paragraphs - 2;
        mem_carve_free_block(BLK(mem_arena_start_segment), mem_conventional_paragraphs - 2, 0);
        mem_carve_free_block(BLK(mem_arena_start_segment + mem_conventional_paragraphs - 2), mem_ems_arena_start_segment - mem_arena_start_segment - mem_conventional_paragraphs + 2, 2);
        mem_free_and_coalesce(BLK(mem_arena_start_segment), 0);
    } else {
        s_2F3E = mem_conventional_paragraphs;
        s_2F40 = s_2F3E;
        mem_free_list_cursor->paras = s_2F40;
        mem_arena_end_pointer = BLK(s_2F3E + mem_arena_start_segment);
        s_8C70 = SEG(mem_arena_end_pointer);
        mem_ems_boundary_segment = s_8C70;
    }
    _fmemset(s_2F46 - s_2F4A, 0, s_2F4A * 4);
    mem_discard_entry_template = *Ralloc(0x20L, 0, "DiscardEntry");
    _fmemcpy(mem_discard_entry_template, &s_2F4E, 0x20);
    atexit(mem_release_dos_heap);
}


/*
 * Shrinks a block by returning its tail or grows it only into the immediately following free block; returns whether the requested paragraph count fit. It changes allocator metadata only. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far mem_resize_in_place(Handle h, unsigned paras, int type)
{
    Block far *b;
    Block far *next;

    /* The compiler merges these two carve paths; factoring their call changes
     * register allocation. The source grouping is inferred from that experiment. */
    b = HDR(h);
    if (b->paras > paras) {
        if (b->paras < paras + 0x20)
            return 1;
        b = mem_free_and_coalesce(b, 0);
        mem_carve_free_block(b, paras, type);
        return 1;
    } else {
        next = BLK(SEG(b) + b->paras);
        if (SEG(next) >= SEG(mem_arena_end_pointer) || next->type != 0x80 || next->paras + b->paras < paras)
            return 0;
        b = mem_free_and_coalesce(b, 0);
        mem_carve_free_block(b, paras, type);
        return 1;
    }
}


/*
 * Claim a free master-pointer slot and update handle counters.
 */
Handle far mem_claim_handle_slot(void)
{
    Handle h;
    int i;

    if (s_2F4A - 1 <= g_2F42)
        Punt("ALL MEMORY HANDLES USED");
    if (g_2F42 < g_2F44)
        Punt("HANDLES USED > HANDLES ALLOCATED");
    h = s_2F46 - 1;
    for (i = 0; i < g_2F42 + 1;) {
        if (!*h) {
            g_2F44++;
            if (g_2F44 > g_2F42)
                g_2F42 = g_2F44;
            return h;
        }
        i++;
        h--;
    }
    Punt("Handle free - but none found");
}


/*
 * Slide the following block into this free block and repair the moved free-list entry.
 */
void far mem_slide_next_block_down(Block far *b)
{
    Block far *n;
    Block save;
    unsigned long seg;   /* unused; byte-equivalent unknown: the code never needs it, but
                          * mem_compact_region's draft is closest with one identifier here */

    save = *b;
    mem_copy_paragraphs(b, BLK((unsigned)SEG(b) + (unsigned long)b->paras), BLK((unsigned)SEG(b) + (unsigned long)b->paras)->paras);
    *(Handle)((char far *)s_2F46 + b->handle) = (char far *)((long)b + 0x20000L);
    b = BLK(b->paras + (unsigned long)(unsigned)SEG(b));
    *b = save;
    if (b->prev)
        BLK(b->prev)->next = SEG(b);
    else
        mem_free_list_cursor = b;
    if (b->next) {
        n = BLK(b->next);
        if (b->next - b->paras == (unsigned)SEG(b)) {
            b->next = n->next;
            b->paras += n->paras;
            n = BLK(b->next);
        }
        if ((unsigned)SEG(n))
            n->prev = SEG(b);
    }
}


/*
 * Discard the oldest eligible unlocked soft block; the argument restricts the scan
 * boundary.
 */
int far mem_discard_oldest_soft_block(int emsOnly)
{
    Block far *b;
    unsigned long oldest;
    Handle h;
    int n;
    Handle found;

    oldest = 0;
    found = 0L;
    h = s_2F46 - 1;
    n = g_2F44;
    for (; n; h--) {
        if (*h) {
            b = HDR(h);
            if ((!emsOnly || (unsigned)SEG(b) < mem_ems_boundary_segment) && b->type == 3 && s_2F30 - b->age >= oldest && !b->lock) {
                oldest = s_2F30 - b->age;
                found = h;
            }
            n--;
        }
    }
    if (found) {
        WinPrintf("OLDESTH=%p", found);
        b = HDR(found);
        *found = (char far *)((long)mem_discard_entry_template + 0x20000L);
        mem_free_and_coalesce(b, 1);
        return 1;
    }
    return 0;
}


/*
 * Compact movable blocks within the selected region; existing compiler steering remains
 * unresolved.
 */
int far mem_compact_region(int emsOnly)
{
    /* Steering: grouping the scan word with a high-word result reproduces the
     * frame. The original grouping and types remain unknown. */
    struct { unsigned seg; unsigned long moved; } state;
    int t;
    long size;
    unsigned paras;
    Block far *n;
    unsigned end;
    Block far *b;
    Block far *nb;

    state.moved = 0;
    b = mem_arena_first_block;
    end = emsOnly ? mem_ems_boundary_segment : s_8C70;
    for (; (state.seg = (unsigned)SEG(b)) < end; b = BLK(b->paras + state.seg)) {
        if (b->type != 0x80)
            continue;
        n = BLK(b->paras + state.seg);
        if ((unsigned)SEG(n) < end && (t = n->type, !n->lock) && (t == 1 || t == 3) && !(n->attr & 0x10)) {
            mem_slide_next_block_down(b);
            continue;
        }
        while ((unsigned)SEG(n) < end) {
            if ((t = n->type, !n->lock) && (t == 1 || t == 3) && b->paras >= n->paras)
                goto found;
            n = BLK((unsigned)SEG(n) + (unsigned long)n->paras);
        }
        continue;
found:
        paras = n->paras;
        size = n->size;
        mem_carve_free_block(b, paras, t);
        _fmemcpy(b->name, n->name, 13);
        nb = b;
        nb->size = size;
        mem_copy_paragraphs((char far *)((long)nb + 0x20000L), (char far *)((long)n + 0x20000L), paras - 2);
        nb->handle = n->handle;
        nb->age = n->age;
        nb->attr = n->attr;
        _disable();
        *(Handle)((char far *)s_2F46 + nb->handle) = (char far *)((long)nb + 0x20000L);
        _enable();
        mem_free_and_coalesce(n, 1);
        state.moved = 0x10000L;
    }
    return (int)(state.moved >> 16);
}


/*
 * Runs the allocator compactor with EMS exclusion disabled and returns its success result; it changes block placement and heap metadata only. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far mem_compact_any_region(void)
{
    return mem_compact_region(0);
}

/*
 * Searches the free chain for enough paragraphs, then compacts and discards unlocked soft blocks before reporting allocation failure. The no-EMS flag restricts the search boundary; this is heap policy, with no game RNG or simulation writes. The recorded static call path contains no S/R draw or SaveRec write.
 */
Block far * far mem_find_free_block(unsigned paras, int type, char far *name, int noems)
{
    Block far *b;
    char buffer[100];

    for (;;) {
        b = mem_free_list_cursor;
        for (; b; b = BLK(b->next)) {
            if (noems && SEG(b) >= mem_ems_boundary_segment)
                break;
            if (b->paras >= paras)
                return b;
        }
        if (s_2F3E > paras && mem_compact_region(noems))
            continue;
        if (!mem_discard_oldest_soft_block(noems) || s_2F3E + s_2F38 <= paras)
            break;
        while (mem_discard_oldest_soft_block(noems) && s_2F3E < paras)
            ;
    }
    sprintf(buffer, "Cannot find a big enough space! (%ld bytes) @ %s", (unsigned long)paras << 4, name);
    Punt(buffer);
}


/*
 * Carve a high-address allocation, compacting or discarding soft blocks if necessary.
 */
Block far * far mem_allocate_high_block(unsigned paras, int type)
{
    int t;
    int first;
    Block far *b;
    Block far *best;
    int compacted;
    Block far *n;
    char buffer[100];

    first = 1;
    compacted = 0;
    for (;;) {
        best = b = mem_free_list_cursor;
        for (; b;) {
            if (b->paras >= paras)
                best = b;
            b = BLK(b->next);
        }
        if (best && best->paras >= paras) {
            if (first) {
                n = BLK((unsigned)SEG(best) + (unsigned long)best->paras);
                for (; (unsigned)SEG(n) < s_8C70;) {
                    t = n->type;
                    if (!n->lock && (t == 1 || t == 3 || t == 0x80))
                        goto again;
                    n = BLK((unsigned)SEG(n) + (unsigned long)n->paras);
                }
            }
            t = best->paras;
            if (t > paras + 4) {
                WinPrintf("<SPLIT>");
                mem_carve_free_block(best, t - paras, 0);
                n = BLK((unsigned)SEG(best) + (unsigned long)best->paras);
                mem_carve_free_block(n, paras, type);
                mem_free_and_coalesce(best, 1);
                goto done;
            }
            WinPrintf("<WHOLE>");
            n = best;
            mem_carve_free_block(n, paras, type);
            goto done;
        }
        if (!first) {
            sprintf(buffer, "Cannot find a big enough space! (%ld bytes)", (unsigned long)paras << 4);
            Punt(buffer);
        }
again:
        if (!compacted) {
            WinPrintf("<CL>");
            if (s_2F3E > paras && mem_compact_region(0)) {
                compacted = first = 1;
                continue;
            }
        }
        WinPrintf("<FO>");
        compacted = 0;
        if (mem_discard_oldest_soft_block(0) && s_2F3E + s_2F38 > paras) {
            WinPrintf("<FO2>");
            while (mem_discard_oldest_soft_block(0) && s_2F3E < paras)
                ;
            first = 1;
        } else
            first = 0;
    }
done:
    return n;
}


/*
 * Find address-ordered free-list neighbors without linking their entries back to the block.
 */
void far mem_find_free_list_neighbors(Block far *b)
{
    Block far *cur;
    Block far *prev;

    cur = mem_free_list_cursor;
    prev = 0L;
    while ((unsigned)SEG(b) > SEG(cur)) {
        if (!cur)
            break;
        prev = cur;
        cur = BLK(cur->next);
    }
    b->prev = SEG(prev);
    b->next = SEG(cur);
}

/*
 * Decrements the live-handle count and clears the selected master pointer after its block is released. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far mem_release_handle_slot(Handle h)
{
    g_2F44--;
    *h = 0L;
}

/*
 * Rounds the requested byte size to 16-byte paragraphs, finds a block, claims a handle slot, and records the block type, lock, name, size and age. It changes heap and handle-table state only. The recorded static call path contains no S/R draw or SaveRec write.
 */
Handle far mem_alloc_handle_block(long size, int flags, char far *name, int unused)
{
    int noems;
    unsigned paras;
    Handle h;
    Block far *b;

    noems = flags & 8;
    flags &= ~8;
    if (size == 0)
        Punt("ALLOC 0 BYTES");
    if (!s_2F34)
        mem_init_movable_heap();
    _fstrncpy(b_8C62, name, 13);
    b_8C62[13] = 0;
    paras = ((unsigned)size + 15) >> 4;
    b = mem_find_free_block(paras + 2, flags & ~0x78, name, noems);
    if (noems)
        WinPrintf("\nNOEMS - memPtr=%p", b);
    h = mem_claim_handle_slot();
    if (!h)
        Punt("Could not allocate handle");
    *h = (char far *)((long)b + 0x20000L);
    mem_carve_free_block(b, paras + 2, flags & ~0x78);
    b->handle = OFF(h);
    b->lock = 0;
    _fstrncpy(b->name, name, 12);
    b->name[12] = 0;
    HDR(h)->size = size;
    HDR(h)->age = s_2F30++;
    HDR(h)->attr = flags & 0x78;
    return h;
}

/*
 * Allocates a movable heap block and returns its master handle; flags select the block type and allocator options. The recorded static call path contains no S/R draw or SaveRec write.
 */
Handle far Ralloc(long size, int flags, char far *name)
{
    return mem_alloc_handle_block(size, flags, name);
}

/*
 * Releases a handle?s block unless already discarded, rejects a still-locked block, then clears the handle slot. It changes allocator state only. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far RallocFree(Handle h)
{
    Block far *b;
    char name[13];

    INIT();
    CHECKH(h);
    b = HDR(h);
    if (b->type != 5)
        mem_free_and_coalesce(b, 1);
    if (HDR(h)->lock) {
        _fmemcpy(name, b->name, 13);
        name[12] = 0;
        Punt("LOCKED FREED %s", (char far *)name);
    }
    HDR(h)->lock = 0;
    mem_release_handle_slot(h);
}

/*
 * Returns the block?s age relative to the allocator?s next age value; it does not refresh the block. The recorded static call path contains no S/R draw or SaveRec write.
 */
long far mem_handle_age_delta(Handle h)
{
    INIT();
    CHECKH(h);
    return HDR(h)->age - s_2F30;
}

/*
 * Moves a block to the newest allocator age by storing and advancing the shared age counter; this affects later discard order only. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far RallocFreshen(Handle h)
{
    INIT();
    CHECKH(h);
    HDR(h)->age = s_2F30++;
}

/*
 * Changes a locked block?s allocation class and attribute bits, adjusting the hard, firm and soft paragraph counters; discarded blocks cannot be retyped. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far RallocSetType(Handle h, int flags)
{
    long paras;
    volatile int type;

    INIT();
    if (SEG(h) == 0xF0F)
        Punt("RL6: Handle must be locked before this operation");
    paras = HDR(h)->paras;
    type = HDR(h)->type;
    HDR(h)->attr = flags & 0x78;
    flags &= ~0x78;
    switch (type) {
    case 0:
        s_2F36 -= paras;
        break;
    case 1:
        s_2F3A -= paras;
        break;
    case 5:
        Punt("Cannot set type on discarded block");
    case 3:
        s_2F38 -= paras;
        break;
    }
    switch (flags) {
    case 0:
        s_2F36 += paras;
        break;
    case 1:
        s_2F3A += paras;
        break;
    case 3:
        s_2F38 += paras;
        break;
    case 2:
        break;
    default:
        Punt("RallocSetType to illegal type");
        break;
    }
    HDR(h)->type = flags;
}

/*
 * Returns the block?s current allocator class, including the discarded sentinel; it reads heap metadata only. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far RallocType(Handle h)
{
    INIT();
    CHECKH(h);
    return HDR(h)->type;
}

/*
 * Returns the requested byte count stored in the block header, excluding paragraph rounding and its two-paragraph header. The recorded static call path contains no S/R draw or SaveRec write.
 */
long far RallocSize(Handle h)
{
    INIT();
    CHECKH(h);
    return HDR(h)->size;
}

/*
 * Returns total free heap capacity in bytes by converting the free paragraph count at 16 bytes per paragraph. The recorded static call path contains no S/R draw or SaveRec write.
 */
long far RallocMemoryFree(void)
{
    INIT();
    return (unsigned long)s_2F3E << 4;
}

/*
 * Returns soft/discardable heap capacity in bytes by converting its paragraph count at 16 bytes per paragraph. The recorded static call path contains no S/R draw or SaveRec write.
 */
long far RallocMemorySoft(void)
{
    INIT();
    return (unsigned long)s_2F38 << 4;
}

/*
 * Reports whether the handle?s block has the discarded type; a discarded block keeps its handle slot but is not usable. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far RallocFreed(Handle h)
{
    INIT();
    CHECKH(h);
    if (HDR(h)->type == 5)
        return 1;
    return 0;
}

/*
 * Discard a block's storage while retaining its handle slot.
 */
void far mem_discard_handle(Handle h)
{
    Block far *b;

    INIT();
    CHECKH(h);
    if (h && HDR(h)->type != 5) {
        b = HDR(h);
        *h = (char far *)((long)mem_discard_entry_template + 0x20000L);
        mem_free_and_coalesce(b, 1);
    }
}

/*
 * Resizes an unlocked, non-encoded handle in place when adjacent space permits, otherwise allocates a replacement and copies the retained paragraphs; the block age is refreshed. It changes heap state only. The recorded static call path contains no S/R draw or SaveRec write.
 */
Handle far RallocRealloc(Handle h, long size, int flags)
{
    unsigned paras;
    int type;
    int lock;
    unsigned oldParas;
    Block far *nb;

    INIT();
    if (SEG(h) == 0xF0F)
        Punt("RL6: Handle must be locked before this operation");
    if (size == 0)
        Punt("REALLOC 0 BYTES");
    if (HDR(h)->lock)
        Punt("Realloc on locked block");
    paras = ((int)size + 15) / 16 + 2;
    if (HDR(h)->paras != paras) {
        if (mem_resize_in_place(h, paras, flags)) {
            HDR(h)->size = size;
            return h;
        }
        lock = HDR(h)->lock;
        type = HDR(h)->type;
        oldParas = HDR(h)->paras - 2;
        HDR(h)->type = 0;
        mem_carve_free_block(nb = mem_find_free_block(paras, flags, HDR(h)->name, 0), paras, flags);
        nb->handle = OFF(h);
        nb->size = size;
        nb->lock = lock;
        HDR(h)->type = type;
        if (type != 5) {
            mem_copy_paragraphs((char far *)((long)nb + 0x20000L), *h, paras - 2 < oldParas ? paras - 2 : oldParas);
            mem_free_and_coalesce(HDR(h), 1);
        }
        *h = (char far *)((long)nb + 0x20000L);
    }
    HDR(h)->age = s_2F30++;
    return h;
}

/*
 * Allocates a movable block and returns the legacy encoded handle representation used by this API family. The recorded static call path contains no S/R draw or SaveRec write.
 */
Handle far mem_Alloc(long size, int flags, char far *name)
{
    Handle h;

    h = mem_alloc_handle_block(size, flags, name);
    return (Handle)((long)(s_2F46 - h) + 0xF0EFFFFL);
}

/*
 * Returns the current nesting count for a handle?s lock without changing it. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far mem_LockLevel(Handle h)
{
    CHECKH(h);
    return HDR(h)->lock;
}

/*
 * Resolves the encoded handle form and forwards the requested byte size and flags to the movable-heap resize path. The recorded static call path contains no S/R draw or SaveRec write.
 */
Handle far mem_Realloc(Handle h, long size, int flags)
{
    CHECKH(h);
    return RallocRealloc(h, size, flags);
}

/*
 * Increments the block lock depth and refreshes its discard age, then returns the block data pointer; discarded blocks and depth above 100 fault. The recorded static call path contains no S/R draw or SaveRec write.
 */
char far * far mem_Lock(Handle h)
{
    Handle p;

    p = mem_lock_handle(h);
    if (!p)
        return 0L;
    return *p;
}

/*
 * Validates the handle range, decrements its lock depth, and returns the legacy encoded handle representation. The recorded static call path contains no S/R draw or SaveRec write.
 */
Handle far mem_Unlock(Handle h)
{
    CHECKH(h);
    return mem_unlock_encoded_handle(h);
}

/*
 * Forwards the handle to the movable-heap release path; it does not touch simulation or SaveRec fields. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far mem_Free(Handle h)
{
    RallocFree(h);
}

/*
 * Returns the requested byte size recorded in a handle?s block header. The recorded static call path contains no S/R draw or SaveRec write.
 */
long far mem_Size(Handle h)
{
    INIT();
    CHECKH(h);
    return HDR(h)->size;
}

/*
 * Marks the referenced block soft/discardable and updates the allocator?s class totals. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far mem_mark_discardable_1c82(Handle h)
{
    CHECKH(h);
    RallocSetType(h, 3);
}

/*
 * Return the data pointer only while its handle is locked.
 */
char far * far mem_pointer_if_locked(Handle h)
{
    CHECKH(h);
    if (HDR(h)->lock)
        return *h;
    return 0L;
}

/*
 * Move an unlocked block high when needed, then lock it and return its data pointer.
 */
char far * far mem_move_high_and_lock(Handle h)
{
    char far *p;
    int type;
    unsigned paras;
    Block far *nb;
    Block far *b;

    CHECKH(h);
    p = *h;
    type = BLK(SEG(p) - 2)->type;
    paras = BLK(SEG(p) - 2)->paras;
    if (type == 5) {
        WinPrintf("{DIS}");
        return 0L;
    }
    if (HDR(h)->lock)
        Punt("Attempt to move block high which is locked");
    if ((unsigned)(s_8C70 - SEG(p)) - paras < 0x1800)
        return mem_Lock(h);
    BLK(SEG(p) - 2)->type = 1;
    nb = mem_allocate_high_block(paras, type);
    b = HDR(h);
    mem_copy_paragraphs(nb, b, paras);
    nb->type = type;
    nb->paras = paras;
    *h = (char far *)((long)nb + 0x20000L);
    mem_free_and_coalesce(b, 1);
    return mem_Lock(h);
}

/*
 * Forward allocation type and attribute flags to RallocSetType.
 */
void far mem_set_alloc_type(Handle h, int flags)
{
    RallocSetType(h, flags);
}

/*
 * Reports whether the block data segment lies above the recorded EMS boundary; this is an allocator placement query. The recorded static call path contains no S/R draw or SaveRec write.
 */
int far mem_handle_above_ems_boundary(Handle h)
{
    CHECKH(h);
    if (SEG(*h) > mem_ems_boundary_segment)
        return 1;
    return 0;
}

/*
 * Scans live handles from the high slot downward and marks each soft block discarded without freeing its handle slot. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far mem_discard_soft_blocks(void)
{
    Handle h;
    int n;

    h = s_2F46 - 1;
    for (n = g_2F44; n; h--) {
        if (*h) {
            if (HDR(h)->type == 3)
                mem_discard_handle(h);
            n--;
        }
    }
}

/*
 * Scans handles downward and compares 13 bytes using the sign-extended first character of the supplied name as an address; no callers were found, so the intended tag lookup is unresolved. The recorded static call path contains no S/R draw or SaveRec write.
 */
Handle far mem_find_handle_tag_legacy(char far *name)
{
    Handle h;
    int n;

    h = s_2F46 - 1;
    for (n = g_2F44; n; h--) {
        if (*h && !_fstrncmp((char far *)(long)*name, HDR(h)->name, 13))
            return h;
    }
    return 0L;
}

/*
 * Rejects discarded blocks and lock depth above 100, then increments the lock count and refreshes the block age. The recorded static call path contains no S/R draw or SaveRec write.
 */
Handle far mem_lock_handle(Handle h)
{
    CHECKH(h);
    if (HDR(h)->lock > 100)
        Punt("Lock depth exceeded 100");
    if (HDR(h)->type == 5)
        Punt("Locked discarded!!");
    HDR(h)->age = s_2F30++;
    HDR(h)->lock++;
    return h;
}

/*
 * Checks that the handle lies in the live handle-table range, decrements its lock count, and returns the encoded form expected by the legacy wrapper. The recorded static call path contains no S/R draw or SaveRec write.
 */
Handle far mem_unlock_encoded_handle(Handle h)
{
    if (h > s_2F46 - 1 || h < s_2F46 - g_2F42)
        Punt("RU: Bad handle in unlock");
    HDR(h)->lock--;
    return (Handle)((long)(s_2F46 - h) + 0xF0EFFFFL);
}

/*
 * Marks the referenced block soft/discardable and updates the allocator?s class totals. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far mem_mark_discardable_20e2(Handle h)
{
    CHECKH(h);
    RallocSetType(h, 3);
}

/*
 * Finds the handle slot recorded in the paragraph header for a data pointer and faults if that slot does not point back to the same address. The recorded static call path contains no S/R draw or SaveRec write.
 */
Handle far mem_handle_from_pointer(char far *p)
{
    char far *q;
    Handle h;

    q = p;
    h = (Handle)((char far *)s_2F46 + BLK(SEG(q) - 2)->handle);
    if (*h != q)
        Punt("FindMemoryHandle: memPtr block has bad handle");
    return h;
}

/*
 * Allocates a hard movable block through the handle API and returns its unlocked data pointer; the temporary malloc-depth counter brackets the call. The recorded static call path contains no S/R draw or SaveRec write.
 */
char far * far mem_malloc(unsigned size, char far *name)
{
    char far *p;

    INIT();
    s_2F2A++;
    p = *Ralloc((long)size, 0, name);
    s_2F2A--;
    return p;
}

/*
 * Allocates a hard movable block tagged ?malloc? and returns its data pointer for the C runtime allocator bridge. The recorded static call path contains no S/R draw or SaveRec write.
 */
char far * far mem_malloc_bridge(unsigned size)
{
    char far *p;

    INIT();
    s_2F2A++;
    p = *Ralloc((long)size, 0, "malloc");
    s_2F2A--;
    return p;
}

/*
 * Adapts the C allocator entry point to the movable-heap pointer allocator. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far * far malloc(unsigned size)
{
    return mem_malloc_bridge(size);
}

/*
 * Maps the data pointer back to its handle, clears the lock count, and releases the block through the movable allocator. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far _ffree(char far *p)
{
    Handle h;

    INIT();
    s_2F2A++;
    h = mem_handle_from_pointer(p);
    if (!h)
        Punt("_ffree: Could not find memory ptr");
    HDR(h)->lock = 0;
    RallocFree(h);
    s_2F2A--;
}

/*
 * Adapts the C deallocator entry point to the movable-heap pointer release path. The recorded static call path contains no S/R draw or SaveRec write.
 */
void far free(void far *p)
{
    _ffree(p);
}

/*
 * Resizes a C-runtime data pointer through its handle; a null pointer takes the allocation path, and the returned pointer may move. The recorded static call path contains no S/R draw or SaveRec write.
 */
char far * far _frealloc(char far *p, unsigned size)
{
    Handle h;

    INIT();
    s_2F2A++;
    if (!p)
        return mem_malloc_bridge(size);
    h = mem_handle_from_pointer(p);
    if (!h)
        Punt("_frealloc: Could not find memory ptr");
    h = RallocRealloc(h, (long)size, 0);
    s_2F2A--;
    return *h;
}

/*
 * Forward a pointer resize request to the far reallocation helper.
 */
void far * far mem_realloc_pointer_bridge(void far *p, unsigned size)
{
    return _frealloc(p, size);
}

/* WIDTH-1: the paragraph-address sum uses a word segment and an unsigned-long
 * paragraph count. Both contributions are unsigned words; the shifted BLK address
 * has the same value as NEXTBLK. The mixed-width expression reproduces DX. */
