"""Bounded original-only audio probes. Clock, resource and UI boundaries are injected."""
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from oracle.conditional import tools
import audio
import formats
import inventory

b = tools()
addr, words = b.symbol_address, b.words
DG = b.match.DGROUP_SEG * 16


def expect(got, wanted, label):
    if got != wanted:
        raise ValueError(f"{label}: {got!r} != {wanted!r}")


@lru_cache(None)
def function(name):
    return b.functions.get(name)


class Original(b.Machine):
    def _on_interrupt(self, cpu, number, userdata):
        if number == 0x1a and "tandy" in self.state:
            expect(cpu.reg_read(b.REGS["ax"]), 0x8100, "Tandy BIOS query")
            cpu.reg_write(b.REGS["ax"], self.state["tandy"])
            return
        super()._on_interrupt(cpu, number, userdata)

    def _on_block(self, cpu, address, size, userdata):
        # LoadGame (S09) and SetMenuEntries (S11) share an entry address.
        # Only intercept calls to other overlays through their RTLink vectors.
        if address in self.callback_addresses and address not in self.pair.vectors:
            target, _ = self.callback_addresses[address]
            unit = b.symbol(target).get("unit")
            if unit and unit != "root" and unit not in self.loaded_units:
                del self.callback_addresses[address]
        super()._on_block(cpu, address, size, userdata)


def machine(name):
    return Original(SimpleNamespace(function=function(name), vectors={
        b.exe.MANAGER_SEG * 16 + v.offset: v for v in b.exe.load().vectors
    }))


def stub(n=0, value=None, **kwargs):
    return b.Callback(n, lambda vm, args: value, **kwargs)


def run(name, args=(), setup=None, callbacks=None, writes=(), **kw):
    vm = machine(name)
    data = [(addr(k), v if isinstance(v, bytes) else words(v)) for k, v in (setup or {}).items()]
    result = vm.run(b.Case(name, args=list(args), writes=data + list(writes),
                           callbacks=callbacks or {}, observe_at_calls=False, **kw))
    return vm, result["return"], [(row["name"], *row["args"]) for row in result["raw_trace"]]


def crossings(sites):
    """MSC shares call instructions between branches, so compare edges, not counts."""
    inv = inventory.Inventory().run()

    def key(name):
        return b.symbol(name)["unit"], addr(name)

    targets = {key(n): n for n in audio.INTERFACE}
    actual = {(inv.insn_owner.get((unit, site)), targets[(u, t)])
              for unit, site, u, t, _ in inv.call_sites if (u, t) in targets}
    expected = {(key(row["function"]), row["api"]) for row in sites}
    expect(actual ^ expected, set(), "original interface edge difference")
    print(f"{len(actual)} distinct DOS caller/API pairs")


