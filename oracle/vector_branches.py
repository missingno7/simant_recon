"""Additional branch-directed calls. Append after the original v1.0 families."""
from itertools import product

from .vector_cases import SITE, Spec, ant


def spider():
    # Place visible prey on the facing ray, or only in the long-hunt search.
    base = {"SpidOn": 1, "SpidX": 328, "SpidY": 328, "SpidDir": 2, "SMode": 0, "Scycle2": 0,
            "MeMode": 0, "MeSMode": 0, "MePlane": 1, "MeLocX": 21, "MeLocY": 20,
            "ListIndexA": 0, "RevSpider": 0, "LifeA": bytes(8192), "TERRAINset": 0}

    def move(mode, changes, seed=1):
        return Spec("MoveSpider", changes={**base, "SMode": mode, **changes}, seed=(seed, 1))

    for x, attr, hunt in ((21, 255, 0), (21, 18, 0), (21, 18, 7), (95, 18, 7), (95, 0, 7)):
        prey = {"AlistX": x, "AlistY": 20, "AlistT": attr, "ListIndexA": int(attr != 255),
                ("LifeA", x * 64 + 20): attr, "MeSMode": hunt}
        yield Spec("SFoundAnt", changes={**base, **prey})
        for mode in (0, 1):
            yield move(mode, prey)
    yield Spec("SFoundAnt", changes={**base, ("LifeA", SITE + 64): 18})
    yield Spec("SFoundAnt", changes={**base, "MeSMode": 7, "MePlane": 2})
    for game, seed in ((0, 1), (1, 150), (2, 1), (2, 8250)):
        yield move(0, {"SpidOn": 0, "CurGameType": game}, seed)
    # A crowd on each fourth phase forces evasion or kills the spider.
    occupied = [x * 64 + y for x in range(19, 23) for y in range(19, 23)]
    for count, revenge, player in ((6, 0, 0), (10, 0, 0), (10, 2, 0), (10, 4, 0), (10, 5, 1)):
        cluster = {("LifeA", site): 18 for site in occupied[:count]}
        yield move(2, {**cluster, "Scycle2": 3, "SpidRevenge": revenge, "MeMode": player})
    # Save/load carries this word. Ordinary increments stop at five.
    crowd = {("LifeA", site): 18 for site in occupied[:10]}
    yield Spec("MoveSpider", changes={**base, **crowd, "Scycle2": 3, "SpidRevenge": 6},
               seed=(1, 1), label="directed-revenge-above-cap")
    for mode, seed in ((0, 75), (1, 10), (4, 25)):
        yield move(mode, {"RevSpider": 1, "MeSMode": 8}, seed)
    yield move(0, {}, 75)
    yield move(1, {}, 10)
    yield move(1, {}, 25)
    yield move(2, {"MeMode": 1, "MeSMode": 7, "Starg": 0, "StargLife": 18, "ListIndexA": 1,
                   "AlistT": 146})
    yield move(2, {"MeMode": 1, "Starg": 0, "StargLife": 18, "ListIndexA": 1, "AlistT": 18,
                   "AlistX": 8, "AlistY": 20, "SpidX": 0, "RevSpider": 1})
    yield move(3, {"Starg": -2, "EatCnt": 11, "MapA": [81] * 8192}, 0x8000)
    for player, attr, target, x, plane in ((0, 18, -1, 22, 2), (0, 18, -1, 30, 1),
                                            (0, 18, -1, 21, 1), (0, 18, 0, 120, 1),
                                            (1, 18, 0, 29, 1), (1, 146, 0, 20, 1)):
        yield move(2, {"MePlane": plane, "Starg": target, "StargLife": attr, "AlistT": attr,
                       "MeMode": player, "MeSMode": 6, "RevSpider": player, "OptionStates": 1,
                       "ListIndexA": 1, "AlistX": x, "AlistY": 20, "MeLocX": x})
    for mode, player in product((2, 3), (0, 1)):
        yield move(mode, {"MeMode": player, "Starg": 0, "StargLife": 18, "AlistT": 146,
                          "ListIndexA": 1, "MeSMode": 6, "OptionStates": 1})
    for player, count in ((1, 0), (0, 11), (0, 0)):
        yield move(3, {"Starg": -2, "EatCnt": count, "SpidBurpCnt": 1, "MeMode": player,
                       "MeSMode": 6, "SillySoundsOptionStorage": 1}, 0x8000 if count else 1)
    yield move(3, {"Starg": 0, "StargLife": 146, "AlistT": 146, "AlistX": 21, "AlistY": 20,
                   "ListIndexA": 1, "MeSMode": 7, "TERRAINset": 1})
    for death, seed in ((500, 2), (100, 1), (10, 80)):
        yield move(5, {"DeathCnt": death}, seed)
    yield move(1, {"SpidX": 2047, "SpidDir": 2})
    yield move(1, {"TERRAINset": 1, ("MapA", SITE): 0x91})
    for mode, cmd in ((7, 0), (0, 1)):
        yield move(0, {"MeMode": 1, "MeSMode": mode, "MeLocX": 20, "MeCmd": cmd, "SuserX": 22,
                       "SuserY": 20, "OptionStates": 1, "MapA": [255] * 8192})


def platform():
    for attr in (8, 24, 40):
        for flags in (1, 11):
            yield Spec("DropMyObject", (1, 20, 20, 21, 20), {"MeType": attr, "MeEggCarried": 3,
                       ("LifeA", SITE + 64): 0, ("MapA", SITE + 64): 0, "ListIndexA": 0},
                       inputs={"bios_keyboard_flags": flags})
    # Alt without Shift reaches the second modifier test in DoLifeExchange.
    for mode, (attr, flags) in product((0, 1), ((146, 8), (146, 11), (3, 11), (82, 11))):
        yield Spec("DoLifeExchange", (2, 20, 20), {**ant("B", attr), "MeMode": mode, "MeType": 16,
                   "MePlane": 1, "MeLocX": 15, "MeLocY": 20, "MeDir": 2, "fd_3D57_0798": 1},
                   inputs={"bios_keyboard_flags": flags})
    # Contrast a clear drop site, a hole and a blocked ring forcing the
    # fallback to the current tile. Retain the supplied flags only on a read.
    base = {"MePlane": 1, "MeLocX": 20, "MeLocY": 20, "MeDir": 2, "MeEggCarried": 3,
            "TERRAINset": 0, "ListIndexA": 0, "MapA": [255] * 8192, "LifeA": bytes(8192)}
    for fn, attr in (("DropMyRock", 72), ("DropMyFood", 24), ("DropMyEgg", 8)):
        for target, here, flags in ((0, 0, 8), (0, 0, 11), (80, 0, 11), (255, 0, 11), (255, 56, 1)):
            yield Spec(fn, (1, 20, 20, 21, 20), {**base, "MeType": attr, ("MapA", SITE + 64): target,
                       ("MapA", SITE): here}, inputs={"bios_keyboard_flags": flags})


