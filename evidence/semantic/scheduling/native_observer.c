/* Test link only. Read complete projected state after the canonical call. */
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "portable/whole_program/platform/graphics_vga.h"
#include "portable/whole_program/platform/handles.h"
#include "portable/whole_program/window_source_rects.h"
#include "portable/platform/sdl3/whole_audio_provider.h"
#include "include/windows_ids.h"

void __real_DoAntSim(void);
uint64_t __real_portable_machine_clock_read_charge(uint64_t);
void portable_machine_video_write(void);
void __real_portable_machine_video_write(void);
void __real_sim_vga_write(SimVga *, uint16_t, uint8_t);
void __real_sim_vga_store_color(SimVga *, uint16_t, unsigned, uint8_t);
void __real_gfx_set_ega_palette(char *, int16_t);
void __real_gfx_set_dac_palette(char *, int16_t);
int16_t __real_snd_song_process_due_events(void);
int16_t __real_LoadGame(void);
extern int32_t CatDelay;
extern SimHandle clip_window_list_handles[SIM_WINDOW_SOURCE_RECT_COUNT];
uint32_t scheduling_yard_clip_pixels;
void __real_portable_sdl3_whole_audio_set_source_timer_observer(
    PortableSdl3WholeAudio *, PortableSdl3SourceTimerObserver, void *);
static unsigned midi_polls, fast_reloads, slow_reloads, chains;
static PortableSdl3SourceTimerObserver source_observer;

int16_t __wrap_snd_song_process_due_events(void)
{
    ++midi_polls;
    return __real_snd_song_process_due_events();
}

int16_t __wrap_LoadGame(void)
{
    int16_t result = __real_LoadGame();
    fprintf(stderr, "Schedule load result: %d %" PRId32 "\n", result, CatDelay);
    return result;
}

static void observe_timer(void *context, uint64_t ns, unsigned event, uint32_t divisor,
                          uint16_t reload, uint16_t remaining)
{
    if (event == 1) {
        fast_reloads += divisor == 214;
        slow_reloads += divisor == 3424;
        fprintf(stderr, "PIT %" PRIu64 " %" PRIu32 " %u %u\n", ns, divisor, reload, remaining);
    } else if (event == 2) {
        ++chains;
    }
    source_observer(context, ns, event, divisor, reload, remaining);
}

void __wrap_portable_sdl3_whole_audio_set_source_timer_observer(
    PortableSdl3WholeAudio *audio, PortableSdl3SourceTimerObserver observer, void *context)
{
    source_observer = observer;
    __real_portable_sdl3_whole_audio_set_source_timer_observer(audio, observe_timer, context);
}

static int logical_video(void)
{
    static int enabled = -1;
    if (enabled < 0)
        enabled = getenv("SIMANT_SCHEDULE_LOGICAL_VIDEO") != NULL;
    return enabled;
}

void __wrap_portable_machine_video_write(void)
{
    if (!logical_video())
        __real_portable_machine_video_write();
}

void __wrap_sim_vga_write(SimVga *vga, uint16_t offset, uint8_t value)
{
    if (!logical_video()) {
        __real_sim_vga_write(vga, offset, value);
        return;
    }
    __real_portable_machine_video_write();
    vga->written |= (vga->map_mask & 15u) != 0;
}

void __wrap_sim_vga_store_color(SimVga *vga, uint16_t offset, unsigned bit, uint8_t color)
{
    if (!logical_video()) {
        __real_sim_vga_store_color(vga, offset, bit, color);
        return;
    }
    __real_portable_machine_video_write();
    vga->written = 1;
}

void __wrap_gfx_set_ega_palette(char *palette, int16_t count)
{
    if (logical_video() && palette)
        __real_portable_machine_video_write();
    __real_gfx_set_ega_palette(palette, count);
}

