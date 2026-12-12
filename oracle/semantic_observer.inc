/* Semantic oracle extension to the pinned DOSBox-X V3 acceptance observer.
 * Inputs use V3's normal PIC events. RESTORE is an explicitly requested guest
 * state intervention; ordinary captures remain observational except SEED.
 */
#include "checkpoint_observer.inc"
struct SemanticSpan {
    uint32_t address, length;
};
struct SemanticCommand {
    unsigned id, occurrence;
    std::string kind;
    int value;
    bool admitted = false;
};
struct SemanticDraw {
    uint32_t pc;
    std::string name, signature;
};
static FILE *semantic_log = nullptr, *semantic_frames = nullptr;
static unsigned semantic_step = 0, semantic_limit, semantic_every;
static uint32_t semantic_return, semantic_ds, semantic_sample, semantic_pause, semantic_windows;
static uint32_t semantic_load, semantic_load_return;
static uint16_t semantic_load_ss, semantic_load_sp;
static uint32_t semantic_s, semantic_r;
static unsigned semantic_s_draws = 0, semantic_r_draws = 0;
static std::unordered_map<uint32_t, char> semantic_generators;
static std::vector<SemanticSpan> semantic_spans;
static std::vector<SemanticCommand> semantic_commands;
static std::unordered_multimap<uint32_t, SemanticDraw> semantic_draw_sites;
static std::map<std::pair<std::string, int>, unsigned> semantic_occurrences;
static std::vector<Bitu> semantic_templates;
static std::unordered_map<Bitu, unsigned> semantic_timed;
static std::vector<int> semantic_previous_windows;
static int semantic_previous_pause = 0;
static constexpr uint64_t semantic_template_start = 100000000, semantic_template_stride = 1000000;

static bool semantic_ideal = false;
// A logical quit retains the final step snapshot, then observes the guest
// through the call to exit(0) before dispatching its single observer stop.
static bool semantic_defer_exit = false;
static uint32_t semantic_seed_pc = 0, semantic_seed_s = 0, semantic_seed_r = 0;
static unsigned semantic_clock_step = 0;
static uint32_t semantic_clock_pc = 0, semantic_clock_private = 0;
static uint32_t semantic_bios_value = 0, semantic_private_value = 0;
static std::multimap<uint64_t, Bitu> semantic_due;
static uint32_t SemanticBiosTick() { return mem_readd(0x46c) - 0x1800b0u / 2u; }
static uint64_t SemanticTicks(uint64_t ms) {
    constexpr uint64_t denominator = 12ull * 65536 * 1000;
    return (ms * 14318180 + denominator - 1) / denominator;
}

static void AcceptanceRunEvent(Bitu);
static void SemanticLogDispatch(Bitu index) {
    const auto &event = acceptance_events[index];
    const auto id = event.at_ms < semantic_template_start ? semantic_timed.at(index)
        : (event.at_ms - semantic_template_start) / semantic_template_stride;
    fprintf(semantic_log, "I %llu %u %u\n", (unsigned long long)id, semantic_step, (unsigned)index);
    if (event.action == ACCEPT_EXIT) {
        fprintf(semantic_log, "X %u\n", semantic_step);
        if (fclose(semantic_frames) || fclose(semantic_log)) abort();
        semantic_log = nullptr;
    }
}
static void SemanticDispatch(Bitu index) {
    SemanticLogDispatch(index);
    AcceptanceRunEvent(index);
}
#ifdef SIMANT_IDEAL_BUILD
static bool SemanticIdealDue() {
    if (!semantic_ideal) return false;
    while (!semantic_due.empty() && semantic_due.begin()->first <= SemanticBiosTick()) {
        const auto index = semantic_due.begin()->second;
        semantic_due.erase(semantic_due.begin());
        compact_due.push_back(index);
    }
    return true;
}
#endif
static void SemanticBoundary(const std::string &kind, int value) {
    const unsigned occurrence = ++semantic_occurrences[{kind, value}];
    fprintf(semantic_log, "B %s %d %u %u\n", kind.c_str(), value, occurrence, semantic_step);
    for (auto &command : semantic_commands) {
        if (command.admitted || command.kind != kind || command.value != value ||
            command.occurrence != occurrence) continue;
        command.admitted = true;
        fprintf(semantic_log, "A %u %u\n", command.id, semantic_step);
        for (auto index : semantic_templates) {
            const uint64_t slot = acceptance_events[index].at_ms - semantic_template_start;
            if (slot / semantic_template_stride != command.id) continue;
            const auto delay = slot % semantic_template_stride;
            if (semantic_ideal) {
                if (acceptance_events[index].action == ACCEPT_EXIT) {
                    if (delay || !semantic_due.empty()) abort();
                    if (!semantic_defer_exit) AcceptanceRunEvent(index);
                    return;
                }
                semantic_due.emplace(SemanticBiosTick() + SemanticTicks(delay), index);
            } else PIC_AddEvent(SemanticDispatch, (pic_tickindex_t)delay, index);
        }
    }
}

