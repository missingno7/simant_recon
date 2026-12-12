"""Executable declaration witnesses in the locked DOS image.

Callbacks isolate device/UI boundaries or unrelated substeps. No callback
implements the load, conversion, condition or store under test.
"""
from functools import partial
from struct import unpack
from types import SimpleNamespace

import behavior as b

addr = b.symbol_address
words = b.words
# TickCount reads CS:12. CRT rand reads/writes DGROUP:7bbe (29F4:29B2..29C8).
TICKS = b.symbol("TickCount")["seg"] * 16 + 0x12
CRT_RANDOM = b.match.DGROUP_SEG * 16 + 0x7bbe


def require(condition, detail):
    if not condition:
        raise ValueError(f"DOS declaration case failed: {detail}")


def run(name, writes, args=(), callbacks=None, result="void", watch=None, pop=0, *, executed):
    image = b.exe.load()
    machine = b.Machine(SimpleNamespace(function=b.functions.get(name),
        vectors={b.exe.MANAGER_SEG * 16 + v.offset: v for v in image.vectors}))
    fn = machine.pair.function
    base = fn["seg"] * 16
    entry = base + fn["off"]

    def hit(cpu, at, size, unused):
        executed.add((name, f"{at - base:04X}"))

    # Track only the entry function. Overlays can reuse the same addresses.
    machine.cpu.hook_add(b.uc.UC_HOOK_CODE, hit, begin=entry, end=entry + fn["size"] - 1)
    if watch is not None:
        address, events = watch

        def observe(cpu, access, at, size, value, unused):
            if machine.active:
                events.append((access, size, int.from_bytes(machine.read(at, size), "little")))
        machine.cpu.hook_add(b.uc.UC_HOOK_MEM_READ, observe, begin=address, end=address)
    data = [(addr(k) if isinstance(k, str) else k, words(v) if isinstance(v, int) else v)
            for k, v in writes.items()]
    output = machine.run(b.Case(name, args=list(args), writes=data, callee_pop=pop,
                                callbacks=callbacks or {}, return_kind=result))
    return machine, output


def saved(machine, index, name, size):
    """Read the exact span addressed by the original DOS SaveRec entry."""
    table = addr("save_record_table")
    unit, count, off, seg = unpack("<4H", machine.read(table + 8 * index, 8))
    require(off + 16 * seg == addr(name) and unit * count == size, (index, name))
    return machine.read(off + 16 * seg, unit * count)


def stubs(names):
    return {name: b.Callback(0, lambda m, a: 0) for name in names.split()}


def step(run, writes, watch=None):
    # Execute the caller, including the actual increment, wrap and latch logic.
    return run("DoAntSim", {"Cycle": 0, "IsGameOver": 0, **writes}, watch=watch,
               callbacks=stubs("FeedAnts DoSmells DoSimYard DoWater DoAntLions MoveSpider "
                               "DoPillar GetStrategy ClrModePop DoAntSimA DoAntSimB DoAntSimR "
                               "DoAntSimY TallyModePop DoAntMoveY Feedback"))


def cycle(run):
    for value, expected in [(255, 256), (256, 257), (4095, 4096), (4096, 0)]:
        reads = []
        m, _ = step(run, {"Cycle": value}, (addr("Cycle"), reads))
        require(m.word(addr("Cycle")) == expected and reads[0][1:] == (2, value), reads)
        reads.clear()
        _, out = run("DoAntSimY", {"MeMode": 0, "MePlane": 1, "MeType": 16,
                                     "MeHealth": 75, "Cycle": expected},
                     callbacks=stubs("SetMyLife SetMyHealth"), watch=(addr("Cycle"), reads))
        require(reads[0][1:] == (1, expected & 255), reads)
        require(any(c["name"] == "SetMyHealth" for c in out["raw_trace"]) ==
                (expected & 63 == 0), expected)