def gates():
    _, result, trace = run("snd_probe_preferred_device", callbacks=dict(
        snd_probe_mpu_reset=stub(0, 0), snd_find_blaster_dsp_base=stub(0, 1)))
    expect((result, trace), (6, [("snd_probe_mpu_reset",), ("snd_find_blaster_dsp_base",)]), "auto skips LPT")
    for mode in (0, -1, 6):
        callbacks = dict(snd_probe_preferred_device=stub(0, 4),
                         snd_initialize_device_channels=stub(2), WinPrintf=stub(0))
        vm, _, calls = run("snd_init_driver_once", setup={"snd_requested_driver_mode": mode},
                           callbacks=callbacks)
        expect(vm.word(addr("snd_interface_initialized")), int(bool(mode)), "latch")
        expected = [("snd_probe_preferred_device",)] if mode == -1 else []
        if mode:
            expected += [("snd_initialize_device_channels", 4 if mode == -1 else mode, 0),
                         ("WinPrintf",), ("WinPrintf",)]
        expect(calls, expected, "initialization")
    for latch in (0, 1):
        for music in (0, 1):
            for fx in (0, 1):
                setup = dict(snd_interface_initialized=latch, OptionStates=words(0, music, fx))
                for name, args, effect, enabled in (
                    ("myBeginSound", (55, 0x8265, -5), 55, fx),
                    ("myBeginSoundReverse", (32, 0, 126), 32, fx),
                    ("snd_start_effect_one_if_music", (), 1, music),
                ):
                    _, _, trace = run(name, args, setup, dict(snd_start_configured_effect=stub(1)))
                    expect(trace, [("snd_start_configured_effect", effect)] if latch and enabled else [], name)
                handles = dict(edit_life_alt_tiles_handle=words(1, 2), edit_life_tiles_handle=words(3, 4))
                vm, _, trace = run("myBeginSong", (10001, 126), setup | handles,
                                   dict(db_ReleaseHandle=stub(2), snd_load_and_start_song=stub(1)))
                expect(trace, [("db_ReleaseHandle", 1, 2), ("db_ReleaseHandle", 3, 4),
                               ("snd_load_and_start_song", 10001)] if latch and music else [], "cache release")
                for name, value in handles.items():
                    expect(vm.read(addr(name), 4), bytes(4) if latch and music else value, name)
            for state in (0, 1, 2):
                vm, done, trace = run("mySongIsDone", setup=setup | dict(
                    midi_playback_state=state, snd_driver_capabilities=6),
                    callbacks=dict(snd_release_song_resources=stub(), snd_stop_assigned_voices=stub(),
                                   snd_drain_sample_release_queue=stub()))
                active = latch and music
                expect(done, int(not active or state != 1), "song done")
                expect(vm.word(addr("midi_playback_state")), 0 if active and state == 2 else state,
                       "pending completion")
                expect(trace, ([("snd_release_song_resources",), ("snd_stop_assigned_voices",)]
                               if state == 2 and active else []) +
                       ([("snd_drain_sample_release_queue",)] if active else []), "service")
    # A reported failure still discards the old song and assigned effects.
    vm, _, calls = run("snd_load_and_start_song", [10001], dict(midi_playback_state=1),
                       dict(snd_release_song_resources=stub(), snd_stop_assigned_voices=stub(),
                            snd_load_song_resources=stub(3, -1), WinPrintf=stub()))
    expect([a[0] for a in calls], ["snd_release_song_resources", "snd_stop_assigned_voices",
                                   "snd_load_song_resources", "WinPrintf"], "failed replacement")
    expect(vm.word(addr("midi_playback_state")), 0, "failure leaves stopped")
    for music in (0, 1):
        for elapsed in (7199, 7200):
            times = iter((elapsed, elapsed + 3))
            vm, _, calls = run("TryAntTheme", setup=dict(LastThemeSong=2, LastThemeTime=words(0, 0),
                               snd_interface_initialized=1, OptionStates=words(0, music, 0)),
                               callbacks=dict(TickCount=b.Callback(0, lambda vm, a: (next(times), 0)),
                                              edit_release_life_tiles=stub(), snd_load_and_start_song=stub(1)))
            admitted = elapsed == 7200
            expect(vm.word(addr("LastThemeSong")), 0 if admitted else 2, "theme wrap")
            expect(vm.read(addr("LastThemeTime"), 4), words(7203 if admitted else 0, 0), "theme clock")
            expect(("snd_load_and_start_song", 10003) in calls, bool(admitted and music), "theme request")

    for name in ("mySoundIsDone", "snd_cheat_request_noop", "snd_yellow_ant_hook_noop",
                 "snd_antlion_effect_noop"):
        vm, value, _ = run(name, setup=dict(snd_interface_initialized=1, midi_playback_state=1))
        expect(vm.written, set(), name)
        if name == "mySoundIsDone":
            expect(value, 1, name)


def voices():
    for row in audio.compiled()["effects"]:
        _, _, trace = run("snd_start_configured_effect", [row["id"]],
                          callbacks=dict(snd_start_instrument_note=stub(4)))
        expect(trace, [("snd_start_instrument_note", row["priority"], row["instrument"],
                        row["note"], row["volume"])], f"effect {row['id']}")
    for priority, first, second, winner in (
        (0, (0, 15), (0, 15), -1), (2, (3, 5), (3, 10), -1), (3, (3, 5), (3, 10), 1),
        (3, (3, 5), (3, 5), 0), (7, (7, 255), (5, 0), 1),
    ):
        def slot(pair):
            p, age = pair
            return bytes((2, 0, p, 1, 60, age))
        vm, result, _ = run("snd_choose_voice_by_priority", [2, priority],
                            dict(snd_voice_slots=slot(first) + slot(second) + bytes(6)))
        expect(result, winner, "voice replacement")
        expect(vm.read(addr("snd_voice_slots") + 5, 1)[0], (first[1] + bool(priority)) % 256, "age")
    for state in (0, 1, 2):
        slots = bytes([2, 0, 3, 1, 60, 2, 2, 1, 7, 1, 60, 3, 0])
        vm, _, trace = run("StopSong", setup=dict(midi_playback_state=state, snd_voice_slots=slots,
                            snd_instrument_descriptors=bytes(6) + words(2)),
                            callbacks=dict(snd_release_song_resources=stub(), snd_opl_clear_voice_pitch=stub(3)))
        expect(trace, [("snd_release_song_resources",), ("snd_opl_clear_voice_pitch", 60, 0, 1),
                       ("snd_opl_clear_voice_pitch", 60, 1, 1)] if state else [], "shared voices")
        expect(vm.word(addr("midi_playback_state")), 0, "stop state")


