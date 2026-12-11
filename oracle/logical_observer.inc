/* logical-v2. IdealStart freezes the PIC at main. Never advance it or
 * schedule physical inputs. Only the game sites in the binding can spend T. */
namespace Logical {
struct Site {
    uint32_t target;
    std::string action, label;
};
struct Command {
    unsigned step, idle, code, x, y;
    std::string kind;
};
static FILE *trace;
static std::map<std::string, uint32_t> vars;
static std::vector<std::pair<std::string, uint32_t>> view;
static std::unordered_map<uint32_t, Site> sites;
static std::vector<Command> commands;
static uint8_t watch[0xa0000];
static uint32_t tick, samples[3], last_poll, pass_start, previous_step;
static unsigned sample, pass, idle, index, spins, polls;
static uint16_t call_ss, call_sp;
static bool calling, selected, opening_map;

static void stop(const char *reason) {
    fprintf(trace, "STOP %s completed=%u pass=%u T=%u pc=%04X:%04X poll=%X\n",
            reason, semantic_step, pass, tick, SegValue(cs), reg_ip, last_poll);
    fflush(trace);
    DOSBOX_AcceptanceExit();
    abort();
}
static uint32_t addr(const char *name) { return vars.at(name); }
static int word(const char *name) { return (int16_t)mem_readw(addr(name)); }
static void arm(uint32_t pc) {
    if (!pc || pc >= sizeof(watch)) abort();
    watch[pc] = 1;
}
static void clocks() {
    if (mem_readd(addr("T")) != tick || mem_readd(0x46c) != (0xc0058u + tick) % 0x1800b0u)
        stop("clock-drift");
}
static void advance(const char *label) {
    clocks();
    ++tick;
    mem_writed(addr("T"), tick);
    const uint32_t bios = (0xc0058u + tick) % 0x1800b0u;
    mem_writed(0x46c, bios);
    if (!bios) mem_writeb(0x470, 1);
    const unsigned units = mem_readw(addr("timer_wait_countdown_units"));
    mem_writew(addr("timer_wait_countdown_units"), (uint16_t)(units > 5 ? units - 5 : 0));
    spins = polls = 0;
    if (tick - pass_start > 16384) stop("wait-budget");
    fprintf(trace, "T %u %u %u %s\n", semantic_step, pass, tick, label);
}
static void state(char tag) {
    clocks();
    fprintf(trace, "%c %u %u %u", tag, semantic_step, pass, tick);
    for (const auto &field : view)
        fprintf(trace, " %d", (int16_t)mem_readw(field.second));
    for (unsigned i = 0; i < 32; ++i) {
        const unsigned win = mem_readw(semantic_windows + 2*i);
        if (win == 0x8000) { fputc('\n', trace); return; }
        if (win & 255) stop("bad-window");
        fprintf(trace, " %u", win);
    }
    stop("unbounded-windows");
}
static bool opened(unsigned id) {
    for (unsigned i = 0; i < 32; ++i) {
        unsigned win = mem_readw(semantic_windows + i*2);
        if (win == 0x8000) break;
        if (win == id) return true;
    }
    return false;
}
// The translated slot is the source of win_GetEvent's 16-byte copy. Skip
// hit testing, feedback and click classification, keep all game dispatch.
static void event(unsigned code, int x = 0, int y = 0, unsigned modifiers = 0) {
    if (mem_readb(addr("pending")) || word("input_event_ring_state")) stop("busy-event");
    const auto at = addr("window_current_event");
    mem_writew(at + 2, mem_readw(0x417));
    mem_writew(at + 4, mem_readw(0x46c));
    mem_writew(at + 6, (uint16_t)modifiers);
    mem_writew(at + 8, (uint16_t)x);
    mem_writew(at + 10, (uint16_t)y);
    mem_writew(at + 12, (uint16_t)code);
    mem_writew(at + 14, 0);
    mem_writeb(addr("pending"), 1);
}
// Enter a real guest far routine at main's loop head, a C call boundary.
// Restart the CPU slice so the normal core reloads CS:IP before fetching.
// No guest opcode is replaced. RETF returns to the still unexecuted CALL.
static void invoke(uint32_t target) {
    calling = true;
    call_ss = SegValue(ss);
    call_sp = reg_sp;
    if (call_sp < 8) stop("stack");
    reg_sp -= 4;
    mem_writew(SegPhys(ss) + reg_sp, reg_ip);
    mem_writew(SegPhys(ss) + reg_sp + 2, SegValue(cs));
    SegSet16(cs, (uint16_t)(target >> 16));
    reg_eip = target & 65535;
    ideal_yield = true;
}
static void boundary() {
    if (SegPhys(ds) != semantic_ds || !selected || sample != 3) stop("pass-context");
    if (calling) {
        if (call_ss != SegValue(ss) || call_sp != reg_sp || mem_readb(addr("pending")))
            stop("command-return");
        calling = false;
        if (opening_map) {
            opening_map = false;
            event(commands[index-1].code);
            invoke(addr("pump"));
            return;
        }
        state('D');
    } else {
        ++pass;
        idle = pass > 1 && previous_step == semantic_step ? idle + 1 : 0;
        previous_step = semantic_step;
        pass_start = tick;
        spins = polls = 0;
        if (idle > 4096) stop("paused-without-step");
        if (pass == 1) state('H');
    }
    if (index < commands.size()) {
        const auto &c = commands[index];
        if (c.step < semantic_step || (c.step == semantic_step && c.idle < idle)) stop("missed-command");
        if (c.step == semantic_step && c.idle == idle) {
            fprintf(trace, "A %u %u %u %u %u\n", index++, semantic_step, idle, pass, tick);
            if (c.kind == "close") {
                if (!opened(c.code)) stop("window-already-closed");
                reg_ax = (uint16_t)c.code; // MSC fastcall win_Close(int)
                invoke(addr("close"));
                return;
            }
            if (c.kind == "walk" || c.kind == "dig") {
                int col = (int)c.x - word("MapPnt"), row = (int)c.y - word("MapY");
                if (col < 0 || row < 0 || col >= word("edit_view_columns_tiles") ||
                    row >= word("edit_view_rows_tiles") || word("CurGameTool") != -1 ||
                    !opened(0) || word("MeMode") != 0 || c.y >= 64 ||
                    c.x >= (word("MapPlane") == 1 ? 128u : 64u) ||
                    word("MapPlane") < (c.kind == "dig" ? 2 : 1)) stop("tile-context");
                event(c.code, word("editTileRect") + col * word("tileWidth"),
                      word("editTop") + row * word("tileHeight"), c.kind == "dig" ? 0x2000 : 0);
            } else if (c.kind == "map" && opened(0x1900)) event(addr("patch"));
            else if (c.kind == "map" && !word("MapMode")) {
                // win_DrawMapWindow immediately redirects mode zero to Yard.
                opening_map = true;
                event(addr("surface"));
            } else event(c.code);
            invoke(addr("pump"));
            return;
        }
    }
    state('P');
    fflush(trace);
}
static void hit(uint32_t pc, const Site &s) {
    // Overlay sections reuse linear addresses. A site must still be a
    // relocated far call to this executable's independently bound callee.
    if (s.target && (mem_readb(pc) != 0x9a ||
        mem_readw(pc+1) + 16u*mem_readw(pc+3) != s.target)) return;
    const auto &op = s.action;
    if (op == "pass") boundary();
    else if (op == "final") fprintf(trace, "F %u %u %u\n", semantic_step, pass, tick);
    else if (op == "quick") {
        if (selected || mem_readw(semantic_windows) != 0x200) stop("unscripted-scenario");
        event(addr("quick"));
        selected = true;
        fprintf(trace, "Q %u\n", tick);
    } else if (op == "seedS" || op == "seedR") {
        if (sample >= 3 || (op == "seedR") != (sample == 2)) stop("seed-order");
        reg_ax = (uint16_t)samples[sample];
        reg_dx = (uint16_t)(samples[sample] >> 16);
        fprintf(trace, "Z %u %u %u\n", sample, tick, samples[sample]);
        ++sample;
    } else if (op == "poll") {
        last_poll = mem_readw(SegPhys(ss)+reg_sp) + 16u*mem_readw(SegPhys(ss)+reg_sp+2);
        if (++polls > 16384) stop("unruled-poll");
    } else if (op == "irq") stop("hardware-timer");
    else if (op == "balloon") fprintf(trace, "B %u %u %u\n", semantic_step, pass, reg_ax);
    else if (op == "spider") fprintf(trace, "V %u %u\n", semantic_step, pass);
    else if (op == "step") {
        if (calling || !pass) stop("step-context");
        state('E');
        if (semantic_step + 1 == semantic_limit - 1) {
            if (index != commands.size()) stop("commands-remaining");
            fflush(trace);
        }
    } else if (op == "delay" && !mem_readw(SegPhys(ss)+reg_sp+4)) return;
    else if (op == "countdown" && !word("timer_wait_countdown_units")) return;
    else if (op == "tick" || op == "delay" || op == "countdown") advance(s.label.c_str());
    else stop("unknown-site");
}
} // namespace Logical