def ticks(run):
    # Constructed high words. Startup seeding and the later song check
    # use different projections of the same DX:AX return.
    states = set()
    for high in (0, 1, 0x8000, 0xffff):
        samples = {TICKS: words(101, high)}
        m, _ = run("SeedSRand", samples)
        require(m.word(addr("simulation_lfsr_state")) == (101 ^ 0x3751), high)
        m, _ = run("SeedRRand", samples)
        states.add((m.word(addr("simulation_lfsr_state")), m.read(CRT_RANDOM, 4)))
        _, out = run("MacTickCount", samples, result="u32")
        require(out["return"] == (3 * ((high << 16) + 101)) & 0xffffffff, high)
        m, out = run("TryAntTheme", {**samples, "LastThemeTime": bytes(4), "LastThemeSong": 0},
                     callbacks=stubs("myBeginSong"))
        require(bool(out["raw_trace"]) == (high == 1), high)
        require(m.read(addr("LastThemeTime"), 4) == (samples[TICKS] if high == 1 else bytes(4)), high)
    require(len(states) == 1, "seed retained high word")


def score_boundary(run):
    # Constructed sign boundary. This does not establish a 2^31-step playthrough.
    for time in (0x7fffffff, 0x80000000):
        m, _ = step(run, {"GameTime": (time - 1).to_bytes(4, "little")})
        raw = m.read(addr("GameTime"), 4)
        require(int.from_bytes(raw, "little") == time, raw)
        for game in (1, 2, 3):
            # Run through the actual DX:AX store, even in experiment mode
            # where the dialog suppresses the numeric score on screen.
            m, _ = run("ScoreDialog", {
                "GameTime": raw, "CurGameType": game, "MeHealth": 10, "HistCnt": 0,
                "TotalEggsLaidB": bytes(4), "BlackLost": 0, "RedLost": 0,
                "YMapPopB": bytes(192), "BColoniesStarted": 0, "RColoniesStarted": 0,
                "BColoniesKilled": 0}, callbacks=stubs(
                    "win_LockWin win_SetObjFormatStr win_FlushEvents win_Open font_SetFont "
                    "win_PrintfAtObj win_IsWinOpen win_Close win_UnlockWin _fstrcat"))
            # Default percentages are 100 for terms 2,3 (also 4,5 in Full
            # and Experimental). Negative i32 time selects the q=1 clamp.
            score = 10 + 100 * (19 + 23 + (29 + 31 if game != 1 else 0)) * 51
            if game == 2:
                score = (score // 81 if time >> 31 else score) * 5
            else:
                score = score * 29 // 10
                if time >> 31:
                    score //= 41
            actual = int.from_bytes(m.read(addr("OverallScore"), 4), "little")
            require(actual == (time + score) & 0xffffffff, (game, time, actual, score))


def surface(run):
    # Both x values have the same low six bits. A 64-column clamp or mask
    # either rejects or reads the empty tile instead of the red surface ant.
    m, _ = run("AddAntToAList", {"ListIndexA": 0, "LifeA": bytes(8192)},
               [81, 13, 0x90, 2, 0])
    life = m.read(addr("LifeA"), 8192)
    require(life[81 * 64 + 13] == 0x90 and life[17 * 64 + 13] == 0, "LifeA writer")
    state = {n: m.read(addr(n), 1) for n in ("AlistX", "AlistY", "AlistT")}
    for x, target in [(81, 0), (17, -2)]:
        m, _ = run("processSpider", {"CurGameTool": 0, "LifeA": life, "ListIndexA": 1,
                                     "Starg": 12, **state}, [x, 13, 1])
        require(m.word(addr("Starg")) == target & 65535, x)
        if x == 81:
            require(m.word(addr("StargLife")) == 144, "LifeA zero extension")


def yard(run):
    base = addr("YMapPopR")
    require(addr("red_yard_population_tail") == base + 32, "yard split")
    m, _ = run("GenerateTutorial", {"YMapPopR": bytes(192)},
               callbacks=stubs("RandYard AddBlackAnts AddRedAnts FullCount SetMapPlane"))
    board = saved(m, 28, "YMapPopR", 192)
    require(board[:32] == bytes(32) and board[11 * 16 + 11] == 160, "tutorial red population")
    for red, expected in [(board, -6), (board[:32] + bytes(160), 0)]:
        _, out = run("GetNearbyPatches", {"YMapPopB": bytes(192), "YMapPopR": red},
                     [11, 11], result="s16")
        require(out["return"] == expected, out["return"])
    # The transfer and bar-height consumers use all eight bits, including
    # the red colony at (11,11). Observe their actual call arguments.
    _, out = run("XferPatch", {"YMapPnt": words(11, 11), "CurYardPnt": words(11, 8),
                              "YMapPopR": board, "YMapPopB": bytes([1]) * 192,
                              "CurGameType": 2, "ColonyTotalBlack": 2},
                 callbacks={**stubs("DrawMap myBeginSong PictStrnDialog InvalQueenStorageDisp"),
                            "RandWorld": b.Callback(5, lambda m, a: 0)})
    require([c["args"][2:] for c in out["raw_trace"] if c["name"] == "RandWorld"]
            == [[160, 11, 11]], out["raw_trace"])
    bars = []

    def rectangle(m, args):
        p = args[0] + 16 * args[1]
        bars.append((m.word(p), m.word(p + 6) - m.word(p + 2)))
        return 0

    run("DrawColonyBars", {"gfx_screen_width_pixels": 640, "map_viewport_rect": bytes(8),
                           "YMapPopB": bytes(192), "YMapPopR": board}, [2],
        {**stubs("ConvColor"), "GRectFill": b.Callback(3, rectangle)})
    require(bars[-1] == (378, 40), bars)
    # Drive the actual fourth key of cheat 19 using the oracle's own table.
    code = m.read(addr("cheat_code_table") + 19 * 4, 4)
    m, _ = run("CheatKeys", {"cheat_key_prefix": code[:3], "cheat_key_count": 3,
                             "YMapPopR": board, "YMapPopB": bytes(192), "simulation_lfsr_state": 1},
               [~code[3] & 255], stubs("WinPrintf myBeginSound UpdateEverything"))
    require(m.word(addr("simulation_lfsr_state")) == 40932, "192 S(2) draws")
    require(m.read(base + 187, 1) == bytes([161]), "red cheat increment past +32")
    # The last red queen dies on the home patch. CountAnts indexes from
    # the tail symbol itself. Seed 3 picks tail row zero, whole-board row 2.
    m, _ = run("CountAnts", {
        "CastePopR": words(0, 0, 0, 0, 0, 1), "CastePopB": bytes(12), "CurGameType": 2,
        "JustXfered": 0, "ColonyTotalRed": 1, "CurYardPnt": words(11, 8),
        "ListIndexA": 0, "ListIndexB": 0, "ListIndexR": 0, "MeMode": 2,
        "simulation_lfsr_state": 3, "YMapPopR": bytes(192)},
        callbacks=stubs("myBeginSong PictStrnDialog"))
    require(saved(m, 28, "YMapPopR", 192) == bytes(32) + bytes([20]) + bytes(159), "tail write")


def seeds(run):
    # Model distinct in-range R results to reveal aliasing or a transposed stride.
    draws = iter(range(192))
    m, out = run("RandYard", {"YMapSeeds": bytes(384), "CurGameType": 2},
                 callbacks={**stubs("ClrArrays ClearHistory initControls InitSimYard"),
                            "RRand": b.Callback(1, lambda m, a: next(draws)),
                            "RandWorld": b.Callback(5, lambda m, a: 0)})
    require(m.read(addr("YMapSeeds"), 384) == words(*range(0x4000, 0x40c0)), "seed walk")
    require(out["raw_trace"][-1]["args"] == [0x4000 + 8 * 12 + 11, 0, 1, 11, 8], "seed lookup")


def lists(run):
    # Experimental game. Seed both streams from a constant software clock.
    seed, _ = run("SeedRRand", {TICKS: words(101, 0)})
    m, _ = run("RandYard", {"TERRAINset": 0, "CurGameType": 3, CRT_RANDOM: seed.read(CRT_RANDOM, 4),
                            "simulation_lfsr_state": seed.word(addr("simulation_lfsr_state"))},
               callbacks=stubs("initControls InvalEuMap"))
    # Ctrl+Shift on the red half of the map button, 32 batches while paused.
    for _ in range(32):
        m.run(b.Case("AddSomeAnts", args=[0], callbacks=stubs("Feedback")),
              preserve=True, original_entry=b.symbol("AddSomeAnts"))
    require(m.word(addr("ListIndexA")) == 1000, "surface capacity")

    # Run the experimental tool overlay separately, carrying the affected
    # nest data and S back into the same world before stepping it.
    sizes = {"simulation_lfsr_state": 2, "ListIndexB": 2, "MapB": 4096,
             "LifeB": 4096, "HoleMapB": 64, "ExitMapB": 4096,
             **{"Blist" + c: 501 for c in "XYTMS"}}
    nest = {name: m.read(addr(name), n) for name, n in sizes.items()}
    require(nest["MapB"][32 * 64 + 1] < 28, "open black nest entrance")
    edited, _ = run("ExpAddAnt", {**nest, "MapPlane": 2}, [32, 1], stubs("myBeginSound"))
    for name, size in sizes.items():
        m.write(addr(name), edited.read(addr(name), size))
    m.run(b.Case("DoAntSim", callbacks=stubs("Feedback"), max_instructions=3000000,
                 max_blocks=500000), preserve=True, original_entry=b.symbol("DoAntSim"))
    require(m.word(addr("ListIndexA")) == 1000, "capacity after worker exit")
    fields = ["Alist" + c for c in "XYMTS"]
    arrays = {name: m.read(addr(name), 1001) for name in fields}
    require([arrays[n][-1] for n in fields] == [25, 31, 2, 0x13, 120], "ExitHole extra slot")
    prefix = {name: saved(m, i, name, 1000) for i, name in enumerate(fields, 5)}
    # Sentinels for the separate 500-byte nest clears are constructed.
    arrays.update({side + "list" + field: bytes([123]) * 501 for side in "BR" for field in "TMS"})
    cleared, _ = run("ClrArrays", arrays)
    for name, old in arrays.items():
        if name[-1] in "TMS":
            require(cleared.read(addr(name), len(old)) == bytes(len(old) - 1) + old[-1:], name)

    # Project the same SaveRec prefixes onto two different process histories.
    fresh, _ = run("DoPreLoadInits", {"CurGameType": 3},
                   callbacks=stubs("initControls InvalEuMap"))
    for name in fields:
        require(seed.read(addr(name) + 1000, 1) == bytes(1), "initial image " + name)
        require(fresh.read(addr(name) + 1000, 1) == bytes(1), "fresh preload " + name)
    reset, _ = run("DoPreLoadInits", {"CurGameType": 3, **arrays},
                   callbacks=stubs("initControls InvalEuMap"))
    restore = {n: prefix[n] + reset.read(addr(n) + 1000, 1) for n in fields}
    require(all(restore[n] == arrays[n] for n in fields), "preload retained extra surface slot")
    for process, expected in [(reset, 0x13), (fresh, 0)]:
        restore = {n: prefix[n] + process.read(addr(n) + 1000, 1) for n in fields}
        back, _ = run("DoLoadInitializations", {
            "MeMode": 2, "ListIndexA": 1000, "ListIndexB": 0, "ListIndexR": 0, **restore},
            callbacks=stubs("OverlayTileSet FullCount SetDefaultWindows CenterEdit SetDefaultWindPrompt"))
        require(back.read(addr("LifeA") + 25 * 64 + 31, 1) == bytes([expected]), "inclusive rebuild")


def levels(run):
    m, _ = run("initControls", {}, callbacks={
        **stubs("gr_BitMapSize win_ModeControlChanged win_CasteControlChanged"),
        "win_GetObjRect": b.Callback(2, lambda m, a: 0, register_args=("ax",), pop=4)})
    weights = m.read(addr("modeLevels"), 6)
    require(weights == words(0x9999, 0x3333, 0x3333), weights)
    require(m.read(addr("casteLevels"), 6) == words(0, 0x9999, 0x6666), "caste weights")
    require(m.read(addr("IdealCaste"), 8) == words(60, 40, 0, 0), "unsigned percentages")
    m, _ = run("SetModeProd", {"modeLevels": weights, "ModePopB": words(0, 10, 0)})
    require(m.word(addr("ModeMe")) == 2, "unsigned product")
    m, _ = run("GiveLesson", {"modeLevels": weights}, [41], stubs("PictStrnDialog"))
    require(m.word(addr("LessonTemp")) == 0xcccc, "lesson sum")
    for marker in (0xcccc, 0xcccd):
        _, out = run("LessonDone", {"LessonTemp": marker, "modeLevels": weights}, [41], result="s16")
        require(out["return"] == int(marker != 0xcccc), marker)


def options(run):
    base = addr("OptionStates")
    for offset, symbol in [(2, "MusicAndEffectsOptions"), (6, "PictureDialogsEnabled"),
                           (8, "AdviceFeedbackEnabled"), (10, "SillySoundsOptionStorage")]:
        require(addr(symbol) == base + offset, symbol)
    # ProcMenu toggles one of six words. Its code argument is at Event+12.
    for slot in range(6):
        before = words(0, 1, 1, 1, 1, 0)
        after = bytearray(before)
        after[2 * slot] ^= 1
        m, _ = run("ProcMenu", {"OptionStates": before, 0x81000: bytes(12) + words(0x31 + slot, 0)},
                   [0, 0x8100], stubs("SetMenuEntries StopSong"))
        require(saved(m, 100, "OptionStates", 12) == after, slot)
        for state in (before, bytes(after)):
            enabled = bool(state[2 * slot])
            if slot in (0, 5):
                # Player-controlled spider on its last feeding tick. One
                # conditional coin and no terrain deposit or scan draws.
                m, out = run("MoveSpider", {
                    "OptionStates": state, "MeMode": 1, "SMode": 3, "SpidOn": 1,
                    "Starg": -2, "EatCnt": 0, "SpidBurpCnt": 1, "Scycle2": 0,
                    "SpidX": 512, "SpidY": 512, "SpidDir": 0, "TERRAINset": 1,
                    "simulation_lfsr_state": 1}, callbacks=stubs("GotoMyAnt DeadAntHere myBeginSound"))
                trace = [r["name"] for r in out["raw_trace"]]
                require(("GotoMyAnt" in trace) == bool(state[0]), trace)
                require(("myBeginSound" in trace) == bool(state[10]), trace)
                require(m.word(addr("simulation_lfsr_state")) == 1 + state[10], "spider coin")
            if slot in (1, 2):
                call = "myBeginSong" if slot == 1 else "myBeginSound"
                target = "snd_load_and_start_song" if slot == 1 else "snd_start_configured_effect"
                _, out = run(call, {"OptionStates": state, "snd_interface_initialized": 1},
                             [3, 0, 126], stubs("edit_release_life_tiles " + target))
                require(any(r["name"] == target for r in out["raw_trace"]) == enabled, call)
                if slot == 1:
                    ticks = iter(range(0, 2000, 10))
                    _, out = run("AnimYellowFight", {"OptionStates": state}, [1, 32, 32, 0, 16, 1], {
                        **stubs("SetMyLife DoEditUpdateDraw snd_yellow_ant_hook_noop mySongIsDone "
                                "MoveMyLife ClearMyLife"),
                        "win_IsWinInFront": b.Callback(0, lambda m, a: 1),
                        "MacTickCount": b.Callback(0, lambda m, a: (next(ticks), 0))})
                    trace = [r["name"] for r in out["raw_trace"]]
                    require(trace.count("MoveMyLife") == (64 if enabled else 32), "fight length")
                    require(trace.count("mySongIsDone") == (64 if enabled else 0), "fight song")
            elif slot == 3:
                _, out = run("PictStrnDialog", {"OptionStates": state}, [0, 1, 0],
                             {**stubs("WinPrintf PictureDialog"),
                              "LoadStringAnt": b.Callback(1, lambda m, a: (0, 0))})
                require(any(r["name"] == "PictureDialog" for r in out["raw_trace"]) == enabled, slot)
                done = b.Callback(0, lambda m, a: 1)
                _, out = run("LionDialog", {"OptionStates": state}, callbacks={
                    **stubs("win_LockWin win_SetObjBitmap win_Open myBeginSound MacTickCount "
                            "win_FlushEvents win_UnlockWin win_Close"),
                    "win_Events": done, "mySoundIsDone": done,
                    "win_GetObjRect": b.Callback(2, lambda m, a: 0, register_args=("ax",), pop=4)})
                require(any(r["name"] == "win_Open" for r in out["raw_trace"]) == enabled, slot)
            elif slot == 4:
                m, _ = run("EditMessage", {"OptionStates": state, "editMessage": bytes(4)},
                           [0, 0x8100, 65535, 65535, 0])
                require(m.read(addr("editMessage"), 4) == (words(0, 0x8100) if enabled else bytes(4)), slot)
                _, out = run("Feedback", {"OptionStates": state, "CurGameType": 1,
                                          "MeMode": 0, "MeHealth": 9}, callbacks=stubs("EditMessage"))
                require(any(r["name"] == "EditMessage" for r in out["raw_trace"]) == enabled, slot)
            elif slot == 5:
                m, _ = step(run, {"OptionStates": state, "FightBalloonCnt": 3})
                require(m.word(addr("FightBalloonCnt")) == (0 if enabled else 3), slot)
                _, out = run("SimEggB", {"OptionStates": state, "Cycle": 1, "Tindex": 0,
                                         "BlistT": bytes([1])}, [32, 32], stubs("EggBalloons"))
                require(any(r["name"] == "EggBalloons" for r in out["raw_trace"]) == enabled, slot)


def swarm(run):
    # One active point of each colour, four real S(3) draws. Multiples
    # of 3 remain multiples of 3 for these first eight left shifts.
    state = {"CurYardPnt": words(4, 5), "MapMode": 0, "map_viewport_rect": bytes(8),
             "gfx_screen_width_pixels": 640, "simulation_lfsr_state": 3}
    for side, color in [("B", "black"), ("R", "red")]:
        state["SwarmCnt" + side] = state["QueenStorage" + side] = 1
        state[f"yard_{color}_swarm_anim_indices"] = bytes([255]) * 34
        for axis in "XY":
            state["Swarm" + axis + side] = bytes(50)
    for displacement, next_seed in [(-1, 48), (-2, 768)]:
        m, out = run("DrawSwarm", state,
                     callbacks={"hanim_AddAnimObject": b.Callback(6, lambda m, a: 1)})
        points = [r["args"][2:4] for r in out["raw_trace"]]
        require(points == [[240 + displacement, 96 + displacement]] * 2, points)
        for index, key in enumerate(("SwarmXB", "SwarmXR", "SwarmYB", "SwarmYR"), 61):
            state[key] = saved(m, index, key, 50)
            require(state[key] == bytes([displacement & 255]) + bytes(49), key)
        state["simulation_lfsr_state"] = m.word(addr("simulation_lfsr_state"))
        require(state["simulation_lfsr_state"] == next_seed, "unexpected reset draws")


def button(run):
    # StillDown and myButton both run. Release at the next service boundary.
    released = {"kbd_scan_code_state": bytes([128]) * 128}
    for mask in range(4):
        def service(m, args):
            m.write(addr("mouse_button_state"), words(0x100 | m.state.get("next", mask)))
            m.state["next"] = 0
            return 0xdead

        boundary = {"snd_service_pending": b.Callback(0, service)}
        _, out = run("myButton", released, callbacks=boundary, result="s16")
        require(out["return"] == mask, mask)
        _, out = run("OpenMiniMapWin", released, callbacks={**boundary, **stubs(
            "win_Open Mini_DrawMapI DrawMiniMapCursor GetMousePos PointInRect win_IsWinOpen win_FlushEvents")})
        trace = [r["name"] for r in out["raw_trace"]]
        require(("GetMousePos" in trace) == bool(mask), trace)
        _, out = run("processExp", {**released, "MapPlane": 1, "tileWidth": 8, "tileHeight": 8}, [2, 2, 0],
                     {**boundary, **stubs("IsValidLocation ReDrawMapEdit GetMousePos win_IsWinInFront")})
        trace = [r["name"] for r in out["raw_trace"]]
        require(("GetMousePos" in trace) == (mask == 1), trace)
    for scan, expected in ((0x52, 1), (0x39, 1), (0x53, 2)):
        keys = bytearray(released["kbd_scan_code_state"])
        keys[scan] = 0
        _, out = run("myButton", {"mouse_button_state": 0x100, "kbd_scan_code_state": bytes(keys)},
                     callbacks=stubs("snd_service_pending"), result="s16")
        require(out["return"] == expected, scan)


def layout_hook(run):
    m, _ = run("InitApplicationWindows", {"startup_executable_fd": 0},
               callbacks=stubs("win_LoadAllWindows win_copy_obj_layout_origin InitMapFunctions"))
    hook = m.read(addr("win_layout_change_hook"), 4)
    target = b.symbol("app_window_layout_changed")
    vector = b.match.vector_for(target["unit"], target["seg"], target["off"])
    require(hook == words(vector.offset, b.exe.MANAGER_SEG), "layout setter")
    # A two-object window with a draggable title. Keep all argument passing
    # through the actual indirect call. Stop at the layout copy boundary.
    for front, other in [(0x100, 0x1900), (0x1900, 0x100), (0x1200, None)]:
        window = bytearray(0x40)
        window[12:14] = words(2)
        window[44:52] = words(0x100, 0x8100, 0x200, 0x8100)
        data = {"clip_window_z_order": front, "win_layout_change_hook": hook,
                0x81000: bytes(window), 0x81221: bytes([12]), 0x81300: bytes(16)}
        pointer = b.Callback(0, lambda m, a: (0, 0x8100))
        cleanup = b.Callback(2, lambda m, a: 0, pop=4)
        _, out = run("win_track_move", data, [0x300, 0x8100], {
            **stubs("win_LockWin win_UnlockWin clip_set_screen_region GRectInvOutline "
                    "ButtonHeldInit ButtonHeld win_Recalc win_rebuild_visible_clips "
                    "win_deactivate_pointer_regions win_activate_pointer_regions StillDown "
                    "win_FlushEvents win_CasteControlChanged win_ModeControlChanged "
                    "win_EditChanged win_MapChanged win_YardClosed"),
            "win_WinRectAddr": pointer, "win_WinAddr": pointer,
            "win_constrain_drag_rect": cleanup, "win_redraw_exposed_windows": cleanup,
            "win_copy_obj_layout_origin": b.Callback(2, lambda m, a: 0)}, pop=4)
        copies = [c["args"] for c in out["raw_trace"] if c["name"] == "win_copy_obj_layout_origin"]
        require(copies == ([[front, other]] if other else []), (front, copies))


def residue(run):
    # Frameless installer pushes only one far pointer. The unused second
    # slot receives the outer far return address, not a null pointer.
    m, _ = run("res_install_cache_hook", {})
    dg = b.match.DGROUP_SEG * 16
    require(m.read(dg + 0x3b82, 4) == words(*reversed(b.SENTINEL)), "cache residue")
    # Real MapToYard calls, with distinct outer frame words. Only observe
    # the stores. The shipped-window observer limit is a separate audit.
    for swap in (False, True):
        windows = {0x8102c: words(0x100, 0x8100), "clip_window_z_order": 0}
        m, _ = run("MapToYard", windows, [17, 18, 19], {
            **stubs("SetMapPlane win_LockWin win_UnlockWin win_LockWinHigh win_Recalc "
                    "win_deactivate_pointer_regions win_raise_and_reclip "
                    "win_activate_pointer_regions clip_SetWin win_DrawWindow clip_Off win_FlushEvents"),
            "win_IsWinOpen": b.Callback(0, lambda m, a: int(swap and m.reg("ax") == 0x100)),
            "win_locked_resource_ptr": b.Callback(0, lambda m, a: (0, 0x8100))})
        frame = list(reversed(b.SENTINEL)) + [17, 18, 19]
        start = int(swap)
        require(m.read(0x81010, 8) == words(*frame[start:start + 4]), ("window residue", swap))


CASES = {case.__name__: case for case in
         (cycle, ticks, score_boundary, surface, yard, seeds, lists, levels, options, swarm, button,
          layout_hook, residue)}


def exercise(case):
    executed = set()
    case(partial(run, executed=executed))
    return executed
