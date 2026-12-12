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
static FILE *line_coverage;
static unsigned submenu;
static unsigned subwindow, subitem;
static bool reading_rect, relocating, relocated, recognized;
static unsigned key_count, saved_shift;
static int old_spider_mode;
static unsigned terminal_choice;
enum class QuitPhase { idle, deferred, prompt, answered };
static QuitPhase quitting = QuitPhase::idle;
static bool handled, old_alarm;
static unsigned hold_window, hold_polls, button_reads;
static bool pushing_key, extended_key, map_handled;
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
    for (auto it = remaining.begin(); it != remaining.end();) {
        const auto &probe = *it;
        unsigned i = 0;
        while (i < probe.bytes.size() && mem_readb(pc+i) == probe.bytes[i]) ++i;
        if (i == probe.bytes.size()) {
            if (probe.id.compare(0, 5, "line:") == 0) {
                // Line probes come first. The same instruction may also be
                // an RNG call. Keep the historical first-hit tape independent.
                fprintf(line_coverage, "%u %s\n", semantic_step, probe.id.c_str());
                fflush(line_coverage);
                it = remaining.erase(it);
                if (remaining.empty()) watch[pc] &= ~2;
                continue;
            }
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
        ++it;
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
static bool patch_is(const char *point, const Command &c) {
    return mem_readw(addr(point)) == c.x && mem_readw(addr(point)+2) == c.y;
}
// win_GetObjRect takes AX and a stack far pointer, and pops the pointer.
// The eight bytes of temporary rectangle storage belong to this caller.
static void request_rect(unsigned obj) {
    if (reg_sp < 20) stop("rect-stack");
    reg_sp -= 12;
    mem_writew(SegPhys(ss)+reg_sp, reg_sp+4);
    mem_writew(SegPhys(ss)+reg_sp+2, SegValue(ss));
    reg_ax = (uint16_t)obj;
    reading_rect = true;
    invoke(addr("getRect"));
    call_sp += 4;
}
static void rect_event(const Command &c) {
    const auto at = SegPhys(ss)+reg_sp;
    const int left = (int16_t)mem_readw(at), top = (int16_t)mem_readw(at+2);
    const int right = (int16_t)mem_readw(at+4), bottom = (int16_t)mem_readw(at+6);
    reg_sp += 8;
    reading_rect = false;
    if (right <= left || bottom <= top) stop("empty-rect");
    if (c.kind == "info_link" || c.kind == "info_popup") {
        if (left+(int)c.x >= right || top+(int)c.y >= bottom) stop("info-point");
        event(c.code, left+c.x, top+c.y);
    } else if (c.kind == "map_cheat") {
        saved_shift = mem_readb(0x417);
        mem_writeb(0x417, (uint8_t)((saved_shift & ~15u) | c.x));
        event(c.code, c.y ? left : right-1, top);
    } else {
        for (int y = top; y < bottom; ++y)
            if ((bottom-y)*100/(bottom-top) == (int)c.x) {
                event(c.code, left, y);
                return;
            }
        stop("unreachable-percent");
    }
}
// Invert GetTriLatDist over integer points of the live triangle. Restrict
// the search to IsPointInIsoTri and verify the actual guest result below.
static void triangle(const Command &c) {
    const auto v = addr(c.kind == "caste_weights" ? "casteVerts" : "modeVerts");
    const int top = mem_readw(v+2), left = mem_readw(v+4);
    const int h = mem_readw(v+6)-top, width = mem_readw(v+8)-left;
    if (h <= 2 || width <= 2 || h > 480 || width > 640) stop("triangle-geometry");
    for (int dy = 0; dy < h; ++dy) {
        const unsigned apex = dy >= h-2 ? 0 : (h-dy-2)*65535u/(h-2);
        if (apex != c.x) continue;
        const int w = apex*(width/2)/65535u, row = width-2*w;
        for (int dx = (width/2)*(h-dy)/h; dx <= width/2+(width-width/2)*dy/h; ++dx) {
            const unsigned right = row <= 2 ? 0 : dx-w >= row-2 ? 65535-apex :
                                   dx-w <= 2 ? 0 : (65535-apex)*(dx-w)/(row-2);
            if (right+c.y+apex == 65535) {
                event(c.code, left+dx, top+dy);
                return;
            }
        }
    }
    stop("unreachable-weights");
}
static void check_triangle(const Command &c) {
    const bool caste = c.kind == "caste_weights";
    const auto levels = addr(caste ? "casteLevels" : "modeLevels");
    const unsigned right = 65535-c.x-c.y;
    if (word(caste ? "CasteAuto" : "ModeAuto") || mem_readw(levels) != c.x ||
        mem_readw(levels+2) != c.y || mem_readw(levels+4) != right) stop("wrong-weights");
    if (caste) {
        const auto ideal = addr("IdealCaste");
        const unsigned half = (50*c.x+0x3fff)/65535;
        if (mem_readw(ideal) != (100*c.y+0x3fff)/65535 ||
            mem_readw(ideal+2) != (100*right+0x3fff)/65535 ||
            mem_readw(ideal+4) != half || mem_readw(ideal+6) != half) stop("wrong-caste-allocation");
    }
}
static void cheat_key(const Command &c) {
    if (word("cheat_key_count") != (int)key_count || mem_readd(addr("keyBuffer")) ||
        mem_readb(addr("pending")) || word("input_event_ring_state")) stop("cheat-prefix");
    const auto row = addr("cheat_code_table")+4*c.code;
    if (!mem_readb(row)) stop("cheat-row");
    push_key(mem_readb(row + key_count++) ^ 255);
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
            if (extended_key) {
                // kbd_read_key_code reads zero then the scan byte. The
                // pushback queue is LIFO, so insert the marker second.
                extended_key = false;
                push_key(0);
                return;
            }
            invoke(addr("pump"));
            return;
        }
        if (opening_map) {
            opening_map = false;
            event(commands[index-1].code);
            invoke(addr("pump"));
            return;
        }
        if (submenu || subwindow) stop("tool-menu-not-consumed");
        const auto &done = commands[index-1];
        if (reading_rect) {
            rect_event(done);
            invoke(addr("pump"));
            return;
        }
        if (quitting == QuitPhase::deferred) {
            if (word("ui_pending_menu_item") != (int)(done.code & 255)) stop("quit-not-deferred");
            quitting = QuitPhase::prompt;
            invoke(addr("pump"));
            return;
        }
        if (done.kind == "quit_cancel") {
            if (quitting != QuitPhase::answered || word("ui_pending_menu_item") ||
                !word("gGameNeedsSaving") || opened(addr("confirm"))) stop("quit-not-cancelled");
            quitting = QuitPhase::idle;
        }
        if (done.kind == "quit") stop("quit-returned");
        if (done.kind == "center" || done.kind == "release" || done.kind == "info_link" ||
            done.kind == "info_popup" || done.kind == "minimap") {
            if (!handled) stop("command-not-dispatched");
            handled = false;
        }
        if (done.kind == "experiment_alt") {
            if (!handled || !(mem_readb(0x417) & 8)) stop("alt-tool-not-dispatched");
            mem_writeb(0x417, (uint8_t)saved_shift);
            handled = false;
        }
        if (done.kind == "release" || done.kind == "alarm_toggle") {
            if (mem_readd(addr("keyBuffer"))) stop("player-key-unconsumed");
            if (done.kind == "alarm_toggle" && (word("MeDropAlarm") != !old_alarm ||
                word("ELayerMode") != (old_alarm ? -1 : 0))) stop("alarm-rejected");
        }
        if (done.kind == "edit_scent" && word("ELayerMode") != (int)done.x-1) stop("scent-rejected");
        if (done.kind == "switch_tools" && word("MeMode") != (done.x ? 2 : 0)) stop("tool-switch-rejected");
        if (hold_window) {
            if (button_reads != 2 || mem_readb(addr("mouse_button_state")) ||
                (hold_window != 1 && opened(hold_window))) stop("popup-release");
            hold_window = hold_polls = button_reads = 0;
        }
        if (done.kind == "map_cheat" || done.kind == "mystery") {
            if (!map_handled) stop("map-cheat-not-dispatched");
            map_handled = false;
            if (done.kind == "map_cheat") mem_writeb(0x417, (uint8_t)saved_shift);
        }
        if (done.kind == "cheat") {
            if (key_count < 4) {
                cheat_key(done);
                return;
            }
            if (!recognized || word("cheat_key_count") || mem_readd(addr("keyBuffer"))) stop("cheat-refused");
            recognized = false;
            key_count = 0;
        }
        if ((done.kind == "player_health_warning" && word("MeWarnHealth") != (int)done.x) ||
            (done.kind == "colony_health_warning" && word("BlkWarnHealth") != (int)done.x))
            stop("wrong-warning");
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
        if (done.kind == "queen_placement_mode" && word("LayDownQueenMode") != (int)done.x)
            stop("wrong-queen-mode");
        if (done.kind == "place_queen" || done.kind == "transfer_patch" || done.kind == "select_patch") {
            const bool place = done.kind == "place_queen";
            if (placing || !patch_is("YMapPnt", done) ||
                (done.kind == "transfer_patch" && !patch_is("CurYardPnt", done)) ||
                (place && word("QueenStorageB") != queen_stock-1)) stop("patch-rejected");
        }
        if (done.kind == "spider_key") {
            if (mem_readd(addr("keyBuffer")) || word("MeMode") != 1) stop("spider-key");
            if (done.x && word("MeSMode") != (old_spider_mode == (int)done.x ? 0 : (int)done.x))
                stop("spider-toggle");
        }
        if (done.kind == "spider_target" && (word("SMode") != 2 || word("Starg") < 0 ||
            !word("StargLife") || word("MeSMode") != 6 || word("CurGameTool") != -1))
            stop("no-prey");
        if (done.kind == "spider_walk" && (word("Starg") != -2 || word("StargLife") != -1 ||
            word("SMode") || word("SuserX") != (int)done.x || word("SuserY") != (int)done.y))
            stop("spider-goal");
        if ((done.kind == "exchange_begin_or_cancel" || done.kind == "queen_become_worker") &&
            mem_readd(addr("keyBuffer"))) stop("key-unconsumed");
        if (done.kind == "queen_become_worker" && (!word("MeNestStarted") || word("MeType") != 0x10))
            stop("founding-failed");
        if (done.kind == "exchange" && word("CurGameTool") != -1) stop("exchange-failed");
        if (done.kind == "mating_flight" && word("FlyAwayB") != 200) stop("flight-rejected");
        if (done.kind == "caste_weights" || done.kind == "behavior_weights") check_triangle(done);
        if (done.kind == "tool" && (word("CurExpTool") != (int)done.x ||
            (done.y && mem_readb(addr("ExpSubStates")+done.x) != (done.y & 255)-2))) stop("wrong-tool");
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
            const auto front = mem_readw(semantic_windows);
            if (c.kind == "quit" || c.kind == "quit_cancel") {
                if (quitting != QuitPhase::idle || !word("gGameNeedsSaving") ||
                    word("ui_pending_menu_item") || mem_readd(addr("keyBuffer"))) stop("quit-context");
                quitting = QuitPhase::deferred;
                event(c.code);
                invoke(addr("pump"));
                return;
            }
            if (c.kind == "release" || c.kind == "alarm_toggle") {
                if (word("MeMode") || mem_readb(addr("pending")) || word("input_event_ring_state") ||
                    mem_readd(addr("keyBuffer"))) stop("player-key-context");
                if (c.kind == "alarm_toggle") {
                    old_alarm = word("MeDropAlarm") != 0;
                    if (!old_alarm && word("MePlane") != 1) stop("alarm-off-surface");
                }
                push_key((uint8_t)c.code);
                return;
            }
            if (c.kind == "info_link" || c.kind == "info_popup") {
                if (front != (c.code & 0xff00)) stop("info-not-front");
                request_rect(c.code);
                return;
            }
            if (c.kind == "center_tile") {
                const int width = word("multiplier");
                if (front != (c.code & 0xff00) || !word("MapPlane") ||
                    width != (word("MapPlane") == 1 ? 128 : 64) || (int)c.x >= width ||
                    word("mapXsize") <= 0 || word("mapYsize") <= 0) stop("map-point-context");
                const int x = word("map_viewport_rect") + ((int)c.x + (width == 64 ? 32 : 0))*word("mapXsize");
                const int y = (int16_t)mem_readw(addr("map_viewport_rect")+2) + c.y*word("mapYsize");
                event(c.code, x, y, 0x2000);
                invoke(addr("pump"));
                return;
            }
            if (c.kind == "center" || c.kind == "switch_primary") {
                if (c.kind == "center" && (word("MeMode") || word("MeMoveMe"))) stop("center-context");
                event(c.code);
                mem_writew(addr("window_current_event")+2, 0);
                invoke(addr("pump"));
                return;
            }
            if (c.kind == "switch_tools" || c.kind == "edit_scent" || c.kind == "minimap" ||
                c.kind == "population" || c.kind == "help") {
                if (front != (c.code & 0xff00)) stop("window-not-front");
                if (c.kind == "switch_tools") {
                    if (word("CurGameType") != (c.x ? 1 : 3)) stop("switch-tools-context");
                    submenu = c.y;
                } else if (c.kind == "edit_scent") submenu = c.y;
                else if (c.kind != "minimap") hold_window = c.x;
                if (mem_readb(addr("mouse_button_state"))) stop("button-already-down");
                event(c.code);
                invoke(addr("pump"));
                return;
            }
            if (c.kind == "relocate_after_death") {
                if (word("CurGameType") != 2 || word("GamePaused")) stop("relocation-context");
                relocating = true;
                state('D');
                state('P');
                return;
            }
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
            if (c.kind == "cheat") {
                cheat_key(c);
                return;
            }
            if (c.kind == "mystery" && mem_readw(semantic_windows) != (c.code & 0xff00))
                stop("map-not-front");
            if (c.kind == "map_cheat" || c.kind == "player_health_warning" || c.kind == "colony_health_warning") {
                if (mem_readw(semantic_windows) != (c.code & 0xff00)) stop("object-not-front");
                request_rect(c.code);
                return;
            }
            if (c.kind == "queen_become_worker" || c.kind == "exchange_begin_or_cancel" || c.kind == "spider_key") {
                if (word("MeMode") != (c.kind == "spider_key" ? 1 : 0) || reg_sp < 10 ||
                    mem_readb(addr("pending")) || word("input_event_ring_state") ||
                    mem_readd(addr("keyBuffer"))) stop("key-context");
                if (c.kind == "spider_key") old_spider_mode = word("MeSMode");
                if (c.kind == "queen_become_worker" && (word("MeType") != 0x40 ||
                    word("MeNestStarted") || word("MePlane") != 2 || word("MeLocY") < 3))
                    stop("founding-context");
                extended_key = c.code == 0x824;
                push_key((uint8_t)c.code);
                return;
            } else if (c.kind == "save" || c.kind == "load") {
                if (word("ui_pending_menu_item")) stop("pending-file");
                file = FilePhase::deferred;
                event(c.code);
            } else if (c.kind == "place_queen" || c.kind == "transfer_patch" ||
                       c.kind == "select_patch" || c.kind == "queen_placement_mode") {
                if (word("CurGameType") != 2 || mem_readw(semantic_windows) != (c.code & 0xff00))
                    stop("yard-context");
                if (c.kind == "place_queen") {
                    if ((queen_stock = word("QueenStorageB")) < 1) stop("no-queens");
                    placing = true;
                    event(c.code);
                } else if (c.kind == "queen_placement_mode") event(c.code);
                else {
                    if (c.kind == "transfer_patch" && patch_is("CurYardPnt", c)) stop("same-patch");
                    patch_event(c, c.kind == "transfer_patch");
                }
            } else if (c.kind == "tool") {
                if (word("CurGameType") != 3 || mem_readw(semantic_windows) != 0) stop("tool-context");
                submenu = addr("firstTool") + c.x;
                subwindow = c.y & 0xff00;
                subitem = c.y;
                event(c.code);
            } else if (c.kind == "ant_help") {
                const int col = word("MeLocX") - word("MapPnt"), row = word("MeLocY") - word("MapY");
                if (front || word("MeMode") || word("CurGameTool") != -1 || word("MeType") == 0x40 ||
                    word("MePlane") != word("MapPlane") || col < 0 || col >= word("edit_view_columns_tiles") ||
                    row < 0 || row >= word("edit_view_rows_tiles") || mem_readb(addr("mouse_button_state")))
                    stop("ant-menu-context");
                submenu = c.x;
                event(c.code, word("editTileRect")+col*word("tileWidth"), word("editTop")+row*word("tileHeight"));
            } else if (c.kind == "walk" || c.kind == "dig" || c.kind == "experiment" || c.kind == "experiment_alt" || c.kind == "inspect" ||
                       c.kind == "interact" || c.kind == "exchange" ||
                       c.kind == "spider_walk" || c.kind == "spider_target") {
                const bool experiment = c.kind == "experiment" || c.kind == "experiment_alt" || c.kind == "inspect";
                if (c.kind == "experiment_alt") {
                    saved_shift = mem_readb(0x417);
                    if (saved_shift & 15 || (word("CurExpTool") != 1 && word("CurExpTool") != 4) ||
                        word("MapPlane") != 1) stop("alt-tool-context");
                    mem_writeb(0x417, (uint8_t)(saved_shift | 8));
                }
                if (c.kind == "inspect") {
                    if (word("CurExpTool") || mem_readb(addr("mouse_button_state"))) stop("inspect-context");
                    hold_window = addr("magnify");
                }
                const bool spider = c.kind == "spider_walk" || c.kind == "spider_target";
                const int tool = c.kind == "exchange" ? 10 : c.kind == "spider_target" ? 11 : -1;
                int col = (int)c.x - word("MapPnt"), row = (int)c.y - word("MapY");
                if (col < 0 || row < 0 || col >= word("edit_view_columns_tiles") ||
                    row >= word("edit_view_rows_tiles") || word("CurGameTool") != tool ||
                    !opened(0) || experiment != (word("CurGameType") == 3) ||
                    (experiment ? mem_readw(semantic_windows) != 0 : word("MeMode") != (spider ? 1 : 0)) ||
                    (spider && word("MapPlane") != 1) || c.y >= 64 ||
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
            } else if (c.kind == "caste_weights" || c.kind == "behavior_weights") {
                if (mem_readw(semantic_windows) != (c.code & 0xff00)) stop("control-not-front");
                triangle(c);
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
// Translate each proximity change through the game's own highlight routine.
// Resume the interrupted win_GetEvent with the original pump frame intact.
static void tool_event(unsigned front) {
    static bool setting;
    static uint16_t ax, bx, cx, dx, es_value, outer_ss, outer_sp;
    if (!subwindow) {
        event(submenu);
        submenu = 0;
        return;
    }
    if (!setting) {
        ax = reg_ax; bx = reg_bx; cx = reg_cx; dx = reg_dx; es_value = SegValue(es);
        outer_ss = call_ss; outer_sp = call_sp;
        setting = true;
        reg_ax = (uint16_t)(submenu ? submenu : subitem);
        invoke(addr("setProx"));
        return;
    }
    if (reg_sp != call_sp || SegValue(ss) != call_ss) stop("prox-return");
    setting = false;
    reg_ax = ax; reg_bx = bx; reg_cx = cx; reg_dx = dx; SegSet16(es, es_value);
    call_ss = outer_ss; call_sp = outer_sp;
    event(0xfb00 | (front >> 8));
    if (submenu) submenu = 0;
    else {
        subwindow = 0;
        submenu = subitem; // next poll accepts the highlighted submenu object
    }
}
// Use the same guest close action as a top-level close, preserving the
// interrupted win_GetEvent fastcall and the enclosing event pump.
static void dismiss_minimap() {
    static bool returning;
    static uint16_t ax, bx, cx, dx, old_es, outer_ss, outer_sp;
    if (!returning) {
        if (mem_readw(semantic_windows) != addr("mini") || mem_readb(addr("pending"))) return;
        ax = reg_ax; bx = reg_bx; cx = reg_cx; dx = reg_dx; old_es = SegValue(es);
        outer_ss = call_ss; outer_sp = call_sp;
        returning = true;
        reg_ax = (uint16_t)addr("mini");
        invoke(addr("close"));
        return;
    }
    if (opened(addr("mini")) || reg_sp != call_sp || SegValue(ss) != call_ss) stop("minimap-close");
    reg_ax = ax; reg_bx = bx; reg_cx = cx; reg_dx = dx; SegSet16(es, old_es);
    call_ss = outer_ss; call_sp = outer_sp;
    returning = false;
    handled = true;
}
static void hit(uint32_t pc, const Site &s) {
    // Overlay sections reuse linear addresses. A site must still be a
    // relocated far call to this executable's independently bound callee.
    if (s.target && (mem_readb(pc) != 0x9a ||
        mem_readw(pc+1) + 16u*mem_readw(pc+3) != s.target)) return;
    const auto &op = s.action;
    if (op == "exit") {
        if (!semantic_defer_exit || !calling || quitting != QuitPhase::answered || !index ||
            commands[index-1].kind != "quit" || index != commands.size() ||
            mem_readw(SegPhys(ss)+reg_sp) != 0 || semantic_step+1 != semantic_limit) stop("unexpected-exit");
        fprintf(trace, "J %u %u %u 0\n", semantic_step, pass, tick);
        fflush(trace);
        AcceptanceRunEvent(0);
        return;
    } else if (op == "command-effect") {
        if (!calling || !index) return;
        const auto &c = commands[index-1];
        const auto args = SegPhys(ss) + reg_sp + 4;
        if (s.label == c.kind) {
            if (c.kind == "experiment_alt" && (mem_readw(args) != c.x || mem_readw(args+2) != c.y ||
                    !(mem_readb(0x417) & 8))) stop("wrong-alt-tool-point");
            if (c.kind == "release" && mem_readw(args) != c.x) stop("wrong-release");
            if (c.kind == "info_link" && mem_readw(args) != vars.at("card"+std::to_string(index-1))) stop("wrong-card");
            if (c.kind == "info_popup" && mem_readw(args+6) != vars.at("card"+std::to_string(index-1))) stop("wrong-popup");
            handled = true;
        }
    } else if (op == "held") {
        if (hold_window && (hold_window == 1 || mem_readw(semantic_windows) == hold_window)) ++hold_polls;
    } else if (op == "button") {
        // After ButtonHeld's two TickCount changes, let StillDown see a
        // press and a release. Neither return value is supplied by the observer.
        if (hold_polls >= 3 && button_reads < 2)
            mem_writeb(addr("mouse_button_state"), ++button_reads == 1 ? 1 : 0);
        if (calling && index && commands[index-1].kind == "ant_help" && submenu)
            mem_writeb(addr("mouse_button_state"), 1);
    } else if (op == "map-effect") {
        if (!calling || !index) return;
        const auto &c = commands[index-1];
        if (c.kind == "mystery" && s.label == "MysteryButton") map_handled = true;
        if (c.kind == "map_cheat" && s.label == std::to_string(c.x)) {
            const auto arg = mem_readw(SegPhys(ss)+reg_sp+4);
            if ((c.x & 1) && arg != c.y) stop("map-cheat-side");
            if (c.x == 4 && arg != 150) stop("map-food-amount");
            map_handled = true;
        }
    } else if (op == "score") {
        if (word("CurGameType") == 2 && word("BlackWon")) {
            const auto args = SegPhys(ss) + reg_sp;
            if (!terminal_choice || !word("IsGameOver") || mem_readw(args) != 0x403 ||
                !word("ForSaleState") || word("ColonyTotalRed")) stop("full-victory-context");
            fprintf(trace, "G %u %u %u %d %d %d %d\n", semantic_step, pass, tick,
                    word("HouseColonies"), word("ForSaleState"), word("ColonyTotalRed"),
                    (int32_t)mem_readd(args+6));
        }
    } else if (op == "relocate") {
        if (!relocating || relocated || mem_readw(semantic_windows) != (addr("yardViewport") & 0xff00) ||
            word("YardMode") != 2 || word("MapPlane") != 0) stop("unexpected-relocation");
        const auto &c = commands[index-1];
        if (patch_is("CurYardPnt", c) || !mem_readb(addr("YMapPopB")+16*c.x+c.y)) stop("empty-colony");
        patch_event(c, false);
        relocated = true;
        fprintf(trace, "X %u %u %u %u %u\n", semantic_step, pass, tick, c.x, c.y);
    } else if (op == "recognized") {
        // CheatKeys pushes the row followed by the far format pointer.
        if (key_count != 4 || recognized ||
            mem_readw(SegPhys(ss)+reg_sp+4) != commands[index-1].code) stop("cheat-row-mismatch");
        recognized = true;
    } else if (op == "files") file_list();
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
        if (calling && index && commands[index-1].kind == "minimap" && s.label == "win_GetEvent") {
            dismiss_minimap();
            if (ideal_yield) return;
        }
        if (quitting == QuitPhase::prompt && s.label == "win_GetEvent" &&
            mem_readw(semantic_windows) == addr("confirm")) {
            event(commands[index-1].kind == "quit" ? addr("discard") : addr("cancel"));
            quitting = QuitPhase::answered;
        }
        if (file != FilePhase::idle && s.label == "win_GetEvent") {
            file_event(mem_readw(semantic_windows));
            if (ideal_yield) return;
        }
        if (placing && s.label == "win_GetEvent" && !mem_readb(addr("pending"))) {
            patch_event(commands[index-1], false);
            placing = false;
        }
        if ((submenu || subwindow) && s.label == "win_GetEvent" &&
            mem_readw(semantic_windows) == (submenu ? submenu & 0xff00 : subwindow)) {
            if (commands[index-1].kind == "ant_help") mem_writeb(addr("mouse_button_state"), 0);
            tool_event(mem_readw(semantic_windows));
            if (ideal_yield) return;
        }
        last_poll = mem_readw(SegPhys(ss)+reg_sp) + 16u*mem_readw(SegPhys(ss)+reg_sp+2);
        if (++polls > 16384) stop("unruled-poll");
    } else if (op == "irq") stop("hardware-timer");
    else if (op == "balloon") fprintf(trace, "B %u %u %u\n", semantic_step, pass, reg_ax);
    else if (op == "spider") fprintf(trace, "V %u %u\n", semantic_step, pass);
    else if (op == "step") {
        if (calling || !pass) stop("step-context");
        if (relocating) {
            if (!relocated || !patch_is("CurYardPnt", commands[index-1])) stop("relocation-incomplete");
            relocating = relocated = false;
        }
        state('E');
        if (semantic_step + 1 == semantic_limit - 1) {
            if (index+1 == commands.size() && commands[index].kind == "quit" &&
                commands[index].step == semantic_step+1) semantic_defer_exit = true;
            else if (index != commands.size() || terminal_choice) stop("commands-remaining");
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
            if (probe.id.compare(0, 5, "line:") == 0 && !line_coverage) {
                line_coverage = fopen("logical-lines.log", "wb");
                if (!line_coverage) abort();
            }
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