static void LogicalConfigure(std::istream &input) {
    using namespace Logical;
    if (trace) abort();
    trace = fopen("logical.log", "wb");
    if (!trace) abort();
    std::string key, name;
    input >> std::dec >> samples[0] >> samples[1] >> samples[2];
    while (input >> key && key != "END") {
        uint32_t address;
        if (key == "VAR" || key == "VIEW") {
            input >> name >> std::hex >> address;
            if (key == "VIEW") view.emplace_back(name, address);
            if (!vars.emplace(name, address).second) abort();
        } else if (key == "SITE") {
            Site site;
            input >> std::hex >> address >> site.target >> site.action >> site.label;
            arm(address);
            if (!sites.emplace(address, site).second) abort();
        } else if (key == "AT") {
            Command c;
            input >> std::dec >> c.step >> c.idle >> c.kind >> c.code >> c.x >> c.y;
            commands.push_back(c);
        } else abort();
    }
    arm(semantic_return);
    arm(semantic_seed_pc);
    arm(semantic_sample);
    for (const auto &entry : semantic_generators) arm(entry.first);
    for (const auto &entry : semantic_draw_sites) arm(entry.first);
    if (!input || key != "END" || acceptance_events.size() != 1 ||
        acceptance_events.front().action != ACCEPT_EXIT) abort();
}
static void LogicalInstruction(uint32_t pc) {
    using namespace Logical;
    if (!trace || !semantic_log) abort();
    static bool attached = false;
    if (!attached) {
        attached = true;
        mem_writed(addr("T"), 0);
        clocks();
    }
    if (++spins > 50000000) stop("no-game-progress");
    if (pc >= sizeof(watch) || !watch[pc]) return;
    const auto found = sites.find(pc);
    if (found != sites.end()) hit(pc, found->second);
    if (!ideal_yield) SemanticObserve(pc);
}
