"""Directed Life and terrain probes on the hash-locked DOS animation bodies."""

import argparse
from pathlib import Path
from types import SimpleNamespace

from oracle.capture import write_json
from oracle.conditional import State, tools


MAP_SIZE = 64 * 64
SYMBOLS = ("MePlane", "MeLocX", "MeLocY", "MeType", "MeDir", "MeMode",
           "MeEgg", "MeNestStarted", "MeHealth", "BpopT", "BlkQueens",
           "ListIndexB", "TilesDugB", "LastThemeSong")


def original(target):
    b = tools()
    exe = b.exe.load()
    pair = SimpleNamespace(function=b.functions.get(target), vectors={
        b.exe.MANAGER_SEG * 16 + row.offset: row for row in exe.vectors})
    return b.Machine(pair)


def probe(target, args, plane, dirt, *, music_done=True, fixture=None):
    b = tools()
    vm = original(target)
    state = State(vm)
    x, y = 20, 20
    me_type = 0x60 if fixture == "queen_tail" or target == "YellowBirth" and args[-1] == 1 else 0x10
    for symbol, value in {"MePlane": plane, "MeLocX": x, "MeLocY": y,
                          "MeType": me_type, "MeDir": 2, "MeHealth": 37,
                          "BpopT": 2, "ListIndexB": 0, "CastePopB": 0,
                          "BlkQueens": 0, "TilesDugB": 0, "TileTotXB": 0,
                          "TileTotYB": 0, "MeMode": 0, "MeColor": 0,
                          "MeNestStarted": 0, "MeEgg": 0,
                          "simulation_lfsr_state": 0x1234,
                          "OptionStates": 0}.items():
        state.store(symbol, value)
    state.store("OptionStates", 1, offset=2)
    state.store("CastePopB", 1, offset=8)
    regions = {name: b.symbol_address(name) for name in ("MapA", "MapB", "LifeA", "LifeB")}
    initial = {name: bytes([0x50 if name == "MapA" else
                            (0x20 if dirt else 0) if name == "MapB" else 0]) * MAP_SIZE
               for name in regions}
    if fixture in ("queen_tail", "occupied_neighbor"):
        clear_x = 19 if fixture == "queen_tail" else 21
        terrain = bytearray(initial["MapB"])
        terrain[x * 64 + y] = terrain[clear_x * 64 + y] = 0
        initial["MapB"] = bytes(terrain)
        if fixture == "occupied_neighbor":
            life = bytearray(initial["LifeB"])
            life[clear_x * 64 + y] = 0x12
            initial["LifeB"] = bytes(life)
    state.writes.extend((regions[name], data) for name, data in initial.items())
    elapsed = 0

    def clock(_vm, _args):
        return elapsed, 0

    def delay(_vm, data):
        nonlocal elapsed
        elapsed += data[0] * 3

    def no_op(_vm, _args):
        return None

    # App state, Life, path selection, dig commands, terrain, and queen
    # insertion execute DOS bytes. Only external UI/audio/clock services are
    # modeled. Keep the RNG plant explicit for insanity at its initial tile.
    callbacks = {name: b.Callback(words, no_op) for name, words in {
        "DoEditUpdateDraw": 0, "DoEditAndMapUpdateDraw": 0, "GotoMyAnt": 0,
        "myBeginSound": 3, "myBeginSong": 2, "win_FlushEvents": 0,
        "YellowDialog": 2, "SetSimCursor": 1, "WinPrintf": 2,
    }.items()}
    callbacks.update({
        "MacTickCount": b.Callback(0, clock),
        "TickCount": b.Callback(0, lambda _vm, _args: (elapsed // 3, 0)),
        "myDelay": b.Callback(2, delay),
        "mySongIsDone": b.Callback(0, lambda _vm, _args: int(music_done or elapsed > 120)),
        "mySoundIsDone": b.Callback(0, lambda _vm, _args: 1),
        "win_Events": b.Callback(0, lambda _vm, _args: 0),
        "win_IsWinInFront": b.Callback(0, lambda _vm, _args: 0, register_args=("ax",)),
        "DigMyTile": b.Callback(3),
        "SetLife": b.Callback(4),
        "SetMap": b.Callback(4),
        "RRand": b.Callback(1, lambda vm, _args: vm.state["offsets"].pop(0)),
    })
    case = b.Case(target, args=args, writes=state.writes, callbacks=callbacks,
                  state={"offsets": ([3, 3] if fixture == "queen_tail" else [3, 6])
                         + [3, 3] * 32}, return_kind="void")
    result = vm.run(case)
    changes = {}
    for name, address in regions.items():
        after = vm.read(address, MAP_SIZE)
        changes[name] = [[i // 64, i % 64, old, new]
                         for i, (old, new) in enumerate(zip(initial[name], after, strict=True))
                         if old != new]
    return {"target": target, "args": args, "dirt": dirt, "music_done_at_first_check": music_done,
            "modeled_elapsed_mac_ticks": elapsed, "final_grid_changes": changes,
            "final_words": {name: vm.word(b.symbol_address(name)) for name in SYMBOLS},
            "calls": [call for call in result["raw_trace"] if call["name"] in
                      ("SetLife", "SetMap", "DigMyTile", "RRand", "myBeginSong", "YellowDialog")]}


def theme_probe(now, variant, last_tick=100):
    b = tools()
    vm = original("TryAntTheme")
    state = State(vm)
    state.store("LastThemeTime", last_tick, 4)
    state.store("LastThemeSong", variant)
    case = b.Case("TryAntTheme", writes=state.writes, return_kind="void", callbacks={
        "TickCount": b.Callback(0, lambda _vm, _args: (now, 0)),
        "myBeginSong": b.Callback(2, lambda _vm, _args: None),
    })
    trace = vm.run(case)["raw_trace"]
    return {"now": now, "initial_last_tick": last_tick, "initial_variant": variant,
            "last_tick": int.from_bytes(state.load("LastThemeTime", 4), "little"),
            "variant": vm.word(b.symbol_address("LastThemeSong")),
            "song_requests": [row["args"] for row in trace if row["name"] == "myBeginSong"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    cases = {
        "fight_combat_clear": ("AnimYellowFight", [2, 20, 20, 2, 0x70, 0], 2, False),
        "fight_combat_dirt": ("AnimYellowFight", [2, 20, 20, 2, 0x70, 0], 2, True),
        "fight_kind2": ("AnimYellowFight", [1, 20, 20, 2, 0x10, 2], 1, False),
        "fight_flicker": ("AnimYellowFight", [1, 20, 20, 2, 0x10, 10], 1, False),
        "insanity_clear": ("AnimYellowInsane", [2, 20, 20, 2, 0x10], 2, False),
        "insanity_dirt": ("AnimYellowInsane", [2, 20, 20, 2, 0x10], 2, True),
        "birth_respawn": ("YellowBirth", [2, 20, 20, 0x10, 0], 2, False),
        "birth_replacement": ("YellowBirth", [2, 18, 20, 0x10, 1], 2, True),
    }
    results = {name: probe(*case, music_done=name != "fight_kind2") for name, case in cases.items()}
    results["fight_kind2_song_complete"] = probe(*cases["fight_kind2"])
    results["insanity_queen_tail"] = probe(
        "AnimYellowInsane", [2, 20, 20, 2, 0x60], 2, True, fixture="queen_tail")
    results["insanity_occupied_neighbor"] = probe(
        *cases["insanity_dirt"], fixture="occupied_neighbor")
    write_json(args.out, {"oracle_sha256": tools().exe.load().sha256, "cases": results,
                          "theme_threshold": [theme_probe(now, 2) for now in (7299, 7300, 7301)]})


if __name__ == "__main__":
    main()