def nest():
    for side in "BR":
        red = 128 if side == "R" else 0
        worker, invader = red + 18, red ^ 146
        mode, attr = side + "listM", side + "listT"
        life, ground, health = "Life" + side, "Map" + side, "Health" + side
        exits = "ExitMap" + side
        entry = "DoNestAnt" + side
        queen_count = "RedQueens" if red else "BlkQueens"

        def pair(a, b, x=20, y=20, task=7):
            return {**ant(side, a, task), "ListIndex" + side: 2, (attr, 1): b,
                    (side + "listX", 1): x, (side + "listY", 1): y,
                    (life, x * 64 + y): b, "Invincible": 0}

        # The second draw after a zero low byte can still expire a resident.
        for task, kind in ((0, 18), (9, 98), (14, 34), (19, 50)):
            a = red + kind
            yield Spec(entry, (20, 20, a), {**ant(side, a, task), health: 0,
                       "FlyAway" + side: 101}, seed=(0x4000 if task == 0 else 128, 1))
        for other in (3, 18, 98):
            state = pair(invader, red + other)
            if other == 98:
                state.update({"ListIndex" + side: 3, (attr, 2): red + 106,
                              (side + "listX", 2): 19, (side + "listY", 2): 20,
                              (life, SITE - 64): red + 106})
            yield Spec(entry, (20, 20, invader), state)
        for occupant in (0, 255):
            yield Spec(entry, (20, 20, invader), {**ant(side, invader, 7), (life, SITE): occupant,
                       "MeColor": 0, "MeType": 16, "Invincible": 1})
        marker = 112 if red else 240
        yield Spec(entry, (20, 20, marker), ant(side, marker, 10))
        if red:
            yield Spec(entry, (20, 20, 3), ant(side, 3, 8))
            for plane in (2, 3):
                yield Spec(entry, (20, 20, invader), {**ant(side, invader, 6), "MePlane": plane})

        # A nonzero downhill potential fixes the inward direction. The same
        # isolated neighbour is the strongest candidate for an outward step.
        for verb, kind in (("DoDigIn", 18), ("DoDigOut", 42), ("DoFoodIn", 26)):
            for tile, occupant in ((0, 0), (48, 0), (0, invader), (0, 255)):
                a = red + kind
                state = {**pair(a, occupant, 21), health: 0, "MeColor": red ^ 128, "MeType": 16,
                         exits: bytes(4096), (exits, SITE): 100, (exits, SITE + 64): 5,
                         (ground, SITE + 64): tile}
                args = (20, 20, a, 2) if verb == "DoDigIn" else (20, 20, a)
                yield Spec(verb + side, args, state, (2, 1))
            for x, y, direction in ((20, 1, 0), (20, 63, 4), (0, 1, 6), (63, 1, 2)):
                a = red + (kind & 0x78) + direction
                state = {**ant(side, a), side + "listY": y, side + "listX": x, (life, SITE): 0,
                         (life, x * 64 + y): a, exits: bytes(4096), (ground, x * 64): 24 if x == 20 else 0,
                         ("HoleMap" + side, x): 80 if red else 20}
                if y == 1 and x == 20:
                    state.update({(exits, 1281): 100, (exits, 1280): 2})
                args = (x, y, a, 2) if verb == "DoDigIn" else (x, y, a)
                yield Spec(verb + side, args, state, (direction // 2 or 1, 1))

        east = {exits: bytes(4096), (exits, SITE): 100, (exits, SITE + 64): 5}
        for caste, tile in ((1, 20), (2, 20), (2, 32), (6, 20), (6, 32)):
            a = red + 8 * caste + 2
            yield Spec("DoDigIn" + side, (20, 20, a, caste),
                       {**ant(side, a, 4), **east, (ground, SITE + 64): tile,
                        (ground, SITE + 63): 32, (ground, SITE + 65): 32})
        yield Spec("DoDigIn" + side, (20, 20, worker, 2),
                   {**ant(side, worker), **east, (ground, SITE + 64): 32, (ground, SITE + 65): 0})
        for kind in (18, 34, 50, 74):
            yield Spec("DoDigOut" + side, (20, 20, kind + red),
                       {**ant(side, kind + red), **east, (ground, SITE + 64): 48})
        yield Spec("DoFoodIn" + side, (20, 20, red + 26),
                   {**ant(side, red + 26), **east, health: 0}, seed=(8, 1))

        for a in (worker, invader):
            yield Spec("DoDrown" + side, (20, 20, a),
                       {**ant(side, a, 17), (ground, SITE): 78}, seed=(25, 1))
        for a in (worker, invader, red + 98):
            yield Spec("DoNestFight" + side, (20, 20),
                       {**ant(side, red + 112, 10), side + "listS": a}, seed=(4, 1))
        sounds = {**ant(side, worker), "SillySoundsOptionStorage": [1, 0]}
        for name in ("DoNestFight", "DoRest", "SimEgg"):
            args = (20, 20, worker) if name == "DoRest" else (20, 20)
            yield Spec(name + side, args, {**sounds, "Cycle": 1, side + "popT": 1,
                                          attr: {"DoRest": 18, "DoNestFight": 112, "SimEgg": 3}[name] + red},
                       seed=(1, 1))
        yield Spec("DoRest" + side, (20, 20, worker), ant(side, worker, 13), seed=(10, 1))
        for name in ("DoRest", "DoRand", "CheckNestFight"):
            args = (20, 20, worker, 2) if name == "DoRand" else (20, 20, worker)
            yield Spec(name + side, args, pair(worker, invader), seed=(16, 1))
        for (x, y, d) in ((0, 10, 6), (63, 10, 2), (20, 63, 4), (20, 20, -1), (20, 1, 0)):
            yield Spec("TryMoveDir" + side, (x, y, d), ant(side, worker))
        for hole in (0, 24):
            yield Spec("GetOut" + side, (20,), {**ant(side, worker), (ground, 1280): hole,
                       (exits, 1280): 4, (ground, 1217): 32, ("HoleMap" + side, 20): 0,
                       "MapA": [81] * 8192}, seed=(0x8000, 1))
        yield Spec("GetOut" + side, (20,), {**ant(side, worker), (ground, 1280): 0,
                   (ground, 1345): 32}, seed=(1, 1))
        yield Spec("RaidIn" + side, (20, 20, invader), {**ant(side, invader, 7), (ground, SITE): 16})
        yield Spec("RaidOut" + side, (20, 20, invader), {**ant(side, invader), **east,
                   ground: [48] * 4096})
        yield Spec("DoDigOut" + side, (0, 1, worker), {**ant(side, worker), (ground, 0): 0},
                   seed=(0x8000, 1))

        # Tail immediately west of a head facing east. Exercise relocation,
        # starvation, laying, and both missing-segment paths.
        head, tail = red + 98, red + 106
        q = {**pair(head, tail, 19, task=9), queen_count: 1, "TileMassX" + side: 25,
             "TileMassY" + side: 20, (ground, SITE + 64): 0, (mode, 1): 9}
        for level in (0, 100):
            yield Spec("SimQueen" + side, (20, 20, 12, head), {**q, health: level}, seed=(32, 1))
        yield Spec("SimQueen" + side, (20, 20, 12, head), {**q, "SillySoundsOptionStorage": [1, 0]})
        # The captured red nest already has one queen. Override the count
        # to test the opposite orphan-tail path on each side.
        yield Spec("SimQueen" + side, (20, 20, 13, tail),
                   {**ant(side, tail, 9), (life, SITE + 64): 0, queen_count: int(not red)})
        yield Spec("SimQueen" + side, (19, 20, 13, tail), {**q, "Tindex": 1, "Cycle": 16, health: 100},
                   seed=(1, 1))
        for tx, y in ((20, 20), (24, 1), (16, 2), (24, 20)):
            yield Spec("QueenMove" + side, (20, y, head),
                       {**q, "TileMassX" + side: tx, "TileMassY" + side: y,
                        (ground, SITE + 64): 48, (ground, 19 * 64 + y): 0})
        for count, age in ((1, 7), (5, 6)):
            yield Spec("SimEgg" + side, (20, 20), {**ant(side, red + age, 8), "Cycle": 0,
                       side + "popT": count, "ModeAuto": 0, "MakeMe": 6, ("modeLevels", 0, "weight"): 0})
        yield Spec("DoNesting" + side, (20, 20, worker, 2), {**ant(side, worker), health: 0,
                   side + "listS": 0, (ground, SITE): 16}, seed=(2, 1))
        yield Spec("DoNesting" + side, (20, 20, red + 10, 1), {**ant(side, red + 10), **east,
                   side + "listS": 0, (ground, SITE): 0}, seed=(0x4000, 1))
        for caste in (1, 2):
            a = red + (caste << 3) + 2
            yield Spec("DoNesting" + side, (20, 20, a, caste),
                       {**ant(side, a), **east, side + "listS": 0, (ground, SITE + 64): 48},
                       seed=(2, 1))
        yield Spec("DoNesting" + side, (20, 20, worker, 2),
                   {**pair(worker, red + 3), side + "listS": 0}, seed=(2, 1))
        for load in ((3,) if red else (3, 11)):
            yield Spec("DoNesting" + side, (20, 20, red + 10, 1),
                       {**ant(side, red + 10, 1), **east, side + "listS": load}, seed=(0x4001, 1))
    for other in (0, 146):
        yield Spec("DoRecruitN", (20, 20, 18),
                   {**ant("B"), "MePlane": 2, ("MapB", SITE + 64): 48, ("LifeB", SITE): other})
    yield Spec("SimEggB", (20, 20), {**ant("B", 7, 8), "Cycle": 0, "ModeAuto": 1, "MakeMe": 6})
    yield Spec("DoNestingB", (20, 20, 50, 6), {**ant("B", 50, 1), "HealthB": 100}, seed=(1, 1))
    yield Spec("TryMoveDirB", (20, 20, 2), {**ant("B"), "MePlane": 2, "MeLocX": 21, "MeLocY": 20,
               "MeType": 16, "MeWantFood": 1, ("LifeB", SITE + 64): 255, ("MapB", SITE + 64): 0})
    yield Spec("TryEatFoodR", (20, 20), {("MapR", SITE): 16, "EatCountR": 30, "HealthR": 75})
    yield Spec("LeaveNestB", (20, 1), {**ant("B"), "MapA": [81] * 8192, ("HoleMapB", 20): 20})
    yield Spec("GetBestDir", (2, 20, 20, 22, 20), {("MapB", SITE + 64): 48})
    yield Spec("GetBestDir", (2, 20, 20, 22, 20), {("MapB", SITE + 64): 0, ("LifeB", SITE + 64): 18})
    for tile in (16, 48):
        yield Spec("StayInR", (20, 20, 18), {**ant("R", 18), "MapR": [tile] * 4096,
                                             ("MapR", SITE): tile, "ExitMapR": bytes(4096)})


def surface():
    # At (0,0) the first S(3) with S=2 picks southeast. GetForageDir
    # returns southeast directly. Keep each interaction on one occupied tile.
    def corner(mode, attr=18, tile=0, other=0, color=0):
        state = {**ant("A", attr, mode), "AlistX": 0, "AlistY": 0, ("LifeA", SITE): 0,
                 ("LifeA", 0): attr, ("LifeA", 65): other, ("MapA", 0): 0, ("MapA", 65): tile,
                 "MeColor": color, "MeWantFood": 1, "MePlane": 1, "MeLocX": 1, "MeLocY": 1,
                 "MeType": 16, "Invincible": 1, "Barrier": 80, "TERRAINset": 0, "PherMapA": int(mode == 11)}
        if other not in (0, 255):
            state.update({"ListIndexA": 2, ("AlistX", 1): 1, ("AlistY", 1): 1, ("AlistT", 1): other})
        return state

    for name, mode in (("DoRandAntA", 0), ("DoRandAntAA", 14), ("DoForageAnt", 2),
                       ("DoToNestAnt", 1), ("DoRecruitAnt", 6), ("DoToAlarm", 11), ("DoAttackAnt", 7)):
        for other, color in ((18, 0), (146, 0), (255, 0), (255, 128)):
            yield Spec(name, (0,), corner(mode, other=other, color=color), seed=(2, 1))
        yield Spec(name, (0,), corner(mode, tile=81), seed=(2, 1))
        yield Spec(name, (0,), {**ant("A", 18, mode), ("MapA", SITE): 80, "TERRAINset": 0})
    for name in ("DoRandAntA", "DoForageAnt", "DoToNestAnt"):
        for attr in (18, 50, 34):
            yield Spec(name, (0,), corner(2, attr, 72), seed=(2, 1))
        for attr in (18, 50, 146):
            yield Spec(name, (0,), corner(2, attr), seed=(2, 1))
    yield Spec("DoAttackAnt", (0,), corner(7, 26), seed=(2, 1))
    yield Spec("DoRecruitAnt", (0,), corner(6, 146), seed=(2, 1))
    yield Spec("DoRecruitAnt", (0,), {**corner(6), "PherMapA": 120})
    yield Spec("DoToAlarm", (0,), {**corner(11), "PherMapA": 0}, seed=(2, 1))
    yield Spec("DoForageAnt", (0,), {**ant(), ("PherMapA", 330): 1})
    yield Spec("DoForageAnt", (0,), ant(), seed=(16, 1))
    yield Spec("DoForageAnt", (0,), corner(2, tile=81), seed=(1, 1))
    yield Spec("DoRandAntA", (0,), {**corner(0, other=255), "MeWantFood": 0}, seed=(2, 1))
    yield Spec("DoRandAntA", (0,), {**corner(0), ("MapA", 1): 0, ("LifeA", 1): 0}, seed=(0x4000, 1))
    yield Spec("DoToNestAnt", (0,), {**corner(1), "AlistS": 0}, seed=(2, 1))
    yield Spec("DoDigOutAntA", (0,), corner(5, 42), seed=(1, 1))
    yield Spec("DoDigOutAntA", (0,), {**ant("A", 42, 5), ("MapA", SITE + 64): 0,
                                      ("LifeA", SITE + 64): 0}, seed=(1, 1))
    for seed in (1, 2, 0x2001):
        yield Spec("DoForageAnt", (0,), {**ant(), ("PherMapA", 330): 0, "PherMapBT": bytes(2048),
                   ("PherMapBT", 330): 200, ("PherMapBT", 362): 20}, seed=(seed, 1))
    for tile, other, attr, seed in ((81, 0, 42, 1), (0, 18, 42, 1), (0, 0, 170, 1),
                                     (0, 0, 74, 2), (0, 0, 18, 1)):
        yield Spec("DoDigOutAntA", (0,), {**ant("A", attr, 5), "Barrier": 80, ("MapA", SITE + 64): tile,
                   ("LifeA", SITE + 64): other}, seed=(seed, 1))
    for name in ("DoReturnFoodAnt", "DoRestAnt"):
        yield Spec(name, (0,), {**ant(), ("MapA", SITE): 80, "TERRAINset": 0})
    yield Spec("DoReturnFoodAnt", (0,), corner(3, 154), seed=(2, 1))
    yield Spec("DoReturnFoodAnt", (0,), corner(3, 26, 81), seed=(2, 1))
    for side, color in (("B", 0), ("R", 128)):
        x = 20 if not color else 80
        for fill in (0, 18 + color):
            yield Spec("GoInNest", (x, 20, 0), {**ant(), "AlistX": x, "ListIndex" + side: 500,
                       side + "listT": [fill] * 500, ("HoleMap" + side, 20): x})
        for fly, scent in ((1, 125), (2, 75)):
            state = {**ant("A", 34 + color, 15), "FlyAway" + side: fly, ("PherMap" + side + "N", 330): scent}
            yield Spec("DoRepoExit", (0,), state, seed=(1, 1))
            yield Spec("DoDefendNest", (0,), state)
        yield Spec("DoRepoLoit", (0,), {**ant("A", 34 + color, 14), "FlyAway" + side: 120}, seed=(1, 1))
        for count, game, seed in ((0, 2, 16), (50, 2, 16), (10, 1, 16), (1, 2, 0x4000)):
            yield Spec("DoRepoFly", (0,), {**ant("A", 34 + color, 16), "SwarmCnt" + side: count,
                       "CurGameType": game}, seed=(seed, 1))
    yield Spec("ClrModePop", changes={"FlyAwayB": 4, "FlyAwayR": 3})
    for game, food, healthy in ((1, 0, 0), (3, 0, 0), (2, 10, 1)):
        yield Spec("FeedAnts", changes={"NextFeed": 1, "FoodA": food, "AlwaysHealthy": healthy,
                                       "CurGameType": game, "HealthB": 0, "HealthR": 0})
    for attr, mode in ((146, 2), (0, 0), (176, 19)):
        yield Spec("DoAntSimA", changes={**ant("A", attr, mode), "HealthR": 0},
                   seed=(0x4000 if mode != 19 else 1, 1))
    for seed in (1, 4):
        for name, attr, mode in (("DoFightA", 112, 10), ("DoRestAnt", 18, 13)):
            yield Spec(name, (0,), {**ant("A", attr, mode), "SillySoundsOptionStorage": [1, 0]}, seed=(seed, 1))
    for terrain, prev, tile in ((0, 16, 0), (1, 8, 2), (1, 20, 3), (0, 18, 80)):
        yield Spec("DeadAntHere", (20, 20, 128), {"DdPtr": 99, "DeadX": 21, "DeadY": 20,
                   "TERRAINset": terrain, ("MapA", SITE): tile, ("MapA", SITE + 64): prev})
    yield Spec("SimEggA", (0,), ant("A", 4, 8), seed=(100, 1))
    yield Spec("LostHeadA", (20, 20, 106), {("LifeA", SITE + 64): 98})
    for tile in (128, 144):
        yield Spec("IsItHole", (20, 20), {"TERRAINset": 1, ("MapA", SITE): tile})
    yield Spec("DoAntSim", changes={"Cycle": 2, "SillySoundsOptionStorage": [1, 0], "IsGameOver": 1,
                                   "ListIndexA": 0, "ListIndexB": 0, "ListIndexR": 0})


def red_initiator():
    # RedInitOn is the high word of NextFeed. Give both words independent values.
    select = {"BpopT": 30, "ListIndexA": 4, "AlistT": [0x90, 0x9a, 0, 0x12],
              "AlistM": [4, 3, 0, 2], "AlistS": [1, 200, 0, 0],
              ("AlistX", 1): 20, ("AlistY", 1): 20, ("LifeA", SITE): 0x9a,
              "RedTask": 2, "NextFeed": [40, 0, 1, 0]}
    for label, changes in (
        ("below-thirty", {"BpopT": 29}),
        ("no-red", {"AlistT": [0x12, 0, 0x30, 0]}),
        ("last-red-carrier", {("NextFeed", 2): 0}),
        ("slot-zero", {"ListIndexA": 1}),
        ("egg", {("AlistT", 1): 0x83, ("AlistM", 1): 8, ("LifeA", SITE): 0x83}),
        ("queen-tail-slot", {("AlistT", 1): 0xea, ("AlistM", 1): 9, ("LifeA", SITE): 0xea}),
        ("fight-survivor", {("AlistT", 1): 0xf0, ("AlistM", 1): 10,
                            ("AlistS", 1): 0x92, ("LifeA", SITE): 0xf0}),
    ):
        yield Spec("MakeRedInitiator", changes={**select, **changes}, label=label)
    for count in (0, 1):
        yield Spec("TallyModePop", changes={**select, "TemRModePop": [0] * 19 + [count],
                   "TemBModePop": [0] * 6 + [5] + [0] * 13}, label=f"already-counted-{count}")

    # Release both former recruits, then fill from the end past a carrier,
    # initiator, black recruit and tombstone. LastFoodDrop is two LE words.
    roster = {"ListIndexA": 9, "AlistT": [0x90, 0xb2, 0x92, 0xb4, 0x94, 0x9a, 0xb0, 0x12, 0],
              "AlistM": [6, 2, 4, 6, 2, 3, 19, 6, 0], "AlistS": [9, 8, 7, 6, 5, 200, 0, 4, 0],
              "RedTask": 0, "RedDestX": 17, "RedDestY": 18}
    # S=1 gives 2 then 4. Each equality fails its strict pursuit gate.
    for label, plane, x, recruits, fx, fy, adults, seed in (
        ("underground", 2, 90, 10, 31, 19, 19, 1),
        ("x-equal", 1, 66, 10, 30, 19, 20, 1),
        ("recruits-equal", 1, 67, 4, 30, 41, 3, 1),
        ("lower-edge", 1, 67, 0, 30, 20, 4, 1),
        ("upper-edge", 1, 64, 0, 30, 40, 8, 1),
        ("pursuit", 1, 67, 5, 30, 40, 8, 1),
        ("one-recruit", 1, 75, 1, 30, 40, 8, 5),
        ("short-roster", 1, 96, 10, 30, 40, 8, 1),
    ):
        yield Spec("GetNewRedTask", changes={**roster, "MePlane": plane, "MeLocX": x,
                   ("ModePopB", 5): recruits, "LastFoodDrop": [fx, 0, fy, 0],
                   ("CastePopR", 1): [adults - 2, 2]}, seed=(seed, 1), label=label)

    # Fix all eight neighbours. For a goal one step east only E improves.
    east = SITE + 64
    ground = {"TERRAINset": 0, "LifeA": bytes(8192), "MapA": bytes(8192)}
    for label, x, y, changes in (
        ("at-goal", 20, 20, {}),
        ("blocked", 21, 20, {("MapA", east): 84}),
        ("yard-limit", 21, 20, {("MapA", east): 83}),
        ("house-limit", 21, 20, {"TERRAINset": 1, ("MapA", east): 144}),
        ("house-wall", 21, 20, {"TERRAINset": 1, ("MapA", east): 145}),
        ("occupied", 21, 20, {("LifeA", east): 0x12}),
        ("clear-beats-nearer", 22, 20, {("LifeA", east): 0x12}),
        ("fallback-bars-worse", 22, 20, {("MapA", east - 1): 16, ("LifeA", east): 0x12}),
        ("first-equal", 22, 20, {("MapA", east): 84}),
        ("clear-improves", 22, 20, {("MapA", east): 15}),
        ("imported-distance-wrap", 220, 20, {}),
    ):
        yield Spec("GetRedBestDirs", (1, 20, 20, x, y), {**ground, **changes}, label=label)

    leader = {**ground, **ant("A", 0xb0, 19), "AlistS": 0, ("LifeA", SITE): 0x9a,
              "RedPlane": 0, "RedLocX": 0, "RedLocY": 0, "RedDestX": 21, "RedDestY": 20,
              "RedTask": 1, "MePlane": 1, "MeLocX": 67, "MeLocY": 21,
              "FuzLocX": 67, "FuzLocY": 22, ("ModePopB", 5): 5}
    for label, seed, changes in (
        ("new-pursuit-old-goal", 1, {"RedTask": 0}),
        ("new-pursuit-immediate-retry", 5, {"RedTask": 0, "MeLocX": 75, "RedDestX": 20}),
        ("new-food-step", 1, {"RedTask": 0, "MePlane": 2, "LastFoodDrop": [20, 0, 16, 0],
                              ("CastePopR", 1): [0, 1]}),
        ("refresh-pursuit", 1, {"RedTask": 2}),
        ("retain-underground", 1, {"RedTask": 2, "MePlane": 2}),
        ("at-goal-retry", 5, {"RedDestX": 20}),
        ("blocked-keep", 1, {("MapA", east): 84}),
        ("cross-food", 1, {("MapA", east): 0x48, "FoodA": 1}),
        ("cross-hole", 1, {("MapA", east): 0x50}),
        ("red-turn", 1, {"AlistT": 0xb4, ("LifeA", SITE): 0xb4, ("LifeA", east): 0x92}),
        ("black-stall", 1, {("LifeA", east): 0x12}),
        ("imported-task", 1, {"RedTask": 3}),
    ):
        yield Spec("DoRedInitiator", (0,), {**leader, **changes}, seed=(seed, 1), label=label)

    # Aim at head or queen tail. Animation is an external effect here.
    fight = {**leader, ("LifeA", SITE): 0xb0, ("LifeA", east): 0xff, "AlistT": [0xb0, 0],
             "MeLocX": 21, "MeLocY": 20, "MeColor": 0, "MeType": 16, "MeMode": 0,
             "MeDir": 2, "MeCmd": 0, "MeStartedFight": 0, "MeDropAlarm": 0,
             "Invincible": 0, "DdPtr": 0, ("DeadX", 1): 10, ("DeadY", 1): 10,
             "RedLost": 0, "BlackLost": 0, "BAntsKilled": 0, "RAntsKilled": 0,
             "ListIndexB": 0, "ListIndexR": 0, "BlistT": 0, "RlistT": 0,
             "CurGameType": 1, "IsGameOver": 0, "PictureDialogsEnabled": 1}
    for label, r, changes in (
        ("player-wins", 1, {}),
        ("queen-tail", 1, {"MeLocX": 22, "MeType": 0x60, ("LifeA", east): 0xfe,
                           ("LifeA", east + 64): 0xff, "Invincible": 1}),
        ("enemy-notice", 3, {}),
        ("imported-attack-flag", 3, {"MeStartedFight": 1}),
        ("events-off", 3, {"PictureDialogsEnabled": 0}),
        ("player-drops-food", 3, {"MeType": 0x18, "FoodA": 0}),
        ("house-corpse", 1, {"TERRAINset": 1}),
        ("restore-old-corpse", 1, {("MapA", 650): 0x10, ("MapA", SITE): 0x48}),
    ):
        yield Spec("DoRedInitiator", (0,), {**fight, **changes}, seed=(1, r), label=label,
                   inputs={"bios_keyboard_flags": 0})
    for label, s in (("lost-before-tally", 0x4000), ("lost-after-tally", 1)):
        yield Spec("DoAntSimA", changes={**fight, "HealthR": 0, "BAntsExpired": 0,
                   ("TemRModePop", 19): 0}, seed=(s, 1), label=label)
    yield Spec("DoAntSimA", changes={**leader, "AlistT": 0x10, ("LifeA", SITE): 0x10,
               ("TemBModePop", 19): 0, ("TemRModePop", 19): 0}, seed=(1, 1), label="imported-black-19")


def strategy():
    # Cross the health, nest-size, numerical advantage and attack thresholds.
    for side, other, queen in (("B", "R", "RedQueens"), ("R", "B", "BlkQueens")):
        for hp, pop, rival, dug in ((8, 24, 8, 32), (25, 30, 30, 32), (42, 30, 30, 32),
                                    (60, 30, 30, 29), (60, 30, 30, 59),
                                    (65, 120, 35, 241), (70, 60, 50, 130)):
            yield Spec("Gstr" + side, changes={"Health" + side: hp, side + "popT": pop,
                       other + "popT": rival, "TilesDug" + side: dug, queen: 1, "JustToBeMean": 0,
                       "FlyAwayR": 0, ("CastePopR", 3): [16, 7]}, seed=(32, 1))
        color = 146 if side == "R" else 18
        for strength, seed in ((0, 1), (0, 2), (25, 1), (50, 0x8001)):
            for name, kind in (("GetNestDir", "N"), ("GetForageDir", "T")):
                scent = "PherMap" + side + kind
                yield Spec(name, (20, 20, 2, color), {scent: bytes(2048), (scent, 330): strength,
                           (scent, 362): 40 if strength else 0, "LastNewHole" + side: [22, 20]}, seed=(seed, 1))
    yield Spec("GstrR", changes={"JustToBeMean": 1})
    yield Spec("GetStrategy", changes={"MePlane": 2})
    for x, y, seed in ((0, 0, 5), (127, 63, 2), (127, 63, 1)):
        yield Spec("GetStrategy", changes={"MePlane": 1, "MeLocX": x, "MeLocY": y, "SpidOn": 1,
                   "SpidX": x * 16 + 8, "SpidY": y * 16 + 8}, seed=(seed, 1))
    yield Spec("SetModeProd", changes={"ModePopB": [30, 0, 0], ("modeLevels", 0, "mid"): 65535})
    yield Spec("SetCasteProd", changes={("CastePopB", 1): [0] * 4, "IdealCaste": [0] * 4})
    for auto, caste in ((0, 2), (0, 4), (0, 6), (1, 2), (1, 6)):
        yield Spec("GetNewModeB", (caste,), {"ModeAuto": auto, "StrategicModeB": 2, "ModeMe": 4})

    # Mixed colonies, soldier and worker, skipped slots and existing recruits.
    roster = {}
    for side in "ABR":
        roster["ListIndex" + side] = 9
        roster[side + "listT"] = [16, 50, 18, 18, 146, 178, 176, 146, 0]
        roster[side + "listM"] = [6, 2, 6, 4, 1, 2, 19, 6, 0]
    for count in (1, 3, 10):
        for name in ("Recruit", "RecruitRed"):
            yield Spec(name, (count,), roster)
    for count in (2, 6, 10):
        yield Spec("UnRecruit", (0,), {**roster, ("TemBModePop", 6): count})
    yield Spec("UnRecruitRed", changes=roster)
    for plane, x in ((1, 20), (1, 30), (2, 20), (3, 20)):
        yield Spec("GetDefendDir", (20, 20, 2), {"MePlane": plane, "ChaseSpid": 0, "FuzLocX": x,
                   "FuzLocY": 20, ("ModePopB", 5): 8})
        yield Spec("GetRedDefendDir", (20, 20, 2), {"RedPlane": plane, "RedLocX": x,
                   "RedLocY": 20, ("ModePopR", 5): 8})
    yield Spec("GetDefendDir", (20, 20, 2), {"MePlane": 1, "ChaseSpid": 1, "SpidX": 320, "SpidY": 320})
    yield Spec("GetAlarmDir", (20, 20, 2), {("PherMapA", 362): 200})
    for xy in ((0, 63), (127, 0)):
        yield Spec("Bounce", xy)
        yield Spec("GetForageDir", (*xy, 2, 146))


def patch(x, y):
    return {("CurYardPnt", 0, "x"): x, ("CurYardPnt", 0, "y"): y}


def colonies():
    # The red grid has two canonical storage owners split after column one.
    def population(side, x, y):
        return ("red_yard_population_tail", (x - 2) * 16 + y) if side == "R" and x >= 2 else (
            "YMapPop" + side, x * 16 + y)

    base = {**patch(8, 8), "YMapPopB": bytes(192), "YMapPopR": bytes(32),
            "red_yard_population_tail": bytes(160), "BpopT": 0, "RpopT": 0, "ForSaleState": 0,
            "CurGameType": 2, "YardCycle": 0, "LayDownQueenMode": 0, "LastColonyPopR": 2}
    for red in (0, 40):
        # Exceed the house eviction threshold, with and without red survivors.
        yield Spec("SimColonies", changes={**base, "YMapPopB": [10] * 26 + [0] * 166,
                   "RpopT": red, "BpopT": 300})
    for side in "BR":
        other = "B" if side == "R" else "R"
        for x in (3, 11):
            state = {**base, population(side, x, 1): 1, population(other, x, 1): 5,
                     population(other, x, 2): 8, population(side, 7, 7): 249,
                     "RpopT": 300, "CastePopB": [0] * 6}
            yield Spec("SimColonies", changes=state, seed=(5, 1))
        yield Spec("SimColonies", changes={**base, population(side, 5, 2): 250}, seed=(5, 1))
    yield Spec("SimColonies", changes={**base, "CastePopB": [0] * 6})
    yield Spec("SimColonies", changes={**base, population("B", 3, 3): 5, population("R", 3, 3): 5})
    yield Spec("SimColonies", changes={**base, "ForSaleState": 1, "LayDownQueenMode": 1, "SwarmDelayB": 20,
               "SwarmDelayR": 20, "QueenStorageB": 2, "QueenStorageR": 3, "SwarmCntB": 3, "SwarmCntR": 5})
    yield Spec("MaintainSwarm", changes={"SwarmCntB": 80, "SwarmCntR": 4,
                                         "QueenStorageR": 52, "QueenStorageB": 1})
    for s in (5120, 16385):
        yield Spec("Reproduce", (11, 0, 0), seed=(s, 1))
    for xy in ((500, 60), (226, 106)):
        yield Spec("StartMigrate", xy, {population("B", 3, 4): 0})
    # A click left of the yard sets the column to -1. The subsequent
    # population lookup at row four reads the byte owned by UnCarryCaste[4].
    yield Spec("StartMigrate", (90, 106), label="left-of-yard")
    for xy in ((10, 30), (254, 106)):
        yield Spec("EndMigrate", xy, {"MigrateX": 3, "MigrateY": 4,
                                      population("B", 3, 4): 80, population("B", 4, 4): 240})


def yard():
    yield from colonies()
    yield Spec("DoSimYard", changes={"NodeNum": 38, "YardCycle": 1023, "BoyHere": 1})
    for terrain, seed in ((1, 1), (0, 8), (0, 0x85A36373)):
        yield Spec("SimRain", changes={"TERRAINset": terrain, "RainOn": 0, "GlobalKey": 0}, seed=(1, seed))

    # Reach an interior animation frame on the current patch. The first
    # S(128)/S(64) pair can hit both a listed ant and the spider.
    for node, x, y in ((0, 0, 2), (2, 0, 2), (10, 0, 1), (12, 1, 0), (21, 1, 3), (33, 0, 0)):
        for tog in (0, 1):
            state = {**patch(x, y), "NodeNum": node, "NodeCnt": 0, "FootTog": tog,
                     "ForSaleState": 0, "MapMode": 0, "YardMode": 2, "MePlane": 1, "CurGameType": 2,
                     "BpopT": 1, "RpopT": 0, "ListIndexA": 1, "AlistX": 2, "AlistY": 4,
                     "AlistT": 18, "LifeA": bytes(8192), ("LifeA", 132): 18, "SpidX": 32, "SpidY": 64}
            yield Spec("SimKidInside", changes=state, seed=(1, 1))
    yield Spec("SimKidInside", changes={"NodeNum": 10, "NodeCnt": 3, "ForSaleState": 0}, seed=(3, 1))

    boy = {"BoyIsMowing": 0, "BoyHere": 1, "BoyTurnCnt": 2, "FootHere": 0, "BoyStandCnt": 1,
           "NodeNum": 38, "BoyX": 230, "BoyY": 123, "BoyPx": 5, "BoyPy": 8, "BoyDir": 1,
           "RainOn": 0, "CurGameType": 2, **patch(8, 8)}
    for here, seed, rain in ((1, 450, 0), (1, 150, 0), (1, 25, 1), (3, 50, 0)):
        yield Spec("SimKidOutside", changes={**boy, "BoyHere": here, "RainOn": rain}, seed=(seed, 1))
    for here in (2, 4, 5):
        row = 5 if here == 5 else 12
        for x, y in ((3, row + 1), (4, row), (3, row)):
            yield Spec("SimKidOutside", changes={**boy, "BoyHere": here, "BoyPx": x, "BoyPy": y})
    for x, y, here in ((30, 20, 1), (400, 205, 1), (173, 90, 1), (173, 90, 3), (125, 70, 1)):
        yield Spec("SimKidOutside", changes={**boy, "BoyX": x, "BoyY": y, "BoyHere": here})
    yield Spec("SimKidOutside", changes={**boy, "BoyTurnCnt": 0, "BoyStandCnt": 0}, seed=(16, 1))
    yield Spec("SimKidOutside", changes={**boy, "FootHere": 1, "YardCycle": 1})
    for direction, tog in product((1, 2), (0, 1)):
        yield Spec("SimKidOutside", changes={**boy, **patch(5, 8), "FootTog": tog, "BoyDir": direction,
                   "BoyHere": 3, "BoyIsMowing": 1, "LastMowX": 5, "LastMowY": 8, "MeMode": 2})
    yield Spec("SimKidOutside", changes={**boy, "BoyIsMowing": 1, "BoyHere": 3, "LastMowX": 1,
               "YMapPopB": [24] * 192, "red_yard_population_tail": [30] * 160})
    for x, y in ((5, 8), (8, 8), (2, 8), (5, 11), (5, 4)):
        yield Spec("FollowBoyDir", changes={**boy, "DogPx": x, "DogPy": y, "BoyIsMowing": 1})
    for x, y in ((3, 3), (10, 0), (6, 3), (6, 0)):
        yield Spec("FollowCatDir", changes={"DogPx": x, "DogPy": y})
    for x, y, direction, count, cat, node in ((140, 10, 0, 2, 0, 0), (360, 208, 2, 1, 0, 0),
                                              (260, 100, 4, 2, 0, 0), (200, 125, 1, 0, 1, 0),
                                              (250, 130, 1, 0, 0, 0), (150, 60, 2, 0, 0, 38)):
        yield Spec("SimDog", changes={**boy, "DogDir": direction, "DogX": x, "DogY": y, "DogPx": 4,
                   "DogPy": 5, "DogTurnCnt": count, "CatOn": cat, "NodeNum": node}, seed=(3, 1))
    yield Spec("MakeBark", (2, 5), {"MapMode": 1})
    yield Spec("SimDog", changes={"DogTurnCnt": 1, "DogDir": 1, "DogX": 250, "DogY": 130}, seed=(5, 1))
    for active, frame in ((1, 1), (2, 11)):
        yield Spec("SimCat", changes={"CatOn": active, "CatCycle": 2, "CatX": 350, "CatY": 25,
                   "CatDir": 2, "CatFrame": frame}, seed=(1, 1))
    for active, x, direction, frame, seed in ((1, 390, 6, 5, 1), (1, 252, 6, 5, 2), (1, 495, 2, 1, 3),
                                              (1, 260, 2, 2, 16), (1, 260, 2, 2, 2), (0, 260, 2, 0, 8),
                                              (2, 270, 6, 12, 3), (3, 252, 2, 29, 1), (3, 264, 2, 23, 1)):
        yield Spec("SimCat", changes={"CatOn": active, "CatDir": direction, "CatCycle": 101, "CatX": x,
                   "CatY": 25, "CatFrame": frame, "CatDelay": 0, "DogX": 390, "DogY": 25,
                   "DogDir": 2, "BoyHere": 0, "MapMode": 0, "YardMode": 0}, seed=(seed, 1))
    yield Spec("SimBird", changes={"BirdOn": 1, "BirdX": -20, "BirdY": 30})
    yield Spec("SimBird", changes={"BirdOn": 1, "BirdX": 152, "BirdGoalX": 155, "BirdGoalY": 70,
                                  "BirdY": 70, "MapMode": 0, "YardMode": 0}, seed=(1, 1))
    yield Spec("SimBird", changes={"BirdOn": 0, "BirdDelay": 100000, "main_iteration_count": 1})
    yield Spec("GetMowDir", (4, 15), {"GrassMap": [0] * 12})
    for mode in (0, 1):
        yield Spec("FootFall", (18, 18), {"BoyDir": 1, ("LifeA", SITE): 255, "SuserX": 25,
                   "SuserY": 20, "MeLocX": 20, "MeLocY": 20, "MeMode": mode, "MePlane": 1})
        yield Spec("MowerFall", (18, 18), {"SpidOn": mode, "MeMode": mode, "MePlane": 1,
                   "CurGameType": 2, "ListIndexA": 0}, seed=(0x4001, 1))


def player():
    base = {"MeMoveMe": 1, "MeMode": 0, "MeLocX": 20, "MeLocY": 20, "MeDir": 2, "MeHealth": 75,
            "MeSteps": 0, "MeType": 16, "MeColor": 0, "MeDropAlarm": 1, "MeScent": 50,
            "TERRAINset": 0, "OptionStates": 0, "MeCmd": 0, "MeCrazyCnt": -2, "MePlane": 1,
            "MeGoalPlane": 1, "MeGoalX": 21, "MeGoalY": 20, "MapA": bytes(8192), "LifeA": bytes(8192)}

    # Isolate a single route, including the direction just vacated.
    blocked = {**base, "MeCmd": 2, "MeGoalX": 24, "MeLastX": 21, "MeLastY": 20,
               "MapA": [255] * 8192, "MeCrazyDir": 2, "MeCrazyRot": 0}
    for delta, rot in product((64, 63, 65, -64), (0, 1, -1)):
        yield Spec("GetMyRandDirs", (rot, 2, 1, 20, 20, 24, 20),
                   {**blocked, ("MapA", SITE + delta): 0})
    for count in (-2, -1, 5):
        yield Spec("GetMyBestDir", (1, 20, 20, 24, 20), {**blocked, "MeCrazyCnt": count,
                   ("MapA", SITE - 64): 0})
    yield Spec("GetMyNextRandDirs", (1, 20, 20, 24, 20), blocked)
    yield Spec("CheckMyBestDirs", (0, 1, 20, 20, 120, 20), {**base, "MeGoalX": 120})

    for plane, side in enumerate("ABR", 1):
        for kind, seed in ((18, 1), (50, 3), (98, 3)):
            yield Spec("YellowFight", (plane, 0), {**base, **ant(side, kind | 128), "Invincible": 0,
                       "MePlane": plane, "MeLocX": 19, "MeCmd": 3, "MeTargLifePlane": plane,
                       "MeTargIndex": 0}, seed=(1, seed))
        if plane == 1:
            continue
        ground = "Map" + side
        hole = ("HoleMap" + side, 20)
        surface_x = 20 if plane == 2 else 80
        nest = {**base, "MePlane": plane, "MeGoalPlane": plane, "MapPlane": plane,
                ground: bytes(4096), "Life" + side: bytes(4096), hole: surface_x}
        yield Spec("DoAntSimY", changes={**nest, "MeType": 96, "Cycle": 1})
        yield Spec("EnterNest", changes={**base, "MeType": 96, "MeLocX": surface_x})
        yield Spec("ExitNest", changes={**nest, "MeLocY": 1, hole: 0})
        for dest, tile in ((plane, 0), (5 - plane, 255), (5 - plane, 0)):
            yield Spec("ExitNest", changes={**nest, "MeType": 96, "MeGoalPlane": dest,
                       "MeLocY": 2, "MapA": [tile] * 8192})
        for track in (0, 1):
            yield Spec("DoAntMoveY", changes={**nest, "MeLocY": 1, "MeGoalY": 0, "MeGoalX": 20,
                       (ground, 1280): 24, "OptionStates": track})
        for kind in (16, 96):
            yield Spec("DoAntMoveY", changes={**nest, "MeType": kind, (ground, SITE + 64): 20})
        # Dig into row one from directly below the exit.
        yield Spec("DoAntMoveY", changes={**nest, "MeLocY": 2, "MeGoalX": 20, "MeGoalY": 1,
                   "MeCmd": 2, ground: [32] * 4096, (ground, 1282): 0})

    for track, dest in ((0, 1), (1, 1), (0, 2)):
        yield Spec("DoAntMoveY", changes={**base, ("MapA", SITE + 64): 0x50, "MeGoalPlane": dest,
                   "MeType": 24, "MeColor": 128, "MapPlane": 1, "OptionStates": track,
                   "LastNewHoleB": [21, 20]})
    for tile in (0x76, 0x78, 0x77):
        yield Spec("DoAntMoveY", changes={**base, "TERRAINset": 1, ("MapA", SITE + 64): tile})
    for tile in (0, 72, 255):
        yield Spec("DoAntMoveY", changes={**base, "MeCmd": 1, "MeType": 24, ("MapA", SITE + 64): tile})
    yield Spec("DoAntMoveY", changes={**base, "MeCmd": 1, "MeType": 24, "MapA": [255] * 8192})
    yield Spec("DoAntMoveY", changes={**base, ("MapA", SITE + 64): 0x50, "MapPlane": 2})
    # A directed off-map click tests both coordinate clamps at the corner.
    yield Spec("DoAntMoveY", changes={**base, "MeCmd": 1, "MeLocX": 0, "MeLocY": 0,
               "MeGoalX": -1, "MeGoalY": -1}, label="off-map-goal")


def deaths():
    # The switch belongs to the player command module. Isolate its eleven
    # causes and the rebirth search through eggs, nest workers and surface ants.
    base = {"MeMode": 0, "MeType": 16, "MeDir": 2, "MePlane": 1, "MeLocX": 18, "MeLocY": 20,
            "MeDropAlarm": 0, "MeStartedFight": 0, "CurGameType": 1, "ColonyTotalBlack": 1,
            "LifeA": bytes(8192), ("LifeA", 18 * 64 + 20): 255,
            "ListIndexA": 0, "ListIndexB": 0, "ListIndexR": 0,
            "AlistT": [0, 0], "BlistT": [0, 0], "RlistT": [0, 0]}
    for cause, events in product(range(11), (0, 1)):
        yield Spec("YellowDeath", (cause,), {**base, "PictureDialogsEnabled": events,
                   "MeStartedFight": events, "MeMode": int(cause == 3)}, label=f"cause-{cause}-events-{events}")
    for side, kind, player in (("B", 3, 96), ("B", 18, 16), ("A", 18, 16), ("R", 18, 16), ("B", 3, 16)):
        yield Spec("YellowDeath", (0,), {**base, **ant(side, kind), side + "listT": [kind, 0],
                   "MeType": player, "MeDropAlarm": 1}, returns={"win_Events": 1, "mySoundIsDone": 1})
    for tile in (0, 255):
        yield Spec("YellowDeath", (5,), {**base, "MeType": 24,
                   "MapA": [tile] * 8192, "TERRAINset": 0}, inputs={"bios_keyboard_flags": 0})
    yield Spec("YellowDeath", (8,), {**base, "CurGameType": 2, "AlistT": 146, "RlistT": 146,
               "BlistT": 146})


def hazards():
    # A waiting ant lion can reach YellowDeath through player contact, or
    # attempt to displace food before checking for prey.
    base = {"LionIndex": 1, "LionListX": 20, "LionListY": 20, "LionListT": 1, "LionListM": 0,
            "TERRAINset": 0, "LifeA": bytes(8192), "MapA": bytes(8192)}
    for events in (0, 1):
        yield Spec("DoAntLions", changes={**base, "MeMode": 0, "MePlane": 1, "MeType": 16,
                   "MeLocX": 20, "MeLocY": 20, ("LifeA", SITE): 255, "PictureDialogsEnabled": events,
                   "ListIndexA": 0, "ListIndexB": 0, "ListIndexR": 0, "AlistT": 0, "BlistT": 0,
                   "RlistT": 0, "CurGameType": 1})
    for seed, fill in ((1, 0), (256, 81)):
        yield Spec("DoAntLions", changes={**base, "MapA": [fill] * 8192, ("MapA", SITE): 72},
                   seed=(seed, 1))
    # Advance the last segment across the removal threshold.
    for direction, x, y in ((0, 20, -6), (1, 134, 20), (2, 20, 69), (3, -6, 20)):
        yield Spec("DoPillar", changes={"TERRAINset": 0, "PillarState": 1, "PillarSeg": 1,
                   "PillDir": direction, "PillarX": x, "PillarY": y, "LifeA": bytes(8192)})
