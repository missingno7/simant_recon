"""Bind logical-v2 game boundaries separately in the original and canonical DOS images."""
import argparse
import hashlib
from collections import Counter
from functools import cache
import json
from pathlib import Path
import re
import struct

from portable.tests.acceptance.capture_dos_steps import countdown_points, seed_returns
from tools import exe

from . import capture, compare, decode, events, invariants, semantic, snapshot

ROOT = capture.ROOT
PROFILE = ROOT / "evidence/semantic/scheduling/profile-v2.json"
SPEEDS = ("slow", "normal", "fast", "ultra")
GAMES = ("tutorial", "quick", "full", "experimental")
TOOLS = ("wall", "dig", "ant", "food", "scent", "kill")
INTERACTIONS = {"pick_up": 1, "drop": 1, "attack": 3, "request_food": 4}
PLAYER_KEYS = {"queen_become_worker": "2", "exchange_begin_or_cancel": "x"}
SPIDER_KEYS = {"spider_target_begin_or_cancel": (ord("1"), 0),
               "spider_hunt_toggle": (ord("2"), 7), "spider_laser_toggle": (0x824, 8)}
EDIT_SCENTS = ("none", "alarm", "black_nest", "black_trail", "red_nest", "red_trail")
WINDOW_ACTIONS = {"center": 0xfa0e, "ant_help": 4, "minimap": 5, "help": 6, "edit_scent": 16,
                  "alarm_toggle": ord("0"), "switch_primary": "EVENT_SCAN_TAB_SHORTCUT",
                  "population": "OBJ_MAP_CASTE_POPULATION", "center_tile": "OBJ_MAP_VIEWPORT",
                  "info_link": "OBJ_INFO_CONTENT", "info_popup": "OBJ_INFO_CONTENT"}
PATCHES = ("place_queen", "select_patch", "transfer_patch", "relocate_after_death")
WEIGHTS = ("behavior_weights", "caste_weights")
WARNINGS = ("player_health_warning", "colony_health_warning")
MAP_CHEATS = {"add_ants": 5, "remove_ants": 13, "add_food": 4, "remove_food": 12}
PLANES = ("yard", "surface", "black_nest", "red_nest")
YARD = ("yard", "house", "strategic", "graphic")
SCENTS = ("black_nest_scent", "black_trail_scent", "red_nest_scent", "red_trail_scent", "alarm_scent")
VIEW = ("main_cycle_phase", "GameSpeed", "GamePaused", "MeMoveMe", "CurGameTool",
        "CurGameType", "MapPlane", "MapMode", "YardMode", "MapPnt", "MapY",
        "edit_view_columns_tiles", "edit_view_rows_tiles", "MeCmd", "MeGoalX", "MeGoalY",
        "MeGoalPlane", "MeLocX", "MeLocY", "MePlane", "SillySoundsOptionStorage")


def ids():
    """Only numeric constants and the window-ID | object-index form in the DOS headers."""
    result = {}
    for header in ("events_ids", "windows_ids"):
        for line in (ROOT / f"include/{header}.h").read_text().splitlines():
            match = re.fullmatch(r"#define (\w+) (?:\((WIN_\w+) \| )?(0x[\da-fA-F]+)\)?", line)
            if match:
                key, window, value = match.groups()
                result[key] = int(value, 16) | (result[window] if window else 0)
    return result


@cache
def cheat_rows():
    """Use catalogue identities. The guest supplies the actual four key bytes."""
    catalogue = json.loads((ROOT / "evidence/semantic/commands/catalogue.json").read_text())
    return {entry["id"].removeprefix("cheat."): int(match[1])
            for entry in catalogue["commands"] if entry["id"].startswith("cheat.")
            if (match := re.search(r"cheat_code_table row (\d+);", entry["availability"]["rule"]))}