#ifdef SIMANT_LOGICAL_V2
static void LogicalConfigure(std::istream &);
#endif
static bool SemanticStart(bool ideal = false) {
    const char *path = getenv("SIMANT_CAPTURE_OBSERVER");
    if (!path) return false;
    std::ifstream config(path);
    std::string tag;
    if (ideal) {
        while (std::getline(config, tag) && tag != "SIMANT_SEMANTIC_ORACLE_2") {}
        if (!config) return false;
    } else if (!(config >> tag) || tag != "SIMANT_SEMANTIC_ORACLE_2") abort();
    semantic_ideal = ideal;
    // Files are relative to the runner's fresh guest working directory.
    semantic_log = fopen("semantic-events.log", "wb");
    semantic_frames = fopen("semantic-spans.bin", "wb");
    if (!semantic_log || !semantic_frames) abort();
    config >> std::hex >> semantic_return >> semantic_ds >> semantic_sample >> semantic_pause
           >> semantic_windows >> semantic_load >> semantic_s >> semantic_r
           >> std::dec >> semantic_every >> semantic_limit;
    if (!config || !semantic_return || !semantic_limit) abort();
    while (config >> tag) {
        if (tag == "SPAN") {
            SemanticSpan span;
            config >> std::hex >> span.address >> span.length;
            if (!span.length || span.address >= 0xa0000 || span.length > 0xa0000 - span.address) abort();
            semantic_spans.push_back(span);
#ifdef SIMANT_LOGICAL_V2
        } else if (tag == "LOGICAL") {
            LogicalConfigure(config);
#endif
        } else if (tag == "COMMAND") {
            SemanticCommand command;
            config >> std::dec >> command.id >> command.kind >> command.value >> command.occurrence;
            semantic_commands.push_back(command);
        } else if (tag == "TIMED") {
            unsigned index, id;
            config >> std::dec >> index >> id;
            if (!semantic_timed.emplace(index, id).second) abort();
        } else if (tag == "SEED" && ideal) {
            config >> std::hex >> semantic_seed_pc >> semantic_seed_s >> semantic_seed_r;
            if (!semantic_seed_pc || semantic_seed_s > 65535) abort();
        } else if (tag == "CLOCK" && ideal) {
            config >> std::dec >> semantic_clock_step >> std::hex >> semantic_clock_pc
                   >> semantic_clock_private >> semantic_bios_value >> semantic_private_value;
            if (!semantic_clock_step || !semantic_clock_pc || !semantic_clock_private) abort();
        } else if (tag == "RESTORE" && ideal) {
            unsigned step;
            std::string path;
            config >> std::dec >> step >> std::quoted(path);
            CheckpointLoad(step, path);
        } else if (tag == "MACHINE" && ideal) {
            config >> std::dec >> checkpoint_capture_devices_step;
        } else if (tag == "RNG") {
            uint32_t pc;
            char stream;
            config >> std::hex >> pc >> stream;
            if (!semantic_generators.emplace(pc, stream).second) abort();
        } else if (tag == "DRAW") {
            SemanticDraw site;
            config >> std::hex >> site.pc >> site.name >> site.signature;
            semantic_draw_sites.emplace(site.pc, site);
        } else abort();
        if (!config) abort();
    }
    if (semantic_spans.empty()) abort();
    for (Bitu i = 0; i < acceptance_events.size(); ++i) {
        if (acceptance_events[i].at_ms >= semantic_template_start) semantic_templates.push_back(i);
        else if (ideal) semantic_due.emplace(SemanticTicks(acceptance_events[i].at_ms), i);
        else PIC_AddEvent(SemanticDispatch, (pic_tickindex_t)acceptance_events[i].at_ms, i);
    }
    DOSBOX_AcceptanceExecArmed = true;
    return true;
}

static void SemanticWrite(FILE *file, uint32_t at, uint32_t length) {
    static std::vector<uint8_t> buffer;
    buffer.resize(length);
    MEM_BlockRead(at, buffer.data(), length);
    if (fwrite(buffer.data(), 1, length, file) != length) abort();
}