def sequencer():
    """Execute the loader and every due-event burst against all shipped SONGs.

    Present ordinary conventional memory handles. Instrument dispatch is the
    observation boundary. Count sequencer decrements, without assuming wall time.
    """
    records = {(r.kind, r.id): r.payload for r in audio.records()}
    channels = audio.compiled()["channels"]
    due = function("snd_song_process_due_events")
    for song in audio.songs():
        number, midi = song["id"], song["midi"]
        stream = records[20, midi]
        vm = machine("snd_load_and_start_song")
        offsets = set()

        def watch(cpu, access, pc, size, value, unused):
            offsets.update(range(pc - 0x90000, pc - 0x90000 + size))

        vm.cpu.hook_add(b.uc.UC_HOOK_MEM_READ, watch, None, 0x90000, 0x90011)
        # No sample banks installed. Test the fixed channel maps before the voice layer.
        callbacks = dict(res_load_firm_object=b.Callback(2, lambda vm, a: (0xE000,
                         0x9000 if a[1] == 18 else 0x8100)), mem_Lock=stub(2, (0, 0x9000)),
                         mem_Unlock=stub(2), db_ReleaseHandle=stub(2), db_UnhookObject=stub(2),
                         mem_set_alloc_type=stub(3), mem_handle_above_ems_boundary=stub(2, 0),
                         mem_Size=stub(2, (len(stream), 0)), WinPrintf=stub(0))
        result = vm.run(b.Case(str(number), args=[number], callbacks=callbacks, writes=[
            (0x90000, records[18, number]), (0x81000, stream), (0x8F000, words(0, 0x8100)),
            (addr("snd_instrument_descriptors"), bytes(56 * 6))]))
        expect([e["args"] for e in result["raw_trace"] if e["name"] == "res_load_firm_object"],
               [[number, 18], [midi, 20]], "resource requests")
        expect(offsets, {0, 1, 6, 7}, "metadata byte reads")
        expect(vm.word(addr("midi_note_transpose")), song["transpose"] & 65535, "transpose")
        expect(vm.word(addr("midi_playback_state")), 1, "song active")
        expect(vm.word(addr("midi_service_countdown")), 5, "initial countdown")
        for table, field in (("midi_channel_priorities", "priority"), ("midi_channel_instruments", "instrument")):
            expect(vm.read(addr(table), 28), words(*(c[field] for c in channels)), table)

        # Compare grouped note calls and exact waits including the final burst.
        bursts = [(5, [])]
        for delay, event in audio.schedule(stream):
            if delay:
                bursts.append((delay, []))
            status = event["status"]
            if not 0x80 <= status <= 0x9f or status & 15 >= 14:
                continue
            c = channels[status & 15]
            note, velocity = event["data"]
            note += song["transpose"]
            velocity = 127 * velocity >> 7 if status >= 0x90 else 0
            if velocity:
                bursts[-1][1].append(("snd_start_instrument_note", c["priority"], c["instrument"], note, velocity))
            else:
                bursts[-1][1].append(("snd_stop_instrument_note", c["instrument"], note))
        delay = 5
        for i, (wanted, notes) in enumerate(bursts):
            expect(delay, wanted, f"{number} delay {i}")
            case = b.Case(f"song {number} burst {i}", return_kind="u16", callbacks={
                "snd_start_instrument_note": stub(4), "snd_stop_instrument_note": stub(2)})
            result = vm.run(case, original_entry=due, preserve=True)
            expect([(r["name"], *r["args"]) for r in result["raw_trace"]], notes, f"{number} notes {i}")
            delay = result["return"]
            expect(vm.word(addr("midi_playback_state")), 2 if i == len(bursts) - 1 else 1, "song end")
        expect(delay, 1, "end return")
        expect(sum(delta for delta, _ in bursts), song["completion_countdowns"], "duration")