def code(cmd, constants):
    kind = cmd["command"]

    def menu(item, allowed):
        if item not in allowed:
            raise ValueError(f"Unknown {kind} selection {item}")
        return constants["EVENT_MENU_COMMAND_BASE"] | constants["MENU_CMD_" + item.upper()]

    if kind in ("quit", "quit_cancel"):
        return menu("quit", ("quit",))
    if kind == "release" and type(cmd["all"]) is bool:
        return ord("4" if cmd["all"] else "3")
    if kind == "switch_tools" and cmd["window"] in ("map", "edit") and type(cmd["experimental"]) is bool:
        return constants["OBJ_MAP_TOOLS"] if cmd["window"] == "map" else 7
    if kind in WINDOW_ACTIONS:
        if kind == "edit_scent" and cmd["layer"] not in EDIT_SCENTS:
            raise ValueError("Invalid Edit scent")
        if kind in ("info_link", "info_popup", "center_tile"):
            width, height = (128, 64) if kind == "center_tile" else (320, 200)
            if not all(type(cmd[k]) is int and 0 <= cmd[k] < size for k, size in (("x", width), ("y", height))):
                raise ValueError("Invalid view point")
            if kind != "center_tile" and not (type(cmd["resource"]) is int and 0 < cmd["resource"] < 32768):
                raise ValueError("Invalid info resource")
        item = WINDOW_ACTIONS[kind]
        return constants[item] if isinstance(item, str) else item
    if kind in ("pause", "silly"):
        return menu(kind, ("pause", "silly"))
    if kind == "new_game" and cmd["game"] == "quick" and cmd["on_game_over"] is True:
        return constants["OBJ_SCENARIO_QUICK_GAME"]
    if kind in PLAYER_KEYS:
        return ord(PLAYER_KEYS[kind])
    if kind in SPIDER_KEYS:
        return SPIDER_KEYS[kind][0]
    if kind in WARNINGS and type(cmd["percent"]) is int and 0 < cmd["percent"] <= 100:
        return 17 + WARNINGS.index(kind)
    if kind == "cheat":
        name = cmd["name"]
        if name == "mystery":
            return constants["OBJ_MAP_MYSTERY"]
        if name in MAP_CHEATS and cmd.get("color", "black") in ("black", "red"):
            return constants["OBJ_MAP_YELLOW_ANT"]
        if name in cheat_rows():
            return cheat_rows()[name]
    if kind == "focus_player":
        return 11  # ProcEditEvent -> GotoMyAnt
    if kind == "mating_flight":
        return constants["OBJ_YARD_MATING"]
    if kind == "queen_placement_mode" and cmd["mode"] in ("place", "drop"):
        return constants[f'OBJ_YARD_{cmd["mode"].upper()}_QUEEN_MODE']
    if kind in PATCHES and all(type(cmd[k]) is int and 0 <= cmd[k] < size
                                                         for k, size in (("x", 12), ("y", 16))):
        return constants["OBJ_YARD_PLACE_QUEEN" if kind == "place_queen" else "OBJ_YARD_VIEWPORT"]
    if kind in ("save", "load") and cmd["path"] == "A.ANT":
        return menu(kind, ("save", "load"))
    if kind in WEIGHTS:
        weights = cmd["weights"]
        if (isinstance(weights, list) and len(weights) == 3 and
                all(type(v) is int and 0 <= v <= 65535 for v in weights) and sum(weights) == 65535):
            return constants["OBJ_" + kind.split("_")[0].upper() + "_TRIANGLE"]
    if kind == "speed":
        return menu(cmd["speed"], SPEEDS)
    if kind == "plane":
        return menu(cmd["plane"], PLANES)
    if kind == "map_mode" and cmd["mode"] in SCENTS:
        return constants["OBJ_MAP_" + cmd["mode"].upper()]
    if kind == "open":
        if cmd["window"] == "yard":
            return menu(cmd.get("mode", "yard"), YARD)
        return menu(cmd["window"], ("map", "history", "edit", "behavior", "caste", "info"))
    if kind in ("behavior", "caste"):
        first = constants["OBJ_" + kind.upper() + "_FIRST_PRESET"]
        if cmd["preset"] == "automatic":
            return first - 2
        if type(cmd["preset"]) is int and 0 <= cmd["preset"] <= 2:
            return first + cmd["preset"]
    if kind == "recruit" and type(cmd["count"]) is int and cmd["count"] == 1000:
        return constants["EVENT_SCAN_RECRUIT_THOUSAND_SHORTCUT"]
    if kind == "tool" and cmd["tool"] in ("magnify", *TOOLS):
        sub = cmd.get("subtype")
        if sub is None or (type(sub) is int and cmd["tool"] != "magnify" and
                           0 <= sub <= (4 if cmd["tool"] == "scent" else 1)):
            return 7  # ProcEditEvent -> EditToolsMenu
    if kind == "close" and cmd["window"] in ("map", "history", "yard", "info"):
        return events.WINDOWS[cmd["window"]]
    if kind in ("walk", "dig", "experiment", "experiment_alt", "inspect", "exchange", "spider_walk", "spider_target",
                *INTERACTIONS) and all(type(cmd[k]) is int and 0 <= cmd[k] < size
                                         for k, size in (("x", 128), ("y", 64))):
        return 4  # ProcEditEvent's Edit viewport selection
    raise ValueError(f"Unsupported logical-v2 command {cmd}")


