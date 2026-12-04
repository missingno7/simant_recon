"""Run a bounded DOS decision with individually supplied random results."""
import argparse
from .verification import CONTROLLED, INPUTS, describe as verification
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

from .snapshot import DIRECTIONS, TREE, ant_lists, unpack_type

ROOT = Path(__file__).resolve().parents[1]
# Each supported branch uses reduced draws, in DOS order. Reproduce is outside
# the initial yard fixture: it would add two SGRand pairs and sign draws.
PRIMITIVES = {"SRand1": None, "RRand": None,
              **{f"SRand{size}": size for size in (2, 8, 16, 32, 64, 256)}}
PEERS = {
    "DoAntSimA": ("SimEggA",),
    "SimColonies": ("MaintainSwarm", "GetNearbyPatches", "Reproduce"),
}
ROLE_SITES = {
    ("DoAntSimA", "SRand256"): ("expiration_check",),
    ("DoAntSimA", "SRand32"): ("expiration_health",),
    ("SimEggA", "SRand1"): ("surface_egg_loss",),
    ("GetWinner", "RRand"): ("combat_outcome",),
    ("GetForageDir", "SRand1"): ("inward_heading",) * 4,
    ("GetForageDir", "SRand8"): ("initial_best_heading", "no_trail_turn"),
    ("SGRand", "SRand1"): ("hatch_threshold_first", "hatch_threshold_second"),
    ("SimCat", "SRand16"): ("walk_or_turn", "sit", "appearance"),
    ("SimCat", "SRand64"): ("yard_vocalization",),
    ("SimColonies", "SRand8"): ("black_swarm_wait", "red_swarm_wait"),
    ("SimColonies", "SRand1"): ("black_patch_spread_check", "red_reseed_column", "red_patch_spread_check"),
}


def role_bindings(pair, candidate):
    """Match the actual far return address to the RNG registry's direct call."""
    b = tools()
    registry = json.loads((ROOT / "evidence/semantic/execution-model/rng.json").read_text())
    oracle = b.exe.load()
    if registry["original_oracle_sha256"] != oracle.sha256:
        raise ValueError("RNG registry belongs to a different DOS executable")
    bindings = {}
    for edge in registry["original_edges"]:
        caller, primitive = edge["caller"], edge["callee"]
        roles = ROLE_SITES.get((caller, primitive))
        if roles is None:
            continue
        function = b.functions.get(caller)
        rng = b.symbol(primitive)
        expected = b"\x9a" + b.words(rng["off"], rng["seg"])
        entry = function["seg"] * 16 + function["off"]
        for site, role in zip(edge["sites"], roles, strict=True):
            unit, relative = site.split(":")
            address = int(relative, 16)
            length = 5
            raw = oracle.read(unit, address, length)
            if raw != expected:
                displacement = int.from_bytes(raw[1:3], "little", signed=True)
                if (raw[0] != 0xe8 or oracle.read(unit, address - 1, 1) != b"\x0e"
                        or address + 3 + displacement != rng["seg"] * 16 + rng["off"]):
                    raise ValueError(f"{site}: RNG call signature differs for {role}")
                length = 3
            target = pair.candidate_entries.get(caller)
            if candidate and target is not None and target not in pair.delegate:
                address = target + address - entry
            bindings[address + length] = role
    return bindings


class Draws:
    def __init__(self, rows):
        self.rows = iter(rows)

    def take(self, role, primitive, limit):
        row = next(self.rows, None)
        if row is None or (row["role"], row["primitive"], row["limit"]) != (role, primitive, limit):
            raise ValueError(f"Unexpected draw {role} {primitive}({limit}); next supplied draw: {row}")
        result = row["value"]
        if type(result) is not int or not 0 <= result < limit:
            raise ValueError(f"Out-of-range draw for {row['role']}")
        return result

    def finish(self):
        row = next(self.rows, None)
        if row is not None:
            raise ValueError(f"Unused draw {row['role']}")


def tools():
    if str(ROOT / "tools") not in sys.path:
        sys.path.insert(0, str(ROOT / "tools"))
    import behavior
    return behavior


