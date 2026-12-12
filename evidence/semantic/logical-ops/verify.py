"""Verify the logical-operation registry and compare independently with DOS."""
import argparse
from copy import deepcopy
from dataclasses import replace
from functools import lru_cache
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from oracle.conditional import State, tools

import cases
import model


LONG = {
    "CatDelay", "BirdDelay", "main_iteration_count", "DogBarkDelay", "BoyMsgCnt",
    "SpidBalloonTicks", "BFightBalloonTicks", "RFightBalloonTicks", "EggBalloonTicks",
    "QueenBalloonTicks", "RestBalloonTicks", "CurBalloonMsgs", "editMessage", "mapMessage",
    "edit_message_deadline", "map_message_deadline", "LastThemeTime", "OverallScore",
    "GameTime", "TotalEggsLaidB", "TotalEggsDiedB", "yardAnimHandle", "yardBalloon",
    "gfx_set_attributes_hook", "gfx_scratch_to_buffer_hook", "gfx_mask_to_buffer_hook",
    "gfx_buffer_intersection_hook", "edit_terrain_tiles_handle",
    "gfx_fill_rect_hook", "gfx_put_picture_hook",
    "TileTotXB", "TileTotYB", "TimeTemp",
    "BAntsEaten", "BAntsExpired", "BAntsKilled", "RAntsEaten", "RAntsExpired", "RAntsKilled",
}
BYTE = {
    "SwarmXB", "SwarmYB", "SwarmXR", "SwarmYR", "YMapPopB", "gfx_display_mode",
    "MapA", "MapB", "LifeA", "LifeB", "ExitMapB", "BlistX", "BlistY", "BlistT", "BlistM", "BlistS",
    "RxTab", "RyTab", "ExpSubStates", "DeadX", "DeadY",
    "LionListX", "LionListY", "LionListM", "LionListS", "LionListT", "AlistT", "RlistT", "YMapPopR",
}
# The near terrain loader cache is private to the original edit TU. R uses
# the pinned rand.c member (execution-model/rng.json).
NEAR = {"terrain_cache": 0x1A2E, "r": 0x7BBE}
TABLES = {"BFightMsgs", "RFightMsgs", "EggMsgs", "QueenMsgs", "RestMsgs", "SpiderMsgs"}
WORK_SEG = 0x8100
STUB = "snd_yellow_ant_hook_noop"


@lru_cache(maxsize=None)
def address(name):
    b = tools()
    return b.match.DGROUP_SEG * 16 + NEAR[name] if name in NEAR else b.symbol_address(name)


def width(name):
    return 4 if name in LONG else 1 if name in BYTE else 2


def encode(value, size):
    items = value if isinstance(value, list) else [value]
    return b"".join((item % (1 << (size * 8))).to_bytes(size, "little") for item in items)


def original(entry):
    b = tools()
    exe = b.exe.load()
    return b.Machine(SimpleNamespace(function=b.functions.get(entry), vectors={
        b.exe.MANAGER_SEG * 16 + row.offset: row for row in exe.vectors
    }))


class RngObserver:
    """Observe entry and RETF in the real PRNGs without replacing any draw."""

    def __init__(self, vm):
        self.trace = []
        self.pending = None
        self.vm = vm
        b = tools()
        for name, start, end, size, state in rng_entries():
            vm.cpu.hook_add(b.uc.UC_HOOK_CODE, self.enter, (name, size, state), start, start)
            vm.cpu.hook_add(b.uc.UC_HOOK_CODE, self.leave, None, end, end)

    def enter(self, cpu, pc, size, entry):
        primitive, limit, state = entry
        if self.pending is not None:
            raise ValueError(f"Nested RNG primitive at {pc:05X}")
        if limit is None:
            limit = self.vm.word(self.vm.reg("ss") * 16 + self.vm.reg("sp") + 4)
        self.pending = (primitive, limit, state, self.read(state))

    def leave(self, cpu, pc, size, unused):
        if self.pending is None:
            raise ValueError(f"RNG return without entry at {pc:05X}")
        primitive, limit, state, before = self.pending
        self.trace.append((primitive, limit, before, self.vm.reg("ax"), self.read(state)))
        self.pending = None

    def read(self, state):
        field, size = ("r", 4) if state == "r" else ("simulation_lfsr_state", 2)
        return int.from_bytes(self.vm.read(address(field), size), "little")


@lru_cache(maxsize=1)
def rng_entries():
    from capstone import Cs, CS_ARCH_X86, CS_MODE_16

    b = tools()
    exe = b.exe.load()
    decoder = Cs(CS_ARCH_X86, CS_MODE_16)
    entries = []
    for name in ("SRand1", "RRand", *(f"SRand{n}" for n in (2, 4, 8, 16, 32, 64, 128, 256))):
        function = b.functions.get(name)
        entry = b.symbol_address(name)
        decoded = list(decoder.disasm(exe.read(function["unit"], entry, function["size"]), entry))
        returns = [i.address for i in decoded if i.mnemonic == "retf"]
        if len(returns) != 1:
            raise ValueError(f"{name}: expected one PRNG return, got {returns}")
        limit = None if name in ("SRand1", "RRand") else int(name[5:])
        entries.append((name, entry, returns[0], limit, "r" if name == "RRand" else "s"))
    return entries