def prepare(scenario):
    def uint(v, bound=2**32):
        return type(v) is int and 0 <= v < bound

    n = scenario["steps"]
    seeds = scenario["seeds"]
    commands = scenario["commands"]
    if (set(scenario) - {"profile", "steps", "seeds", "commands", "description"} or
            not isinstance(scenario.get("description", ""), str) or set(seeds) != {"S", "R", "startup_ticks"} or
            scenario["profile"] != "logical-v2" or not uint(n, 1000000) or not n or
            not uint(seeds["S"], 65536) or not seeds["S"] or not uint(seeds["R"]) or
            len(seeds["startup_ticks"]) != 3 or not all(uint(t) for t in seeds["startup_ticks"]) or
            not commands or commands[0] not in [{"command": "new_game", "game": g} for g in GAMES]):
        raise ValueError("Require logical-v2 new game, positive step count and explicit S, R and three seed samples")
    previous = (0, 0)
    constants = ids()
    fields = {"speed": {"speed"}, "plane": {"plane"}, "map_mode": {"mode"},
              "open": {"window"}, "close": {"window"}, "pause": set(), "silly": set(),
              "behavior": {"preset"}, "caste": {"preset"}, "recruit": {"count"}, "tool": {"tool"},
              "queen_placement_mode": {"mode"}, "mating_flight": set(), "cheat": {"name"},
              "save": {"path"}, "load": {"path", "discard"}, "new_game": {"game", "on_game_over"},
              **dict.fromkeys(WEIGHTS, {"weights"}), **dict.fromkeys(WARNINGS, {"percent"})}
    fields.update(dict.fromkeys(WINDOW_ACTIONS, set()))
    fields.update({"quit_cancel": set(), "quit": {"discard"}, "release": {"all"},
                   "edit_scent": {"layer"}, "switch_tools": {"window", "experimental"},
                   "center_tile": {"x", "y"}, "info_link": {"x", "y", "resource"},
                   "info_popup": {"x", "y", "resource"}})
    fields.update(dict.fromkeys((*PLAYER_KEYS, *SPIDER_KEYS, "focus_player"), set()))
    fields.update(dict.fromkeys(("walk", "dig", "experiment", "experiment_alt", "inspect", "exchange", "spider_walk", "spider_target",
                                *PATCHES, *INTERACTIONS), {"x", "y"}))
    selected = None
    game = commands[0]["game"]
    files = []
    for index, cmd in enumerate(commands[1:], 1):
        kind = cmd.get("command")
        if kind == "cheat":
            fields[kind] = {"name", "color"} if cmd.get("name") in ("add_ants", "remove_ants") else {"name"}
        allowed = {"command", "after_step", "idle_passes"} | fields.get(kind, set())
        if kind == "tool":
            allowed.add("subtype")
        if kind == "open" and cmd.get("window") == "yard":
            allowed.add("mode")
        if kind not in fields or set(cmd) - allowed or not fields[kind] <= cmd.keys() or "after_step" not in cmd:
            raise ValueError(f"Unknown or incomplete logical command {cmd}")
        when = cmd["after_step"], cmd.get("idle_passes", 0)
        if kind == "quit" and (cmd is not commands[-1] or when != (n, 0) or cmd["discard"] is not True):
            raise ValueError("Quit requires a terminal discard after the last snapshot")
        if not uint(when[0], n + (kind == "quit")) or not uint(when[1], 4097) or when < previous:
            raise ValueError(f"Invalid or out-of-order boundary {when}")
        previous = when
        code(cmd, constants)
        if kind == "new_game" and (cmd is not commands[-1] or when != (n - 1, 0)):
            raise ValueError("The end-game chooser must be armed on the final pass")
        if kind in ("mating_flight", "queen_become_worker", "queen_placement_mode", *PATCHES) and commands[0]["game"] != "full":
            raise ValueError(f"{kind} requires Full Game")
        if kind.startswith("spider_") and commands[0]["game"] == "experimental":
            raise ValueError("Spider control requires a player")
        if kind == "relocate_after_death" and any(c.get("after_step") == when[0] for c in commands[index+1:]):
            raise ValueError("Arm relocation last at this step")
        if kind in ("save", "load"):
            if ((kind == "save" and files) or
                    (kind == "load" and (files != ["save"] or cmd["discard"] is not True))):
                raise ValueError("Only one fresh save and a subsequent discard-and-load are admitted")
            files.append(kind)
        if kind == "switch_tools":
            if game not in ("quick", "experimental") or cmd["experimental"] == (game == "experimental"):
                raise ValueError("Invalid Quick/Experimental switch")
            game = "experimental" if cmd["experimental"] else "quick"
            selected = None
        if kind == "tool":
            selected = cmd["tool"]
        if kind in ("alarm_toggle", "center", "ant_help", "release") and game == "experimental":
            raise ValueError("Player commands require an active player")
        if ((kind in ("tool", "experiment", "experiment_alt", "inspect") and game != "experimental") or
                (kind == "inspect" and selected != "magnify") or
                (kind == "experiment_alt" and selected not in ("wall", "food")) or
                (kind == "experiment" and selected in (None, "magnify"))):
            raise ValueError("Select an Experimental tool before applying it")
    # The only V3 template is a terminal exit. No PIC events or gestures.
    return (seeds["S"], seeds["R"]), {"schema": events.V2, "commands": [
        {"command": "end_replay", "when": {"event": "step", "step": n}}]}


def far_symbols(build_report):
    if build_report is None:
        symbols = json.loads((ROOT / "layout/symbols.json").read_text())["code"]
        return {k: (v["seg"], v["off"]) for k, v in symbols.items()}
    path = ROOT / json.loads(build_report.read_text())["link"]["candidate_executable"]["path"]
    result = {}
    for seg, off, key in re.findall(
            r"^\s*([0-9A-F]{4}):([0-9A-F]{4})\s+(?:Res|Ovl)\s+[_@](\w+)\b",
            path.with_name("SOURCE.MAP").read_text(encoding="latin1"), re.M):
        result.setdefault(key, (int(seg, 16), int(off, 16)))
    return result


