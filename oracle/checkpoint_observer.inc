/* Optional guest-state intervention for checkpoint experiments. This is not a
 * VM restore: CPU, PIC/device and ideal-clock state remain the recipient's.
 * SCP1 payloads are produced by oracle.checkpoint from verified capture spans.
 */
#include <iomanip>
static unsigned checkpoint_restore_step = 0;
struct CheckpointWrite { uint32_t address; std::vector<uint8_t> bytes; };
static std::vector<CheckpointWrite> checkpoint_writes;
static uint32_t CheckpointU32(FILE *file) {
    uint8_t bytes[4];
    if (fread(bytes, 1, 4, file) != 4) abort();
    return bytes[0] | uint32_t(bytes[1]) << 8 | uint32_t(bytes[2]) << 16 | uint32_t(bytes[3]) << 24;
}
static void CheckpointLoad(unsigned step, const std::string &path) {
    if (checkpoint_restore_step || !step) abort();
    FILE *file = fopen(path.c_str(), "rb");
    char magic[4];
    if (!file || fread(magic, 1, 4, file) != 4 || memcmp(magic, "SCP1", 4)) abort();
    const uint32_t count = CheckpointU32(file);
    if (!count || count > 65536) abort();
    uint32_t previous_end = 0;
    for (uint32_t i = 0; i < count; ++i) {
        CheckpointWrite write;
        write.address = CheckpointU32(file);
        const uint32_t length = CheckpointU32(file);
        if (!length || write.address < previous_end || write.address >= 0xa0000 || length > 0xa0000 - write.address) abort();
        previous_end = write.address + length;
        write.bytes.resize(length);
        if (fread(write.bytes.data(), 1, length, file) != length) abort();
        checkpoint_writes.push_back(std::move(write));
    }
    if (fgetc(file) != EOF || fclose(file)) abort();
    checkpoint_restore_step = step;
}
static void CheckpointApply(unsigned step) {
    if (step != checkpoint_restore_step) return;
    FILE *log = fopen("checkpoint-intervention.json", "wb");
    if (!log) abort();
    uint32_t bytes = 0, changed = 0;
    for (const auto &write : checkpoint_writes) {
        for (size_t i = 0; i < write.bytes.size(); ++i)
            changed += mem_readb(write.address + (uint32_t)i) != write.bytes[i];
        MEM_BlockWrite(write.address, write.bytes.data(), (Bitu)write.bytes.size());
        bytes += (uint32_t)write.bytes.size();
    }
    fprintf(log, "{\"step\":%u,\"spans\":%u,\"bytes\":%u,\"changed_bytes\":%u}\n",
            step, (unsigned)checkpoint_writes.size(), bytes, changed);
    if (fclose(log)) abort();
    checkpoint_writes.clear();
}
static void CheckpointRegisters(unsigned step, uint32_t pc) {
    const auto path = "semantic-full." + std::to_string(step) + ".json";
    FILE *file = fopen(path.c_str(), "wb");
    if (!file) abort();
    fprintf(file, "{\"step\":%u,\"pc\":%u,\"ss\":%u,\"sp\":%u,\"bp\":%u,"
                  "\"cs\":%u,\"ds\":%u,\"es\":%u,\"si\":%u,\"di\":%u}\n",
            step, pc, SegValue(ss), reg_sp, reg_bp, SegValue(cs), SegValue(ds), SegValue(es), reg_si, reg_di);
    if (fclose(file)) abort();
}
