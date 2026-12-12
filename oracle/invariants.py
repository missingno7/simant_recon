"""Check source-backed snapshot properties and explicit census hypotheses."""
import argparse
from collections import Counter
import json
from pathlib import Path

from .compare import differences, field_name, observations, sequence
from .snapshot import PLANES
from .verification import CONTROLLED, INPUTS, describe as verification

ANT = "evidence/semantic/ant-model/fields.json"
WORLD = "evidence/semantic/world-model/fields.json"
CENSUS = "src/simulation/food_water_counts.c::CountAnts"
LOAD = "src/ui/save_load.c::LoadGame,DoLoadInitializations"
RULES = {
    "list_extent": ("invariant", "src/simulation/ant_lists.c::AddAntToAList,AddAntToBList,AddAntToRList"),
    "live_position": ("invariant", ANT + "::AlistX,BlistX,RlistX"),
    "tombstone_projection": ("invariant", "src/simulation/surface_ants.c::DoAntSimA"),
    "egg_age": ("invariant", ANT + "::AlistT; src/simulation/black_nest.c::SimEggB"),
    "terrain_byte_grid": ("invariant", WORLD + "::MapA,MapB,MapR"),
    "life_byte_grid": ("invariant", WORLD + "::LifeA,LifeB,LifeR"),
    "nest_hole_coordinates": ("ordinary-play", WORLD + "::HoleMapB,HoleMapR"),
    "yard_seed_domain": ("ordinary-play", "src/simulation/world_generation.c::RandYard"),
    "colony_health": ("ordinary-play", ANT + "::HealthB,HealthR"),
    "player_health": ("ordinary-play", "src/simulation/life_tiles.c::SetMyHealth"),
    "food_nonnegative": ("hypothesis", WORLD + "::FoodA,FoodB,FoodR"),
    "population_caste_sum": ("hypothesis", CENSUS),
    "live_caste_census": ("hypothesis", CENSUS),
    "queen_count": ("hypothesis", ANT + "::BlkQueens,RedQueens,QueenStorageB,QueenStorageR"),
    "last_egg_position": ("ordinary-play", "src/simulation/world_generation.c::RandWorld; " +
                          ANT + "::LastBlackEgg,LastRedEgg"),
    "roundtrip_preserved": ("load-boundary", LOAD),
    "roundtrip_pause": ("load-boundary", LOAD),
}

CASTE_GROUPS = ((0,), (1, 2, 3, 5), (6, 7, 9), (4,), (8,), (12,))
LIMITS = {"surface": 1000, "black_nest": 500, "red_nest": 500}


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def live_position(plane, ant):
    """Check list coordinates, including CheatKeys.queen-right-edge."""
    x = ant["x"]
    if not integer(ant["y"], 0, 63):
        return False
    if plane == "surface":
        return integer(x, 0, 127)
    if integer(x, 0, 63):
        return True
    # The cheat accepts even surface coordinates. A head starts at p+2
    # and a tail at p+1. A westward return from 64 leaves the tail at 64.
    if ant["mode"] != 9 or plane != ant["colony"] + "_nest":
        return False
    if ant["direction"] == "E" and ant["caste"] in (12, 13):
        return integer(x, 64, 129 if ant["caste"] == 12 else 128)
    return (ant["caste"] == 13 and integer(x, 64, 64)
            and ant["direction"] in ("SW", "W", "NW"))


def census(snapshot):
    counts = {colony: Counter() for colony in ("black", "red")}
    for row in snapshot["ants"].values():
        for ant in row:
            if ant is not None:
                counts[ant["colony"]][ant["caste"]] += 1
    player = snapshot["player"]
    if player["mode"] == 0:
        counts[player["colony"]][player["caste"]] += 1
    return {colony: [sum(table[caste] for caste in group) for group in CASTE_GROUPS]
            for colony, table in counts.items()}