def bind(scenario, memory, base, image, build_report, cited_sites=()):
    profile = json.loads(PROFILE.read_text())
    addresses = image.binding.addresses
    offsets = struct.unpack_from("<4h", memory, base + addresses["game_speed_delay_table"])
    if list(offsets) != profile["time"]["offsets"]:
        raise ValueError(f"Unexpected DOS speed offsets {offsets}")
    symbols = far_symbols(build_report)
    constants = ids()
    raw = exe.load()
    claims = {c["name"]: c for module in json.loads((ROOT / "layout/manifest.json").read_text())[
        "modules"].values() for c in module.get("claims", ())}

    def linear(name):
        seg, off = symbols[name]
        return base + seg * 16 + off

    def far(name):
        seg, off = symbols[name]
        return (seg + base // 16) << 16 | off

    if build_report is None:
        runtime = json.loads((ROOT / "layout/symbols.json").read_text())["runtime"]["_exit"]
        symbols["exit"] = (runtime["seg"], runtime["off"])
    # win_Events reads the translated slot's private pending byte in DGROUP.
    # Require the same displacement at win_GetEvent's test and clear.
    flag = decode.single((ins for ins in decode.instructions(memory, linear("win_Events"))
                          if ins.bytes[0] == 0xa0), "pending event")
    offset = flag.bytes[1:]
    get = decode.instructions(memory, linear("win_GetEvent"))
    for op in (b"\x80\x3e", b"\xc6\x06"):
        decode.single((ins for ins in get if ins.bytes == op + offset + b"\0"), "win_GetEvent flag")
    # kbd_unread_char exchanges AX with the pending word, then stores
    # the previous value in the following word. Check kbd_poll_bios_key
    # reads the same private buffer in each build.
    unread = decode.instructions(memory, linear("kbd_unread_char"))
    slot = decode.single((i for i in unread if i.bytes[:2] == b"\x87\x06"), "keyboard pushback")
    key_offset = int.from_bytes(slot.bytes[2:], "little")
    decode.single((i for i in unread if i.bytes == b"\xa3" + struct.pack("<H", key_offset + 2)),
                  "second keyboard slot")
    if memory[linear("kbd_poll_bios_key"):linear("kbd_poll_bios_key")+3] != b"\xa1" + slot.bytes[2:]:
        raise ValueError("Keyboard poll and pushback buffers differ")
    seeds = seed_returns(memory, base, addresses)
    countdown, _, storage = countdown_points(memory, base, addresses, seeds)
    if storage != ("D", base + addresses["timer_wait_countdown_units"]):
        raise ValueError("Countdown storage differs")
    game = scenario["commands"][0]["game"].upper()
    choice = game + "_GAME" if game in ("QUICK", "FULL") else game
    extra = {"T": base + image.binding.runtime["software_tick"][0],
             "pending": base + image.dgroup + int.from_bytes(offset, "little"),
             "pump": far("ui_pump_events_edge_scroll"), "close": far("win_Close"),
             "unread": far("kbd_unread_char"), "keyBuffer": base + image.dgroup + key_offset,
             "setLine": far("list_set_line_selected"), "fileList": constants["OBJ_FILE_SELECT_LIST"],
             "fileWindow": constants["WIN_FILE_SELECT"], "acceptFile": constants["OBJ_FILE_SELECT_ACCEPT"],
             "yardViewport": constants["OBJ_YARD_VIEWPORT"],
             "getRect": far("win_GetObjRect"), "setProx": far("_win_SetProxItem"),
             "quick": constants["OBJ_SCENARIO_" + choice], "patch": constants["OBJ_YARD_PATCH"],
             "toolMenu": constants["WIN_EXPERIMENT_TOOLS_MENU"],
             "firstTool": constants["OBJ_EXPERIMENT_TOOLS_MENU_FIRST_TOOL"],
             "surface": constants["EVENT_MENU_COMMAND_BASE"] | constants["MENU_CMD_SURFACE"],
             "SillySoundsOptionStorage": base + addresses["OptionStates"] + 2*snapshot.OPTION_NAMES.index("silly_sounds"),
             "mini": constants["WIN_MINIMAP"], "magnify": constants["WIN_MAGNIFY"],
             "confirm": constants["WIN_SAVE_CONFIRM"], "cancel": constants["OBJ_SAVE_CONFIRM_CANCEL"],
             "discard": constants["OBJ_SAVE_CONFIRM_DISCARD"],
             "MapY": base + addresses["MapPnt"] + 2, "editTop": base + addresses["editTileRect"] + 2}
    for i, cmd in enumerate(scenario["commands"][1:]):
        if cmd["command"] in ("info_link", "info_popup"):
            extra[f"card{i}"] = cmd["resource"]
    for key in (*VIEW, "mapXsize", "mapYsize", "multiplier", "ELayerMode", "MeDropAlarm",
                "mouse_button_state", "timer_wait_countdown_units", "input_event_ring_state", "window_current_event",
                "editTileRect", "tileWidth", "tileHeight", "MeMode", "CurExpTool",
                "CasteAuto", "ModeAuto", "modeSet", "casteSet", "MeNestStarted", "MeType",
                "FlyAwayB", "casteVerts", "IdealCaste", "ui_pending_menu_item", "gGameNeedsSaving",
                "map_viewport_rect", "yard_screen_origin", "QueenStorageB", "CurYardPnt", "YMapPnt",
                "gfx_screen_width_pixels", "kbd_pointer_suppressed", "text_entry_pending_key",
                "BlackWon", "IsGameOver", "HouseColonies", "ForSaleState", "ColonyTotalRed",
                "YMapPopB", "LayDownQueenMode", "modeVerts", "modeLevels",
                "casteLevels", "ExpSubStates", "MeWarnHealth", "BlkWarnHealth", "cheat_key_count",
                "cheat_code_table", "Starg", "StargLife", "SMode", "MeSMode", "SuserX", "SuserY"):
        if key not in extra:
            extra[key] = base + addresses[key]
    rows = ["LOGICAL " + " ".join(map(str, scenario["seeds"]["startup_ticks"]))]
    rows += [f"{'VIEW' if k in VIEW else 'VAR'} {k} {extra[k]:X}"
             for k in (*VIEW, *sorted(extra.keys() - set(VIEW)))]

    def site(pc, action, label, target=0):
        rows.append(f"SITE {pc:X} {target:X} {action} {label}")

    # Keep offsets in the registry. Check them against the exact original
    # caller and callee, then bind the corresponding call in the selected image.
    for caller, delta, callee, action in profile["waits"]["sites"] + profile["admission"]["sites"]:
        fn = claims[caller]
        target = (json.loads((ROOT / "layout/symbols.json").read_text())["runtime"]["_exit"]
                  if callee == "exit" else claims[callee])
        pc = linear(caller) + int(delta, 16)
        original = fn["seg"] * 16 + fn["off"] + int(delta, 16)
        data = raw.read(fn["unit"], original, 5)
        if caller == "ui_show_alert":  # push cs / call near
            if (data[0] != 0xe8 or original + 3 + struct.unpack("<h", data[1:3])[0] !=
                    target["seg"] * 16 + target["off"] or memory[pc-1:pc+1] != b"\x0e\xe8" or
                    pc + 3 + struct.unpack("<h", memory[pc+1:pc+3])[0] != linear(callee)):
                raise ValueError("Timed alert call differs")
            dest = 0
        else:
            if data != b"\x9a" + struct.pack("<HH", target["off"], target["seg"]):
                raise ValueError(f"Original binding differs at {caller}+{delta}")
            if fn["unit"] == "root" and memory[pc:pc+5] != b"\x9a" + struct.pack("<I", far(callee)):
                raise ValueError(f"Resident call differs at {caller}+{delta}")
            dest = linear(callee)
        site(pc, action, caller + "+" + delta, dest)
    site(linear("ButtonHeld"), "held", "ButtonHeld")
    site(linear("StillDown"), "button", "StillDown")
    for handler, effect in (("UnRecruit", "release"), ("CenterAnt", "center"),
                            ("DoTool", "experiment_alt"),
                            ("DisplayCard", "info_link"), ("PopUpInfoWindow", "info_popup")):
        site(linear(handler), "command-effect", effect)
    site(countdown[1], "countdown", "timer_wait_countdown")
    site(seeds["SeedSRand"], "seedS", "SeedSRand")
    site(seeds["SeedRRand"], "seedR", "SeedRRand")
    site(linear("timer_input_interrupt"), "irq", "INT08")
    site(linear("list_replace_text"), "files", "list_replace_text")
    for name, effect in (("KillSomeAnts", 13), ("AddSomeAnts", 5), ("SubtractFood", 12),
                         ("AddFood", 4), ("MysteryButton", "MysteryButton")):
        site(linear(name), "map-effect", str(effect))
    site(base + image.step_return, "step", "DoAntSim")
    site(linear("DrawSpider"), "spider", "DrawSpider")
    site(decode.instructions(memory, linear("BalloonIsVisible"))[-1].address,
         "balloon", "BalloonIsVisible")
    for name in ("TickCount", "win_GetEvent", "win_Events", "kbd_poll_bios_key"):
        site(linear(name), "poll", name)
    if build_report is None:
        from .logical_hits import probes
        rows.extend(probes(raw, claims, base, addresses, cited_sites))
    for cmd in scenario["commands"][1:]:
        kind = "map" if cmd["command"] == "open" and cmd["window"] == "map" else cmd["command"]
        x, y = cmd.get("x", 0), cmd.get("y", 0)
        if kind == "edit_scent":
            x = EDIT_SCENTS.index(cmd["layer"])
            y = constants["WIN_SCENT_MENU"] + 2 + x
        elif kind == "release":
            x = int(cmd["all"])
        elif kind == "switch_tools":
            x = int(cmd["experimental"])
            y = (constants["WIN_QUICK_GAME_TOOLS_MENU"] + 2 if x else
                 constants["OBJ_EXPERIMENT_TOOLS_MENU_LAST_TOOL"])
        elif kind == "population":
            x = constants["WIN_CASTE_POPULATION"]
        elif kind == "help":
            x = 1
        elif kind == "ant_help":
            x = constants["WIN_ANT_COMMAND_MENU"] + 2 + 5
        elif kind in INTERACTIONS:
            kind = "interact"
        elif kind == "tool":
            x = ("magnify", *TOOLS).index(cmd["tool"])
            if cmd.get("subtype") is not None:
                y = constants[f'WIN_{cmd["tool"].upper()}_TOOL_MENU'] + 2 + cmd["subtype"]
        elif kind in SPIDER_KEYS:
            x = SPIDER_KEYS[kind][1]
            kind = "spider_key"
        elif kind in WARNINGS:
            x = cmd["percent"]
        elif kind in WEIGHTS:
            x, y, _ = cmd["weights"]
        elif kind == "queen_placement_mode":
            x = int(cmd["mode"] == "drop")
        elif kind == "cheat" and cmd["name"] in MAP_CHEATS:
            kind = "map_cheat"
            x, y = MAP_CHEATS[cmd["name"]], int(cmd.get("color") == "black")
        elif kind == "cheat" and cmd["name"] == "mystery":
            kind = "mystery"
        elif kind in ("behavior", "caste"):
            x = 3 if cmd["preset"] == "automatic" else cmd["preset"]
        rows.append(f'AT {cmd["after_step"]} {cmd.get("idle_passes", 0)} {kind} '
                    f'{code(cmd, constants)} {x} {y}')
    return "\n".join(rows + ["END", ""])


def command_result(cmd, before, state):
    kind = cmd["command"]
    if kind == "quit_cancel":
        return before["CurGameType"] == state["CurGameType"] and before["windows"] == state["windows"]
    if kind == "switch_tools":
        return (before["windows"][0] == cmd["window"] and
                (before["CurGameType"], state["CurGameType"]) == ((1, 3) if cmd["experimental"] else (3, 1)))
    if kind == "switch_primary":
        return state["windows"][0] in (("map", "yard") if before["windows"][0] == "edit" else ("edit",))
    if kind in ("center_tile", "center"):
        if kind == "center_tile":
            if before["windows"][0] != "map" or state["windows"][0] != "edit":
                return False
            x, y = cmd["x"], cmd["y"]
        else:
            if before["MeMoveMe"] or state["MapPlane"] != state["MePlane"]:
                return False
            x, y = state["MeLocX"], state["MeLocY"]
        width = 128 if state["MapPlane"] == 1 else 64
        cols, rows = state["edit_view_columns_tiles"], state["edit_view_rows_tiles"]
        return (state["MapPnt"] == min(width-cols, max(0, x-cols//2)) and
                state["MapY"] == min(64-rows, max(0, y-rows//2)))
    if kind in ("info_link", "info_popup", "edit_scent", "ant_help", "help", "minimap", "population"):
        window = "info" if kind.startswith("info_") else "map" if kind == "population" else "edit"
        return before["windows"][0] == state["windows"][0] == window
    if kind in ("alarm_toggle", "release"):
        return before["CurGameType"] == state["CurGameType"] != 3
    if kind == "new_game":
        return state["CurGameType"] == before["CurGameType"]  # armed, consumed at W
    if kind == "pause":
        return state["GamePaused"] == (before["GamePaused"] ^ 1)
    if kind == "speed":
        return state["GameSpeed"] == SPEEDS.index(cmd["speed"])
    if kind == "plane":
        return state["MapPlane"] == state["MapMode"] == PLANES.index(cmd["plane"])
    if kind == "map_mode":
        selected = 4 + SCENTS.index(cmd["mode"])
        return state["MapMode"] == (1 if before["MapMode"] == selected else selected)
    if kind in ("open", "close"):
        window = cmd["window"]
        if kind == "close":
            return window in before["windows"] and window not in state["windows"]
        return window in state["windows"] and (window != "yard" or
            state["MapPlane"] == state["MapMode"] == 0 and state["YardMode"] == YARD.index(cmd.get("mode", "yard")))
    if kind in ("tool", "experiment", "experiment_alt", "inspect"):
        return state["CurGameType"] == 3 and state["windows"][0] == "edit"
    if kind in ("behavior", "caste"):
        return state["windows"][0] == kind
    if kind in WEIGHTS:
        return state["windows"][0] == kind.split("_")[0]
    if kind in WARNINGS:
        return state["windows"][0] == "edit"
    if kind == "cheat":
        return (before["windows"][0] == "map" if cmd["name"] in (*MAP_CHEATS, "mystery")
                else before["CurGameType"] == state["CurGameType"])
    if kind == "spider_target_begin_or_cancel":
        return ((before["CurGameTool"] == -1 and state["CurGameTool"] == 11 and state["GamePaused"] == 1)
                or (before["CurGameTool"] == 11 and state["CurGameTool"] == -1))
    if kind == "spider_target":
        return before["CurGameTool"] == 11 and state["CurGameTool"] == -1
    if kind in (*SPIDER_KEYS, "spider_walk"):
        return before["CurGameType"] != 3 and state["CurGameTool"] == before["CurGameTool"]
    if kind in ("save", "load"):
        return kind == "save" or state["GamePaused"] == 1
    if kind == "relocate_after_death":
        return state["CurGameType"] == 2 and not state["GamePaused"]
    if kind in ("mating_flight", "queen_placement_mode", *PATCHES):
        return state["windows"][0] == "yard" and state["CurGameType"] == 2
    if kind == "recruit":
        return state["CurGameType"] != 3 and cmd["count"] == 1000
    if kind == "focus_player":
        return (before["windows"][0] == "edit" and state["CurGameType"] != 3 and
                state["MapPlane"] == state["MePlane"] and
                0 <= state["MeLocX"] - state["MapPnt"] < state["edit_view_columns_tiles"] and
                0 <= state["MeLocY"] - state["MapY"] < state["edit_view_rows_tiles"])
    if kind == "queen_become_worker":
        return state["CurGameType"] == 2 and state["MePlane"] == 2
    if kind == "exchange_begin_or_cancel":
        return (before["CurGameTool"], state["CurGameTool"]) in ((-1, 10), (10, -1))
    if kind == "exchange":
        return before["CurGameTool"] == 10 and state["CurGameTool"] == -1
    if kind in ("walk", "dig", *INTERACTIONS):
        x = cmd["x"]
        if before["MapPlane"] >= 2 and cmd["y"] < 2:
            x = min(62, max(1, x))
        return (state["MeCmd"], state["MeMoveMe"], state["MeGoalPlane"], state["MeGoalX"],
                state["MeGoalY"]) == (INTERACTIONS.get(kind, 2 if kind == "dig" else 0),
                                      1, before["MapPlane"], x, cmd["y"])
    return kind == "silly" and state["SillySoundsOptionStorage"] == (before["SillySoundsOptionStorage"] ^ 1)


def signed32(v):
    return (v + 2**31) % 2**32 - 2**31


def schedule(scenario, trace):
    """Check all step, phase, command, pump and clock decisions against the game rule."""
    profile = json.loads(PROFILE.read_text())
    offsets = profile["time"]["offsets"]
    waits = {f"{name}+{delta}" for name, delta, _, _ in profile["waits"]["sites"]}
    waits.add("timer_wait_countdown")
    commands = scenario["commands"][1:]
    ticks, pumps, visibility = Counter(), Counter(), Counter()
    passes, applied, samples = [], [], []
    now = completed = 0
    quitting = bool(commands and commands[-1]["command"] == "quit")
    initial = current = active = quick = None

    def require(ok):
        if not ok:
            raise ValueError(f"Unexpected logical transition at T={now}, step {completed}: {line}")

    def state(values):
        step, number, t, *data = values
        require(step == completed and t == now and number > 0 and len(data) >= len(VIEW))
        windows = [events.WINDOW_NAMES.get(k, k) for k in data[len(VIEW):]]
        return dict(zip(VIEW, data), windows=windows)

    for line in trace.read_text().splitlines():
        tag, *fields = line.split()
        if tag == "T":
            step, number, t = map(int, fields[:3])
            label = fields[3]
            require(label in waits and step == completed and t == now + 1)
            if label == "main+2e3":
                require(number == len(passes) and not active and passes and "final" not in passes[-1])
                passes[-1]["pumps"].append(t)
            ticks[label] += 1
            now = t
            continue
        values = list(map(int, fields))
        if tag == "Z":
            require(values[:2] == [len(samples), 0])
            samples.append(values[2])
        elif tag == "Q":
            require(quick is None and values == [now] and
                    ticks == {"IBMInitStuff+3bd": 72, "ShowIntro+249": 720, "PictureDialog+18f": 270})
            quick = now
        elif tag == "X":
            step, number, t, x, y = values
            require(applied and commands[len(applied)-1]["command"] == "relocate_after_death"
                    and "selection_tick" not in applied[-1] and step == completed
                    and number == len(passes) == applied[-1]["pass"] and t == now)
            cmd = commands[len(applied)-1]
            require((x, y) == (cmd["x"], cmd["y"]))
            applied[-1]["selection_tick"] = now
        elif tag == "G":
            step, number, t, house, sale, red, score = values
            require(applied and commands[-1]["command"] == "new_game" and "victory" not in applied[-1]
                    and completed == step == scenario["steps"] - 1 and number == len(passes) and now == t
                    and initial["CurGameType"] == GAMES.index("full") and sale and red == 0)
            applied[-1]["victory"] = dict(house_colonies=house, for_sale=sale, red_colonies=red,
                                          score=score, score_tick=t)
        elif tag == "W":
            step, number, t, game, won = values
            require(applied and commands[-1]["command"] == "new_game" and "outcome" not in applied[-1]
                    and completed == step == scenario["steps"] - 1 and number == len(passes) and now == t
                    and game == initial["CurGameType"] and won in (0, 1))
            require(("victory" in applied[-1]) == (game == GAMES.index("full") and bool(won)))
            applied[-1]["outcome"] = dict(chooser_tick=t, black_won=bool(won))
        elif tag == "H":
            require(quick is not None and not passes and initial is None)
            initial = current = state(values)
            require(initial["CurGameType"] == GAMES.index(scenario["commands"][0]["game"]))
        elif tag == "A":
            i, step, idle, number, t = values
            require(i == len(applied) and not active and step == completed and number == len(passes)+1 and t == now)
            cmd = commands[i]
            require(step == cmd["after_step"] and idle == cmd.get("idle_passes", 0))
            require(idle == (passes[-1]["idle"]+1 if passes and passes[-1]["completed"] == step else 0))
            active = {"command_index": i+1, "pass": number, "start": t}
        elif tag == "J":
            require(quitting and active and len(applied)+1 == len(commands) and
                    completed == scenario["steps"] and passes[-1].get("final") is not None and
                    values == [completed, len(passes)+1, now, 0])
            applied.append(dict(active, end=now, exit_status=0))
            active = None
        elif tag == "D":
            after = state(values)
            require(active and values[1] == active["pass"] and command_result(commands[len(applied)], current, after))
            applied.append(dict(active, end=now, result=after))
            active, current = None, after
        elif tag == "P":
            require(not active and values[1] == len(passes)+1 and (not passes or "final" in passes[-1]))
            current = state(values)
            require(current["main_cycle_phase"] == len(passes) % 64)
            run = not current["GamePaused"] or bool(current["MeMoveMe"] and current["CurGameTool"] < 10)
            idle = passes[-1]["idle"]+1 if passes and passes[-1]["completed"] == completed else 0
            passes.append(dict(number=len(passes)+1, completed=completed, idle=idle,
                               start=now, state=current, run=run, pumps=[]))
        elif tag == "E":
            row = passes[-1]
            require(values[1] == len(passes) and row["run"] and "step" not in row and "final" not in row)
            if (applied and applied[-1]["pass"] == len(passes) and
                    commands[len(applied)-1]["command"] == "relocate_after_death"):
                require("selection_tick" in applied[-1])
            current = state(values)
            completed += 1
            if completed == scenario["steps"] and commands and commands[-1]["command"] == "new_game":
                require(applied and "outcome" in applied[-1] and current["CurGameType"] == GAMES.index("quick"))
            row.update(step=completed, snapshot=now)
        elif tag == "F":
            row = passes[-1]
            require(values == [completed, len(passes), now] and "final" not in row and
                    ("step" in row) == row["run"])
            speed = row["state"]["GameSpeed"]
            deadline = signed32(3 * row["start"] + (offsets[speed] if row["run"] else 0))
            charged = row["pumps"]
            if current["GameSpeed"] == 3 and current["main_cycle_phase"] & 3:
                require(not charged)
            else:
                require(charged and all(signed32(3*t) < deadline for t in charged[:-1])
                        and signed32(3*now) >= deadline)
            row["final"] = now
            pumps[f"{SPEEDS[speed]}/{'step' if row['run'] else 'idle'}/{len(charged)}"] += 1
        elif tag in ("V", "B"):
            require(values[0] == completed)
            visibility["spider_draws" if tag == "V" else
                       "balloon_visible" if values[2] else "balloon_hidden"] += 1
        else:
            require(False)
    require(initial and not active and len(applied) == len(commands) and
            samples == scenario["seeds"]["startup_ticks"] and completed == scenario["steps"] and
            len(passes) and passes[-1].get("step") == completed and ("final" in passes[-1]) == quitting)
    return dict(quick_at=quick, initial=initial, startup_ticks=samples, commands=applied, passes=passes,
                ticks=dict(ticks), pump_counts=dict(pumps), visibility=dict(visibility))


def statement_tapes(data):
    """Keep the original ordered tape byte-for-byte when extending the probe set."""
    tapes = {"line_hits": bytearray(), "extra_line_hits": bytearray()}
    for line in data.splitlines(keepends=True):
        key = "extra_line_hits" if line.rstrip().endswith(b":extra") else "line_hits"
        tapes[key].extend(line)
    result = {}
    for key, tape in tapes.items():
        result[key] = tape.decode("ascii")
        result[key + "_sha256"] = hashlib.sha256(tape).hexdigest()
    return result


def verify(scenario, out):
    trace = out / "guest/logical.log"
    log = schedule(scenario, trace)
    steps = [p for p in log["passes"] if p["run"]]

    def checked():
        for snapshot in compare.sequence(out / "snapshots.jsonl"):
            row = steps[snapshot["tick"] - 1]
            t = row["snapshot"]
            clock = snapshot["clocks"]
            if (clock["software_tick"] != t or clock["bios_tick"] != (0xc0058 + t) % 0x1800b0 or
                    clock["outer_iteration"] != row["number"] or
                    clock["outer_phase"] != row["state"]["main_cycle_phase"]):
                raise ValueError(f"Snapshot clocks differ at step {row['step']}")
            yield snapshot

    result = invariants.report(checked(), inputs=("independent_scheduling", "controlled_external_inputs"))
    capture.write_json(out / "invariants.json", result)
    capture.write_json(out / "schedule.json", log)
    failed = {k: v["violations"] for k, v in result["checks"].items() if v["violations"]}
    hard = [k for k in failed if result["checks"][k]["scope"] != "hypothesis"]
    if hard or result["observations"] != scenario["steps"]:
        raise ValueError(f"Failed snapshot checks {hard}, see {out / 'invariants.json'}")
    lines = out / "guest/logical-lines.log"
    supplemental = statement_tapes(lines.read_bytes()) if lines.is_file() else {}
    return dict(**supplemental, clock_contract="logical-v2", scenario=scenario, profile_sha256=capture.sha(PROFILE),
                logical_trace_sha256=capture.sha(trace), schedule_sha256=capture.sha(out / "schedule.json"),
                invariants_sha256=capture.sha(out / "invariants.json"), hypothesis_violations=failed,
                passes=len(log["passes"]), first_tick=steps[0]["snapshot"], last_tick=steps[-1]["snapshot"],
                ticks=log["ticks"], pump_counts=log["pump_counts"], visibility=log["visibility"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--observer", type=Path, required=True)
    parser.add_argument("--build-report", type=Path)
    parser.add_argument("--host-seconds", type=int, default=300)
    args = parser.parse_args()
    receipt = semantic.record(args.out, semantic=args.scenario, observer=args.observer,
                              build_report=args.build_report, host_seconds=args.host_seconds,
                              logical=True, sound_off=True)
    print(receipt["target"], receipt["steps"], receipt["snapshots_sha256"])


if __name__ == "__main__":
    main()
