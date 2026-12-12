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
// Original-only first hits. Separate from admission, semantic state and the
// cross-build trace. Compare relocated code because overlays reuse PCs.
struct Probe {
    std::string id;
    std::vector<uint8_t> bytes;
};
static std::unordered_map<uint32_t, std::vector<Probe>> probes;
static FILE *coverage;
static unsigned submenu;
static unsigned terminal_choice;
static bool pushing_key;
static int queen_stock;
static bool placing;
enum class FilePhase { idle, deferred, saving, discard, loading, selected, accepted };
static FilePhase file = FilePhase::idle;
static int file_row = -1;
struct Record { uint32_t address, size; };
static std::vector<Record> records;
static unsigned reads, writes;
static void stop(const char *reason);
static void observe(uint32_t pc) {
    auto &remaining = probes.at(pc);
    for (auto it = remaining.begin(); it != remaining.end(); ++it) {
        const auto &probe = *it;
        unsigned i = 0;
        while (i < probe.bytes.size() && mem_readb(pc+i) == probe.bytes[i]) ++i;
        if (i == probe.bytes.size()) {
            if (probe.id == "save" || probe.id == "load") {
                // Just after the CRT far call, before cdecl stack cleanup.
                const auto args = SegPhys(ss) + reg_sp;
                auto &index = probe.id == "save" ? writes : reads;
                const auto &record = records.at(index);
                if (mem_readw(args+2) + 16u*mem_readw(args+4) != record.address ||
                    mem_readw(args+6) != record.size || reg_ax != record.size) stop("record-transfer");
                fprintf(coverage, "%u %s:%u\n", semantic_step, probe.id.c_str(), index);
                if (++index < records.size()) return;
                fflush(coverage);
                remaining.erase(it);
                if (remaining.empty()) watch[pc] &= ~2;
                return;
            }
            fprintf(coverage, "%u %s\n", semantic_step, probe.id.c_str());
            fflush(coverage);
            remaining.erase(it);
            if (remaining.empty()) watch[pc] &= ~2;
            return;
        }
    }
}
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
    watch[pc] |= 1;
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
static void push_key(uint16_t key) {
    if (reg_sp < 10) stop("key-stack");
    pushing_key = true;
    reg_sp -= 2;
    mem_writew(SegPhys(ss) + reg_sp, key);
    invoke(addr("unread"));
}
// Translate a patch centre by inverting YardArea's viewport transform.
static void patch_event(const Command &c, bool transfer) {
    const auto origin = addr("yard_screen_origin");
    int x = (int16_t)mem_readw(origin) + 28*(int)c.x - 10*(int)c.y + 14;
    int y = (int16_t)mem_readw(origin+2) + 10*(int)c.y + 4;
    if (word("gfx_screen_width_pixels") == 320) {
        x = x/2 - 2;
        y = y/2 + 8;
    }
    event(addr("yardViewport"), word("map_viewport_rect")+x,
          (int16_t)mem_readw(addr("map_viewport_rect")+2)+y, transfer ? 0x2000 : 0);
}
// FileSelect supplies NUL-separated, space-padded entries after sorting.
// Skip directory rows. list_replace_text takes AX and a stacked far pointer.
static void file_list() {
    if (file != FilePhase::loading || reg_ax != addr("fileList")) return;
    const auto args = SegPhys(ss) + reg_sp + 4;
    const auto start = mem_readw(args) + 16u*mem_readw(args+2);
    auto p = start;
    file_row = -1;
    for (int i = 0; i < 200 && mem_readb(p); ++i) {
        ++p; // list selection byte
        std::string name;
        while (mem_readb(p)) {
            if (p - start >= 3200) stop("invalid-file-list");
            name.push_back((char)mem_readb(p++));
        }
        ++p;
        while (!name.empty() && name.back() == ' ') name.pop_back();
        if (name == "A.ANT") {
            if (file_row >= 0) stop("duplicate-save");
            file_row = i;
        }
    }
    if (file_row < 0) stop("missing-save");
}
// Reproduce the list control's selection before the translated accept.
// Preserve the interrupted fastcall and the outer pump's frame.
static void file_event(unsigned front) {
    static uint16_t ax, bx, cx, dx, old_es, old_ss, sp;
    if (file == FilePhase::discard && front == 0x2100) {
        event(0x2103);
        file = FilePhase::loading;
    } else if (front == addr("fileWindow") && file != FilePhase::accepted && file != FilePhase::saving) {
        if (file == FilePhase::loading) {
            ax = reg_ax; bx = reg_bx; cx = reg_cx; dx = reg_dx; old_es = SegValue(es);
            old_ss = call_ss; sp = call_sp;
            if (file_row < 0) stop("no-file-list");
            reg_ax = (uint16_t)addr("fileList"); reg_dx = (uint16_t)file_row; reg_bx = 1;
            file = FilePhase::selected;
            invoke(addr("setLine"));
            return;
        }
        if (file == FilePhase::selected) {
            if (reg_sp != call_sp || SegValue(ss) != call_ss) stop("list-return");
            reg_ax = ax; reg_bx = bx; reg_cx = cx; reg_dx = dx; SegSet16(es, old_es);
            call_ss = old_ss; call_sp = sp;
        } else stop("file-context");
        event(addr("acceptFile"));
        file = FilePhase::accepted;
    }
}
static void boundary() {
    if (SegPhys(ds) != semantic_ds || !selected || sample != 3) stop("pass-context");
    if (calling) {
        if (call_ss != SegValue(ss) || call_sp != reg_sp || mem_readb(addr("pending")))
            stop("command-return");
        calling = false;
        if (pushing_key) {
            pushing_key = false;
            reg_sp += 2; // cdecl caller removes kbd_unread_char's single word
            invoke(addr("pump"));
            return;
        }
        if (opening_map) {
            opening_map = false;
            event(commands[index-1].code);
            invoke(addr("pump"));
            return;
        }
        if (submenu) stop("tool-menu-not-consumed");
        const auto &done = commands[index-1];
        if (file == FilePhase::deferred) {
            if (word("ui_pending_menu_item") != (int)(done.code & 255) ||
                mem_readd(addr("keyBuffer"))) stop("file-not-deferred");
            if (done.kind == "save") {
                file = FilePhase::saving;
                push_key('A');
            } else {
                file = word("gGameNeedsSaving") ? FilePhase::discard : FilePhase::loading;
                invoke(addr("pump"));
            }
            return;
        }
        if (done.kind == "save" || done.kind == "load") {
            if (file != FilePhase::accepted || word("ui_pending_menu_item") || word("gGameNeedsSaving") ||
                mem_readd(addr("keyBuffer")) || opened(addr("fileWindow"))) stop("file-incomplete");
            if ((done.kind == "save" ? writes : reads) != records.size()) stop("incomplete-records");
            file = FilePhase::idle;
        }
        if (done.kind == "place_queen" || done.kind == "transfer_patch") {
            const bool place = done.kind == "place_queen";
            const auto point = addr(place ? "YMapPnt" : "CurYardPnt");
            if (placing || mem_readw(point) != done.x || mem_readw(point+2) != done.y ||
                (place && word("QueenStorageB") != queen_stock-1)) stop("patch-rejected");
        }
        if ((done.kind == "exchange_begin_or_cancel" || done.kind == "queen_become_worker") &&
            mem_readd(addr("keyBuffer"))) stop("key-unconsumed");
        if (done.kind == "queen_become_worker" && (!word("MeNestStarted") || word("MeType") != 0x10))
            stop("founding-failed");
        if (done.kind == "exchange" && word("CurGameTool") != -1) stop("exchange-failed");
        if (done.kind == "mating_flight" && word("FlyAwayB") != 200) stop("flight-rejected");
        if (done.kind == "caste_weights" && (word("CasteAuto") ||
            mem_readd(addr("IdealCaste")) || mem_readw(addr("IdealCaste")+4) != 50 ||
            mem_readw(addr("IdealCaste")+6) != 50)) stop("wrong-caste-allocation");
        if (done.kind == "tool" && word("CurExpTool") != (int)done.x) stop("wrong-tool");
        if (done.kind == "behavior" || done.kind == "caste") {
            const bool caste = done.kind == "caste";
            if (word(caste ? "CasteAuto" : "ModeAuto") != (done.x == 3) ||
                (done.x < 3 && word(caste ? "casteSet" : "modeSet") != (int)done.x))
                stop("wrong-preset");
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
            if (c.kind == "new_game") {
                // Arm only at this pass head. EndGameDialog calls NewGame
                // before the terminal DoAntSim can return a snapshot.
                terminal_choice = c.code;
                state('D');
                state('P');
                return;
            }
            if (c.kind == "close") {
                if (!opened(c.code)) stop("window-already-closed");
                reg_ax = (uint16_t)c.code; // MSC fastcall win_Close(int)
                invoke(addr("close"));
                return;
            }
            if (c.kind == "queen_become_worker" || c.kind == "exchange_begin_or_cancel") {
                if (word("MeMode") != 0 || reg_sp < 10 ||
                    mem_readb(addr("pending")) || word("input_event_ring_state") ||
                    mem_readd(addr("keyBuffer"))) stop("key-context");
                if (c.kind == "queen_become_worker" && (word("MeType") != 0x40 ||
                    word("MeNestStarted") || word("MePlane") != 2 || word("MeLocY") < 3))
                    stop("founding-context");
                push_key((uint16_t)c.code);
                return;
            } else if (c.kind == "save" || c.kind == "load") {
                if (word("ui_pending_menu_item")) stop("pending-file");
                file = FilePhase::deferred;
                event(c.code);
            } else if (c.kind == "place_queen" || c.kind == "transfer_patch") {
                if (word("CurGameType") != 2 || mem_readw(semantic_windows) != (c.code & 0xff00))
                    stop("yard-context");
                if (c.kind == "place_queen") {
                    if ((queen_stock = word("QueenStorageB")) < 1) stop("no-queens");
                    placing = true;
                    event(c.code);
                } else patch_event(c, true);
            } else if (c.kind == "tool") {
                if (word("CurGameType") != 3 || mem_readw(semantic_windows) != 0) stop("tool-context");
                submenu = addr("firstTool") + c.x;
                event(c.code);
            } else if (c.kind == "walk" || c.kind == "dig" || c.kind == "experiment" ||
                       c.kind == "interact" || c.kind == "exchange") {
                const bool experiment = c.kind == "experiment";
                int col = (int)c.x - word("MapPnt"), row = (int)c.y - word("MapY");
                if (col < 0 || row < 0 || col >= word("edit_view_columns_tiles") ||
                    row >= word("edit_view_rows_tiles") || word("CurGameTool") != (c.kind == "exchange" ? 10 : -1) ||
                    !opened(0) || experiment != (word("CurGameType") == 3) ||
                    (experiment ? mem_readw(semantic_windows) != 0 : word("MeMode") != 0) || c.y >= 64 ||
                    c.x >= (word("MapPlane") == 1 ? 128u : 64u) ||
                    word("MapPlane") < (c.kind == "dig" ? 2 : 1)) stop("tile-context");
                event(c.code, word("editTileRect") + col * word("tileWidth"),
                      word("editTop") + row * word("tileHeight"),
                      c.kind == "dig" || c.kind == "interact" ? 0x2000 : 0);
            } else if (c.kind == "recruit") {
                if (word("MeMode") != 0) stop("recruit-context");
                event(c.code);
                mem_writew(addr("window_current_event") + 2, 8); // translated Alt scan
            } else if (c.kind == "mating_flight") {
                if (word("CurGameType") != 2 || mem_readw(semantic_windows) != (c.code & 0xff00) ||
                    word("FlyAwayB")) stop("flight-context");
                event(c.code);
            } else if (c.kind == "caste_weights") {
                if (mem_readw(semantic_windows) != (c.code & 0xff00)) stop("control-not-front");
                // ProcCasteEvent reads the initial point before testing StillDown.
                event(c.code, word("casteVerts"), mem_readw(addr("casteVerts")+2));
            } else if (c.kind == "behavior" || c.kind == "caste") {
                if (mem_readw(semantic_windows) != (c.code & 0xff00)) stop("control-not-front");
                event(c.code);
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
    if (op == "files") file_list();
    else if (op == "pass") boundary();
    else if (op == "final") fprintf(trace, "F %u %u %u\n", semantic_step, pass, tick);
    else if (op == "quick") {
        if (mem_readw(semantic_windows) != 0x200) stop("scenario-context");
        if (selected) {
            if (!terminal_choice || !word("IsGameOver")) stop("unscripted-scenario");
            fprintf(trace, "W %u %u %u %d %d\n", semantic_step, pass, tick, word("CurGameType"), word("BlackWon"));
            event(terminal_choice);
            terminal_choice = 0;
            return;
        }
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
        // ui_edit_text_field drains on entry. Only click accept after the
        // editor has consumed FileSelect's pending 'A' and polls for more.
        if (file == FilePhase::saving && s.label == "win_Events" &&
            mem_readw(semantic_windows) == addr("fileWindow") &&
            mem_readb(addr("kbd_pointer_suppressed")) && !mem_readb(addr("text_entry_pending_key"))) {
            event(addr("acceptFile"));
            file = FilePhase::accepted;
        }
        if (file != FilePhase::idle && s.label == "win_GetEvent") {
            file_event(mem_readw(semantic_windows));
            if (ideal_yield) return;
        }
        if (placing && s.label == "win_GetEvent" && !mem_readb(addr("pending"))) {
            patch_event(commands[index-1], false);
            placing = false;
        }
        if (submenu && s.label == "win_GetEvent" && mem_readw(semantic_windows) == addr("toolMenu")) {
            event(submenu);
            submenu = 0;
        }
        last_poll = mem_readw(SegPhys(ss)+reg_sp) + 16u*mem_readw(SegPhys(ss)+reg_sp+2);
        if (++polls > 16384) stop("unruled-poll");
    } else if (op == "irq") stop("hardware-timer");
    else if (op == "balloon") fprintf(trace, "B %u %u %u\n", semantic_step, pass, reg_ax);
    else if (op == "spider") fprintf(trace, "V %u %u\n", semantic_step, pass);
    else if (op == "step") {
        if (calling || !pass) stop("step-context");
        state('E');
        if (semantic_step + 1 == semantic_limit - 1) {
            if (index != commands.size() || terminal_choice) stop("commands-remaining");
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
        } else if (key == "RECORD") {
            Record r;
            input >> std::hex >> r.address >> std::dec >> r.size;
            records.push_back(r);
        } else if (key == "PROBE") {
            Probe probe;
            unsigned count, byte;
            input >> std::hex >> address >> probe.id >> std::dec >> count;
            if (!count || count > 64 || address >= sizeof(watch)-count) abort();
            for (unsigned i = 0; i < count; ++i) {
                input >> std::hex >> byte;
                probe.bytes.push_back((uint8_t)byte);
            }
            if (!coverage) coverage = fopen("logical-hits.log", "wb");
            if (!coverage) abort();
            probes[address].push_back(probe);
            watch[address] |= 2;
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
    if (watch[pc] & 2) observe(pc);
    if (!(watch[pc] & 1)) return;
    const auto found = sites.find(pc);
    if (found != sites.end()) hit(pc, found->second);
    if (!ideal_yield) SemanticObserve(pc);
}