def prepare(target):
    b = tools()
    function = b.functions.get(target)
    ctx = b.modctx.resolve(func=target)
    if {target, *PEERS.get(target, ())} - {row["name"] for row in ctx.claims}:
        raise ValueError(f"{target}: decision and compiled peers must have exact claims")
    compiled = b.modctx.compile_text(ctx)
    if not compiled.ok:
        raise ValueError(compiled.log)
    obj = b.modctx.read_obj(compiled.obj)
    for name in {target, *PEERS.get(target, ())}:
        result, _ = b.modctx.bind_function(ctx, obj, b.functions.get(name))
        if result is None or not result.exact:
            raise ValueError(f"{name}: current whole-module compilation lacks a strict match")
    public = b.match.public_in(obj, target)[1]
    segment = public["segment"]
    raw = obj.segments[segment]
    binder = b.ExecutionBinder(b.match.Target(function["unit"], b.CODE_SEG, 0, len(raw)),
                               obj, segment, None, ctx.placements_bind, span=(0, len(raw)))
    linked = binder.bind()
    if linked.unbound or len(linked.candidate) != len(raw):
        raise ValueError(f"{target}: unresolved candidate bindings {linked.unbound}")
    entries = {b.match.c_name(row["name"]): b.CODE_SEG * 16 + row["offset"]
               for row in obj.publics + getattr(obj, "local_publics", [])
               if row["segment"] == segment}
    active = {target, *PEERS.get(target, ())}
    delegate = {pc: b.symbol(name) for name, pc in entries.items() if name not in active}
    oracle = b.exe.load()
    return SimpleNamespace(
        function=function, code=linked.candidate, candidate_entry=(b.CODE_SEG, public["offset"]),
        candidate_entries=entries, delegate=delegate,
        vectors={b.exe.MANAGER_SEG * 16 + row.offset: row for row in oracle.vectors},
        identity={"oracle_sha256": oracle.sha256, "object_sha256": b.digest(compiled.obj),
                  "source_sha256": b.digest(ctx.source.read_bytes()),
                  "compiled_entries": sorted(active)})


def packed(ant):
    low = ant["egg_age"] if ant["caste"] == 0 else DIRECTIONS.index(ant["direction"])
    return (128 if ant["colony"] == "red" else 0) | (ant["caste"] << 3) | low


class State:
    """Select the snapshot fields that each directed decision can read or write."""
    def __init__(self, machine):
        self.machine = machine
        self.writes = []

    def store(self, symbol, value, size=2, offset=0):
        self.writes.append((tools().symbol_address(symbol) + offset,
                            (value % (1 << (size * 8))).to_bytes(size, "little")))

    def load(self, symbol, size, offset=0):
        return self.machine.read(tools().symbol_address(symbol) + offset, size)

    def fields(self, tree, value):
        for key, field in tree.items():
            if key not in value:
                continue
            if isinstance(field, dict):
                self.fields(field, value[key])
            else:
                def flatten(item):
                    if isinstance(item, list):
                        for child in item:
                            yield from flatten(child)
                    else:
                        yield item
                data = b"".join(v.to_bytes(field.width, "little", signed=field.signed)
                                for v in flatten(value[key]))
                if len(data) != field.length:
                    raise ValueError(f"{key}: wrong field size")
                self.writes.append((tools().symbol_address(field.symbol), data))

    def observe(self, tree, requested):
        return {key: self.observe(tree[key], value) if isinstance(tree[key], dict) else
                tree[key].read({tree[key].symbol: self.load(tree[key].symbol, tree[key].length)})
                for key, value in requested.items()}

    def ant(self, suffix, ant):
        self.store("ListIndex" + suffix, 1)
        for column, value in zip("XYTMS", (ant["x"], ant["y"], packed(ant), ant["mode"],
                                            ant["scratch"]["value"])):
            self.store(f"{suffix}list{column}", value, 1)
        self.store("Life" + suffix, packed(ant), 1, ant["x"] * 64 + ant["y"])

    def read_ant(self, suffix):
        source = {"ListIndex" + s: self.load("ListIndex" + s, 2) if s == suffix else b"\0\0"
                  for s in "ABR"}
        source.update({s + "list" + col: self.load(s + "list" + col, 1) if s == suffix else b""
                       for s in "ABR" for col in "XYTMS"})
        plane = next(name for name, code in (("surface", "A"), ("black_nest", "B")) if code == suffix)
        return ant_lists(source)[plane]


