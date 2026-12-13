"""Shadow ownership at logical-v2 DoAntSim boundaries.

python -m oracle.lifecycle PATH/TO/suite-83
Uses only lifecycle.json, scenario commands, original first-hit logs and snapshots.
A witness is an INFERRED assignment, never proof of unobserved intermediate writes.
Unsupported transitions are errors. Continue from an explicitly marked new baseline
after each error so that a single missing edge cannot hide later failures.
"""
from collections import Counter, defaultdict
from functools import cache
from pathlib import Path
import argparse
import hashlib
import json

try:
    from orjson import loads
except ImportError:
    from json import loads

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "evidence/semantic/ant-model/lifecycle.json"
MODEL = json.loads(REGISTRY.read_bytes())
RULES = MODEL["replay"]
PLANES = RULES["planes"]
CASTE = RULES["castes"]
OPS = MODEL["operations"]
STEP = RULES["ordinary_step"]
LOSS = RULES["loss"]


class Gap(ValueError):
    """No registry witness for this observation."""


def check(ok, *detail):
    if not ok:
        raise Gap(*detail)


@cache
def operation(name, effect=None, order=None):
    rows = [(key, row) for key, row in OPS.items()
            if (key == name or key.split(":")[0] == name) and
            (not order or row["order"] == order) and (effect is None or effect in row["INFERRED"]["identity"])]
    check(len(rows) == 1, "missing or ambiguous operation", name, effect)
    return rows[0]


def pack(row):
    return [slot for slot in row if slot is not None]


def area(ant):
    return ant["x"], ant["y"]


def near(a, b, radius=1):
    return all(abs(a[k] - b[k]) <= radius for k in ("x", "y"))


def family(a):
    caste = a["caste"]
    for group in RULES["families"]:
        if caste in group:
            return group[0]
    return caste


def compatible(a, b):
    return a["colony"] == b["colony"] and family(a) == family(b)


def lions(d):
    r = d["creatures"]["ant_lions"]
    check(0 <= r["limit"] <= operation("AddAntLion")[1]["limit"], "pit bound")
    return list(zip(r["x"], r["y"]))[:r["limit"]]


def owners(d):
    """Independent expected domain. Queen tails and foot tiles are parts."""
    places = {}
    for plane, slots in d["ants"].items():
        limit = operation("AddAntTo" + PLANES[plane] + "List")[1]["limit"]
        check(len(slots) <= limit, plane, "capacity")
        for i, a in enumerate(slots):
            if a and a["caste"] != CASTE["tail"]:
                places[plane, i] = a
    if d["player"]["mode"] == RULES["player_modes"]["ant"]:
        places["player"] = d["player"]
    for loc, a in list(places.items()):
        if a["caste"] == CASTE["carrier"]:
            places["cargo", loc] = a
    for name, (field, _) in RULES["actors"].items():
        if d["creatures"][name][field]:
            places[name] = d["creatures"][name]
    for name in RULES["yard"]:
        if name not in RULES["actors"]:
            places[name] = d["creatures"][name]
    for i in RULES["sow_indices"]:
        places["sow", i] = d["creatures"]["sow_bugs"]["x"][i]
    for i, xy in enumerate(lions(d)):
        places["lion", i] = xy
    return places


class Ledger:
    def __init__(self, before, hits, tick):
        self.before = before
        self.hits = hits
        self.tick = tick
        self.after = {}
        self.born = set()
        self.gone = set()
        self.events = Counter()
        self.ambiguous = []
        self.excluded = {}

    def event(self, op, effect):
        key, _ = operation(op, effect)
        check(self.hits.get(op.split(":")[0], self.tick) < self.tick, "no original hit yet", op, effect)
        self.events[key, effect] += 1

    def put(self, loc, token):
        check(loc not in self.after, "two owners", loc)
        self.after[loc] = token

    def birth(self, loc, op):
        self.event(op, "created")
        token = self.tick, len(self.born)
        self.born.add(token)
        self.put(loc, token)

    def retire(self, src, op, kind="destroyed"):
        self.event(op, kind)
        token = self.before[src]
        check(token not in self.gone, "double retirement", src)
        self.gone.add(token)

    def move(self, src, dst, op=None, kind="same"):
        if op:
            self.event(op, kind)
        self.put(dst, self.before[src])

    def transient(self, birth, retirement):
        """One append and retirement between observations, with no live endpoint."""
        loc = "transient", len(self.born)
        self.birth(loc, birth)
        self.event(retirement, "destroyed")
        self.gone.add(self.after.pop(loc))

    def finish(self, expected):
        before, after = set(self.before.values()), set(self.after.values())
        check(len(before) == len(self.before) and len(after) == len(self.after), "duplicate ID")
        check(not self.born & before and self.gone <= (before | self.born), "invalid origin")
        check(after == (before | self.born) - self.gone, "unbalanced ledger")
        check(expected.keys() == self.after.keys(), "owner domain", expected.keys() ^ self.after.keys())
        return self.after