def vm_environment(case, state):
    b = tools()
    callbacks = {}
    effects = []
    setup = {}

    def boundary(name, words=0, value=None, *, registers=(), event=None, pop=0):
        def run(vm, args):
            if event:
                effects.append((event, *args))
            return value

        callbacks[name] = b.Callback(words, run, register_args=registers, pop=pop)

    def silent(**arities):
        for name, words in arities.items():
            boundary(name, words)

    boundary("TickCount", value=(case.soft & 65535, case.soft >> 16))
    boundary("MacTickCount", value=(case.mac & 65535, case.mac >> 16))
    boundary("myBeginSound", 3, event="sound")
    boundary("myBeginSong", 2, event="song")
    silent(InvalQueenStorageDisp=0)

    if case.services == "yard":
        setup.update(yardAnimHandle=1, yardBalloon=0, gfx_screen_width_pixels=640,
                     map_viewport_rect=[0, 0, 0, 0], yard_rain_anim_indices=list(range(15)))
        for offset in (0x2A2A, 0x2A32, 0x2A3E, 0x2A40):
            state.writes.append((b.match.DGROUP_SEG * 16 + offset, b.words(-1)))
        state.writes.append((b.match.DGROUP_SEG * 16 + 0x2A3A, bytes(4)))
        silent(EraseYardCursor=0, DrawYardCursor=0, DrawDog=0, DrawSimCat=0, DrawSimBird=0,
               DrawForSale=0, DrawSimColonies=1, DrawColonyBars=1, hanim_RemoveAnimObject=3,
               hanim_RenderAnimSet=2, DrawAnimYardMessage=0, font_SetFont=1, gr_BitMapSize=3,
               mem_Free=2)
        boundary("hanim_SetObjectPos", 7, event="sprite")
        boundary("hanim_AddAnimObject", 6, 8)
        boundary("MakeBalloon", 3, (0, 0))
        if case.entry == "DrawYard":
            boundary("win_IsWinOpen", value=int(case.external["yard_open"]), registers=("ax",))
            silent(clip_SetWin=1, clip_Off=0, win_ObjFormatPrint=2)
    if case.services in ("composite", "spider", "palps", "edit-ribbon"):
        setup.update(edit_tile_renderer_kind=1, spider_redraw_tile_left=500, gfx_display_mode=0)
        silent(font_SetFont=1, edit_set_viewport_clip=0, edit_prepare_life_tiles=1,
               edit_restore_tile_ems_map=0, DoCalcTile=2, edit_compose_life_tile=0, edit_copy_ground_tile=0)
        # Use the same inert far-call boundary for indirect pixel services.
        neutral = b.symbol(STUB)
        ptr = neutral["seg"] << 16 | neutral["off"]
        setup.update(gfx_set_attributes_hook=ptr, gfx_scratch_to_buffer_hook=ptr,
                     gfx_mask_to_buffer_hook=ptr, gfx_buffer_intersection_hook=ptr)
        boundary(STUB)
    if case.services in ("palps", "spider"):
        boundary("ConvColor", 1, 1)
        silent(ed_MoveTo=2, ed_LineTo=2)
    if case.services == "palps":
        boundary("ed_LineTo", 2, event="palp-end")
    if case.services == "spider":
        setup.update(spider_redraw_tile_left=5, spider_redraw_tile_top=5,
                     spider_composite_bitmap=[112, 112], edit_current_life_tile=0)
        silent(gfx_buffer_line_target=3, anim_bitmap_to_buffer=5, DrawLegs=4)
    if case.services == "composite":
        bitmap = encode([0, 0, 0, 0, 8, 8], 2)
        state.writes.append((WORK_SEG * 16 + 0x2100, bitmap))
        boundary("MakeBalloon", 3, (0, 0), event="balloon-pointer")
        boundary("mem_Lock", 2, (0x2100, WORK_SEG))
        boundary("mem_Alloc", 5, (0, 0))
        silent(WinPrintf=2, mem_Unlock=2, mem_Free=2, _fmemset=4)
        setup.update(edit_current_life_tile=0)
    if case.services == "edit-ribbon":
        # Empty tile viewport, no spider/candidates. Expiry and cleanup run.
        setup.update(edit_view_rows_tiles=0, edit_view_columns_tiles=0, SillySoundsOptionStorage=0)
        silent(clip_Push=0, clip_Pop=0, PreDrawSpider=0)
    if case.services == "terrain":
        setup.update(gfx_display_mode=1, edit_terrain_tiles_handle=0)
        silent(mem_Free=2, db_UnhookObject=2)
        boundary("res_load_firm_object", 2, (0, 0), event="tiles")
    if case.services == "score":
        def percent(vm, args, lo, hi):
            category = args[0] - 0x1802
            if lo <= category < hi:
                # The formatted print is also used for blank Experimental
                # categories. Percent values are used here only for Full.
                value = args[-1]
                effects.append(("score-percentage", category, (value + 32768) % 65536 - 32768))

        silent(win_Open=1, win_FlushEvents=0, font_SetFont=1, _fstrcat=4)
        callbacks["win_SetObjFormatStr"] = b.Callback(2, lambda vm, args: percent(vm, args, 0, 4))
        end = 8 if case.state["CurGameType"] == 2 else 4
        callbacks["win_PrintfAtObj"] = b.Callback(4, lambda vm, args: percent(vm, args, 4, end))
        for name in ("win_LockWin", "win_Close", "win_UnlockWin", "win_IsWinOpen"):
            boundary(name, value=0, registers=("ax",))
    if case.entry in ("yard_update_message", "edit_render_viewport"):
        boundary("win_SetColorNum", registers=("ax",))
        silent(ui_draw_centered_clipped_text=5)
    if case.services in ("animation", "payoff"):
        elapsed = 0

        def clock(now):
            return now & 65535, now >> 16

        def delay(vm, args):
            nonlocal elapsed
            elapsed += 3 * (args[0] | args[1] << 16)

        def observe_frame(vm, args, stage):
            plane, x, y, kind, direction = (vm.word(address(name)) for name in cases.animations.PLAYER)
            tile, life = ("MapB", "LifeB") if plane == 2 else ("MapA", "LifeA")
            index = x * 64 + y
            frame = (stage, plane, x, y, kind, direction, vm.word(address("MeEgg")),
                     vm.read(address(life) + index, 1)[0], vm.read(address(tile) + index, 1)[0])
            if case.entry == "YellowBirth":
                dest_plane, dest_x, dest_y = case.args[:3]
                dest_field = "LifeB" if dest_plane == 2 else "LifeA"
                frame += (vm.read(address(dest_field) + dest_x * 64 + dest_y, 1)[0],)
            effects.append(frame)

        callbacks.update(
            TickCount=b.Callback(0, lambda vm, args: clock(case.soft + elapsed // 3)),
            MacTickCount=b.Callback(0, lambda vm, args: clock(case.mac + elapsed)),
            myDelay=b.Callback(2, delay),
            DoEditUpdateDraw=b.Callback(0, lambda vm, args: observe_frame(vm, args, "frame")),
            DoEditAndMapUpdateDraw=b.Callback(0, lambda vm, args: observe_frame(vm, args, "edit-map-frame")),
        )
        if case.services == "animation":
            boundary("win_IsWinInFront", value=int(case.external.get("front", False)), registers=("ax",))
            boundary("win_Events", value=int(case.external.get("event", False)))
            boundary("mySongIsDone", value=int(case.external.get("song_done", False)))
            boundary("mySoundIsDone", value=1)
            boundary("YellowDialog", 2, event="birth-dialog")
            silent(WinPrintf=2, win_FlushEvents=0, GotoMyAnt=0, SetSimCursor=1)
        else:
            pending = iter(case.external.get("payoff_wait", ()))

            def poll(vm, args):
                nonlocal elapsed
                advance = next(pending, None)
                if advance is None:
                    return 1
                elapsed += 3 * advance
                return 0

            callbacks["DialogAbortOrCont"] = b.Callback(0, poll)
            boundary("mySongIsDone", value=1)
            callbacks["win_DrawBitMap"] = b.Callback(0, lambda vm, args: effects.append(
                ("payoff-frame", args[0] - 0x3F52)), register_args=("bx",))
    if case.services in ("view", "payoff", "yard-plane", "yard-control"):
        setup.update(gfx_screen_width_pixels=640)
        silent(WinPrintf=2, SetMapTitle=0, win_YardClosed=0, clip_Push=0, clip_Pop=0, clip_SetWin=1,
               win_SetObjBitmap=0, win_MakeGroupUnselected=0)
        for name in ("win_LockWin", "win_UnlockWin", "win_MakeObjInvisible", "win_MakeObjVisible",
                     "win_MakeObjSelected", "win_DrawObjectNum"):
            boundary(name, registers=("ax",))

        def is_open(vm, args):
            return {0x100: case.external.get("map_open", False),
                    0x1900: case.external.get("yard_open", False)}.get(args[0], False)

        callbacks["win_IsWinOpen"] = b.Callback(0, is_open, register_args=("ax",))
        boundary("DrawYard", event="yard-update")
        boundary("win_Swap", 2, event="swap")
        if case.services != "yard-plane" and not case.external.get("change_plane"):
            boundary("SetMapPlane", 1, event="restore-plane")
    if case.services in ("scroll", "yard-plane") or case.external.get("change_plane"):
        boundary("UpdateEdit", event="edit-update")
    if case.services == "yard-plane" or case.external.get("change_plane"):
        silent(clip_Off=0, edit_post_update_noop=0, CenterEdit=2, InvalEuMap=4)
    if case.services in ("payoff", "spider-popup"):
        silent(win_Open=1, DialogWaitInit=1)
        def rectangle(vm, args):
            vm.write(args[1] + 16 * args[2], b.words(0, 0, 320, 200))

        callbacks["win_GetObjRect"] = b.Callback(2, rectangle, register_args=("ax",), pop=4)
        boundary("win_Close", registers=("ax",))
        if case.services == "spider-popup":
            boundary("DialogAbortOrCont", value=1)
    if case.services == "spider-popup":
        silent(win_SetObjBitmap=0, win_FlushEvents=0)
        boundary("win_DrawBitMap", registers=("ax", "dx", "bx"))
        for name in ("win_LockWin", "win_UnlockWin"):
            boundary(name, registers=("ax",))
        boundary("PictStrnDialog", 3, event="story")
    if case.services == "tutor":
        boundary("PictStrnDialog", 3, event="tutorial-card")
    if case.services == "pause":
        silent(clip_SetWin=1, win_SetObjSelectedState=0, clip_Off=0, SetMenuEntries=0)
    if case.services == "allocation":
        state.writes.append((WORK_SEG * 16 + 0x2200, bytes(12) + b.words(case.external["code"])))
        silent(clip_SetWin=1, clip_Off=0, win_MakeGroupInvisible=0, win_MakeGroupVisible=0, win_MakeObjSelected=0)
        name = "win_DrawCasteWindow" if case.entry == "ProcCasteEvent" else "win_DrawModeWindow"
        boundary(name, 1, event="control-refresh")
    if case.services in ("yard-point", "yard-control"):
        state.writes.append((WORK_SEG * 16 + 0x2200, b.words(*case.external["event"])))
    if case.services == "yard-point":
        silent(WinPrintf=2, EraseYardCursor=0, DrawYardCursor=0)

        def patch(vm, args):
            point = address("YMapPnt")
            effects.append(("transfer-patch", vm.word(point), vm.word(point + 2)))

        callbacks["XferPatch"] = b.Callback(0, patch)
    if case.services == "map-ribbon":
        neutral = b.symbol(STUB)
        ptr = neutral["seg"] << 16 | neutral["off"]
        setup.update(gfx_fill_rect_hook=ptr, gfx_put_picture_hook=ptr, MapPlane=2, SpidOn=0,
                     mapXsize=1, mapYsize=1, map_viewport_rect=[0, 0, 128, 64])
        boundary(STUB)
        boundary("MapToYard", event="map-to-yard")
        boundary("mem_Lock", 2, (0, WORK_SEG))
        boundary("mem_Alloc", 5, (0, 0))
        boundary("ConvColor", 1, 1)
        boundary("_fmemcmp", 5, 0)
        boundary("win_SetColorNum", registers=("ax",))
        silent(win_MapChanged=0, map_generate_surface_colours=0, EraseMapCursor=0,
               clip_Push=0, clip_Pop=0, clip_SubInclude=2, _fmemcpy=5, map_dispatch_scaled_bitmap=5,
               mem_Unlock=2, mem_Free=2, DrawMapFoot=0, DrawMapCursor=0, ui_draw_centered_clipped_text=5)
    if case.services == "end-game":
        silent(win_Open=1, win_PrintfAtObj=1, font_SetFont=1, DialogWaitInit=1)
        polls = iter([1] * len(case.external["song_polls"]) + [0])
        completions = iter(case.external["song_polls"])
        callbacks["win_IsWinOpen"] = b.Callback(0, lambda vm, args: next(polls), register_args=("ax",))
        callbacks["mySongIsDone"] = b.Callback(0, lambda vm, args: next(completions))
        boundary("win_Events", value=0)
        boundary("DialogAbortOrCont", value=int(case.external.get("close_at") == 0))
        boundary("win_Close", registers=("ax",), event="close-result")
        boundary("NewGame", 1, value=case.external["scenario_result"], event="new-game")
        boundary("MenuQuit", value=0, event="quit")
    if case.entry == "DropWall":
        state.writes.append((0x417, b"\x00"))
    if case.services == "yellow-death":
        silent(SetSimCursor=1, SetDefaultWindPrompt=1, GotoMyAnt=0, DoEditAndMapUpdateDraw=0,
               YellowDialog=2, UpdateEverything=0, UnRecruit=1)
        boundary("AnimYellowInsane", 6, event="insanity")
        boundary("AnimYellowFight", 6, event="fight")
    if case.services == "lion":
        boundary("snd_antlion_effect_noop", 7, event="lion-hook")
    if case.services == "scheduler":
        elapsed = 0

        def pump(vm, args):
            nonlocal elapsed
            effects.append(("pump",))
            elapsed += 1

        def step(vm, args):
            iteration = int.from_bytes(vm.read(address("main_iteration_count"), 4), "little")
            effects.append(("step", iteration))

        callbacks.update(
            TickCount=b.Callback(0, lambda vm, args: (case.soft + elapsed, 0)),
            MacTickCount=b.Callback(0, lambda vm, args: (case.mac + 3 * elapsed, 0)),
            ui_pump_events_edge_scroll=b.Callback(0, pump), DoAntSim=b.Callback(0, step),
            win_IsWinOpen=b.Callback(0, lambda vm, args: int(case.external.get({
                0: "edit_open", 0x100: "map_open", 0x1900: "yard_open"
            }[args[0]], False)), register_args=("ax",)),
        )
        boundary("win_IsWinInFront", value=int(case.external.get("front", False)), registers=("ax",))
        # Startup services are outside the measured interval. The real main
        # prologue supplies its frame and stack depth before the first pass.
        setup.update(gfx_display_mode=0)
        boundary("_open", 3, 5)
        boundary("NewGame", 1, 0)
        silent(_close=1, _signal=3, res_install_cache_hook=0, bios_probe_reset_disks=0,
               IBMInitStuff=3, db_SetDataBase=2, snd_init_driver_once=0, ShowIntro=0,
               CustomerIDDialog=0, win_NoWindowsShouldBeLocked=0, edit_post_update_noop=0)
        for name, event, arity in (
            ("snd_service_pending", "service-sound", 0), ("DrawMap", "map-draw", 0),
            ("MakeDMap", "map-regenerate", 1), ("UpdateYard", "yard-update", 0),
            ("yard_refresh_message_area", "yard-ribbon", 0), ("UpdateEdit", "edit-update", 0),
        ):
            boundary(name, arity, event=event)

    for name, value in (setup | case.setup).items():
        state.writes.append((address(name), encode(value, width(name))))
    clock_samples = []
    for name, domain in (("TickCount", "soft"), ("MacTickCount", "mac"), ("myDelay", "delay")):
        if name not in callbacks:
            continue
        callback = callbacks[name]

        def capture(vm, args, handler=callback.handler, domain=domain):
            result = handler(vm, args)
            low, high = args if domain == "delay" else result
            clock_samples.append((domain, low | high << 16))
            return result

        callbacks[name] = replace(callback, handler=capture)
    return callbacks, effects, clock_samples


class LogicalClocks:
    def __init__(self, case):
        self.case = case
        self.samples = []
        self.elapsed = 0
        self.options = case.external

    def __call__(self, domain):
        value = getattr(self.case, domain) + (self.elapsed if domain == "mac" else self.elapsed // 3)
        self.samples.append((domain, value))
        return value

    def delay(self, ticks):
        self.samples.append(("delay", ticks))
        self.advance(ticks)

    def advance(self, ticks):
        self.elapsed += ticks * 3


def model_result(case):
    expected = model.Outcome(deepcopy(case.state))
    rng = model.Random(case.s, case.r)
    clock = LogicalClocks(case)
    case.operation(expected, rng, clock, case.args if case.model_args is None else case.model_args)
    return expected, rng, clock.samples


def compare(case):
    b = tools()
    vm = original(case.entry)
    adapter = State(vm)
    observer = RngObserver(vm)
    callbacks, raw_events, actual_clocks = vm_environment(case, adapter)
    adapter.store("simulation_lfsr_state", case.s)
    adapter.writes.append((address("r"), encode(case.r, 4)))
    for index, (name, value) in enumerate(case.state.items()):
        if name in TABLES:
            offset = 0x100 * (index + 1)
            adapter.writes.append((WORK_SEG * 16 + offset, encode(value, 4)))
            value = (WORK_SEG << 16) | offset
            adapter.store(name, value, 4)
        else:
            adapter.writes.append((address(name), encode(value, width(name))))
    call = b.Case(case.label, args=list(case.args), callbacks=callbacks, writes=adapter.writes,
                  observe_at_calls=False, return_kind=case.return_kind)
    if case.services == "scheduler":
        dos = run_outer_pass(vm, call, case, raw_events, actual_clocks)
    else:
        dos = vm.run(call)

    expected, rng, clocks = model_result(case)
    if dos.get("return") != expected.value:
        raise ValueError(f"Result: spec {expected.value} != DOS {dos.get('return')}")
    for field, value in expected.state.items():
        if field in TABLES:
            continue
        encoded = encode(value, width(field))
        observed = vm.read(address(field), len(encoded))
        if observed != encoded:
            index = next(i for i, (a, b) in enumerate(zip(encoded, observed, strict=True)) if a != b)
            raise ValueError(f"{field} at byte {index}: spec {encoded[index]:02X} != DOS {observed[index]:02X}")
    if observer.trace != rng.trace:
        raise ValueError(f"RNG trace differs at {first_difference(rng.trace, observer.trace)}")
    if observer.pending is not None or (observer.read("s"), observer.read("r")) != (rng.s, rng.r):
        raise ValueError("Final RNG states differ")
    if actual_clocks != clocks:
        raise ValueError(f"Clock samples differ at {first_difference(clocks, actual_clocks)}")
    actual_events = []
    for name, *args in raw_events:
        if name == "sprite":
            x, y, picture, _, _, slot, _ = args
            if picture == 0x1B5D:
                actual_events.append(("rain", slot, x, y))
        elif name == "balloon-pointer":
            actual_events.append(("balloon", args[0] | args[1] << 16))
        else:
            actual_events.append((name, *args))
    if case.setup.get("gfx_screen_width_pixels") == 320:
        expected.events = [(name, slot, (x >> 1) + 5, (y >> 1) + 6)
                           for name, slot, x, y in expected.events]
    if actual_events != expected.events:
        raise ValueError(f"Logical outputs differ at {first_difference(expected.events, actual_events)}")
    return len(rng.trace)


def run_outer_pass(vm, call, case, events, clock_samples):
    """Run main to the next outer-loop entry, the frontier of this operation."""
    b = tools()
    frontier = b.symbol("main")["seg"] * 16 + 0x1AB
    start = end = None

    def at_head(cpu, pc, size, unused):
        nonlocal start, end
        stamp = ((vm.reg("bp") - 0xA) & 65535) + 16 * vm.reg("ss")
        if start is None:
            start = len(vm.raw_trace)
            clock_samples.clear()
            for name in ("GameSpeed", "main_cycle_phase", "map_background_redraw_phase"):
                vm.set_word(address(name), case.state[name])
            vm.write(stamp, encode(case.external["yard_stamp"], 4))
        else:
            end = len(vm.raw_trace)
            events.append(("yard-stamp", int.from_bytes(vm.read(stamp, 4), "little")))
            cpu.emu_stop()

    vm.cpu.hook_add(b.uc.UC_HOOK_CODE, at_head, None, frontier, frontier)
    try:
        vm.run(call)
    except b.ExecutionError as exc:
        if end is None or "stopped before return" not in str(exc):
            raise
    if end is None:
        raise ValueError("main did not reach the next pass")
    return {"raw_trace": vm.raw_trace[start:end]}


def first_difference(expected, actual):
    for i, (left, right) in enumerate(zip(expected, actual)):
        if left != right:
            return f"index {i}: spec {left} != DOS {right}"
    return f"length: spec {len(expected)} != DOS {len(actual)}"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def registry(doc, inventory):
    """Validate references and require an executable comparison for each record."""
    if doc["schema"] != "simant-logical-operations-v1":
        raise ValueError("Unknown logical operation schema")
    effects = read(HERE.parent / "presentation/effects.json")
    windows = read(HERE.parent / "windows/differences.json")
    known_windows = {item["id"] for item in windows["records"]}
    expected = {item["id"]: item for item in effects["effects"]}
    operations = {item["id"]: item for item in doc["operations"]}
    if len(operations) != len(doc["operations"]) or operations.keys() != expected.keys():
        raise ValueError("Operation inventory differs from the presentation effect registry")
    if {case.effect for case in inventory} != operations.keys():
        raise ValueError("Directed fixtures do not cover the operation inventory")
    if len({(case.effect, case.label) for case in inventory}) != len(inventory):
        raise ValueError("Duplicate directed fixture label")
    for case in inventory:
        if case.entry not in operations[case.effect]["entries"]:
            raise ValueError(f"{case.effect}: undocumented fixture entry {case.entry}")
    for name, row in operations.items():
        for key in ("entries", "inputs", "admission", "pixel_projection", "logical_updates",
                    "animation_transitions", "gameplay_effects", "verification_scope"):
            if not row[key]:
                raise ValueError(f"{name}: missing {key}")
        if not isinstance(row["rng"], list) or not all(isinstance(item, str) and item for item in row["rng"]):
            raise ValueError(f"{name}: bad RNG contract")
        for part in ("admission", "operation"):
            if not row["dos_sources"][part]:
                raise ValueError(f"{name}: missing DOS citation for {part}")
            for citation in row["dos_sources"][part]:
                check_citation(citation)
        if (row["win16"]["comparison_records"] != expected[name]["win16_records"]
                or set(row["win16"]["comparison_records"]) - known_windows
                or row["mac"]["status"] != expected[name]["mac_status"]):
            raise ValueError(f"{name}: cross-version reference drift")
        for platform in ("win16", "mac"):
            if row[platform]["effect_record"] != name or not row[platform]["finding"]:
                raise ValueError(f"{name}: incomplete {platform} comparison")
    return len(operations)


@lru_cache(maxsize=None)
def source_lines(path):
    return (ROOT / path).read_text(encoding="latin1").splitlines()


def check_citation(citation):
    path = Path(citation["file"])
    if path.is_absolute() or ".." in path.parts or path.parts[0] not in ("src", "include"):
        raise ValueError(f"Bad DOS citation path {path}")
    first, last = citation["first"], citation["last"]
    lines = source_lines(path)
    if not 1 <= first <= last <= len(lines):
        raise ValueError(f"DOS citation out of bounds {path}:{first}-{last}")
    digest = hashlib.sha256("\n".join(lines[first - 1:last]).encode("latin1")).hexdigest()
    if digest != citation["sha256"]:
        raise ValueError(f"DOS citation changed {path}:{first}-{last}")


def load_verifier(family):
    path = HERE.parent / family / "verify.py"
    spec = importlib.util.spec_from_file_location(f"{family}_evidence", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def cross_version(operations, mac, win16):
    module = load_verifier("presentation")
    doc = module.read(HERE.parent / "presentation/effects.json")
    module.check_registry(doc)
    if mac is not None:
        mapped = {row["id"]: row for row in doc["effects"]}
        for operation in operations:
            mapped[operation["id"]]["mac"].extend(operation["mac"].get("instructions", ()))
        module.check_mac(doc, mac)
    if win16 is not None:
        module.check_win(doc, win16)
        win_docs = read(HERE.parent / "windows/differences.json")
        verifier = load_verifier("windows")
        exe = verifier.WindowsEvidence(win16, win_docs["provenance"])
        baseline = sum(len(row["win16"]) for row in win_docs["records"])
        for row in win_docs["records"]:
            for citation in row["win16"]:
                exe.check(citation)
        exe.check_save_records(verifier.dos_save_records())
        checked = 0
        for operation in operations:
            win = operation["win16"]
            for citation in win.get("instructions", ()):
                exe.check(citation)
                checked += len(citation["instructions"])
            for row in win.get("selector_bindings", ()):
                selector = int(row["offset"], 16)
                target = {"kind": "internal", "segment": row["target_segment"], "offset": 0}
                if not any(selector in fixup["sites"] and fixup["target"] == target
                           for fixup in exe.segments[row["segment"]]["relocations"]):
                    raise ValueError(f"{operation['id']}: Win16 selector binding changed {row}")
            for row in win.get("data_symbols", ()):
                key = (row["segment"], int(row["offset"], 16))
                if exe.symbols[key] != row["symbol"]:
                    raise ValueError(f"{operation['id']}: Win16 data binding changed {row}")
        print(f"Verified {baseline} baseline Win16 citations and bilateral save records, "
              f"plus {checked} logical-operation instruction anchors and their data bindings.")


def special_xfer():
    """Translate logical selections into returned events, through YellowDeath and RandWorld."""
    b = tools()
    import resource_domains
    sine = next(r["payload"] for r in resource_domains.decoder().parse_records("SHARED")[1]
                if r["kind"] == 9 and r["id"] == 1000)
    for width, seed in ((320, 1234), (640, 1234), (640, 0)):
        vm = original("YellowDeath")
        rng = RngObserver(vm)
        selections = iter([None, (-2, 0), (1, 1), (0, 2)])

        def event(m, args):
            point = next(selections)
            if point is None:
                return 0
            x, y = point
            h, v = 100 + 28*x - y*10, 40 + 10*y
            if width == 320:
                h, v = h//2 - 2, v//2 + 8
            # The consumer only tests h,v. Even a high-bit event can select.
            m.write(args[0] + 16*args[1], b.words(0, 0, 0, 0, h, v, 0xFA06, 0))
            return 1

        callbacks = {name: b.Callback(0, lambda *_: 0) for name in (
            "SetSimCursor SetDefaultWindPrompt GotoMyAnt DoEditAndMapUpdateDraw UpdateEverything "
            "UnRecruit WinPrintf win_LockWin win_MakeObjInvisible win_UnlockWin win_YardClosed "
            "clip_Push clip_SetWin win_MakeObjSelected clip_Pop SetMapTitle win_MakeGroupUnselected "
            "clip_Off UpdateEdit DrawMap InvalQueenStorageDisp InvalEuMap EraseYardCursor "
            "yard_update_message DrawSimColonies win_ObjFormatPrint DrawYardCursor win_DrawBitMap"
        ).split()}
        callbacks.update(win_GetEvent=b.Callback(2, event, pop=4),
                         win_IsWinInFront=b.Callback(0, lambda *_: 1),
                         win_IsWinOpen=b.Callback(0, lambda *_: 1),
                         myBeginSong=b.Callback(2, lambda *_: 0),
                         myBeginSound=b.Callback(3, lambda *_: 0),
                         PictStrnDialog=b.Callback(3, lambda *_: 0),
                         EditMessage=b.Callback(5, lambda *_: 0),
                         DrawYard=b.Callback(0), RandWorld=b.Callback(5))
        fields = dict(CurGameType=2, MeMode=0, MeType=16, MePlane=2, ColonyTotalBlack=2,
                      QueenStorageB=1, QueenStorageR=2, SwarmCntB=3, SwarmCntR=4,
                      TERRAINset=1, gfx_screen_width_pixels=width, MapPlane=2, MapMode=2,
                      simulation_lfsr_state=1)
        writes = [(address("gfx_display_mode"), bytes([1]))] + [(address(n), b.words(v)) for n, v in fields.items()]
        writes += [(address("CurYardPnt"), b.words(1, 1)), (address("YMapPopB")+17, b"\x01"),
                   (address("YMapPopB")+2, b"\x01"), (address("YMapSeeds")+48, b.words(seed)),
                   (address("map_viewport_rect"), b.words(0, 0, 320, 200)),
                   (address("yard_screen_origin"), b.words(100, 40)),
                   (address("WindPromptStrs"), b.words(0, WORK_SEG)),
                   (address("sine_quadrant_resource"), b.words(512, WORK_SEG)),
                   (16*WORK_SEG + 512, b.words(*[int.from_bytes(sine[i:i+2], "big")
                                                 for i in range(0, 128, 2)]))]
        vm.run(b.Case("special transfer", args=[3], writes=writes, callbacks=callbacks,
                      max_instructions=3000000, max_blocks=500000))
        def calls(name):
            return [r["args"] for r in vm.raw_trace if r["name"] == name]
        assert len(calls("DrawYard")) == 3 and vm.word(address("ColonyUpdateFlag")) == 0
        assert calls("PictStrnDialog")[-2:] == [[0, 0x274A, 1], [0, 0x2717, 0]]
        assert [args[2] for args in calls("EditMessage")] == [65534, 120, 120, 65534]
        assert all(row[0] != "RRand" for row in rng.trace)
        if seed:
            assert len(rng.trace) == 437
            assert rng.trace[0] == ("SRand1", 6, 1234, 2, 2468)
            assert rng.trace[-1] == ("SRand1", 9, 48992, 7, 25909)
        else:
            assert len(rng.trace) == 434 and all(row[2:] == (0, 0, 0) for row in rng.trace)
            assert vm.word(address("simulation_lfsr_state")) == 0
        assert len(calls("win_GetEvent")) == 4 and len(calls("myBeginSound")) == 3
        assert calls("myBeginSong") == [[0x2AFB, 126], [0x2AFA, 126]]
        assert calls("RandWorld") == [[seed, 1, 0, 0, 2]]
        assert vm.read(address("YMapPopB")+17, 1) == bytes(1)
        for name in ("YMapPnt", "CurYardPnt"):
            assert vm.read(address(name), 4) == b.words(0, 2)
        for name in ("QueenStorageB", "QueenStorageR", "SwarmCntB", "SwarmCntR",
                     "MapPlane", "MapMode", "OldMapPlane", "HealthR"):
            assert vm.word(address(name)) == 0, name
        assert vm.word(address("JustXfered")) == 0 and vm.word(address("MeNestStarted")) == 1
        assert vm.word(address("YardMode")) == 2


def eating_dialog():
    """Execute the two waits, translation, close and an exposed Edit content hook."""
    b = tools()
    dg = b.match.DGROUP_SEG * 16
    import resource_domains
    payload = next(row["payload"] for row in resource_domains.decoder().parse_records("HCEGANT")[1]
                   if row["kind"] == 0 and row["id"] == 26)
    objects = resource_domains.window_domain(payload)["objects"]
    flags = int.from_bytes(payload[28:30], "little")
    assert flags == 0x843
    assert [(o["type"], o["flags"]) for o in objects] == [(15, 3), (6, 65), (1, 1)]
    for route in ("timeout", "pending", "close", "key", "outside", "inside"):
        vm = original("YellowDialog")
        rng = RngObserver(vm)
        early = route in ("close", "outside")
        queue = {"close": [0xf083], "pending": [0xfa06],
                 "outside": [0xff00], "inside": [0x1a00]}.get(route, [])
        ticks = iter(range(100, 500))
        shown = 16*WORK_SEG
        calls = []

        def note(name, handler):
            def handler_with_trace(m, args):
                calls.append((name, args, len(rng.trace)))
                return handler(m, args)
            return handler_with_trace

        def pop(m, args):
            m.write(args[0]+16*args[1], b.words(0, 0, 0, 0, 8 if route == "inside" else 0, 8, queue.pop(0), 0))

        def rect(m, args):
            m.write(args[0]+16*args[1], b.words(2, 4, 100, 100))

        def remove(m, args):
            m.write(address("clip_window_z_order"), b.words(0, 0x8000))

        def key(m, args):
            return int(route == "key" and sum(n == "myBeginSound" for n, _, _ in calls) == 2)

        callbacks = {name: b.Callback(0, lambda *_: 0) for name in (
            "win_LockWin win_UnlockWin win_SetObjBitmap win_Open snd_service_pending WinPrintf "
            "win_deactivate_pointer_regions win_activate_pointer_regions clip_set_desktop_region "
            "win_redraw_desktop_menu clip_SetWin clip_Off win_LockWinHigh sprintf win_EditChanged "
            "win_SetColorFromObjNum win_DrawBitMapAtObjNum clip_Push edit_set_viewport_clip "
            "clip_Pop edit_prepare_life_tiles edit_restore_tile_ems_map font_SetFont"
        ).split()}
        callbacks.update(
            TickCount=b.Callback(0, lambda *_: (next(ticks), 0)),
            win_GetObjRect=b.Callback(2, rect, pop=4),
            input_event_count=b.Callback(0, lambda *_: len(queue)),
            input_pop_event=b.Callback(2, note("pop", pop)),
            kbd_poll_bios_key=b.Callback(0, key),
            kbd_read_key_code=b.Callback(0, note("read", lambda *_: 27)),
            StillDown=b.Callback(0, lambda *_: 0),
            win_IsWinOpen=b.Callback(0, lambda m, _: m.word(shown+28) & 512),
            win_WinAddr=b.Callback(0, lambda *_: (0, WORK_SEG)),
            win_ObjAddr=b.Callback(0, lambda *_: (objects[0]["offset"], WORK_SEG)),
            win_dispatch_desktop_click=b.Callback(0), win_dispatch_object_event=b.Callback(0),
            win_locked_resource_ptr=b.Callback(0, lambda *_: (0, WORK_SEG)),
            clip_KillWin=b.Callback(1, note("remove", remove)),
            clip_restrict_rect=b.Callback(2, lambda *_: 0, pop=4),
            clip_SubExclude=b.Callback(2, lambda *_: 0, pop=4),
            win_DrawBitMap=b.Callback(0, note("overlay", lambda *_: 0), register_args=("ax", "dx", "bx")),
            myBeginSound=b.Callback(3, note("myBeginSound", lambda *_: 0)),
            win_Events=b.Callback(0), win_Close=b.Callback(0), DialogWaitInit=b.Callback(1),
            DialogAbortOrCont=b.Callback(0), win_FlushEvents=b.Callback(0), myDelay=b.Callback(2),
            win_DrawEditWindow=b.Callback(1))
        neutral = b.symbol(STUB)
        hook = b.symbol("win_DrawEditWindow")
        writes = [(dg+off, b.words(neutral["off"], neutral["seg"]))
                  for off in (0x62E4, 0x62E8, 0x62F4, 0x62E0)]
        writes += [(address("win_drawHooks"), b.words(hook["off"], hook["seg"])),
                   (address("clip_window_z_order"), b.words(0x1a00, 0, 0x8000)),
                   (address("clip_active_list_offset"), b.words(512, WORK_SEG)),
                   (shown, payload), (shown+514, b.words(0x8000)), (shown+28, b.words(flags | 512)),
                   (dg+0x8BA8, b.words(100, 0, 5400)),
                   (address("OptionStates")+6, b.words(1)),
                   (address("gfx_screen_width_pixels"), b.words(320)),
                   (address("SillySoundsOptionStorage"), b.words(1)),
                   (address("ELayerMode"), b.words(-1)), (address("simulation_lfsr_state"), b.words(1)),
                   (address("EggBalloonCnt"), b.words(1)), (address("GamePaused"), b.words(0))]
        writes += [(address("Last"+ch+"Pnt"), b.words(-1, -1)) for ch in ("Fight","Rest","Queen")]
        vm.run(b.Case(route, args=[0x2396, -1], writes=writes, callbacks=callbacks))
        order = [r["name"] for r in vm.raw_trace]
        assert [r["args"] for r in vm.raw_trace if r["name"] == "myDelay"] == [[45, 0]]*2
        assert [args[0] for n, args, _ in calls if n == "myBeginSound"] == [42, 45]
        assert [args for n, args, _ in calls if n == "overlay"] == ([] if early else [[42, 39, 9111]])
        assert [count for n, _, count in calls if n == "myBeginSound"] == [0, 2 if early else 0]
        assert order.count("win_DrawEditWindow") == 1
        assert order.count("win_Close") == (2 if early else 1)
        assert order.count("win_FlushEvents") == (2 if route == "close" else 1)
        assert ("DialogWaitInit" in order) == (route == "key")
        assert ("win_dispatch_desktop_click" in order) == (route == "outside")
        assert ("win_dispatch_object_event" in order) == (route == "inside")
        if route in ("pending", "inside", "outside"):
            assert order.count("win_Events") == 3 and "DialogAbortOrCont" not in order
        if route == "key":
            assert order.count("kbd_read_key_code") == 2
        assert rng.trace == [("SRand32", 32, 1, 2, 2), ("SRand4", 4, 2, 0, 4)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", default="", help="Select by substring of effect or case name")
    parser.add_argument("--static", action="store_true", help="Check registry and test inventory without DOS")
    parser.add_argument("--win16", type=Path, help="Verify comparison citations against the Win16 checkout")
    parser.add_argument("--mac-root", type=Path, help="Verify Mac receipts against the extracted resource fork")
    args = parser.parse_args()
    inventory = list(cases.directed())
    doc = read(HERE / "operations.json")
    print(f"{registry(doc, inventory)} operation records verified")
    if args.win16 is not None or args.mac_root is not None:
        cross_version(doc["operations"], args.mac_root, args.win16)
    if args.static:
        return 0
    selected = [case for case in inventory if args.case in f"{case.effect}/{case.label}"]
    if not args.case or args.case == "modal-edges":
        special_xfer()
        eating_dialog()
        print("PASS: YellowDeath through transfer at two resolutions and six eating-dialog routes")
        if args.case:
            return 0
    if not selected:
        parser.error("No directed fixtures match --case")
    checked = draws = 0
    failures = []
    for case in selected:
        label = f"{case.effect}/{case.label}"
        try:
            draws += compare(case)
            checked += 1
        except Exception as exc:
            failures.append(f"{label}: {exc}")
    for error in failures:
        print(error, file=sys.stderr)
    print(f"{checked} DOS cases matched, {draws} original RNG calls matched, {len(failures)} failures")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
