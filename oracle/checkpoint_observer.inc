/* Optional original-address intervention, not an arbitrary VM restart.
 * SCP1/2 write guest spans; SCP3 also restores explicitly captured components
 * and logical clock/input continuation. CPU state is not restored.
 * Payloads are produced by oracle.checkpoint from verified capture spans.
 */
#include <iomanip>
static std::string CheckpointExternal();
static std::string CheckpointDevices();
static void CheckpointRestoreExternal(const std::string &, const std::string &);
static std::string checkpoint_external_guard;
static std::string checkpoint_devices;
static unsigned checkpoint_capture_devices_step = 0;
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
    if (!file || fread(magic, 1, 4, file) != 4 ||
        (memcmp(magic, "SCP1", 4) && memcmp(magic, "SCP2", 4) && memcmp(magic, "SCP3", 4))) abort();
    const bool devices = !memcmp(magic, "SCP3", 4);
    const bool guarded = devices || !memcmp(magic, "SCP2", 4);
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
    if (guarded) {
        const uint32_t length = CheckpointU32(file);
        if (!length || length > 1048576) abort();
        checkpoint_external_guard.resize(length);
        if (fread(&checkpoint_external_guard[0], 1, length, file) != length) abort();
    }
    if (devices) {
        const uint32_t length = CheckpointU32(file);
        if (!length || length > 16777216) abort();
        checkpoint_devices.resize(length);
        if (fread(&checkpoint_devices[0], 1, length, file) != length) abort();
    }
    if (fgetc(file) != EOF || fclose(file)) abort();
    checkpoint_restore_step = step;
}
static void CheckpointApply(unsigned step) {
    if (step != checkpoint_restore_step) return;
    if (!checkpoint_devices.empty()) CheckpointRestoreExternal(checkpoint_external_guard, checkpoint_devices);
    if (!checkpoint_external_guard.empty() && checkpoint_external_guard != CheckpointExternal()) {
        FILE *failure = fopen("checkpoint-external-mismatch.txt", "wb");
        if (failure) {
            const auto actual = CheckpointExternal();
            fprintf(failure, "expected\n%s\nactual\n%s\n", checkpoint_external_guard.c_str(), actual.c_str());
            fclose(failure);
        }
        LOG_MSG("Checkpoint external clock/input continuation differs; no guest writes applied");
        abort();
    }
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
                  "\"cs\":%u,\"ds\":%u,\"es\":%u,\"si\":%u,\"di\":%u,\"external_guard\":",
            step, pc, SegValue(ss), reg_sp, reg_bp, SegValue(cs), SegValue(ds), SegValue(es), reg_si, reg_di);
    // The guard is a printable token stream, JSON-quoted using the same escape rules.
    std::ostringstream guard;
    guard << std::quoted(CheckpointExternal());
    fprintf(file, "%s}\n", guard.str().c_str());
    if (fclose(file)) abort();
    if (step == checkpoint_capture_devices_step) {
        const auto devices = CheckpointDevices();
        FILE *binary = fopen((path + ".devices").c_str(), "wb");
        if (!binary || fwrite(devices.data(), 1, devices.size(), binary) != devices.size() || fclose(binary)) abort();
    }
}

static void CheckpointProgress(unsigned step, uint32_t pc) {
    if (!checkpoint_restore_step || step < checkpoint_restore_step) return;
    static uint64_t instructions = 0;
    if (++instructions % 1000000) return;
    FILE *file = fopen("checkpoint-progress.log", "ab");
    if (!file) abort();
    fprintf(file, "%u %llu %X es=%X bx=%X si=%X di=%X bp=%X sp=%X\n", step,
            (unsigned long long)instructions, pc, SegValue(es), reg_bx, reg_si, reg_di, reg_bp, reg_sp);
    fclose(file);
}