def samples():
    data = audio.compiled()
    bank = "snd_lpt_instruments"
    instruments = machine("snd_start_sample_note").read(addr(bank), 336)
    length = {r.id: len(formats.delta_samples(r.payload)) for r in audio.records() if r.kind == 5}
    # Exercise all twelve step entries at the sample's base octave.
    sample = data["samples"][data["banks"][bank][0]["descriptor"]]
    for key, step in enumerate(data["sample_pitch"]["steps"]):
        note = 12 * sample["octave"] + key - sample["tune"]
        _, _, calls = run("snd_start_sample_note", [0, note, 126, 0],
                          dict(snd_instrument_descriptors=instruments),
                          dict(snd_start_sample_voice=stub(5)))
        expect(calls[0][3], step, f"semitone {key}")
    for row in data["effects"]:
        i = row["instrument"]
        sample = data["samples"][data["banks"][bank][i]["descriptor"]]
        pcm = sample["pcm"]
        octave, key = divmod(row["note"] + sample["tune"], 12)
        shift = octave - sample["octave"]
        step = data["sample_pitch"]["steps"][key]
        step = step << shift if shift >= 0 else step >> -shift
        vm, _, calls = run("snd_start_sample_note", [i, row["note"], 126, 0],
                           dict(snd_instrument_descriptors=instruments),
                           dict(res_load_firm_object=stub(2, (0x100, 0x8100)), mem_Size=stub(2, (length[pcm], 0)),
                                snd_start_sample_timer=stub()))
        expect(calls, [("res_load_firm_object", pcm, 5), ("mem_Size", 0x100, 0x8100),
                       ("snd_start_sample_timer",)], "effect sample")
        expect(vm.read(addr("snd_sample_channel_records") + 6, 6),
               words(length[pcm]-2, sample["loop"]+2, step), "end, loop, step")

    # The first expired sample jumps straight to clock service. Even a
    # later playing channel misses its advance on that interrupt.
    for entry in ("snd_timer_mix_two_channels", "snd_timer_mix_four_channels"):
        for pos in (96, 97):
            def channel(start):
                return words(start, 0, 0x8100, 98, 0, 384, 0, 128, 0, 0x8100)
            setup = dict(snd_sample_channel_records=channel(pos) + channel(0) + bytes(40))
            vm, _, _ = run(entry, [2], setup, writes=[
                (0x81000, words(0x100, 0x8100)), (0x81100, words(0, 0x8200)),
                (DG + 0x6B3E, words(2, 16)), (DG + 0x74A3, words(10))],
                io_reads={0x61: 0}, callee_pop=2)
            records = addr("snd_sample_channel_records")
            expect(vm.word(records), pos + 2, "step plus fraction")
            expect(vm.read(records + 2, 4), words(0, 0x8100 if pos == 96 else 0), "strict expiry")
            expect(vm.word(records + 20), 2 if pos == 96 else 0, "later channel advancement")
            expect(vm.word(DG + 0x74A3), 9, "chain after expiry")


def choices():
    for music in (0, 1):
        vm, _, calls = run("GstrR", setup=dict(HealthR=9, RpopT=50, BpopT=10, BlkQueens=1,
                           JustToBeMean=0, simulation_lfsr_state=1, snd_interface_initialized=1,
                           OptionStates=words(0, music, 0)), callbacks=dict(SRand1=b.Callback(1),
                           EditMessage=stub(), edit_release_life_tiles=stub(), snd_load_and_start_song=stub(1)))
        expect(calls[0], ("SRand1", 100), "attack duration")
        expect(("snd_load_and_start_song", 11018) in calls, bool(music), "attack song")
        expect(vm.word(addr("JustToBeMean")), 32, "aggression")
        expect(vm.word(addr("simulation_lfsr_state")), 2, "attack RNG")
    for fx in (0, 1):
        def drop(vm, args):
            expect(vm.word(addr("OptionStates") + 4), 0, "death drop muted")
            return 1
        callbacks = {name: stub() for name in ("SetSimCursor", "SetDefaultWindPrompt", "GotoMyAnt",
                     "DoEditAndMapUpdateDraw", "UpdateEverything", "ClearMyLife", "UnRecruit")}
        callbacks.update(DropMyObject=b.Callback(5, drop), snd_start_configured_effect=stub(1))
        vm, _, trace = run("YellowDeath", [3], dict(MeMode=0, MeType=0x18, OptionStates=words(0, 0, fx, 0),
                           ListIndexA=-1, ListIndexB=-1, ListIndexR=-1, CurGameType=1,
                           snd_interface_initialized=1), callbacks)
        expect(any(a[0] == "DropMyObject" for a in trace), True, "death drop")
        expect(vm.word(addr("OptionStates") + 4), fx, "death option restored")
        expect(("snd_start_configured_effect", 1) in trace, bool(fx), "death effect")