def check(snapshot):
    """Emit every applicable assertion, including checks whose scope is a hypothesis."""
    expected_caste = census(snapshot)
    for plane in PLANES:
        width = 128 if plane == "surface" else 64
        slots = snapshot["ants"][plane]
        yield "list_extent", plane, len(slots) <= LIMITS[plane], len(slots)
        for i, ant in enumerate(slots):
            if ant is None:
                continue
            path = f"ants.{plane}[{i}]"
            coordinate = [ant["x"], ant["y"]]
            yield "live_position", path, live_position(plane, ant), coordinate
            live = (ant["colony"] != "black" or ant["caste"] != 0 or bool(ant["egg_age"])
                    or bool(ant["fight_frame"]))
            yield "tombstone_projection", path, live and ant["plane"] == plane, ant
            if ant["caste"] == 0 and ant["mode"] != 10:
                yield "egg_age", path, integer(ant["egg_age"], 0, 7), ant["egg_age"]
        for layer in ("terrain", "life"):
            grid = snapshot["world"][layer][plane]
            if layer == "life" and grid is None and snapshot["phase"] == "save":
                continue
            valid = (isinstance(grid, list) and len(grid) == width
                     and all(len(column) == 64 and all(integer(v, 0, 255) for v in column)
                             for column in grid))
            yield f"{layer}_byte_grid", plane, valid, "invalid dimensions or byte"
    for plane in ("black_nest", "red_nest"):
        holes = snapshot["world"]["nest_holes"][plane]
        yield "nest_hole_coordinates", plane, len(holes) == 64 and all(
            integer(x, 0, 126) for x in holes), holes
    seeds = snapshot["yard"]["generation_seeds"]
    yield "yard_seed_domain", "yard.generation_seeds", len(seeds) == 16 and all(
        len(row) == 12 and all(integer(seed, 0, 32767) for seed in row) for row in seeds), "expected 16×12 RRand seeds"
    for colony in ("black", "red"):
        row = snapshot["colonies"][colony]
        caste = row["population_by_caste"]
        yield "colony_health", colony, integer(row["health"], 0, 100), row["health"]
        yield "food_nonnegative", colony, row["food"] >= 0, row["food"]
        yield "population_caste_sum", colony, row["population"] == sum(caste[1:]), [row["population"], caste]
        yield "live_caste_census", colony, caste == expected_caste[colony], [caste, expected_caste[colony]]
        eggs = row["queen_and_eggs"]
        queens = [eggs["queens"], eggs["stored_queens"], caste[5]]
        yield "queen_count", colony, min(queens) >= 0 and queens[0] == queens[2], queens
        tile = eggs["last_egg_tile"]
        yield "last_egg_position", colony, tile == [-1, -1] or all(integer(v, 0, 63) for v in tile), tile
    health, food = snapshot["player"]["health"], snapshot["world"]["surface_food"]
    yield "player_health", "player", integer(health, 0, 100), health
    yield "food_nonnegative", "surface", food >= 0, food


def roundtrip(saved, loaded):
    """Use a SaveRec projection and an immediate post-load observation."""
    if saved["phase"] != "save" or loaded["phase"] != "memory":
        raise ValueError("Round trip requires a save and the immediate post-load memory projection")
    for path in (("ants",), ("world", "terrain"), ("world", "pheromones"),
                 ("yard", "generation_seeds"), ("game", "type"), ("clocks", "game_time")):
        left, right = saved, loaded
        for key in path:
            left, right = left[key], right[key]
        found = next(differences(left, right, path, False, set()), None)
        yield "roundtrip_preserved", field_name(path), found is None, field_name(found[0]) if found else None
    yield "roundtrip_pause", "options.paused", loaded["options"]["paused"] == 1, loaded["options"]["paused"]


def report(rows, saved=None, *, inputs=(CONTROLLED,)):
    counts, violations, first = Counter(), Counter(), {}
    total = 0

    def add(checks, tick):
        for name, location, passed, actual in checks:
            counts[name] += 1
            if not passed:
                violations[name] += 1
                first.setdefault(name, {"tick": tick, "field": location, "actual": actual})

    for row in observations(rows):
        total += 1
        add(check(row), row["tick"])
        if saved is not None:
            add(roundtrip(saved, row), row["tick"])
    if not total:
        raise ValueError("No observations supplied")
    return {"schema": "simant-invariant-report-v1", "observations": total,
            "verification": verification(6, inputs), "checks": {
        name: {"scope": scope, "source": source, "checks": counts[name], "violations": violations[name],
               "first": first.get(name)}
        for name, (scope, source) in RULES.items()}}