void __wrap_gfx_set_dac_palette(char *palette, int16_t count)
{
    if (logical_video() && palette && count >= 0)
        __real_portable_machine_video_write();
    __real_gfx_set_dac_palette(palette, count);
}

int __wrap_portable_sdl3_audio_open(PortableSdl3Audio *audio, int rate)
{
    (void)audio;
    (void)rate;
    fputs("Scheduling test attempted to open an SDL audio device\n", stderr);
    abort();
}

uint64_t __wrap_portable_machine_clock_read_charge(uint64_t quantum)
{
    static int flat = -1;
    if (flat < 0)
        flat = getenv("SIMANT_SCHEDULE_FLAT") != NULL;
    return flat ? quantum : __real_portable_machine_clock_read_charge(quantum);
}

static uint32_t yard_clip_area(void)
{
    const uint8_t *bytes;
    size_t size;
    uint32_t area = 0;
    if (!sim_handles_global_resolve_payload(clip_window_list_handles[WIN_YARD >> 8], &bytes, &size))
        return 0;
    for (size_t offset = 0; offset + sizeof(struct Rect) <= size; offset += sizeof(struct Rect)) {
        struct Rect rect;
        memcpy(&rect, bytes + offset, sizeof(rect));
        if (rect.top == INT16_MIN)
            return area;
        if (rect.left >= rect.right || rect.top >= rect.bottom)
            abort();
        area += (uint32_t)(rect.right - rect.left) * (uint32_t)(rect.bottom - rect.top);
    }
    abort();
}

void __wrap_DoAntSim(void)
{
    static unsigned step, limit, count;
    static int observe_yard_clip;
    static FILE *output;
    static struct {
        int64_t offset;
        size_t width;
    } *ranges;

    if (!step) {
        FILE *config = fopen(getenv("SIMANT_SCHEDULE_VIEWS"), "r");
        observe_yard_clip = getenv("SIMANT_SCHEDULE_YARD_CLIP") != NULL;
        output = fopen(getenv("SIMANT_SCHEDULE_OUTPUT"), "wb");
        if (!config || !output || fscanf(config, "%u %u", &limit, &count) != 2 ||
                !limit || !count)
            abort();
        ranges = calloc(count, sizeof(*ranges));
        if (!ranges)
            abort();
        for (unsigned i = 0; i < count; ++i)
            if (fscanf(config, "%" SCNd64 " %zu", &ranges[i].offset, &ranges[i].width) != 2)
                abort();
        fclose(config);
    }
    const char *clock = getenv("SIMANT_SCHEDULE_CLOCK");
    if (clock) {
        unsigned at;
        int64_t bios_offset, software_offset;
        uint32_t bios, software;
        if (sscanf(clock, "%u %" SCNd64 " %" SCNu32 " %" SCNd64 " %" SCNu32,
                   &at, &bios_offset, &bios, &software_offset, &software) != 5)
            abort();
        if (step + 1 == at) {
            if (bios != UINT32_MAX)
                *(uint64_t *)((uintptr_t)__wrap_DoAntSim + bios_offset) = bios;
            if (software != UINT32_MAX)
                *(uint64_t *)((uintptr_t)__wrap_DoAntSim + software_offset) = software;
            fprintf(stderr, "Clock intervention at step %u: %" PRIu32 " %" PRIu32 "\n",
                    at, bios, software);
        }
    }
    __real_DoAntSim();
    if (observe_yard_clip)
        scheduling_yard_clip_pixels = yard_clip_area();
    for (unsigned i = 0; i < count; ++i) {
        uintptr_t address = (uintptr_t)__wrap_DoAntSim + ranges[i].offset;
        if (fwrite((const void *)address, 1, ranges[i].width, output) != ranges[i].width)
            abort();
    }
    if (++step == limit) {
        if (fclose(output))
            abort();
        fprintf(stderr, "Schedule sound work: %u %u %u %u\n",
                fast_reloads, slow_reloads, chains, midi_polls);
        exit(0);
    }
}