def timers():
    """Inject one IRQ at a time. Observe the chain boundary, never host I/O."""
    two = "snd_timer_mix_two_channels"
    four = "snd_timer_mix_four_channels"
    slow = "snd_slow_timer_interrupt"
    descriptor = words(0x100, 0x8100, 100, 0, 0x0500, 0, 1)
    vector = words(function(two)["off"], function(two)["seg"])
    vm, _, _ = run("snd_start_sample_voice", [0, 0x8100, 256, 1, 0],
                   writes=[(0x81000, descriptor), (DG + 0x74A3, words(190)),
                           (DG + 0x74A9, words(214)), (DG + 0x74BC, vector)])
    expect(vm.word(DG + 0x74A3), 1, "sample restart advances next chain")
    expect(vm.read(0x20, 4), vector, "fast IRQ vector")
    expect(vm.io, [("out", 67, 1, 54), ("out", 64, 1, 214), ("out", 64, 1, 0)], "PIT reset")
    # Use a registered callback address as old_int8. Both paths pop IP, CS and FLAGS.
    hook = "snd_yellow_ant_hook_noop"
    saved = words(function(hook)["off"], function(hook)["seg"])
    for entry, playing, stage, remaining, serviced, chained, after in (
        (two, True, 2, 1, False, True, 306),
        (two, False, 2, 190, False, False, 12),
        (four, False, 2, 190, False, False, 12),
        (four, True, 2, 1, False, True, 306),
        (two, False, 1, 1, True, True, 306),
        (slow, False, 2, 1, True, True, 19),
        (slow, False, 2, 2, True, False, 1),
    ):
        setup = dict(snd_timer_code_state=saved, midi_service_countdown=1,
                     snd_sample_channel_records=bytes(80))
        if playing:
            setup["snd_sample_channel_records"] = words(0, 0, 0x8100, 98, 0, 256, 0) + bytes(66)
        vm, _, calls = run(entry, [2], setup, {hook: stub(pop=2), "snd_song_process_due_events": stub(0, 7)},
                           [(0x81000, descriptor), (0x81100, words(0, 0x8200)),
                            (DG + 0x6B3E, words(stage, 16)), (DG + 0x74A3, words(remaining, 306, 19, 214, 3424))],
                           io_reads={0x61: 0}, callee_pop=2)
        expect(calls, ([("snd_song_process_due_events",)] if serviced else []) +
               ([(hook,)] if chained else []), entry)
        expect(vm.word(DG + 0x74A3), after, "chain interval")
        expect(vm.word(addr("midi_service_countdown")), 7 if serviced else 1, "sequencer interval")
        if entry != slow and not playing and stage != 1:
            expect(vm.word(0x20), function(slow)["off"], "idle switch")


