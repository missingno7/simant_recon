/* Test boundaries around whole, mechanically lowered canonical TUs.
 * DB lookup/file cursor and allocation are fixtures; DBRecall itself, the
 * sample expansion and the external font reader come from current src/.
 * LZSS is the port's controlled state-machine translation of DOS assembly.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include "portable/whole_program/types/database.h"

OpenDBRec openDBData[4];
static FILE *dat;

IndexEntry *FindIndex(int16_t db, int16_t id, int16_t kind)
{
    for (int i = 0; i < openDBData[db].indexHeader.count; ++i) {
        IndexEntry *r = openDBData[db].index + i;
        if (r->id == id && r->kind == kind) return r;
    }
    return NULL;
}
int16_t db_read_cached_range(int16_t file, int32_t offset, char *out, int32_t count)
{
    (void)file;
    if (fseek(dat, offset, SEEK_SET) || fread(out, 1, count, dat) != (size_t)count) abort();
    return 0;
}
void db_read_at_cursor(int16_t file, void *out, uint32_t count)
{
    (void)file;
    if (fread(out, 1, count, dat) != count) abort();
}
char *mem_hook_ralloc(uint32_t size, int16_t flags, char *name)
{
    (void)flags; (void)name;
    char **h = malloc(sizeof(*h));
    if (!h || !(*h = malloc(size ? size : 1))) abort();
    return (char *)h;
}
char *mem_Lock(char **h) { return *h; }
char **mem_Unlock(char **h) { return h; }
void mem_hook_rallocfree(char *h) { free(*(char **)h); free(h); }
void mem_hook_rallocsettype(char *h, int16_t type) { (void)h; (void)type; }
void Punt(char *fmt, ...) { fprintf(stderr, "unexpected canonical failure: %s\n", fmt); abort(); }
int16_t WinPrintf(char *fmt, ...) { fprintf(stderr, "unexpected canonical diagnostic: %s\n", fmt); abort(); }

char *DBRecall(int16_t db, int16_t id, int16_t type, int16_t *size);
char *snd_decode_delta_nibbles(uint8_t *src, char *out, uint16_t n);
void UnpackInit(const uint8_t *, int16_t);
uint16_t Unpack(uint8_t *, uint16_t);

struct Font {
    int16_t header[13];
    char *image;
    int16_t *locTable, *owTable;
    int16_t proportional, missing;
};
struct Font *font_ReadFont(char *name);
struct Font *font_DumpFont(struct Font *font);
/* Only FontHeader's allocation changes for host pointer width, as in the
 * maintained port; every file-read length and decoding statement is retained. */
char *mem_malloc(uint16_t size, char *name)
{
    if (strcmp(name, "FontHeader") == 0) size = sizeof(struct Font);
    char *result = malloc(size);
    if (!result) abort();
    return result;
}

/* Unexercised siblings of the decoder entry points must never run. PE linkers
 * resolve their references even with --gc-sections. Storage is fixture-only. */
int16_t dest_bitmap_width, source_bitmap_width, midi_service_active;
uint16_t snd_volume_table_offset;
unsigned char out_buffer[32], snd_instrument_descriptors[2048], snd_sample_channel_records[2048];
uint16_t _fstrlen(char *s) { (void)s; abort(); }
void ClearBuffer(void) { abort(); }
void DrawChar(void) { abort(); }
void snd_sample_interrupts_disable(void) { abort(); }
void snd_sample_interrupts_enable(void) { abort(); }
void snd_start_sample_timer(void) { abort(); }
int16_t snd_load_sample_resource(void) { abort(); }
void snd_queue_sample_release(void) { abort(); }

static void emit(FILE *out, const void *data, size_t size)
{ if (fwrite(data, 1, size, out) != size) abort(); }

int main(int argc, char **argv)
{
    if (argc != 3) return 2;
    FILE *out = fopen(argv[2], "wb");
    if (!out) return 3;
    const char *names[] = {"HCEGANT", "SHARED", "SOUND"};
    char path[2048];
    for (unsigned di = 0; di < 3; ++di) {
        snprintf(path, sizeof(path), "%s/%s.NDX", argv[1], names[di]);
        FILE *ndx = fopen(path, "rb");
        if (!ndx) return 4;
        if (fread(&openDBData[0].indexHeader, 1, 20, ndx) != 20) return 5;
        uint16_t count = openDBData[0].indexHeader.count;
        openDBData[0].index = malloc(count * sizeof(IndexEntry));
        if (fread(openDBData[0].index, 8, count, ndx) != count) return 6;
        fclose(ndx);
        snprintf(path, sizeof(path), "%s/%s.DAT", argv[1], names[di]);
        dat = fopen(path, "rb");
        if (!dat) return 7;
        emit(out, &count, 2);
        for (unsigned i = 0; i < count; ++i) {
            IndexEntry *r = &openDBData[0].index[i];
            int16_t size;
            char *h = DBRecall(0, r->id, r->kind, &size);
            if (!h) return 8;
            uint16_t n = (uint16_t)size;
            emit(out, &r->id, 2); emit(out, &r->kind, 1); emit(out, &n, 2);
            uint8_t *p = (uint8_t *)mem_Lock((char **)h);
            emit(out, p, n);
            if (r->kind == 5) {
                uint16_t expanded = (n - 16u) * 2u;
                char *pcm = malloc(expanded);
                snd_decode_delta_nibbles(p, pcm, expanded);
                emit(out, &expanded, 2); emit(out, pcm, expanded); free(pcm);
            }
            if (r->kind == 2 && n >= 4 && p[0] == 255 && p[1] == 255) {
                uint16_t decoded = p[2] | (uint16_t)p[3] << 8;
                uint8_t *image = malloc(decoded);
                UnpackInit(p + 4, (int16_t)decoded);
                if (Unpack(image, decoded) != decoded) return 9;
                emit(out, &decoded, 2); emit(out, image, decoded); free(image);
            }
            mem_hook_rallocfree(h);
        }
        free(openDBData[0].index); fclose(dat);
    }
    for (unsigned i = 1; i <= 4; ++i) {
        snprintf(path, sizeof(path), "%s/FONT%u", argv[1], i);
        struct Font *font = font_ReadFont(path);
        if (!font) return 10;
        uint16_t count = font->header[2] - font->header[1] + 3;
        uint16_t size = font->header[12] * font->header[7] * 2;
        emit(out, font->header, 26); emit(out, font->image, size);
        emit(out, font->locTable, 2 * count); emit(out, font->owTable, 2 * count);
        font_DumpFont(font);
    }
    return fclose(out) != 0;
}
