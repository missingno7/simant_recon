/* Test link only. Read complete projected state after the canonical call. */
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

void __real_DoAntSim(void);
uint64_t __real_portable_machine_clock_read_charge(uint64_t);

uint64_t __wrap_portable_machine_clock_read_charge(uint64_t quantum)
{
    static int flat = -1;
    if (flat < 0)
        flat = getenv("SIMANT_SCHEDULE_FLAT") != NULL;
    return flat ? quantum : __real_portable_machine_clock_read_charge(quantum);
}

void __wrap_DoAntSim(void)
{
    static unsigned step, limit, count;
    static FILE *output;
    static struct {
        int64_t offset;
        size_t width;
    } *ranges;

    __real_DoAntSim();
    if (!step) {
        FILE *config = fopen(getenv("SIMANT_SCHEDULE_VIEWS"), "r");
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
    for (unsigned i = 0; i < count; ++i) {
        uintptr_t address = (uintptr_t)__wrap_DoAntSim + ranges[i].offset;
        if (fwrite((const void *)address, 1, ranges[i].width, output) != ranges[i].width)
            abort();
    }
    if (++step == limit) {
        if (fclose(output))
            abort();
        exit(0);
    }
}