def evaluate(machine, case):
    b = tools()
    target = case["decision"]
    inputs = case["state"]
    state = State(machine)
    draws = Draws(case["draws"])
    sites = role_bindings(machine.pair, machine.candidate)

    def supply(vm, args, primitive, fixed):
        stack = vm.reg("ss") * 16 + vm.reg("sp")
        return_pc = vm.word(stack) + 16 * vm.word(stack + 2)
        role = sites.get(return_pc)
        if role is None:
            raise ValueError(f"Uncovered {primitive} call site at {return_pc:05X}")
        return draws.take(role, primitive, args[0] if fixed is None else fixed)

    callbacks = {name: b.Callback(int(limit is None),
                                  lambda vm, args, n=name, fixed=limit: supply(vm, args, n, fixed))
                 for name, limit in PRIMITIVES.items()}
    args, return_kind = [], "void"
    request = {}
    if target == "GetWinner":
        args = [packed(ant) for ant in case["combatants"]]
        state.fields(TREE, inputs)
        request = {"score": {"black": {"ants_killed": None}, "red": {"ants_killed": None}},
                   "game": {"black_lost": None, "red_lost": None}}
        return_kind = "u16"
    elif target == "GetForageDir":
        ant = inputs["ants"]["surface"][0]
        args = [ant["x"], ant["y"], DIRECTIONS.index(ant["direction"]), packed(ant)]
        state.fields(TREE, inputs)
        return_kind = "s16"
    elif target == "SimCat":
        state.fields(TREE, inputs)
        ticks = inputs["clocks"]["software_tick"] * 3
        callbacks.update(MacTickCount=b.Callback(0, lambda vm, args: (ticks & 65535, ticks >> 16)),
                         myBeginSound=b.Callback(3, lambda vm, args: None))
        state.store("GlobalKey", 0)
        request = {"creatures": {"cat": inputs["creatures"]["cat"]}}
    elif target == "SimColonies":
        state.fields(TREE, inputs)
        state.store("LayDownQueenMode", 0)
        request = {"yard": inputs["yard"], "score": inputs["score"],
                   "colonies": {col: {"yard_colony_total": None} for col in ("black", "red")}}
    elif target in ("DoAntSimA", "SimEggB"):
        suffix, plane = ("A", "surface") if target == "DoAntSimA" else ("B", "black_nest")
        ant = inputs["ants"][plane][0]
        state.ant(suffix, ant)
        state.fields(TREE, inputs)
        if target == "DoAntSimA":
            for col in ("B", "R"):
                for mode in range(17):
                    state.store(f"Tem{col}ModePop", 0, offset=mode * 2)
        else:
            state.store("Tindex", 0)
            state.store("MakeMe", case["hatch_caste"])
            state.store("OptionStates", 0, offset=10)
            args = [ant["x"], ant["y"]]
            request = {"score": {"black_eggs_died": None}}
    else:
        raise ValueError(f"Unknown decision {target}")
    result = machine.run(b.Case(case["id"], args=args, writes=state.writes,
                                callbacks=callbacks, return_kind=return_kind,
                                observe_at_calls=False))
    draws.finish()
    output = state.observe(TREE, request)
    if target == "GetWinner":
        output["winner"] = unpack_type(result["return"])
    elif target == "GetForageDir":
        output["direction"] = None if result["return"] < 0 else DIRECTIONS[result["return"]]
    elif target == "SimCat":
        output["sounds"] = [row["args"] for row in result["raw_trace"] if row["name"] == "myBeginSound"]
    elif target in ("DoAntSimA", "SimEggB"):
        output["ants"] = {plane: state.read_ant(suffix)}
        output["life_at_ant"] = state.load("Life" + suffix, 1, ant["x"] * 64 + ant["y"])[0]
        if target == "DoAntSimA":
            output["sampled_mode_count"] = int.from_bytes(
                state.load("TemBModePop", 2, ant["mode"] * 2), "little")
    return output