def new_world(log, d, patch):
    keep = set(RULES["yard"]) | {("sow", 0)}
    if d["world"]["terrain_set"] != operation("InitPillar")[1]["sow_terrain"]:
        keep.update(("sow", i) for i in RULES["sow_indices"])
    expected = owners(d)
    for loc in log.before:
        if patch and loc in keep and loc in expected:
            log.move(loc, loc)
        else:
            log.retire(loc, "XferPatch" if patch else "NewGame")
    for loc, a in expected.items():
        if loc in log.after:
            continue
        if loc == "player":
            op = "InitYelloAnt"
        elif loc in RULES["actors"]:
            op = RULES["actors"][loc][1] if loc != "spider" else "InitSpider"
        elif loc in RULES["yard"]:
            op = "InitSimYard"
        elif loc[0] == "lion":
            op = "AddAntLion"
        elif loc[0] == "sow":
            op = "RandWorld" if loc[1] == 0 else "InitSow"
        elif a["caste"] == CASTE["head"]:
            op = "MakeBlkQueen" if a["colony"] == "black" else "MakeRedQueen"
        elif a["caste"] == CASTE["egg"]:
            op = "PlaceEgg" + PLANES[loc[0]]
        else:
            check(loc[0] == "surface", "unexpected regenerated body", loc)
            op = "BuildAntListA"
        log.birth(loc, op)


def actors(log, p, d, commands):
    for name, (field, op) in RULES["actors"].items():
        old = p["creatures"][name][field]
        new = d["creatures"][name][field]
        if old and new:
            log.move(name, name)
        elif old:
            log.retire(name, "InitSpider" if name == "spider" and "switch_tools" in commands else op)
        elif new:
            log.birth(name, op)
    for name in RULES["yard"]:
        if name not in RULES["actors"]:
            log.move(name, name)
    for i in RULES["sow_indices"]:
        log.move(("sow", i), ("sow", i))
    # Fixed pit coordinates, ascending survivors, additions at end only.
    old, new = lions(p), lions(d)
    j = 0
    for i, xy in enumerate(old):
        if j < len(new) and xy == new[j]:
            log.move(("lion", i), ("lion", j))
            j += 1
        else:
            log.retire(("lion", i), "KillAntLion")
    for i in range(j, len(new)):
        log.birth(("lion", i), "AddAntLion")


def rows(log, p, d, commands):
    """Reindex prior locations. Never pair two lists by coordinate similarity."""
    cycle = d["clocks"]["cycle"]
    schedule = operation("DoSmells")[1]
    result = {}
    for plane, slots in p["ants"].items():
        row = [(plane, i) if a else None for i, a in enumerate(slots)]
        if plane == "surface" and "remove_ants" in commands:
            row = pack(row)
            color = commands["remove_ants"]["color"]
            selected = [s for s in reversed(row) if slots[s[1]]["colony"] == color][:operation("KillSomeAnts")[1]["quota"]]
            for s in selected:
                log.retire(s, "KillSomeAnts")
                row.remove(s)
        if cycle % schedule["period"] == schedule["pack"][plane]:
            log.event("CompactList" + PLANES[plane], "same")
            row = pack(row)
            # Byte evidence beyond the new bound is not shadow ownership.
            for i in range(len(row), len(slots)):
                log.excluded[plane, i] = slots[i]
        if plane == "surface":
            # A waiting pit becomes active on prey or obstacle. Only the former
            # can erase a slot. Look for an actual stable shift and score delta.
            pits = p["creatures"]["ant_lions"]
            now = d["creatures"]["ant_lions"]
            eaten = sum(d["score"][c]["ants_eaten"] - p["score"][c]["ants_eaten"]
                        for c in ("black", "red"))
            for k, (x, y) in enumerate(lions(p)):
                pit_rule = operation("DoAntLions")[1]
                if (not eaten or pits["mode"][k] or now["mode"][k] != pit_rule["active"]
                        or now["scratch"][k] != pit_rule["prey_hold"]):
                    continue
                choices = [i for i, s in enumerate(row) if s and near(slots[s[1]], dict(x=x, y=y))]
                if not choices:
                    continue
                def cost(i):
                    rest = row[:i] + row[i+1:]
                    return sum(1 for s, a in zip(rest, d["ants"][plane])
                               if a and (s is None or not near(slots[s[1]], a)))
                choices.sort(key=cost)
                if len(choices) > 1 and cost(choices[0]) == cost(choices[1]):
                    log.ambiguous.append(("pit victim", choices))
                log.retire(row.pop(choices[0]), "RemoveFromAList")
                eaten -= 1
        check(len(row) <= len(d["ants"][plane]), "unexplained shrink", plane, len(row))
        result[plane] = row
    return result


