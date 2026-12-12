"""Independent portable examples. Run as python tests/function_vector_consumer.py DIR.

Only Python's standard library and v1 JSON are needed. The three stateful
contracts follow pheromones.c, food_water_counts.c and surface_ants.c.
"""
import json
from pathlib import Path
import sys


class Streams:
    def __init__(self, seeds):
        self.s = seeds["S"]
        self.r = seeds["R"]
        self.draws = []

    def simulation(self, mask=None, bound=None):
        self.s = ((self.s << 1) & 65535) ^ (0x1BF5 if self.s & 0x8000 else 0)
        if mask is None:
            result = self.s % bound
            if result > 32767:
                result -= 65536
            draw = dict(primitive="SRand1", range=bound)
        else:
            result = self.s & mask
            draw = dict(primitive=f"SRand{mask + 1}", mask=mask)
        self.draws.append(dict(stream="S", result=result, **draw))
        return result

    def runtime(self, bound=None):
        self.r = (214013 * self.r + 2531011) & 0xFFFFFFFF
        result = (self.r >> 16) & 32767
        if bound is None:
            draw = dict(primitive="_rand", mask=32767)
        else:
            result %= abs(bound)
            draw = dict(primitive="RRand", range=bound)
        self.draws.append(dict(stream="R", result=result, **draw))
        return result

    def compare(self, case):
        if self.draws != case["draws"]:
            raise AssertionError("random draws")
        if dict(S=self.s, R=self.r) != case["rng_after"]:
            raise AssertionError("random states")


def unpack(rows):
    result = {}
    for run in rows:
        for index, value in enumerate(run["values"], start=run["index"]):
            key = (run["name"], index, run.get("field", ""))
            if key in result:
                raise AssertionError("duplicate element")
            result[key] = value
    return result


def alarm_here(data, write, rng, x, y, level):
    key = "PherMapA", (x >> 1) * 32 + (y >> 1), ""
    write[key] = min(200, data[key] + level) & 255


def pickup_food_b(data, write, rng, x, y):
    tile = "MapB", x * 64 + y, ""
    count = "FoodB", 0, ""
    if data[tile] == 16:
        write[tile] = rng.simulation(mask=7)
    elif 17 <= data[tile] <= 19:
        write[tile] = data[tile] - 1
    else:
        return
    if data[count] > 0:
        write[count] = data[count] - 1


def get_winner(data, write, rng, a, b):
    if data["Invincible", 0, ""] == 1:
        key = "RAntsKilled", 0, ""
        write[key] = data[key] + 1
        return b if a & 128 else a
    table = "src/simulation/surface_ants.c::"
    first, second = (data[table + "combatLevel", (v & 120) >> 3, ""] for v in (a, b))
    threshold = data[table + "combatOdds", first * 4 + second, ""]
    winner = a if rng.runtime(10) < threshold else b
    for name in (("BlackLost", "BAntsKilled") if winner & 128 else ("RedLost", "RAntsKilled")):
        key = name, 0, ""
        write[key] = data[key] + 1
    return winner


STATEFUL = {"AlarmHere": alarm_here, "PickupFoodB": pickup_food_b, "GetWinner": get_winner}
MASKS = {f"SRand{1 << bits}": (1 << bits) - 1 for bits in range(1, 9)}
RANDOM = {*MASKS, "SRand1", "RRand", "SGIRand", "SGRand", "SGSRand", "GetSRandSeed",
          "SetSRandSeed", "SetRRandSeed", "SeedSRand", "SeedRRand", "GetRRandSeed"}


def random_function(name, args, rng, effects):
    if name in MASKS:
        return rng.simulation(mask=MASKS[name])
    if name == "SRand1":
        return rng.simulation(bound=args[0])
    if name == "RRand":
        return rng.runtime(args[0])
    if name in ("SGIRand", "SGRand", "SGSRand"):
        pair = [rng.simulation(bound=args[0]) for _ in range(2)]
        if name == "SGIRand":
            return max(pair)
        if name == "SGSRand" and rng.simulation(mask=1):
            return -min(pair)
        return min(pair)
    if name == "GetSRandSeed":
        return rng.s
    if name == "SetSRandSeed":
        rng.s = args[0] & 65535
    elif name in ("SeedSRand", "SeedRRand"):
        rng.s = (effects[0]["supplied"]["return"] & 65535) ^ 0x3751
        if name == "SeedRRand":
            count = rng.simulation(mask=127)
            rng.r = effects[1]["supplied"]["return"] & 65535
            for _ in range(count):
                rng.runtime()
    elif name != "SetRRandSeed":
        raise ValueError(name)


def check(name, case):
    if not case["portable"]:
        raise ValueError("unbound case")
    rng = Streams(case["rng_before"])
    data, write = unpack(case["pre"]), {}
    args = [arg["value"] for arg in case["arguments"]]
    clocks = int(name == "SeedSRand") + 2 * int(name == "SeedRRand")
    if [(e["callee"], e["arguments"]) for e in case["effects"]] != [("TickCount", [])] * clocks:
        raise AssertionError("logical effects")
    if name == "GetRRandSeed":
        supplied, = case["inputs"]
        if supplied["name"] != "bios_tick_count" or supplied["width"] != 32:
            raise AssertionError("GetRRandSeed platform input")
        value = supplied["value"]
    elif name in STATEFUL:
        value = STATEFUL[name](data, write, rng, *args)
    else:
        value = random_function(name, args, rng, case["effects"])
    rng.compare(case)
    if value != case["return"] or case["outputs"]:
        raise AssertionError("function result")
    for key, changed in (("post", True), ("unchanged_writes", False)):
        if {k: v for k, v in write.items() if (data[k] != v) == changed} != unpack(case[key]):
            raise AssertionError(key)


def audit_draws(name, case):
    """Weaker check for other functions: replay recorded primitive *requests*.

    Verify the reductions, stream states and the patch-seed handoff. This does
    not independently predict which calls those other functions should make.
    """
    if name in RANDOM:
        return check(name, case)
    rng = Streams(case["rng_before"])
    if name == "RandWorld":
        rng.s = case["arguments"][0]["value"] & 65535
    yard = name in ("RandYard", "GenerateTutorial")
    if yard:
        seeds = [(rng.runtime(32767) - 0xC000) & 0x7FFF for _ in range(192)]
        rng.s = seeds[8 * 12 + 11]
        result = unpack(case["post"]) | unpack(case["unchanged_writes"])
        for i, seed in enumerate(seeds):
            if (result["YMapSeeds", 2*i, ""] + 256 * result["YMapSeeds", 2*i+1, ""]) != seed:
                raise AssertionError("yard seed")
    for draw in case["draws"][len(rng.draws):]:
        if draw["stream"] == "S":
            rng.simulation(draw.get("mask"), draw.get("range"))
        else:
            rng.runtime(draw.get("range"))
    rng.compare(case)


def main(directory):
    checked = audited = skipped = 0
    for path in sorted(directory.glob("*.json")):
        if path.name in ("coverage.json", "manifest.json"):
            continue
        vector = json.loads(path.read_bytes())
        name = vector["function"]
        for case in vector["cases"]:
            if not case["portable"]:
                skipped += 1
                continue
            try:
                if name in RANDOM or name in STATEFUL:
                    check(name, case)
                    checked += 1
                else:
                    audit_draws(name, case)
                    audited += 1
            except Exception as error:
                raise AssertionError(f"{name}/{case['id']}: {error}") from error
    if not checked:
        raise ValueError("no independent examples selected")
    print(f"{checked} independent cases, {audited} additional RNG audits, {skipped} unbound skipped")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("build/current/handoff/vectors"))