def draw(role, primitive, limit, value):
    return {"role": role, "primitive": primitive, "limit": limit, "value": value}


def directed_cases():
    worker = {"colony": "black", "caste": 2, "direction": "E"}
    red = {**worker, "caste": 6, "colony": "red"}
    counters = {"score": {col: {"ants_killed": 0} for col in ("black", "red")},
                "game": {"black_lost": 0, "red_lost": 0}}
    for roll in (*range(10), None):
        yield {"id": f"combat-{roll}", "decision": "GetWinner", "combatants": [worker, red],
               "state": {**counters, "options": {"invincible": int(roll is None)}},
               "draws": [] if roll is None else [draw("combat_outcome", "RRand", 10, roll)]}

    for label, x, y, scent, rolls in (
            ("corner", 0, 0, 0, []),
            ("edge", 0, 20, 0, [draw("inward_heading", "SRand1", 3, 2)]),
            ("empty", 20, 20, 0, [draw("initial_best_heading", "SRand8", 8, 1),
                                     draw("no_trail_turn", "SRand8", 8, 6)]),
            ("scent", 20, 20, 5, [draw("initial_best_heading", "SRand8", 8, 1)])):
        trail = [[0] * 32 for _ in range(64)]
        trail[11][10] = scent
        yield {"id": f"forage-{label}", "decision": "GetForageDir", "draws": rolls, "state": {
            "ants": {"surface": [{**worker, "x": x, "y": y}]},
            "world": {"pheromones": {"surface": {"black_trail": trail}}}}}

    egg = {"x": 20, "y": 20, "colony": "black", "caste": 0, "egg_age": 7,
           "mode": 8, "scratch": {"value": 0}}
    for first, roll in ((1, 0), (1, 1), (0, 1)):
        health_draw = [] if first else [draw("expiration_health", "SRand32", 32, 31)]
        yield {"id": f"surface-egg-{first}-{roll}", "decision": "DoAntSimA",
               "draws": [draw("expiration_check", "SRand256", 256, first), *health_draw,
                         draw("surface_egg_loss", "SRand1", 200, roll)],
               "state": {"ants": {"surface": [egg]}, "colonies": {"black": {"health": 100}}}}
    for roll in (0, 200):
        yield {"id": f"nest-egg-{roll}", "decision": "SimEggB", "hatch_caste": 2,
               "draws": [draw("hatch_threshold_first", "SRand1", 255, roll),
                         draw("hatch_threshold_second", "SRand1", 255, 254)],
               "state": {"ants": {"black_nest": [egg]}, "clocks": {"cycle": 0},
                         "score": {"black_eggs_died": 0}, "colonies": {
                             "black": {"population": 3},
                             "allocation": {"automatic_mode": 0, "mode": [0, 0, 128]}}}}

    base_cat = {"x": 260, "y": 25, "direction": 2, "active": 1, "frame": 1, "cycle": 101, "deadline": 15}
    for label, active, visible, rolls in (
            ("spawn", 0, False, [draw("appearance", "SRand16", 16, 0)]),
            ("walk", 1, False, [draw("walk_or_turn", "SRand16", 16, 1),
                                draw("sit", "SRand16", 16, 0)]),
            ("sound", 1, True, [draw("walk_or_turn", "SRand16", 16, 1),
                                draw("yard_vocalization", "SRand64", 64, 0)]),
            ("visible-walk", 1, True, [draw("walk_or_turn", "SRand16", 16, 0),
                                       draw("yard_vocalization", "SRand64", 64, 1),
                                       draw("sit", "SRand16", 16, 0)])):
        yield {"id": f"cat-{label}", "decision": "SimCat", "draws": rolls, "state": {
            "creatures": {"cat": {**base_cat, "active": active},
                          "dog": {"x": 450, "y": 100, "direction": 2}, "boy": {"present": 0}},
            "game": {"map_mode": int(not visible), "yard_mode": 0},
            "clocks": {"software_tick": 10}}}

    for cycle, population in ((0, 15), (1, 15), (0, 249)):
        black, red = ([[0] * 16 for _ in range(12)] for _ in range(2))
        black[3][3] = population
        red[5][5] = 10
        rolls = [draw("black_patch_spread_check", "SRand1", 10, 9)] if population == 249 else []
        if not cycle:
            rolls.append(draw("red_swarm_wait", "SRand8", 8, 3))
        yield {"id": f"yard-colony-{cycle}-{population}", "decision": "SimColonies", "state": {
            "yard": {"active_patch": [2, 2], "black_populations": black, "red_populations": red,
                     "house_colonies": 0, "colony_update": 0, "swarm": {
                         col: {"count": 0, "delay": 0} for col in ("black", "red")}},
            "game": {"type": 1}, "clocks": {"yard_cycle": cycle},
            "colonies": {col: {"population": 7, "yard_colony_total": 0, "queen_and_eggs": {
                "stored_queens": 0}} for col in ("black", "red")},
            "score": {col: {"colonies_killed": 0, "colonies_started": 0} for col in ("black", "red")}},
            "draws": rolls}