def waits():
    """Execute real option, poll and RNG paths with deterministic clock samples."""
    for music, latch, state, frames in ((1, 0, 0, 0), (0, 0, 0, 32), (1, 1, 1, 64), (1, 1, 2, 0)):
        ticks = iter(range(0, 2048, 8))
        vm, _, calls = run("AnimYellowFight", (1, 20, 20, 2, 16, 2),
                           dict(OptionStates=words(0, music, 0), snd_interface_initialized=latch,
                                snd_driver_capabilities=6 if latch else 0, midi_playback_state=state,
                                simulation_lfsr_state=1),
                           dict(win_IsWinInFront=stub(0, 1), DoEditUpdateDraw=stub(), SetMyLife=stub(),
                                MoveMyLife=stub(), ClearMyLife=stub(), SetMap=stub(), SRand8=b.Callback(0),
                                snd_release_song_resources=stub(), snd_stop_assigned_voices=stub(),
                                MacTickCount=b.Callback(0, lambda vm, a: (next(ticks), 0))))
        for event in ("MoveMyLife", "SetMap", "SRand8"):
            expect(calls.count((event,)), frames, f"fight {event} music={music} mode active={latch}")

    for early, soft, event, delays in (
        ("timeout", [0, 1, 300], 0, [1, 45, 5, 5]),
        ("input", [0, 1], 1, [45, 5, 5]),
        ("complete", [0], 0, [45]),
    ):
        clock = iter(soft)
        mac = iter(range(0, 200, 12))

        def delay(vm, args):
            if args[0] == 5 and vm.state.setdefault("remaining", 2) == 1:
                vm.set_word(addr("midi_playback_state"), 2)
            if args[0] == 5:
                vm.state["remaining"] -= 1

        def start(vm, args):
            vm.set_word(addr("midi_playback_state"), 2 if early == "complete" else 1)

        callbacks = {name: stub() for name in (
            "SetMyLife", "ClearMyLife", "DoEditAndMapUpdateDraw", "SetLife", "DoEditUpdateDraw",
            "win_FlushEvents", "ResetYellowVars", "SetMyHealth", "MakeBlkQueen", "SetSimCursor",
            "YellowDialog", "snd_release_song_resources", "snd_stop_assigned_voices", "edit_release_life_tiles")}
        callbacks.update(myDelay=b.Callback(1, delay), win_Events=stub(0, event),
                         TickCount=b.Callback(0, lambda vm, a: (next(clock), 0)),
                         MacTickCount=b.Callback(0, lambda vm, a: (next(mac), 0)),
                         snd_load_and_start_song=b.Callback(1, start), snd_start_configured_effect=stub(1))
        vm, _, calls = run("YellowBirth", [2, 18, 20, 16, 1],
                           dict(MePlane=2, MeColor=0, OptionStates=words(0, 1, 1), snd_interface_initialized=1,
                                snd_driver_capabilities=6), callbacks, max_blocks=1500)
        expect([a[1] for a in calls if a[0] == "myDelay"], delays, early)
        expect([a[1] for a in calls if a[0].startswith("snd_") and len(a) > 1],
               [20000, 28, 49, 20001], "birth sequence")
        expect(vm.word(addr("OptionStates") + 4), 1, "birth restores effects")


def controls():
    for state in (0, 1):
        vm, _, calls = run("snd_shutdown_device_channels", setup=dict(midi_playback_state=state,
                           snd_driver_capabilities=6, snd_instrument_descriptors=bytes(336)),
                           callbacks=dict(snd_release_song_resources=stub(), snd_stop_assigned_voices=stub(),
                                          snd_shutdown_blaster_output=stub(), snd_restore_bios_timer=stub(1)))
        expect(calls.count(("snd_stop_assigned_voices",)), 2 + state, "shutdown silences effects")
        expect(calls[-2:], [("snd_shutdown_blaster_output",), ("snd_restore_bios_timer", 0)], "shutdown")
        expect(vm.word(addr("midi_playback_state")), 0, "shutdown stops song")
    for item in (0x32, 0x33, 0x41, 0x46):
        for on in (0, 1):
            vm, _, trace = run("ProcMenu", (0, 0x8100), dict(OptionStates=words(0, on, 1), GamePaused=0),
                               dict(SetMenuEntries=stub(), SetPause=stub(1), StopSong=stub()),
                               [(0x81000, bytes(12) + words(item))])
            expect(("StopSong",) in trace, item == 0x32, "menu stop")
            expect(vm.read(addr("OptionStates") + 2, 4), words(on ^ (item == 0x32), item != 0x33), "options")

    for music, fx in ((0, 1), (1, 0)):
        callbacks = {n: stub() for n in ("__fstrcpy", "DoPreLoadInits", "EditMessage", "_close",
                                         "SetMenuEntries", "PauseGame", "DoLoadInitializations", "StopSong")}
        callbacks.update(FileSelect=stub(0, 1), _open=stub(0, 5), _read=b.Callback(4, lambda vm, a: a[3]))
        _, ok, trace = run("LoadGame", setup=dict(gGameNeedsSaving=0, OptionStates=words(0, music, fx)),
                           callbacks=callbacks)
        expect(ok, 1, "successful load")
        expect(trace.count(("StopSong",)), 1 - music, "load checks music alone")

    for choice, effect in ((6, 32), (7, None), (11, 2), (13, None), (14, 2)):
        seed = next(i for i in range(1000) if ((214013*i + 2531011) >> 16 & 32767) % 15 == choice)
        vm, _, calls = run("MysteryButton", setup=dict(Invincible=0, snd_interface_initialized=1,
                           OptionStates=words(0, 0, 1)), writes=[(DG + 0x7BBE, words(seed, 0))],
                           callbacks=dict(SubtractFood=stub(), PictStrnDialog=stub(),
                                          snd_start_configured_effect=stub(1), RRand=b.Callback(1)))
        expect(int.from_bytes(vm.read(DG + 0x7BBE, 4), "little"), 214013*seed + 2531011, "mystery RNG")
        expect(calls[0], ("RRand", 15), "mystery range")
        expect([a[1] for a in calls if a[0] == "snd_start_configured_effect"],
               [] if effect is None else [effect], "mystery effect")