def transition(log, p, d, commands):
    actors(log, p, d, commands)
    indexed = rows(log, p, d, commands)
    old, new = owners(p), owners(d)
    pending = {}
    appended = {}
    holes = Counter()
    fights = []
    cycle = d["clocks"]["cycle"]

    def choose(pool, pred, reason):
        choices = [s for s, a in pool.items() if pred(s, a)]
        if len(choices) > 1:
            log.ambiguous.append((reason, choices))
        if choices:
            return choices[0]
        return None

    for plane, row in indexed.items():
        side = PLANES[plane]
        for j, a in enumerate(d["ants"][plane]):
            dst = plane, j
            if j >= len(row):
                if not a:
                    holes[plane] += 1
                elif dst in new:
                    appended[dst] = a
                continue
            src = row[j]
            if not src:
                check(not a, "tombstone reuse", dst)
                continue
            b = p["ants"][plane][src[1]]
            if b["caste"] == CASTE["tail"]:
                check(not a or a["caste"] == CASTE["tail"], "part promoted", src)
                continue
            if not a:
                pending[src] = b
                continue
            if ((a["caste"] == CASTE["fight"] and
                 (b["caste"] != a["caste"] or (a["scratch"]["value"] and
                  a["scratch"]["value"] != b["scratch"]["value"]))) or
                    (b["colony"] != a["colony"] and b["caste"] != CASTE["fight"])):
                # Defender can still be due in this pass and resolve immediately.
                fights.append((src, dst))
                continue
            if b["caste"] == CASTE["fight"] and (a["caste"] != b["caste"] or
                                                    a["scratch"]["value"] != b["scratch"]["value"]):
                w = b["scratch"]["winner"]
                check(w and compatible(w, a), "wrong winner", src)
                log.move(src, dst, "DoFightA" if side == "A" else "DoNestFight" + side)
            elif b["caste"] == CASTE["egg"] and b["caste"] != a["caste"]:
                egg = operation("SimEgg" + side)[1]
                check(b["egg_age"] == egg["ages"][1] and cycle % min(egg["periods"]) == 0,
                      "invalid hatch", src)
                log.move(src, dst, "SimEgg" + side)
            else:
                check(compatible(b, a) or (a["mode"] == STEP["initiator_mode"] and a["colony"] == "red"),
                      "unexpected rewrite", src, b["caste"], a["caste"])
                if not all((a[k] - b[k]) % STEP["delta_modulus"] in STEP["axis_steps"] for k in "xy"):
                    # Only allow DOS's witnessed out-of-bounds red queen writes.
                    check(side == "A" and spill(d, j, a, b), "displacement", src, area(b), area(a))
                log.move(src, dst)

    # Replacements and exchanges remove a list owner. An egg selected on
    # death represents that same individual through YellowBirth, not the dead Me.
    y, z = p["player"], d["player"]
    if "queen_become_worker" in commands and y["caste"] == CASTE["founder"] and z["caste"] == CASTE["worker"]:
        head = choose(appended, lambda s, a: a["caste"] == CASTE["head"], "founder")
        check(head, "missing founder")
        appended.pop(head)
        log.move("player", head, "YellowBirth")
        log.birth("player", "YellowBirth")
    elif "exchange" in commands and "player" in old:
        out = choose(appended, lambda s, a: compatible(y, a) and near(y, a), "returned body")
        check(out, "missing exchange append")
        appended.pop(out)
        log.move("player", out, RULES["editor"]["exchange" if "player" in new else "spider_exchange"], "proxied")
        if "player" in new:
            target = choose(pending, lambda s, a: compatible(z, a) and area(a) == area(z), "exchange")
            check(target, "missing exchange source")
            pending.pop(target)
            log.move(target, "player", RULES["editor"]["exchange"], "proxied")
    elif "switch_tools" in commands:
        if "player" in old:
            menu = RULES["editor"]["switch"][commands["switch_tools"]["window"]]
            log.retire("player", menu)
        if "player" in new:
            log.birth("player", "InitYelloAnt")
    elif "player" in old and "player" in new:
        replacement = None
        if z["health"] == 100 and (not near(y, z) or y["plane"] != z["plane"]):
            search = operation("YellowDeath", "same")[1]["search"]
            for plane, egg in [(search[0], True)] + [(s, False) for s in search]:
                hits = [s for s, a in pending.items() if s[0] == plane and a["colony"] == "black"
                        and (a["caste"] == CASTE["egg"]) == egg and area(a) == area(z)]
                if hits:
                    replacement = max(hits)
                    break
        stale = log.excluded.get(("black_nest", len(d["ants"]["black_nest"])))
        if replacement:
            pending.pop(replacement)
            log.retire("player", "YellowDeath")
            log.move(replacement, "player", "YellowDeath", "same")
        elif (stale and stale["caste"] == CASTE["egg"] and stale["colony"] == "black"
              and z["plane"] == 2 and area(stale) == area(z) and z["egg"] == 7
              and y["egg"] != z["egg"] and z["health"] == 100):
            log.retire("player", "YellowDeath")
            log.event("YellowBirth", "proxied")
            log.birth("player", "YellowDeath")
            log.excluded.pop(("black_nest", len(d["ants"]["black_nest"])))
        else:
            if y["plane"] != z["plane"]:
                op = "EnterNest" if y["plane"] == 1 else "ExitNest" if z["plane"] == 1 else "DoAntMoveY"
                log.event(op, "same")
            else:
                check(near(y, z), "unexplained player relocation", area(y), area(z))
            check(compatible(y, z), "unexplained player rewrite")
            log.move("player", "player")

    for src, dst in fights:
        defender = old[src]
        a = new[dst]
        side = PLANES[src[0]]
        op = "StartFightA" if side == "A" else "DoNestAnt" + side
        attacker = choose(pending, lambda s, b: s[0] == src[0] and near(a, b)
                          and b["colony"] != defender["colony"], "fight")
        if attacker:
            pending.pop(attacker)
            win, lose = (src, attacker) if a["colony"] == defender["colony"] else (attacker, src)
            log.move(win, dst, op, "proxied")
            log.retire(lose, operation(op, "proxied")[0])
        else:
            if side == "A" and holes[src[0]] and commands.get("tools", {}).get("ant"):
                # A command-time addition attacked before its first observation.
                holes[src[0]] -= 1
                check(near(commands["experiment"], a), "missing editor attacker")
                if defender["colony"] != a["colony"]:
                    log.retire(src, op)
                    log.birth(dst, "ExpAddAnt")
                    log.event(op, "proxied")
                else:
                    log.move(src, dst, op, "proxied")
                    log.transient("ExpAddAnt", op)
                continue
            check(side != "A", "no attacker", src)
            op = "CheckNestFight" + side
            if defender["colony"] == a["colony"]:
                log.move(src, dst, op, "proxied")
            else:
                log.retire(src, op)
                log.birth(dst, op)

    # Brood ownership follows the carrier's identity independent of slot.
    prior = {v: k for k, v in log.before.items()}
    for place in new:
        if not isinstance(place, tuple) or place[0] != "cargo":
            continue
        carrier = place[1]
        previous = prior[log.after[carrier]]
        if ("cargo", previous) in old:
            if carrier == "player":
                check(y["carrying_egg"] == z["carrying_egg"], "changed carried egg")
            elif carrier[0] == "black_nest":
                check((old[previous]["scratch"]["value"] ^ new[carrier]["scratch"]["value"]) & 7 == 0,
                      "brood age changed in transit", carrier)
            log.move(("cargo", previous), place)
            continue
        plane = STEP["order"][z["plane"] - 1] if carrier == "player" else carrier[0]
        def picked(s, a):
            if s[0] != plane or a["caste"] != CASTE["egg"]:
                return False
            if carrier == "player":
                return near(a, z) and a["egg_age"] == z["carrying_egg"] & 7
            if plane == "black_nest":
                mask = operation("DoNestingB", "proxied", "tombstone")[1]["age_mask"]
                age = new[carrier]["scratch"]["value"] & mask
                if age != a["egg_age"] and not (s[1] > previous[1] and cycle_gate(d)
                                                and age == a["egg_age"] + 1):
                    return False
            return area(a) == area(old[previous])

        egg = choose(dict(reversed(pending.items())), picked, "pickup")
        if egg is None and carrier != "player" and holes[plane]:
            # Higher index deposits first, lower worker takes the newly appended egg.
            relay = choose(old, lambda s, a: isinstance(s, tuple) and s[0] == "cargo" and
                           s[1] != "player" and s[1][0] == plane and s[1][1] > previous[1] and
                           area(a) == area(old[previous]) and log.before[s] not in log.after.values() and
                           (plane != "black_nest" or a["scratch"]["value"] == new[carrier]["scratch"]["value"] + 8),
                           "relay")
            if relay:
                holes[plane] -= 1
                op = "DoNesting" + PLANES[plane]
                log.event(operation(op, "proxied", "append")[0], "proxied")
                log.move(relay, place, operation(op, "proxied", "tombstone")[0], "proxied")
                continue
        check(egg, "unexplained cargo", carrier)
        pending.pop(egg)
        op = "PickupMyEgg" if carrier == "player" else "DoNesting" + PLANES[plane]
        log.move(egg, place, op if carrier == "player" else operation(op, "proxied", "tombstone")[0], "proxied")
    for place in old:
        if not isinstance(place, tuple) or place[0] != "cargo" or log.before[place] in log.after.values():
            continue
        carrier = place[1]
        plane = STEP["order"][y["plane"] - 1] if carrier == "player" else carrier[0]
        if carrier == "player":
            age = y["carrying_egg"] & 7
        elif plane == "black_nest":
            age = old[carrier]["scratch"]["value"] & operation("DoNestingB", "proxied", "tombstone")[1]["age_mask"]
        else:
            age = operation("DoNestingR", "proxied", "append")[1]["deposit_age"]
        egg = choose(appended, lambda s, a: s[0] == plane and a["caste"] == CASTE["egg"] and
                     a["egg_age"] == age and near(old[carrier], a, int(carrier == "player")), "drop")
        check(egg, "lost cargo", carrier)
        appended.pop(egg)
        op = "DropMyEgg" if carrier == "player" else "DoNesting" + PLANES[plane]
        log.move(place, egg, op if carrier == "player" else operation(op, "proxied", "append")[0], "proxied")

    # Nest arrivals can be processed immediately. A return in the same step
    # consumes both an A append and a newly appended null in the nest.
    last_entry = {}
    for dst, a in list(appended.items()):
        plane = dst[0]
        if plane == "surface":
            continue
        def enters(s, b):
            return (s[0] == "surface" and compatible(b, a) and
                    (b["x"] < operation("GoInNest")[1]["split"]) == (plane == "black_nest")
                    and near(a, dict(x=b["y"], y=operation("GoInNest")[1]["row"]))
                    and (not a["scratch"]["value"] or a["scratch"]["value"] == b["scratch"]["value"]))
        src = choose(dict(reversed(pending.items())), enters, "entry")
        if src:
            pending.pop(src)
            appended.pop(dst)
            check(src[1] < last_entry.get(plane, 1000), "entry order", src, dst)
            last_entry[plane] = src[1]
            log.move(src, dst, "GoInNest")

    exit_order = []
    for dst, a in appended.items():
        plane = dst[0]
        side = PLANES[plane]
        if plane == "surface":
            def fits(b):
                return compatible(b, a) or (a["mode"] == STEP["initiator_mode"] and b["colony"] == "red")

            def outside(s, b):
                nest = s[0] if s[0] != plane else ("black_nest" if b["x"] < 64 else "red_nest")
                col = b["x"] if s[0] != plane else b["y"]
                if col >= 64 or not fits(b):
                    return False
                hx = d["world"]["nest_holes"][nest][col]
                if not near(a, dict(x=hx, y=col)) and not spill(d, dst[1], a, dict(x=hx, y=col)):
                    return False
                return holes[nest] > 0 if s[0] == plane else b["y"] == 1

            def rank(s):
                b = pending[s]
                if s[0] == plane:
                    return (1 if b["x"] < 64 else 2, s[1] - 2000)
                return (1 if s[0] == "black_nest" else 2, -s[1])

            choices = {s: pending[s] for s in sorted(pending, key=rank)}
            src = choose(choices, outside, "exit")
            if src:
                exit_order.append(rank(src))
                b = pending.pop(src)
                if src[0] == plane:
                    holes["black_nest" if b["x"] < 64 else "red_nest"] -= 1
                    log.event("GoInNest", "same")
                log.move(src, dst, "ExitHole")
                continue
        if a["caste"] == CASTE["egg"] and side != "A":
            if a["colony"] + "_eggs" in commands:
                op = "CheatKeys"
            else:
                op = "SimQueen" + side
                check(cycle % operation(op, "created")[1]["period"] == 0, "ungated egg", dst)
                if z["caste"] == CASTE["head"] and z["mode"] == 0 and near(z, a, 2):
                    op = "DoAntSimY"
                else:
                    check(any(b and b["caste"] == CASTE["tail"] and near(b, a)
                              for b in p["ants"][plane] + d["ants"][plane]), "no laying tail", dst)
            log.birth(dst, op)
        elif a["caste"] == CASTE["head"] and "create_" + a["colony"] + "_queen" in commands:
            log.birth(dst, RULES["sources"]["create_" + a["colony"] + "_queen"][0])
        elif "exchange" in commands and "switch_tools" in commands and side == "B":
            log.birth(dst, "InitYelloAnt")
        elif commands.get("tools", {}).get("ant"):
            log.birth(dst, RULES["editor"]["ant"])
        elif side == "A" and ("add_ants" in commands or "mystery" in commands):
            log.birth(dst, RULES["sources"]["add_ants"][int(a["colony"] == "red")])
        elif side == "A" and log.hits.get("GiveLesson") == log.tick - 1:
            log.birth(dst, "GiveLesson")
        else:
            raise Gap("unexplained append", dst, area(a), a["caste"], a["mode"], list(pending)[:4])

    check(exit_order == sorted(exit_order), "exit order", exit_order)
    retirements(log, p, d, commands, pending, indexed)
    tools = commands.get("tools", {})
    for plane, count in holes.items():
        if not count:
            continue
        check(count <= tools.get("ant", 0), "unexplained transient", plane, count)
        if tools.get("kill"):
            remove = RULES["editor"]["kill"]
            check(count <= tools["kill"] * 8, "too many editor casualties")
        elif tools.get("dig") and plane != "surface":
            remove = "ClearLife" + PLANES[plane]
        elif "exchange" in commands and "switch_tools" in commands:
            remove = RULES["editor"]["switch"][commands["switch_tools"]["window"]]
            log.event(RULES["editor"]["exchange"], "proxied")
        else:
            check(plane == "surface" and count <= sum(
                a["caste"] == CASTE["fight"] for a in appended.values()), "unexplained combat", count)
            remove = LOSS["surface_collision"]
        for _ in range(count):
            log.transient(RULES["editor"]["ant"], remove)
    check(log.events[operation(RULES["editor"]["ant"])[0], "created"] <= tools.get("ant", 0),
          "more births than placement commands")


