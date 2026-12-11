/* Same-phase guard and optional bridge to existing emulator component serializers.
 * The bridge accepts only a quiescent foreground boundary and a pinned observer.
 * No donor decisions or expected game outputs execute here.
 */
static std::string CheckpointExternal() {
#ifdef SIMANT_LOGICAL_V2
    // Full projections are controls only. V1 continuation lacks the scenario
    // cursor, wait sites and pass state of the game clock.
    return "logical-v2-no-restore";
#else
    std::ostringstream out;
    out << std::setprecision(17) << "ideal-phase-1 "
        << ideal_ns << ' ' << ideal_target_ns << ' ' << ideal_quantum_ns << ' '
        << (double)PIC_FullIndex() << ' ' << PIT0_GetAssignedCounter() << ' '
        << ideal_video_written << ' ' << ideal_video_write_ns << ' '
        << ideal_busy << ' ' << ideal_async_busy << ' ' << ideal_yield << ' '
        << ideal_scopes.size() << ' ' << ideal_internal_scopes.size() << ' '
        << compact_timers.size() << ' ' << compact_holding << ' ' << compact_dispatch << ' '
        << compact_repeat_pending << ' ';
    if (compact_repeat_pending)
        out << compact_repeat_key << ' ' << compact_repeat_due << ' ' << std::quoted(compact_repeat_name) << ' ';
    out << "due " << semantic_due.size() << ' ';
    for (const auto &entry : semantic_due) out << entry.first << ' ' << entry.second << ' ';
    out << "delivery " << compact_due.size() << ' ';
    for (auto index : compact_due) out << index << ' ';
    out << "admitted " << semantic_commands.size() << ' ';
    for (const auto &command : semantic_commands) out << command.admitted << ' ';
    out << "occurrences " << semantic_occurrences.size() << ' ';
    for (const auto &entry : semantic_occurrences)
        out << entry.first.first << ' ' << entry.first.second << ' ' << entry.second << ' ';
    out << "windows " << semantic_previous_windows.size() << ' ';
    for (int window : semantic_previous_windows) out << window << ' ';
    out << "pause " << semantic_previous_pause << " load " << semantic_load_return;
    return out.str();
#endif
}

extern std::string CheckpointDevicePic(const std::string *);
extern std::string CheckpointDeviceTimer(const std::string *);
extern std::string CheckpointDeviceKeyboard(const std::string *);
extern std::string CheckpointDeviceMouse(const std::string *);
extern std::string CheckpointDeviceVga(const std::string *);
static std::string (*const checkpoint_components[])(const std::string *) = {
    CheckpointDevicePic, CheckpointDeviceTimer, CheckpointDeviceKeyboard, CheckpointDeviceMouse, CheckpointDeviceVga
};
static std::string CheckpointDevices() {
    std::ostringstream stream(std::ios::out|std::ios::binary);
    stream.write("SCD2",4);
    for (auto component : checkpoint_components) {
        const auto bytes = component(nullptr);
        uint32_t length=(uint32_t)bytes.size();
        stream.write((const char*)&length,4);stream.write(bytes.data(),length);
    }
    return stream.str();
}
static void CheckpointRestoreExternal(const std::string &guard, const std::string &devices) {
    // Only the foreground boundary is supported. Active ISR, modal or clock
    // continuations require their stacks and are deliberately rejected.
    if (ideal_busy || ideal_async_busy || !ideal_scopes.empty() || !ideal_internal_scopes.empty() ||
        !compact_timers.empty() || compact_holding || compact_dispatch) abort();
    std::istringstream input(guard);
    std::string tag;
    uint64_t ns,target,quantum,write_ns;
    double pic_ms;
    unsigned counter,video,busy,async,yield,scopes,internal,timers,holding,dispatch,repeat;
    input >> tag >> ns >> target >> quantum >> pic_ms >> counter >> video >> write_ns
          >> busy >> async >> yield >> scopes >> internal >> timers >> holding >> dispatch >> repeat;
    if (tag!="ideal-phase-1" || !input || quantum!=ideal_quantum_ns || busy || async || yield ||
        scopes || internal || timers || holding || dispatch || ns!=target) abort();
    compact_repeat_pending=repeat!=0;
    if (repeat) input >> compact_repeat_key >> compact_repeat_due >> std::quoted(compact_repeat_name);
    size_t count;
    input >> tag >> count;if(tag!="due" || count>acceptance_events.size()) abort();
    semantic_due.clear();
    for(size_t i=0;i<count;++i) {
        uint64_t due;Bitu index;input >> due >> index;
        if(index>=acceptance_events.size()) abort();semantic_due.emplace(due,index);
    }
    input >> tag >> count;if(tag!="delivery" || count>acceptance_events.size()) abort();
    compact_due.clear();
    for(size_t i=0;i<count;++i) {
        Bitu index;input >> index;if(index>=acceptance_events.size()) abort();compact_due.push_back(index);
    }
    input >> tag >> count;if(tag!="admitted" || count!=semantic_commands.size()) abort();
    for(auto &command:semantic_commands) {unsigned admitted;input >> admitted;command.admitted=admitted!=0;}
    input >> tag >> count;if(tag!="occurrences" || count>1000000) abort();
    semantic_occurrences.clear();
    for(size_t i=0;i<count;++i) {
        std::string kind;int value;unsigned occurrence;input >> kind >> value >> occurrence;
        semantic_occurrences[{kind,value}]=occurrence;
    }
    input >> tag >> count;if(tag!="windows" || count>32) abort();
    semantic_previous_windows.clear();
    for(size_t i=0;i<count;++i) {int window;input >> window;semantic_previous_windows.push_back(window);}
    input >> tag >> semantic_previous_pause;if(tag!="pause") abort();
    input >> tag >> semantic_load_return;if(tag!="load" || semantic_load_return || !input) abort();
    input >> std::ws;if(!input.eof()) abort();
    std::istringstream binary(devices,std::ios::in|std::ios::binary);
    char magic[4];binary.read(magic,4);if(memcmp(magic,"SCD2",4)) abort();
    for(auto component:checkpoint_components) {
        uint32_t length;binary.read((char*)&length,4);if(!length || length>16777216) abort();
        std::string bytes(length,'\0');binary.read(&bytes[0],length);if(!binary) abort();component(&bytes);
    }
    if(binary.peek()!=std::char_traits<char>::eof()) abort();
    ideal_ns=ns;ideal_target_ns=target;ideal_video_written=video!=0;ideal_video_write_ns=write_ns;
    ideal_stall=0;
    // Do not advance to the donor's time: install its existing phase. Advancing
    // the recipient would deliver extra IRQs and external inputs.
    if(PIT0_GetAssignedCounter()!=counter || (double)PIC_FullIndex()!=pic_ms) abort();
}