def banks():
    compiled = audio.compiled()
    vm = machine("snd_init_ps1_channels")
    kinds = "SND_NONE SND_DAC SND_FM SND_PSG3 SND_PSG4 SND_PSG5 SND_MIDI SND_MIDIDRUM".split()
    for bank, items in compiled["banks"].items():
        # Ninth, unreferenced table follows the register-chip bank in S27.
        base = addr(bank) if bank != "dac_psg_instrument_descriptors" else addr("snd_regchip_instruments") + 336
        for index, item in enumerate(items):
            entry = base + 6 * index
            if item is None:
                expect(vm.read(entry, 6), bytes(6), "implicit last descriptor")
                continue
            expect(vm.word(entry), kinds.index(item["kind"]), bank)
            if item["kind"] == "SND_DAC":
                p = vm.word(entry + 2) + vm.word(entry + 4) * 16
                s = compiled["samples"][item["descriptor"]]
                expect(vm.word(p + 29), item["pcm"], f"{bank} sample {index}")
                expect(vm.read(p + 6, 6), words(s["loop"]) + bytes([s["looped"], s["octave"]]) +
                       words(s["tune"]), "sample parameters")

    # Compare every original slot pool and bank copy with the mode registry.
    modes = json.loads(audio.MODEL.read_text())["modes"]
    for row in modes:
        mode = row["mode"]
        if mode == 0:
            continue
        voices = row["voices"]
        for bios in ((0, 0xc4) if mode == 2 else (0,)):
            callbacks = dict(snd_probe_tandy_sound=stub(0, 1), snd_probe_ps1_sound=stub(0, 1),
                             snd_probe_opl_timer=stub(0, int("FM" in voices)), snd_find_regchip_base=stub(0, 1),
                             snd_find_blaster_dsp_base=stub(0, int("FM" in voices)), snd_probe_mpu_reset=stub(0, 1),
                             snd_opl_reset_voices=stub(), snd_opl_probe_tone=stub(), snd_regchip_initialize=stub(),
                             snd_mpu_write_command=stub(), snd_mpu_write_data=stub(), db_set_recall_hook=stub(2),
                             snd_select_two_channel_timer=stub(2), snd_select_four_channel_timer=stub(2),
                             snd_start_sample_timer=stub())
            vm, selected, trace = run("snd_initialize_device_channels", (mode, 0),
                                      dict(snd_sb_io_base=0x220), callbacks, [(0x408, words(0x378))],
                                      io_reads={0x37a: 0}, state=dict(tandy=bios))
            expect(selected, mode, "selected mode")
            slots = vm.read(addr("snd_voice_slots"), 33 * 6)[::6]
            expect(Counter(kinds[k][4:] for k in slots if k), voices, f"mode {mode} pool")
            expect(slots.index(0), sum(voices.values()), "first vacant slot")
            data = vm.read(addr(row["bank"]), 336) if row["bank"] else bytes(336)
            expect(vm.read(addr("snd_instrument_descriptors"), 336), data, row["when"])
            timer = "snd_select_four_channel_timer" if mode == 7 else "snd_select_two_channel_timer"
            expect((timer, 214, 306) in trace, True, "timer selection")
            if mode == 3:
                vm.run(b.Case("PS/1 effect", args=[1]), preserve=True,
                       original_entry=function("snd_start_configured_effect"))
                expect(vm.read(addr("snd_voice_slots"), 30)[2::6], bytes(5), "unassigned priorities")