static void SemanticObserve(uint32_t pc) {
    CheckpointProgress(semantic_step, pc);
    if (pc == semantic_clock_pc && semantic_step + 1 == semantic_clock_step &&
            SegPhys(ds) == semantic_ds) {
        // All timed controls must have been delivered before moving either counter.
        if (!semantic_due.empty() || !compact_due.empty()) abort();
        if (semantic_bios_value != UINT32_MAX) mem_writed(0x46c, semantic_bios_value);
        if (semantic_private_value != UINT32_MAX) mem_writed(semantic_clock_private, semantic_private_value);
        FILE *receipt = fopen("semantic-interventions.log", "w");
        if (!receipt) abort();
        fprintf(receipt, "CLOCK %u %X %X\n", semantic_clock_step, semantic_bios_value, semantic_private_value);
        if (fclose(receipt)) abort();
        semantic_clock_pc = 0;
    }
    if (pc == semantic_seed_pc && SegPhys(ds) == semantic_ds) {
        mem_writew(semantic_s, semantic_seed_s);
        mem_writed(semantic_r, semantic_seed_r);
        fprintf(semantic_log, "Z %u %u\n", semantic_seed_s, semantic_seed_r);
        semantic_seed_pc = 0;
    }
    if (pc == semantic_return) {
        if (SegPhys(ds) != semantic_ds || mem_readb(pc) != 0xcb || ++semantic_step >= semantic_limit) abort();
        CheckpointApply(semantic_step);
        for (const auto &span : semantic_spans) SemanticWrite(semantic_frames, span.address, span.length);
        if (semantic_every && (semantic_step == 1 || semantic_step % semantic_every == 0)) {
            const auto path = "semantic-full." + std::to_string(semantic_step) + ".bin";
            FILE *full = fopen(path.c_str(), "wb");
            if (!full) abort();
            SemanticWrite(full, 0, 0xa0000);
            if (fclose(full)) abort();
            CheckpointRegisters(semantic_step, pc);
        }
        fprintf(semantic_log, "S %u %.6f %u %u\n", semantic_step,
                PIC_FullIndex() - acceptance_start_time, semantic_s_draws, semantic_r_draws);
        SemanticBoundary("step", semantic_step);
    }
    if (pc == semantic_sample && SegPhys(ds) == semantic_ds) {
        int pause = mem_readw(semantic_pause) != 0;
        if (pause != semantic_previous_pause) {
            semantic_previous_pause = pause;
            SemanticBoundary(pause ? "paused" : "resumed", 0);
        }
        // The DOS z-order is the front-to-back list of open windows, terminated by 8000h.
        std::vector<int> opened;
        for (unsigned i = 0; i < 32; ++i) {
            unsigned win = mem_readw(semantic_windows + i * 2);
            if (win == 0x8000) break;
            if ((win & 255) || i == 31) abort();
            opened.push_back(win);
            if (std::find(semantic_previous_windows.begin(), semantic_previous_windows.end(), win) ==
                          semantic_previous_windows.end())
                SemanticBoundary("window_opened", win);
        }
        for (int win : semantic_previous_windows)
            if (std::find(opened.begin(), opened.end(), win) == opened.end())
                SemanticBoundary("window_closed", win);
        semantic_previous_windows.swap(opened);
    }
    if (pc == semantic_load) {
        const auto stack = SegPhys(ss) + reg_sp;
        semantic_load_return = mem_readw(stack) + 16 * mem_readw(stack + 2);
        semantic_load_ss = SegValue(ss);
        semantic_load_sp = reg_sp + 4;
    } else if (pc == semantic_load_return && SegValue(ss) == semantic_load_ss && reg_sp == semantic_load_sp) {
        semantic_load_return = 0;
        if (reg_al == 1) SemanticBoundary("load_completed", 0);
    }
    const auto generator = semantic_generators.find(pc);
    if (generator != semantic_generators.end()) {
        if (generator->second == 'S') ++semantic_s_draws;
        else ++semantic_r_draws;
    }
    const auto draws = semantic_draw_sites.equal_range(pc);
    for (auto it = draws.first; it != draws.second; ++it) {
        const auto &site = it->second;
        bool match = true;
        for (size_t j = 0; j < site.signature.size(); j += 2)
            if (mem_readb(pc + (uint32_t)(j / 2)) != strtoul(site.signature.substr(j, 2).c_str(), nullptr, 16)) {
                match = false;
                break;
            }
        if (match) fprintf(semantic_log, "R %u %s %u %u\n", semantic_step, site.name.c_str(),
                           mem_readw(semantic_s), mem_readd(semantic_r));
    }
}