def capture_original_roundtrip(preload, out):
    """Observe the original terminal LoadGame RETF with a successful return."""
    from . import capture, decode
    from tools import exe, functions

    capture.hidden_desktop.install()
    out = capture.run.observation_path(out)
    receipt = json.loads((preload / "receipt.json").read_text())
    saved = preload / "guest/A.ANT"
    if receipt["target"] != "original" or receipt["saves"]["A.ANT"] != capture.sha(saved):
        raise ValueError("This capture requires an original new-game-save receipt and A.ANT")
    out.mkdir(parents=True)
    keyboard = capture.run.KEYBOARD_ENVIRONMENT
    try:
        capture.run.KEYBOARD_ENVIRONMENT = capture.keyboard_pin(out)
        image = decode.bind_image()
        boot = out / "binding.scr"
        boot.write_text(f"2500 dump 0 {capture.DUMP_SIZE:X} binding.bin\n2501 exit\n", encoding="ascii")
        binding = out / "binding"
        capture.run_guest(binding, capture.runner_args(binding, boot, 10000, 50, saved_game=saved))
        base = image.load_base((binding / "dump-binding.bin").read_bytes())
        row = functions.get("LoadGame")
        entry = row["seg"] * 16 + row["off"]
        code = exe.load().read(row["unit"], entry, row["size"])
        instructions = decode.instructions(code, 0, len(code))
        returns = [ins.address for ins in instructions if ins.bytes == b"\xcb"]
        if returns != [len(code) - 1]:
            raise ValueError("LoadGame does not have a single terminal far return")
        load_return = base + entry + returns[0]
        script = out / "load.scr"
        lines = (capture.ROOT / "dos/scenarios/load-from-save.scr").read_text().splitlines()
        replay = [line for line in lines if line and int(line.split()[0]) < 32000]
        script.write_text("\n".join([f"0 on_exec lin {load_return:X} 1 dump 0 {capture.DUMP_SIZE:X} loaded",
                                     *replay, "32000 exit", ""]), encoding="ascii")
        guest = out / "guest"
        elapsed, _ = capture.run_guest(guest, capture.runner_args(guest, script, 10000, 50, saved_game=saved))
    finally:
        capture.run.KEYBOARD_ENVIRONMENT = keyboard
    registers = json.loads((guest / "exec-loaded.1.json").read_text())["registers"]
    if int(registers["eax"], 16) & 255 != 1:
        raise ValueError("The original load returned unsuccessfully")
    memory = (guest / "exec-loaded.1.bin").read_bytes()
    if image.load_base(memory) != base or memory[load_return - 4:load_return + 1] != code[-5:]:
        raise ValueError("Terminal return does not belong to the independently bound LoadGame")
    persisted = decode.decode_save(saved.read_bytes())
    loaded = image.binding.decode(memory)
    capture.write_json(out / "saved.json", persisted)
    capture.write_json(out / "loaded.json", loaded)
    result = report([loaded], persisted)
    result.update(save_sha256=capture.sha(saved), guest_wall_seconds=elapsed)
    capture.write_json(out / "invariants.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshots", nargs="?", type=Path)
    parser.add_argument("--roundtrip-from", type=Path, help="Pre-load save projection for an immediate load observation")
    parser.add_argument("--capture-roundtrip", type=Path, metavar="ORIGINAL_CAPTURE",
                        help="Replay LoadGame on the original using A.ANT from a prior capture")
    parser.add_argument("--out", type=Path, help="Scratch directory for a live round trip")
    parser.add_argument("--inputs", choices=INPUTS, action="append",
                        help="Declare input provenance for a supplied snapshot stream")
    args = parser.parse_args()
    if args.capture_roundtrip:
        if not args.out or args.snapshots or args.roundtrip_from:
            parser.error("--capture-roundtrip requires --out and has its own snapshots")
        result = capture_original_roundtrip(args.capture_roundtrip, args.out)
    else:
        if not args.snapshots or args.out:
            parser.error("Provide a snapshot stream or --capture-roundtrip with --out")
        saved = None
        if args.roundtrip_from:
            saved, = observations(sequence(args.roundtrip_from))
        if not args.inputs:
            parser.error("Provide --inputs for supplied snapshots")
        result = report(sequence(args.snapshots), saved, inputs=args.inputs)
    print(json.dumps(result, indent=2))
    return int(any(row["violations"] and row["scope"] != "hypothesis" for row in result["checks"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