def panels():
    setup = dict(OptionStates=words(0, 0, 1, 1), gfx_screen_width_pixels=bytes([0x40, 1]))
    callbacks = {name: stub() for name in (
        "win_LockWin", "win_SetObjBitmap", "win_Open", "win_FlushEvents", "win_UnlockWin",
        "win_Close", "win_DrawBitMap", "DialogWaitInit")}
    callbacks.update(win_GetObjRect=stub(2, pop=4), win_IsWinOpen=stub(0, 1), win_Events=stub(0, 0),
                     myBeginSound=stub(3), myDelay=stub(1), kbd_poll_bios_key=stub(0, 0))
    ticks = iter([0, 0, 30, 30, 30, 60, 60, 60, 90, 90, 90, 300])
    _, _, trace = run("LionDialog", setup=setup, callbacks=callbacks | {
        "MacTickCount": b.Callback(0, lambda vm, a: (next(ticks), 0))})
    expect([a[1] for a in trace if a[0] == "myBeginSound"], [38, 37, 37], "lion frames")
    expect(trace.count(("win_DrawBitMap",)), 3, "lion timeout")

    _, _, trace = run("YellowDialog", [0x2396, -1], setup, callbacks)
    expect([a[1] for a in trace if a[0] in ("myBeginSound", "myDelay")], [42, 45, 45, 45], "eating")
    for entry in ("LionDialog", "YellowDialog"):
        _, _, trace = run(entry, [0x2396, -1], dict(OptionStates=words(0, 0, 1, 0)), callbacks)
        expect(trace, [], "events disabled")

    ticks = iter([0, 0] + [v for i in range(1, 5) for v in (8*i, 8*i)])
    polls = iter([0, 0, 0, 0, 1])
    _, _, trace = run("SpiderDialog", setup=setup, callbacks=callbacks | {
        "MacTickCount": b.Callback(0, lambda vm, a: (next(ticks), 0)),
        "DialogAbortOrCont": b.Callback(0, lambda vm, a: next(polls)), "PictStrnDialog": stub()})
    expect([a[1:] for a in trace if a[0] == "myBeginSound"], [(45, 0, 126)] * 2, "spider wrap")
    opened = iter([1, 0])
    _, _, trace = run("ShowIntro", setup=dict(startup_info_block_handle=bytes(4)), callbacks=callbacks | {
        "win_IsWinOpen": b.Callback(0, lambda vm, a: next(opened)), "DialogAbortOrCont": stub(0, 1),
        "myBeginSong": stub(2)})
    expect(trace[1], ("myBeginSong", 10001, 126), "intro")
    _, _, trace = run("myDelay", [5], callbacks=dict(TickCount=stub(0, (10, 0)),
                      WaitedEnough=stub(3, 0), win_Events=stub(0, 1), DialogAbortOrCont=stub(0, 1)))
    expect([a[0] for a in trace], ["TickCount", "WaitedEnough", "win_Events"], "interrupt delay")
    expect(trace[1][-1], 1, "floor ticks/3")
    _, _, trace = run("myDelay", [1], callbacks=dict(TickCount=stub(0, (10, 0)), win_Events=stub(0, 1)))
    expect(trace, [("TickCount",)] * 4, "zero delay expires before event service")
    held = iter([1, 0])
    vm, _, trace = run("DialogWaitInit", [40], callbacks=dict(StillDown=b.Callback(0, lambda vm, a: next(held)),
                       win_FlushEvents=stub(), TickCount=stub(0, (10, 0))))
    expect(trace, [("StillDown",), ("win_FlushEvents",), ("StillDown",), ("TickCount",)], "dialog origin")
    expect(vm.read(DG + 0x8BA8, 6), words(10, 0, 720), "dialog deadline")


def saves():
    vm = machine("LoadGame")
    expect(vm.read(addr("OptionStates"), 12), words(0, 1, 1, 1, 1, 0), "initial options")
    fields = {"LastThemeSong", "OptionStates", "DogBarkDelay", "SpidBurpCnt"}
    excluded = {"LastThemeTime": 4, "midi_playback_state": 2, "midi_last_event_ticks": 4,
                "snd_voice_slots": 33 * 6, "midi_service_countdown": 2}
    for i, _, size, count, field in formats.save_layout():
        row = addr("save_record_table") + 8*i
        start = vm.word(row + 4) + 16 * vm.word(row + 6)
        end = start + vm.word(row) * vm.word(row + 2)
        if field in fields:
            expect((start, end), (addr(field), addr(field) + size*count), field)
            fields.remove(field)
        for key, width in excluded.items():
            if start < addr(key) + width and addr(key) < end:
                raise ValueError(f"{key} intersects {field}")
    expect(fields, set(), "missing audio fields")


def verify(sites):
    crossings(sites)
    for check in (gates, voices, banks, sequencer, samples, timers, waits, choices, controls, panels, saves):
        check()
        print(f"Original {check.__name__} passed")