def spill(d, j, a, b):
    for axis, key in enumerate("xy"):
        spec = STEP["red_queen_spill"]
        if (a[key] - b[key]) % STEP["delta_modulus"] in STEP["axis_steps"]:
            continue
        if not any(q and q["caste"] in (CASTE["head"], CASTE["tail"]) and
                   a[key] == spec["colony_bit"] + q["caste"] * 8 + spec["directions"].index(q["direction"]) and
                   (q["x"] - spec["first_column"]) * spec["stride"] + q["y"] == axis * spec["column_length"] + j
                   for q in d["ants"]["red_nest"]):
            return False
    return True


def aggregates(log, p, d, commands, departures):
    """The swarm has counts only. Balance local departures after the yard pass."""
    yard = operation("SimColonies")[1]
    fly = operation("DoRepoFly")[1]
    gate = not d["clocks"]["yard_cycle"] % yard["period"]
    bird = (p["creatures"]["bird"]["active"], d["creatures"]["bird"]["active"])
    for color in ("black", "red"):
        pop = color + "_populations"
        if p["yard"][pop] != d["yard"][pop]:
            if gate:
                log.event("SimColonies", "aggregated")
            elif any(c in commands for c in ("mixed_yard_population", "black_yard_population")):
                log.event("CheatKeys", "aggregated")
            elif "place_queen" in commands:
                log.event("PlaceQueenInYard", "aggregated")
            elif d["creatures"]["boy"]["mowing"]:
                log.event("SimKidOutside", "aggregated")
            else:
                raise Gap("unexplained population change", color)
        swarm = p["yard"]["swarm"][color]["count"]
        stock = p["colonies"][color]["queen_and_eggs"]["stored_queens"]
        stock += commands.get(color + "_stock_delta", 0)
        if color == "black":
            stock -= commands.get("placements", 0)
        if bird == (1, 2):
            divisor = operation("SimBird")[1]["divisor"]
            swarm -= (swarm + divisor - 1) // divisor
            stock -= (stock + divisor - 1) // divisor
            log.event("SimBird", "aggregated")
        if gate:
            swarm = min(fly["limit"], max(stock, swarm - max(1, swarm // 4)))
            log.event("MaintainSwarm", "aggregated")
        count = d["yard"]["swarm"][color]["count"]
        check(count == swarm + departures[color], "swarm balance", color, swarm, departures[color], count)
        remaining = d["colonies"][color]["queen_and_eggs"]["stored_queens"]
        check(0 <= remaining - stock <= departures[color] or
              (gate and 0 <= remaining <= departures[color]), "stock balance", color, stock, remaining)


def retirements(log, p, d, commands, pending, indexed):
    delta = {key: sum(d["score"][c][key] - p["score"][c][key] for c in ("black", "red"))
             for key in ("ants_eaten", "ants_expired", "ants_killed")}
    fly = operation("DoRepoFly")[1]
    departures = Counter()
    # Resolve spider prey against the post-pack, post-pit index, never
    # against the old owner of that numeric target.
    spider = p["creatures"]["spider"]
    target = spider["target"]
    surface = indexed["surface"]
    if delta["ants_eaten"] and 0 <= target < len(surface) and surface[target] in pending:
        src = surface[target]
        a = pending[src]
        attr = (int(a["colony"] == "red") << 7) | (a["caste"] << 3)
        mask = operation("MoveSpider", "destroyed")[1]["prey_mask"]
        if not (attr ^ spider["target_life"]) & mask:
            log.retire(src, LOSS["spider"])
            pending.pop(src)
            delta["ants_eaten"] -= 1
    for src, a in pending.items():
        side = PLANES[src[0]]
        if a["mode"] == fly["mode"] and side == "A":
            if d["game"]["type"] == fly["game"]:
                departures[a["colony"]] += 1
            log.retire(src, "DoRepoFly", "aggregated" if d["game"]["type"] == fly["game"] else "destroyed")
            continue
        if a["caste"] == CASTE["fight"] and a["scratch"]["value"] == 0:
            op = "DoFightA" if side == "A" else "DoNestFight" + side
        elif a["caste"] == CASTE["egg"] and side in ("B", "R") and any(
                b and b["colony"] != a["colony"] and area(a) == area(b)
                for b in p["ants"][src[0]] + d["ants"][src[0]]):
            op = LOSS["invader_egg"][side]
        elif commands.get("tools", {}).get("kill"):
            op = RULES["editor"]["kill"]
        elif a["mode"] == STEP["drowning_mode"]:
            op = "DoDrown" + side
        elif a["caste"] == CASTE["egg"] and a["egg_age"] == 7 and side == "B" and cycle_gate(d):
            op = "SimEggB"
        elif side == "R" and a["caste"] == 0 and a["colony"] == "black":
            op = LOSS["foreign_black_egg"]
        elif delta["ants_expired"] > 0:
            delta["ants_expired"] -= 1
            op = LOSS["expired"][side]
        elif side == "A" and d["creatures"]["foot"]["present"]:
            op = LOSS["mower"] if d["creatures"]["boy"]["mowing"] else LOSS["foot"]
        elif a["caste"] == CASTE["head"] and side != "A" and not delta["ants_killed"]:
            op = "SimQueen" + side
        elif delta["ants_killed"] > 0:
            delta["ants_killed"] -= 1
            if near(a, p["player"], 2) or near(a, d["player"], 2):
                op = LOSS["player_win"]
            elif side == "A" and any(v and near(v, a, 2) and v["colony"] != a["colony"]
                                      for v in p["ants"]["surface"]):
                op = LOSS["surface_collision"]
            else:
                raise Gap("unresolved combat", src, area(a))
        elif side == "A" and (a["x"] > 127 or a["y"] > 63):
            # world-model/queen_live.py checks StartFightA -> FindInAList
            # without GetWinner at the tail spill boundary.
            op = LOSS["surface_collision"]
        elif side == "A" and p["player"]["special_mode"] == STEP["laser_mode"]:
            op = LOSS["laser"]
        else:
            raise Gap("unexplained removal", src, area(a), a["caste"], a["mode"], delta)
        log.retire(src, op)
    aggregates(log, p, d, commands, departures)


def cycle_gate(d):
    return not d["clocks"]["cycle"] % min(operation("SimEggB")[1]["periods"])


class Replay:
    def __init__(self, path):
        self.path = path
        self.commands = defaultdict(list)
        self.scenario = loads((path / "scenario.json").read_bytes())
        for cmd in self.scenario["commands"]:
            self.commands[cmd.get("after_step", 0)].append(cmd)
        self.hits = {}
        for line in (path / "logical-hits.log").read_text().splitlines():
            if " fn:" in line:
                tick, name = line.split(" fn:")
                self.hits.setdefault(name, int(tick))
        self.saves = {}
        self.excluded = {}
        self.tool = None
        self.last = None
        self.ids = {}
        self.counts = Counter()
        self.gaps = []
        self.multiple = []

    def step(self, d):
        tick = d["tick"]
        p = self.last
        before = self.ids
        commands = {}
        for cmd in self.commands[tick - 1]:
            name = cmd.get("name", cmd["command"])
            commands[name] = cmd
            if name in ("red_queen_stock", "black_queen_stock"):
                key = name.split("_")[0] + "_stock_delta"
                commands[key] = commands.get(key, 0) + 10
            if name == "place_queen":
                commands["placements"] = commands.get("placements", 0) + 1
            if name == "tool":
                self.tool = cmd["tool"]
            if name == "experiment":
                commands.setdefault("tools", Counter())[self.tool] += 1
            if name == "save":
                self.saves[cmd["path"]] = p, before, self.excluded
            elif name == "load":
                p, before, self.excluded = self.saves[cmd["path"]]
                self.counts["load"] += 1
        log = Ledger(before, self.hits, tick)
        expected = owners(d)
        try:
            if "save" in commands:
                log.event("SaveGame", "same")
            if "load" in commands:
                log.event("LoadGame", "same")
                log.event("DoLoadInitializations", "same")
            if "new_game" in commands:
                new_world(log, d, False)
            elif p["yard"]["active_patch"] != d["yard"]["active_patch"]:
                check("transfer_patch" in commands or "relocate_after_death" in commands, "patch")
                new_world(log, d, True)
            else:
                check(p["clocks"]["game_time"] + 1 == d["clocks"]["game_time"], "time")
                log.excluded = self.excluded.copy()
                transition(log, p, d, commands)
            self.ids = log.finish(expected)
            self.excluded = {s: a for s, a in log.excluded.items() if s[1] >= len(d["ants"][s[0]])}
            for witness in RULES["witnesses"]:
                if witness["scenario"] == self.path.name and witness["tick"] == tick:
                    op = witness["operation"]
                    check(any(k.split(":")[0] == op and effect == witness.get("effect", effect)
                              for k, effect in log.events),
                          "missing witness operation", op)
            self.counts.update(log.events)
            if log.ambiguous:
                self.multiple.append((tick, log.ambiguous))
        except Gap as error:
            self.excluded = {}
            self.gaps.append((tick, error.args))
            self.ids = {loc: (tick, i) for i, loc in enumerate(expected)}
        self.last = d


def replay(path):
    receipt = loads((path / "receipt.json").read_bytes())
    check(receipt["target"] == "original" and receipt["boundary"] == "DoAntSim:before-retf",
          "wrong provenance", path.name)
    tracker = Replay(path)
    check(receipt["scenario"] == tracker.scenario, "scenario changed", path.name)
    lines = set()
    for field in ("line_hits", "extra_line_hits"):
        data = receipt[field]
        check(hashlib.sha256(data.encode()).hexdigest() == receipt[field + "_sha256"],
              "hit log hash", path.name, field)
        for line in data.splitlines():
            if " line:" in line:
                tick, rest = line.split(" line:")
                source, number, _ = rest.split(":", 2)
                lines.add((int(tick), source, int(number)))
    for witness in RULES["witnesses"]:
        if witness["scenario"] != path.name:
            continue
        tick = witness["tick"]
        check(1 <= tick <= receipt["steps"], "missing witness step", path.name, tick)
        for number in witness.get("first_lines", []):
            check(any((tick - 1, op["path"], number) in lines for key, op in OPS.items()
                      if key.split(":")[0] == witness["operation"]),
                  "missing line hit", path.name, tick, number)
    digest = hashlib.sha256()
    steps = 0
    with (path / "snapshots.jsonl").open("rb") as stream:
        for steps, line in enumerate(stream, 1):
            digest.update(line)
            d = loads(line)
            check(d["phase"] == "after_step" and d["tick"] == steps, "missing boundary", path.name, steps)
            tracker.step(d)
    check(steps == receipt["steps"] == tracker.scenario["steps"], "incomplete capture", path.name)
    check(digest.hexdigest() == receipt["snapshots_sha256"], "snapshot hash", path.name)
    return tracker


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", type=Path, help="directory with the 83 logical-v2 original captures")
    parser.add_argument("--report", type=Path, help="JSON with operation counts and ambiguous matches")
    args = parser.parse_args()
    paths = sorted(p.parent for p in args.suite.glob("*/scenario.json"))
    check(len(paths) == 83, "expected 83 scenarios", len(paths))
    check({w["scenario"] for w in RULES["witnesses"]} <= {p.name for p in paths},
          "missing witness scenario")
    counts = Counter()
    gaps, ambiguous = {}, {}
    total = 0
    for path in paths:
        result = replay(path)
        total += result.last["tick"]
        counts.update(result.counts)
        if result.gaps:
            gaps[path.name] = result.gaps
            for tick, reason in result.gaps:
                print(path.name, tick, "UNEXPLAINED", reason)
        if result.multiple:
            ambiguous[path.name] = result.multiple
    summary = dict(scenarios=len(paths), boundaries=total, loads=counts.pop("load", 0),
                   unexplained=sum(map(len, gaps.values())),
                   multiple_candidates=sum(map(len, ambiguous.values())))
    print(json.dumps(summary))
    if args.report:
        events = {key + "/" + effect: n for (key, effect), n in sorted(counts.items())}
        args.report.write_text(json.dumps(dict(summary=summary, unexplained=gaps,
                                               INFERRED=events, multiple_candidates=ambiguous),
                                          indent=2) + "\n", encoding="utf-8")
    return int(bool(gaps))


if __name__ == "__main__":
    raise SystemExit(main())