def cases_digest(cases):
    return hashlib.sha256(json.dumps(cases, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Local DOS comparison report under build/")
    parser.add_argument("--cases", action="store_true", help="Print semantic inputs for an independent adapter")
    parser.add_argument("--actual", type=Path, help="Compare adapter outputs keyed by case ID")
    parser.add_argument("--inputs", choices=INPUTS, action="append",
                        help="Declare the adapter input provenance when using --actual")
    parser.add_argument("--decision", choices=sorted({case["decision"] for case in directed_cases()}))
    args = parser.parse_args()
    inventory = list(directed_cases())
    cases = [case for case in inventory if args.decision in (None, case["decision"])]
    if sum((args.cases, args.actual is not None, args.out is not None)) != 1:
        parser.error("Choose one of --cases, --actual, or --out")
    if args.cases:
        print(json.dumps({"schema": "simant-conditional-cases-v1", "cases": cases}))
        return 0
    if args.actual:
        if not args.inputs:
            parser.error("--actual requires --inputs")
        reference = json.loads((ROOT / "evidence/semantic/verification/conditional-v1.json").read_text())
        if reference["cases_sha256"] != cases_digest(inventory):
            raise ValueError("Conditional case inventory has changed since the reference run")
        from .compare import differences, field_name
        actual = json.loads(args.actual.read_text(encoding="utf-8"))
        expected = {case["id"]: reference["outputs"][case["id"]] for case in cases}
        problems = [field_name(row[0]) for row in differences(expected, actual, (), False, set())]
        print(json.dumps({"matched": not problems, "different_fields": problems,
                          "verification": verification(4, args.inputs)}))
        return int(bool(problems))
    pairs, results = {}, []
    for case in cases:
        target = case["decision"]
        if target not in pairs:
            pair = prepare(target)
            pairs[target] = pair, tools().Machine(pair), tools().Machine(pair, True)
        _, original, canonical = pairs[target]
        expected, actual = evaluate(original, case), evaluate(canonical, case)
        results.append({"case": case, "expected": expected, "canonical": actual, "equal": actual == expected})
    proof = verification(4, (CONTROLLED,))
    report = {"schema": "simant-conditional-report-v1", "cases_sha256": cases_digest(cases),
              "verification": proof, "builds": {
        target: pair.identity for target, (pair, _, _) in pairs.items()}, "results": results}
    path = tools().modctx.under_build(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"matched": sum(row["equal"] for row in results), "cases": len(results),
                      "verification": proof}))
    return int(any(not row["equal"] for row in results))


if __name__ == "__main__":
    raise SystemExit(main())
