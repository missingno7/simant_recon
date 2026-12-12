"""Directed inputs only. Expected values always come from executing SIMANT.EXE."""
from dataclasses import dataclass, field
from itertools import product


SEEDS = ((1, 1), (0xBEEF, 0xDEADBEEF), (0x7ACE, 0x7FFFFFFF))
SITE = 20 * 64 + 20


@dataclass
class Spec:
    name: str
    args: tuple = ()
    changes: dict = field(default_factory=dict)
    seed: tuple = SEEDS[1]
    clock: int = 0x1234
    returns: dict = field(default_factory=lambda: {"win_IsWinOpen": 0})
    label: str = ""
    overlay: dict = field(default_factory=dict)
    inputs: dict = field(default_factory=dict)

    @property
    def seeds(self):
        return dict(zip("SR", self.seed, strict=True))


def random_cases():
    for s, r in (*SEEDS, (0, 0), (0x8000, 0x80000000), (65535, 0xFFFFFFFF)):
        for mask in (2, 4, 8, 16, 32, 64, 128, 256):
            yield Spec(f"SRand{mask}", seed=(s, r))
        for name in ("SRand1", "RRand", "SGIRand", "SGRand", "SGSRand"):
            for bound in (1, 7, 255, 32767):
                yield Spec(name, (bound,), seed=(s, r))
        yield Spec("GetSRandSeed", seed=(s, r))
        yield Spec("SetRRandSeed", seed=(s, r))
    for value in (0, -1, 1, -32768, 32767):
        yield Spec("SetSRandSeed", (value,))
    for seed in SEEDS:
        yield Spec("RRand", (-7,), seed=seed)
        yield Spec("SRand1", (65535,), seed=seed)
    for clock in (0, 0x3751, 0x1234, 0x12345678, 0xFFFFFFFF):
        for name in ("SeedSRand", "SeedRRand"):
            yield Spec(name, clock=clock)
    yield Spec("GetRRandSeed")
    yield Spec("GetRRandSeed", inputs={"bios_tick_count": 0xABCDEF12}, label="supplied-count")


def generation_cases():
    for game, seed in product(range(4), SEEDS):
        state = {"CurGameType": game, "TERRAINset": 0}
        label = f"type-{game}-seed-{seed[0]}"
        yield Spec("RandYard", (), state, seed, label=label)
        yield Spec("RandWorld", (seed[0], int(game != 2), 1, 11, 8),
                   {**state, "MeNestStarted": int(game != 2)}, seed, label=label)
    # Force both nest walks, both kinds of house row and absent queens.
    for seed, x, y, black, red in ((7, 0, 0, 0, 0), (37, 1, 5, 6, 8), (17, 11, 8, 70, 70)):
        yield Spec("RandWorld", (seed, black, red, x, y),
                   {"CurGameType": 2, "MeNestStarted": int(black > 0), "TERRAINset": int(x < 2)})
    yield Spec("ClrArrays")
    yield Spec("InitSimVars")
    yield Spec("GenerateTutorial")
    blocked = bytes([0x51]) * 8192
    yield Spec("InitYelloAnt", changes={"CurGameType": 2, "MeNestStarted": 0, "MapA": blocked})
    yield Spec("AddFood", (12, 0), {"LifeA": bytes([16]) * 8192})
    for game in range(4):
        yield Spec("InitYelloAnt", changes={"CurGameType": game, "MeNestStarted": int(game != 2),
                                           "MeDropAlarm": game % 2, "RebornX": 32, "RebornY": 10})
    for side, color in zip("BR", ("Black", "Red")):
        for count in (0, 96):
            yield Spec(f"DigOut{side}Nest", (count,))
        # Walk a fresh nest far enough to encounter the clamps at both edges.
        yield Spec(f"DigOut{side}Nest", (1350,), {"Map" + side: bytes([32]) * 4096}, seed=(12, 1))
        yield Spec(f"Add{color}Ants", (1,), {"MapA": blocked})
        yield Spec(f"Place{color}Queen")
        yield Spec("MakeBlkQueen" if side == "B" else "MakeRedQueen", (28, 12, 2))
        for count, length in ((32, 0), (2, 999)):
            yield Spec(f"Add{color}Ants", (count,), {"ListIndexA": length})
    for angle in (-1, 0, 1, 63, 64, 65, 127, 128, 191, 192, 255, 256):
        for name in ("fracSIN", "fracCOS"):
            yield Spec(name, (angle,))
    for x, y in ((-1, -1), (20, 20), (128, 64)):
        yield Spec("GrabMap", (x, y))
    for n, sound, terrain in ((0, 0, 0), (25, 1, 0), (-1, 0, 1)):
        yield Spec("AddFood", (n, sound), {"TERRAINset": terrain})
    yield Spec("MakeMap", (11, 8), {"TERRAINset": 0})
    yield Spec("MakeMap", (2, 5), {"TERRAINset": 1})
    yield Spec("MakeYardPatch", changes={"TERRAINset": 0})
    # Controlled outputs at the external OverlayTileSet boundary (edit_view.c).
    yield Spec("MakeYardPatch", changes={"TERRAINset": 1, "Barrier": 144},
               overlay={"TERRAINset": 0, "Barrier": 80})
    yield Spec("MakeHousePatch", (1,), {"TERRAINset": 0, "Barrier": 80},
               overlay={"TERRAINset": 1, "Barrier": 144})
    # Keep the published room IDs stable and exercise every selector through 0x25.
    rooms = (0, 1, 2, 4, 5, 6, 7, 8, 9, 12, 15, 20, 36)
    for n in (*rooms, *(i for i in range(38) if i not in rooms)):
        yield Spec("MakeHousePatch", (n,), {"TERRAINset": 1})
    for name in ("FloorTiles", "CarpetFloorL", "CarpetFloorR", "MakeKitchenWall", "MakeSink"):
        yield Spec(name, changes={"TERRAINset": 1})
    for name in ("MakeLint2", "TileFrame1", "TileFrame2"):
        yield Spec(name, (5, 24, 6, 25))
    for name in ("MakeOutletV", "MakeOutletH", "MakePlugV", "MakePlugH",
                 "MakeKnob", "MakePenny", "MakeClip"):
        yield Spec(name, (20, 20))
    for name in ("FillMap", "FillMapLegs"):
        yield Spec(name, (3, 30, 2, 35, 4))
        yield Spec(name, (30, 3, 35, 2, 4))
    yield Spec("AddRocks")
    for size in (3, 5):
        for shape in range(6):
            yield Spec(f"AddRock{size}", (20, 20, shape), {"MapA": bytes(8192)})
        yield Spec(f"AddRock{size}", (20, 20, 1), {("MapA", SITE): 0x51})


def scent_cases():
    levels = bytes(range(256)) * 8
    for side in "BR":
        yield Spec(f"FillHoles{side}N", changes={f"HoleMap{side}": [0, 10, 12],
                                                ("MapA", 10 * 64 + 1): 0x51,
                                                ("MapA", 12 * 64 + 2): 0})
        for scent in ("N", "T"):
            symbol = f"PherMap{side}{scent}"
            yield Spec(f"ColonySmell{side}{scent}", changes={symbol: levels})
            for old in (10, 30, 50):
                yield Spec(f"JamScent{side}{scent}", (19, 11, 30), {(symbol, 293): old})
    for level in (8, 9, 255):
        yield Spec("SmoothAlarm", changes={"PherMapA": bytes([level]) * 2048})
    yield Spec("SmoothAlarm", changes={"PherMapA": levels})
    for name in ("AlarmHere", "AlarmHere2"):
        for old, level in ((0, 1), (199, 1), (199, 2), (100, 25), (201, 255)):
            yield Spec(name, (19, 11, level), {("PherMapA", 293): old})
    for red in (0, 1):
        symbol = "PherMapRT" if red else "PherMapBT"
        for value in (0, 5):
            yield Spec("DecTSmell", (19, 11, red), {(symbol, 293): value})
        for x, y, d in ((0, 0, 6), (0, 0, 0), (63, 31, 2), (63, 31, 4), (8, 5, 2)):
            yield Spec("GetSmellT", (x, y, d, red), {(symbol, 293): 173})


def food_cases():
    for name in ("CountAnts", "FullCount", "CountUpdate", "InitWater"):
        yield Spec(name)
    for rain, clearing in product((0, 1), repeat=2):
        yield Spec("DoWater", changes={"RainOn": rain, "ClearRainFlag": clearing, "WaterTable": 40})
    for game in (1, 2):
        yield Spec("CountAnts", changes={"CurGameType": game, "MeColor": 128, "MeMode": 0, "MeType": 16,
                                         "ListIndexA": 0, "ListIndexB": 0, "ListIndexR": 0,
                                         ("CastePopB", 5): 1, ("CastePopR", 5): 1, "JustXfered": 0,
                                         "ColonyTotalRed": 1, ("CurYardPnt", 0, "x"): 11,
                                         ("CurYardPnt", 0, "y"): 8})
    yield Spec("CountAnts", changes={**slots("A"), **slots("B"), **slots("R"), ("CastePopR", 5): 0})
    drops = {("MapA", x * 64 + 20): 0x74 + x % 4 for x in range(100)}
    for rain, terrain, seed in ((1, 0, 25), (0, 0, 5), (1, 1, 5)):
        yield Spec("DoWater", changes={**drops, "RxTab": list(range(100)), "RyTab": [20] * 100,
                                       "RainOn": rain, "TERRAINset": terrain, "WaterTable": 40,
                                       "ClearRainFlag": 1}, seed=(seed, 1))
    yield Spec("DoWater", changes={"RainOn": 0, "TERRAINset": 0, "WaterTable": 40,
                                   "ClearRainFlag": 0}, seed=(5, 1))
    for level in (0, 50):
        yield Spec("PlaceDrop", (99,), {"MapA": bytes(8192), "PherMapBN": [level] * 2048,
                                        "PherMapRN": [level] * 2048})
    yield Spec("PlaceDrop", (0,), {"MapA": [0x51] * 8192})
    for name, tiles in (("AddWater", [0, 0x2e]), ("DropWater", [0x4e, 0x5d])):
        changes = {("Map" + side, x * 64 + 32): tiles[x % 2] for side in "BR" for x in range(64)}
        yield Spec(name, (32,), changes)
    for terrain, tile, count in ((0, 0x48, 1), (0, 0x49, 0), (1, 0x18, 1), (1, 0x1b, 5)):
        yield Spec("PickupFoodA", (20, 20), {"TERRAINset": terrain, ("MapA", SITE): tile, "FoodA": count})
    for terrain, tile in product((0, 1), (1, 5, 9, 24, 39, 72, 75)):
        yield Spec("DropFoodA", (20, 20), {"TERRAINset": terrain, ("MapA", SITE): tile, "DROPdir": 0})
    for tile in (2, 40):
        yield Spec("FoodFall", (20, 20), {("MapA", SITE): tile, "DROPdir": 0})
    yield Spec("FoodFall", (0, 20), {("MapA", 20): 40, "DROPdir": 3})
    for side in "BR":
        for tile, count in ((0x10, 1), (0x10, 0), (0x12, 2), (0, 0), (0x20, 1)):
            yield Spec("PickupFood" + side, (20, 20), {("Map" + side, SITE): tile, "Food" + side: count})
        for y, length in ((0, 0), (20, 0), (20, 500)):
            yield Spec("PlaceEgg" + side, (20, y, 1 if side == "B" else 129), {"ListIndex" + side: length})
        for x, y in ((20, 1), (0, 63), (63, 63), (20, 20)):
            fields = {"ExitMap" + side: [22] * 4096, ("Map" + side, x * 64): 0}
            for verb in ("Enter", "Exit"):
                yield Spec(f"Get{verb}Dir{side}", (x, y, 0), fields)
        yield Spec(f"GetExitDir{side}", (20, 1, 2), {("Map" + side, 1280): 0x18})
    for x, y in product((-1, 0, 1), repeat=2):
        yield Spec("GetDir", (7, 9, 7 + x, 9 + y))
    for args in ((1, 2, 4, 6), (0, 0, 256, -500), (30, 20, 30, 20)):
        yield Spec("GetDis", args)
    for xy in ((-1, 22), (64, 10), (0, 0), (0, 1), (63, 63), (32, 64)):
        yield Spec("InNestBounds", xy)
    for tile in (0, 31, 32, 46, 47, 255):
        yield Spec("IsItDirt", (tile,))


def slots(side):
    red = 128 if side == "R" else 0
    return {"ListIndex" + side: 5, side + "listX": [20, 10, 11, 20, 20],
            side + "listY": [20, 20, 20, 19, 20], side + "listT": [16 + red, 0, 1 + red, 16 + red, 96 + red],
            side + "listM": [4, 1, 8, 4, 9], side + "listS": [1, 0, 0, 3, 0]}


def list_cases():
    for side in "ABR":
        state = slots(side)
        yield Spec("CompactList" + side, changes=state)
        for xy in ((20, 20), (10, 20), (11, 20), (4, 3)):
            extra = () if side == "A" else (16 if side == "B" else 144,)
            yield Spec("FindIn" + side + "List", xy + extra, state)
        for length in (0, 1000 if side == "A" else 500):
            yield Spec(f"AddAntTo{side}List", (20, 20, 144 if side == "R" else 16, 4, 123),
                       {"ListIndex" + side: length, ("Life" + side, SITE): 0})
        if side != "A":
            yield Spec("Drown" + side + "List", (20,), state)
            yield Spec("ClearList" + side, changes=state)
    yield Spec("RemoveFromAList", (1,), slots("A"))
    for colony in (0, 1):
        yield Spec("GetFromAlist", (colony,), slots("A"))
    yield Spec("GetFromAlist", (0,), {"ListIndexA": 1, "AlistT": 16})
    for typ, mode, x in ((16, 4, 20), (16, 3, 20), (144, 4, 80), (16, 6, 70)):
        yield Spec("ExitHole", (x, 20, typ, mode, 119), {"MapA": bytes(8192)})
    yield Spec("ExitHole", (20, 20, 16, 4, 123), {"MapA": [81] * 8192})
    for attr in (0, 16):
        yield Spec("ExitHole", (20, 20, 16, 4, 0),
                   {"MapA": bytes(8192), "ListIndexA": 1000, "AlistT": [attr] * 1000})
    yield Spec("BuildAntListA", changes={"LifeA": [0, 16, 254, 255, 144]})
    yield Spec("BuildAntListA", changes={"LifeA": [16] * 1000 + [0] * 7192})


def life_cases():
    for side, plane in zip("ABR", (1, 2, 3)):
        state = slots(side)
        for index in (-1, 2, 5):
            yield Spec("GetAntIndex", (plane, index, -1, -2, -3, -4, -5), state)
            yield Spec("SetAntIndex", (plane, index, 10, 11, 144, 6, 259), state)
        for x in (11, 40):
            yield Spec("FindLifeIndex", (plane, x, 20, 1, 7, 127), state)
            yield Spec("FindAntIndex", (plane, x, 20, 129 if plane == 3 else 1), state)
        for n in (1, 500 if plane != 1 else 1000):
            yield Spec("AddAntToList", (plane, 20, 20, 18, 4, 5), {"ListIndex" + side: n})
        for tile in (0, 0x10, 0x1e, 0x2e, 0x30, 0x48, 0x51):
            inputs = {("Map" + side, SITE): tile, ("Life" + side, SITE): 0, "MeType": 16,
                      "MeWantFood": 0, "TERRAINset": 0}
            for name in ("IsClearTile", "IsItFoodAt", "IsNotObstacle", "IsItDigable", "IsLiftable"):
                yield Spec(name, (plane, 20, 20), inputs)
            if tile in (0, 0x30, 0x51):
                yield Spec("PickupMyRock", (plane, 20, 20), inputs)
            if tile in (0, 0x10, 0x48):
                yield Spec("PickupMyFood", (plane, 20, 20), inputs)
            yield Spec("TileCanBeMovedOn", (plane, 20, 20, plane, 19, 20, 1), inputs)
        for value in (0, 0x10, 0xff):
            inputs = {("Life" + side, SITE): value, ("Map" + side, SITE): 3,
                      "MePlane": plane, "MeMode": 0}
            for name in ("IsItYellow", "IsClear3x3", "GetLife", "IsClearTile"):
                yield Spec(name, (plane, 20, 20), inputs)
            yield Spec("ClearLife", (plane, 20, 20, 16), inputs)
        for name in ("IsItAHole", "DropPebble"):
            yield Spec(name, (plane, 20, 0), {("Map" + side, 1280): 80 if plane == 1 else 24,
                                              ("HoleMapB", 20): 20, ("HoleMapR", 20): 80})
        yield Spec("IsItAHole", (plane, 20, 20))
        yield Spec("IsSamePlane", (plane,), {"MePlane": 1})
    for plane in (0, 1, 2, 3, 4):
        for xy in ((-1, 0), (20, 20)):
            for name in ("GetMap", "GetLife", "IsValidLocation"):
                yield Spec(name, (plane, *xy))
            for name in ("SetMap", "SetLife"):
                yield Spec(name, (plane, *xy, 17))
    for side, limit in (("A", 128), ("B", 64)):
        for xy in ((0, 0), (limit - 1, 63), (-1, 0), (0, -1), (limit, 0), (0, 64)):
            yield Spec("IsValid" + side, xy)
    for tile in (0, 1, 7, 8, 15, 16, 19, 20, 129, 254, 255):
        for name in ("IsYellowAnt", "IsThisEgg", "IsItNFood"):
            yield Spec(name, (tile,))
    for plane, tile in product((0, 1, 2), (0, 16, 28, 32, 48, 50, 72, 81, 84)):
        for name in ("IsThisGrass", "IsThisFood", "IsThisPebble"):
            yield Spec(name, (plane, tile))
    for terrain, tile in product((0, 1), (0x50, 0x51, 0x59, 0x60)):
        for name in ("IsNotBarrier", "IsLessThanHole"):
            yield Spec(name, (tile,), {"TERRAINset": terrain})
    yield Spec("IsSamePlane", (0,), {"MePlane": 1})
    for plane, y, digging, x in product((2, 3), (0, 1), (0, 1), (19, 20)):
        yield Spec("TileCanBeMovedOn", (plane, 20, y, plane, x, 0, digging),
                   {("MapB" if plane == 2 else "MapR", 1280): [0x20 if digging else 0x18, 3]})
    for value in (16, 96):
        state = {"MePlane": 1, "MeLocX": 20, "MeLocY": 20, "MeType": value,
                 ("LifeA", SITE): 255, ("LifeA", SITE - 64): 254}
        yield Spec("ClearMyLife", (1, 20, 20, value, 2), state)
        yield Spec("MoveMyLife", (1, 22, 20, value, 2), state)
        for life in (0, 255):
            yield Spec("SetMyLife", (1, 20, 20, value, 2, life), state)
            yield Spec("SetQueenTail", (1, 20, 20, 2, life), state)
    for name in ("EndTargetMode", "EndLifeTransferMode", "TargetAnt", "StartLifeTransfer"):
        yield Spec(name)
    for name in ("ExchangeLives", "DoLifeExchange"):
        yield Spec(name, (2, 20, 20), {("LifeB", SITE): 0})
    yield from exchange_cases()
    yield from carrying_cases()
    for name, kind in (("DropMyFood", 24), ("DropMyRock", 40), ("DropMyEgg", 8), ("DropMyObject", 24)):
        for carried in (16, kind):
            yield Spec(name, (1, 20, 20, 21, 20), {"MeType": carried, "MeEggCarried": 3,
                                                   ("LifeA", SITE + 64): 0, ("MapA", SITE + 64): 0})
    for life, x in ((0, 41), (0, 11), (1, 11), (1, 41)):
        state = {**slots("A"), ("LifeA", x * 64 + 20): life, "MeType": 16, "MeHealth": 100}
        for name in ("FindLifeAt", "FindEggAt"):
            yield Spec(name, (-7, 1, x, 20), state)
        for name in ("PickupMyEgg", "PickupMyObject"):
            yield Spec(name, (1, x, 20), state)
    for health, hungry in ((-1, 0), (0, 0), (9, 0), (11, 0), (30, 0), (31, 0), (101, 0), (2, 1)):
        yield Spec("SetMyHealth", (health,), {"NeverHungry": hungry, "MeWarnHealth": 30, "MeHealthCntDwn": 40})
    yield Spec("EatMyFood", (0,), {"MeHealth": 50, "BpopT": 4})
    for kind in (1, 2, 3):
        yield Spec("EatMyFood", (kind,), {"MeHealth": 50, "BpopT": 4}, returns={"mySoundIsDone": 1})
    yield Spec("TryMyDropOrLift", (1, 20, 20), {"MeType": 16, ("MapA", SITE): 0, ("LifeA", SITE): 0,
                                               "ListIndexA": 0})


def exchange_cases():
    player = {"MePlane": 1, "MeLocX": 15, "MeLocY": 20, "MeDir": 2, "MeColor": 0, "MeType": 16,
              "MeEggCarried": 3, "MeMode": 0, "SpidX": 328, "SpidY": 328, "ListIndexA": 0}
    for mode, attr in product((0, 1), (2, 10, 18, 42, 146, 255)):
        state = {**player, **ant("B", attr), "MeMode": mode}
        yield Spec("DoLifeExchange", (2, 20, 20), state)
    for old in (8, 16, 40, 96):
        state = {**player, "MeType": old}
        yield Spec("DoLifeExchange", (1, 20, 20), {**state, ("LifeA", SITE): 0})
        yield Spec("DoLifeExchange", (2, 20, 20), {**state, **ant("B")})
    queen = {**player, **ant("B", 98, 9), "ListIndexB": 2, ("BlistT", 1): 106, ("BlistX", 1): 19,
             ("BlistY", 1): 20, ("BlistM", 1): 9, ("LifeB", SITE - 64): 106}
    for x in (19, 20):
        yield Spec("ExchangeLives", (2, x, 20), queen, returns={"mySoundIsDone": 1})
        yield Spec("DoLifeExchange", (2, x, 20), {**queen, "MeMode": 1})
    yield Spec("ExchangeLives", (2, 20, 20), {**player, **ant("B")})
    yield Spec("ExchangeLives", (2, 20, 20), queen, returns={"mySoundIsDone": [0, 1]})
    yield Spec("DoLifeExchange", (1, 20, 20), {**player, ("LifeA", SITE): 0, "SpidX": 1600})
    yield Spec("DoLifeExchange", (2, 20, 20), {**player, ("LifeB", SITE): 18, "ListIndexB": 0})
    for capacity in (999, 1000):
        state = {**player, "MeType": 96, "ListIndexA": capacity}
        yield Spec("DoLifeExchange", (2, 20, 20), {**state, **ant("B")})
        yield Spec("DoLifeExchange", (1, 20, 20), {**state, ("LifeA", SITE): 0})
    for attr, tile, x in ((24, 0, 20), (64, 0, 20), (64, 0x51, 20), (16, 0x48, 21), (16, 0x51, 21)):
        state = {**player, "MeLocX": 20, "MeType": attr, "MeNestStarted": 0, "TERRAINset": 0,
                 "LifeA": bytes(8192), "MapA": bytes(8192), ("MapA", x * 64 + 20): tile}
        yield Spec("TryMyDropOrLift", (1, x, 20), state)
    # Occupied neighbours force the fallback to the current tile.
    for name, attr in (("DropMyFood", 24), ("DropMyRock", 40)):
        for tile in (0, 16, 24, 46, 56):
            yield Spec(name, (2, 20, 20, 20, 20), {"MeType": attr, "MeDir": 2, "LifeB": [16] * 4096,
                                                   ("MapB", SITE): tile})
        yield Spec(name, (3, 0, 1, 0, 0), {"MeType": attr, "LifeR": bytes(4096), "MapR": [16] * 4096})


def carrying_cases():
    yield Spec("TargetAnt", changes={"CurGameTool": 11})
    yield Spec("StartLifeTransfer", changes={"CurGameTool": 10})
    yield Spec("MoveMyLife", (0, 21, 20, 16, 2), {"MePlane": 1, "MeLocX": 20, "MeLocY": 20})
    yield Spec("SetLife", (-1, 20, 20, 1))
    for plane, x, y in ((1, -1, 0), (1, 128, 0), (1, 0, -1), (1, 0, 64), (2, -1, 0)):
        yield Spec("TileCanBeMovedOn", (plane, x, y, plane, 20, 20, 0))
        yield Spec("IsItFoodAt", (plane, x, y))
    for plane, distance in ((1, 0), (1, 800), (2, 0)):
        yield Spec("IsItYellow", (plane, 20, 20), {"MePlane": plane, "MeMode": 1,
                                                  "SpidX": 328 + distance, "SpidY": 328})
    for which in ("B", "R"):
        plane, x = (2, 20) if which == "B" else (3, 80)
        hole = {("HoleMap" + which, 20): x}
        yield Spec("PickupMyRock", (plane, 20, 0), {**hole, "MeType": 16, ("Map" + which, 1280): 49})
        yield Spec("DropPebble", (1, x, 20), {**hole, ("MapA", x * 64 + 20): 80, "TERRAINset": 0})
        for terrain in (0, 1):
            yield Spec("PickupMyRock", (1, x, 20), {**hole, "MeType": 16, "TERRAINset": terrain,
                                                    ("MapA", x * 64 + 20): 81})
        for tile in (24, 28, 32):
            yield Spec("TileCanBeMovedOn", (plane, 20, 0, plane, 20, 1, 1),
                       {("Map" + which, 1280): [tile, 32]})
        for attr, want in ((16, 1), (64, 0), (48, 0)):
            yield Spec("PickupMyFood", (plane, 20, 20), {"MeWantFood": want, "MeType": attr,
                                                        ("Map" + which, SITE): 17, "Food" + which: 2})
    yield Spec("IsNotObstacle", (1, 20, 20), {"TERRAINset": 1, ("MapA", SITE): 0x60})
    yield Spec("PickupMyRock", (1, 80, 20), {"MeType": 48, "TERRAINset": 1, ("MapA", 5140): 81,
                                            ("HoleMapR", 20): 0})
    yield Spec("PickupMyObject", (1, 20, 20), {"MeType": 24})
    yield Spec("PickupMyEgg", (1, 20, 20), {**ant("A", 3, 8), "MeLocX": 20, "MeLocY": 20,
                                           "MeType": 48, "MeHealth": 9})
    yield Spec("TryMyDropOrLift", (1, 21, 20), {"MeLocX": 20, "MeLocY": 20, "MePlane": 1, "MeType": 16,
                                               "MeWantFood": 1, "TERRAINset": 0, ("MapA", SITE + 64): 72,
                                               ("LifeA", SITE + 64): 0, "ListIndexA": 0})
    yield Spec("EatMyFood", (3,), {"MeHealth": 50, "BpopT": 3}, returns={"mySoundIsDone": [0, 1]})
    yield Spec("EatMyFood", (2,), {"MeHealth": 3})
    for attr in (8, 40):
        yield Spec("DropMyObject", (2, 20, 20, 21, 20),
                   {"MeType": attr, "MeEggCarried": 3, "LifeB": [16] * 4096, ("MapB", SITE): 46})
    for tile in (0, 24, 46, 56):
        yield Spec("DropMyEgg", (2, 20, 20, 20, 20), {"MeType": 8, "MeDir": 2, "MeEggCarried": 3,
                                                     "LifeB": [16] * 4096, ("MapB", SITE): tile})


def dig_cases():
    for x in (0, 80, 127):
        yield Spec("CreateNewHole", (x, 20), {"TERRAINset": 0, "MapA": bytes(8192)})
    for tile in (0, 2, 3, 4, 0x20, 0x2f, 0x4f, 0x5e, 0x62, 0x66, 0x68):
        yield Spec("CanBeHouseHole", (tile,))
        yield Spec("RIsItDirt", (tile,))
    for name in ("DigMyNewHole", "CreateNewHole", "HoleBorder"):
        for terrain in (0, 1):
            yield Spec(name, (20, 20), {"TERRAINset": terrain, ("MapA", SITE): 0})
    for side in "BR":
        for xy in ((-1, 20), (20, 64)):
            yield Spec("SmoothEdges" + side, xy)
        for tile in (0x30, 0x50):
            yield Spec("SmoothEdges" + side, (20, 20), {"Map" + side: bytes(4096),
                                                       ("Map" + side, SITE): tile})
        for x in (0, 20, 63):
            yield Spec("DigTileThem" + side, (x, 0), {"Map" + side: [32] * 4096})
    yield Spec("DigTileB", (20, 56), {"MapB": [32] * 4096, "MapR": [32] * 4096}, seed=(16, 1))
    for side, plane in zip("BR", (2, 3)):
        for terrain in (0, 1):
            yield Spec("MakeNewHole" + side, (20,), {"TERRAINset": terrain})
            yield Spec("MakeNewHole" + side, (20,), {"TERRAINset": terrain, "MapA": [255] * 8192})
        for y, tile in ((1, 24), (20, 0), (20, 0x2e), (20, 0x4f)):
            changes = {("Map" + side, 1280 + y): tile, ("ExitMap" + side, 1344 + y): 200}
            yield Spec("DigMyTile", (plane, 20, y), changes)
            for verb in ("DigTile", "DigTileThem", "FixExitMap", "SmoothEdges"):
                yield Spec(verb + side, (20, y), changes)
        for x, y in ((0, 0), (0, 63), (63, 63), (20, 20)):
            for verb in ("FixExitMap", "SmoothEdges"):
                yield Spec(verb + side, (x, y), {"Map" + side: bytes(4096)})
    yield Spec("FloodNestB", changes={"MapB": bytes(range(64)) * 64})


def ant(side="A", attr=18, mode=2):
    return {"Tindex": 0, "ListIndex" + side: 1, side + "listX": 20, side + "listY": 20,
            side + "listT": attr, side + "listM": mode, side + "listS": 18,
            ("Life" + side, SITE): attr, ("Map" + side, SITE): 0, "SillySoundsOptionStorage": [0, 0]}


def surface_cases():
    quiet = {"ListIndexA": 0, "ListIndexB": 0, "ListIndexR": 0, "MeMode": 1, "MeSMode": 0,
             "SMode": 0, "SuserX": 20, "SuserY": 20, "MeLocX": 20, "MeLocY": 20,
             "ForSaleState": 1, "Cycle": 1}
    yield Spec("DoAntSim", changes=quiet)
    yield Spec("DoAntSimA", changes={"ListIndexA": 0})
    for cycle in (0, 31, 63, 4096):
        yield Spec("DoAntSim", changes={"Cycle": cycle, "SillySoundsOptionStorage": [0, 0]})
    for cycle in (0, 32, 64, 96):
        yield Spec("DoSmells", changes={"Cycle": cycle})
    for name in ("ClrModePop", "TallyModePop", "FeedAnts"):
        yield Spec(name)
    for mode, name in enumerate(("DoRandAntA", None, "DoForageAnt", "DoReturnFoodAnt",
                                 "DoToNestAnt", "DoDigOutAntA", "DoRecruitAnt", "DoAttackAnt",
                                 "SimEggA", "SimQueenA", "DoFightA", "DoToAlarm", "DoDefendNest",
                                 "DoRestAnt", "DoRepoLoit", "DoRepoExit", "DoRepoFly")):
        attr = {3: 26, 5: 42, 8: 7, 9: 98, 10: 112, 14: 34, 15: 34, 16: 34}.get(mode, 18)
        state = ant("A", attr, mode)
        yield Spec("DoAntSimA", changes=state)
        if name:
            yield Spec(name, (0,), state)
    yield Spec("DoAntSimA", changes={**ant(), "HealthB": 0}, seed=(128, 5))
    yield Spec("DoRandAntAA", (0,), ant())
    yield Spec("LostHeadA", (20, 20, 106), ant("A", 106, 9))
    yield Spec("SimQueenA", (0,), ant("A", 106, 9))
    for x in (20, 80):
        yield Spec("GoInNest", (x, 20, 0), {**ant(), "AlistX": x})
    fight = {**ant(), "ListIndexA": 2, "AlistX": [20, 21], "AlistY": [20, 20], "AlistT": [18, 178],
             ("LifeA", SITE + 64): 178}
    yield Spec("StartFightA", (0, 20, 20, 21, 20), fight)
    yield Spec("StartFightA", (0, 20, 20, 21, 20), ant())
    for invincible, a, seed in product((0, 1), (18, 178), SEEDS):
        yield Spec("GetWinner", (a, 196 - a), {"Invincible": invincible}, seed)
    yield Spec("GetWinner", (146, 18), {"Invincible": 0}, seed=(1, 0))
    for seed in SEEDS:
        yield Spec("RandTurn", (7,), seed=seed)
    for terrain in (0, 1):
        yield Spec("DeadAntHere", (20, 20, 0), {**ant(), "TERRAINset": terrain})
        for tile in (0, 24, 40, 72, 76, 80, 89):
            yield Spec("IsItHole", (20, 20), {("MapA", SITE): tile, "TERRAINset": terrain})
            yield Spec("IsItFood", (tile,), {"TERRAINset": terrain})


def nest_cases():
    for side in "BR":
        red = 128 if side == "R" else 0
        worker = 18 + red
        state = ant(side, worker)
        for mode in range(18):
            attr = {3: 26, 8: 7, 9: 98, 10: 112}.get(mode, 18) + red
            yield Spec("DoNestAnt" + side, (20, 20, attr), ant(side, attr, mode))
        for mode in (4, 7):
            attr = worker ^ 128
            yield Spec("DoNestAnt" + side, (20, 20, attr), ant(side, attr, mode))
        yield Spec("DoAntSim" + side, changes=slots(side))
        yield Spec("DoAntSim" + side, changes=ant(side, worker ^ 128, 7))
        for name in ("RaidIn", "RaidOut", "DoRest", "DoDrown", "CheckNestFight", "DoFoodIn", "DoDigOut"):
            attr = worker ^ 128 if name.startswith("Raid") else worker
            yield Spec(name + side, (20, 20, attr), ant(side, attr))
        for name in ("DoRand", "DoNesting", "DoDigIn"):
            yield Spec(name + side, (20, 20, worker, 2), state)
        for caste, load, health, s in ((1, 3, 100, 4), (1, 11, 100, 8), (2, 8, 100, 4),
                                       (2, 0, 100, 4), (2, 0, 0, 9), (6, 0, 0, 2)):
            attr = (caste << 3) + red + 2
            nest = {**ant(side, attr, 1), side + "listS": load, "Health" + side: health,
                    ("Map" + side, SITE): 16}
            yield Spec("DoNesting" + side, (20, 20, attr, caste), nest, seed=(s, 1))
        egg = {**state, side + "listS": 0, ("Life" + side, SITE): red + 3, "ListIndex" + side: 2,
               (side + "listT", 1): red + 3, (side + "listX", 1): 20, (side + "listY", 1): 20}
        yield Spec("DoNesting" + side, (20, 20, worker, 2), egg)
        for seed in (SEEDS[0], SEEDS[1], (4, 55)):
            yield Spec("DoNestFight" + side, (20, 20), ant(side, 112 + red, 10), seed)
        for cycle, attr in ((0, 7), (0, 3), (1, 7)):
            yield Spec("SimEgg" + side, (20, 20),
                       {**ant(side, attr + red, 8), "Cycle": cycle, "MakeMe": 2})
        for name in ("DropFood", "EatFood", "StealFood", "TryEatFood"):
            for tile in (0x10, 0x11):
                yield Spec(name + side, (20, 20), {**state, ("Map" + side, SITE): tile, "Food" + side: 3})
        yield Spec("DecEat" + side)
        for dtype, caste in ((98, 12), (106, 13)):
            yield Spec("SimQueen" + side, (20, 20, caste, dtype + red), ant(side, dtype + red, 9))
        for name, attr in (("KillTail", 106), ("MakeNewTail", 98)):
            yield Spec(name + side, (0,), ant(side, attr + red, 9))
        for name, attr in (("LostHead", 106), ("LostTail", 98), ("QueenMove", 98)):
            yield Spec(name + side, (20, 20, attr + red), ant(side, attr + red, 9))
        for tile in (0, 0x2e, 0x30):
            yield Spec("TryMoveDir" + side, (20, 20, 2), {**state, ("Map" + side, SITE + 64): tile})
        for tile in (0x18, 0x1e):
            yield Spec("GetOut" + side, (20,), {**state, side + "listY": 1, ("Map" + side, 1280): tile})
    yield Spec("LeaveNestB", (20, 1), {**ant("B"), "BlistY": 1})
    yield Spec("StayInR", (20, 20, 18), ant("R", 18))
    yield Spec("DoRecruitN", (20, 20, 18), ant("B"))
    for dest in ((20, 20), (20, 25), (30, 25)):
        yield Spec("GetBestDir", (2, 20, 20, *dest))


def player_cases():
    for name in ("DoAntMoveY", "DoAntSimY"):
        yield Spec(name)
    player = {"MeMoveMe": 1, "MeMode": 0, "MeLocX": 20, "MeLocY": 20, "MeDir": 2, "MeHealth": 75,
              "MeSteps": 0, "MeType": 16, "MeColor": 0, "MeDropAlarm": 1, "MeScent": 50,
              "TERRAINset": 0, "OptionStates": 0, "NeverHungry": 0}
    for cmd, distance in ((3, 1), (3, 3), (4, 1), (4, 0)):
        target = {**player, **ant(), "MePlane": 1, "MeCmd": cmd, "MeGoalPlane": 1,
                  "MeTargLifePlane": 1, "MeTargIndex": 0 if distance else -1, "MeTargLife": 18,
                  "AlistX": 20 + distance, "Invincible": 1}
        yield Spec("DoAntMoveY", changes=target)
    for plane, side in zip((1, 2, 3), "ABR"):
        size = 8192 if plane == 1 else 4096
        state = {**player, "MePlane": plane, "MeGoalPlane": plane, "MeGoalY": 20,
                 "Map" + side: bytes(size), "Life" + side: bytes(size)}
        for dest in range(1, 4):
            if plane != dest:
                for name in ("GetMyDis", "GetMyDir"):
                    yield Spec(name, (plane, 20, 20, dest, 24, 18), state)
        for cmd, goal, tile, attr in ((0, 21, 0, 24), (1, 21, 0, 16), (2, 23, 32, 16),
                                      (0, 20, 0, 16), (0, 21, 0, 64)):
            yield Spec("DoAntMoveY", changes={**state, "MeCmd": cmd, "MeGoalX": goal, "MeType": attr,
                                             "MeNestStarted": 0, ("Map" + side, SITE + 64): tile})
        for attr, tile, health in ((16, 0, 70), (96, 0, 95), (16, 0x4e, 1), (16, 0, 0)):
            yield Spec("DoAntSimY", changes={**state, "Cycle": 64, "MeColor": 128 if plane == 3 else 0,
                                            "MeType": attr, "MeHealth": health, "MeHealthCntDwn": 99,
                                            ("Map" + side, SITE): tile}, seed=(1, 1))
        yield Spec("YellowFight", (plane, 0), {**ant(side, 146), "Invincible": 1, "MeType": 16})
        for dest in ((20, 20), (24, 18)):
            state = {"MePlane": plane, "MeCrazyDir": 2, "MeCrazyRot": 1,
                     "Map" + side: bytes(8192 if side == "A" else 4096)}
            for name in ("GetMyBestDirs", "GetMyBestDir", "GetMyNextRandDirs"):
                yield Spec(name, (plane, 20, 20, *dest), state)
            for name in ("GetMyInitialRandDir", "GetMyRandDirs"):
                yield Spec(name, (1, 2, plane, 20, 20, *dest), state)
            yield Spec("CheckMyBestDirs", (0, plane, 20, 20, *dest), state)
            for name in ("GetMyDir", "GetMyDis"):
                yield Spec(name, (plane, 20, 20, plane, *dest), state)
        if plane != 1:
            yield Spec("ExitNest", changes={"MePlane": plane, "MeLocX": 20, "MeLocY": 1, "MeType": 16,
                                           ("HoleMap" + side, 20): 20 if plane == 2 else 80})
    for x in (20, 80):
        yield Spec("EnterNest", changes={"MePlane": 1, "MeLocX": x, "MeLocY": 20, "MeType": 16})


def strategy_cases():
    for name in ("GetStrategy", "GstrB", "GstrR", "SetCasteProd", "SetModeProd", "StartAttack", "UnRecruitRed"):
        yield Spec(name)
    for side, caste in product("AB", (0, 1, 2, 3, 5, 6, 7, 12)):
        yield Spec("ForceMode" + side, (0, caste, 6), ant(side, caste << 3))
    for name in ("Recruit", "UnRecruit", "RecruitRed"):
        yield Spec(name, (1,), {**slots("A"), **slots("B")})
    for caste in (0, 1, 2, 3, 4, 6, 8, 12):
        for side in "BR":
            yield Spec("GetNewMode" + side, (caste,))
            yield Spec("GetNewMode", (caste, (caste << 3) + (128 if side == "R" else 0)))
    for xy in ((20, 20), (0, 0), (0, 20), (127, 63), (60, 63), (40, 0), (127, 5)):
        for name in ("GetAlarmDir", "GetRandDir", "GetDefendDir", "GetRedDefendDir"):
            yield Spec(name, (*xy, 2))
        for name in ("GetForageDir", "GetNestDir"):
            yield Spec(name, (*xy, 2, 18))
        yield Spec("Bounce", xy)


def spider_cases():
    yield Spec("InitSpider")
    yield Spec("KillSpider")
    for command, x in ((0, 20), (0, 27), (7, 22), (8, 24)):
        yield Spec("MoveSpider", changes={**ant(), "MeMode": 1, "MeSMode": command, "SMode": 0,
                                         "SpidX": 320, "SpidY": 320, "SpidDir": 2, "SuserX": x,
                                         "SuserY": 20, "MeLocX": 20, "MeLocY": 20, "MeCmd": 1})
    for x, y in ((0, 0), (20, 20), (127, 63)):
        state = {**ant(), "SpidX": x * 16 + 8, "SpidY": y * 16 + 8, "SpidDir": 2}
        yield Spec("ScanForAnts", changes=state)
        yield Spec("SGetDis", (x, y, 4, 8))
        yield Spec("SpiderScan", changes=state)
        for command in (0, 7):
            yield Spec("SFoundAnt", changes={**state, "MeSMode": command})
    for mode in range(6):
        yield Spec("MoveSpider", changes={**ant(), "SMode": mode, "Starg": 0, "StargLife": 18,
                                         "SpidOn": 1, "SpidX": 320, "SpidY": 320, "SpidDir": 2,
                                         "MeMode": 0, "DeathCnt": 1, "EatCnt": 2})


def yard_cases():
    for name in ("SimKidInside", "DoSimYard"):
        yield Spec(name, changes={"ForSaleState": 1})
    for name in ("InitSimYard", "DoSimYard", "InitGrassMap", "SimBird",
                 "SimDog", "FollowBoyDir", "FollowCatDir", "SimColonies"):
        yield Spec(name)
    for rain, key, count in ((1, 0, 1), (1, 0, 10), (0, 0, 0), (0, 168, 0)):
        yield Spec("SimRain", changes={"RainOn": rain, "GlobalKey": key, "RainCnt": count})
    for active, x, y, target in ((1, 180, 90, 90), (1, 180, 88, 90), (1, 180, 92, 90),
                                 (1, 180, 65, 90), (1, 100, 100, 90), (1, 499, 90, 90),
                                 (2, 180, 90, 90), (2, 180, 0, 90)):
        yield Spec("SimBird", changes={"BirdOn": active, "BirdX": x, "BirdY": y, "BirdGoalX": 192,
                                      "BirdGoalY": target, "SwarmCntB": 17, "SwarmCntR": 23,
                                      "QueenStorageB": 7, "QueenStorageR": 14, "MapMode": 0, "YardMode": 0})
    for red in (0, 17):
        yield Spec("SimBird", changes={"BirdOn": 0, "BirdDelay": 2, "main_iteration_count": 3,
                                      ("CurYardPnt", 0, "x"): 7, "SwarmCntB": 0, "SwarmCntR": red},
                   seed=(1, 1))
    for i in range(6):
        yield Spec("SimKidOutside", changes={"BoyHere": i, "NodeNum": 38, "BoyDir": 2, "FootHere": 0})
    # nodeLen has 22 entries. In the outdoor group outChance[6:8] is
    # zero, so those two directed states cannot produce a returning call.
    for node in (*range(22), *range(30, 36)):
        yield Spec("SimKidInside", changes={"NodeNum": node, "NodeCnt": 0})
    for node, s in product((0, 2, 5, 6, 8, 14, 17, 20), (1, 2, 3)):
        yield Spec("SimKidInside", changes={"NodeNum": node, "NodeCnt": 100}, seed=(s, 1))
    for node, count in ((20, 2), (20, 5), (21, 0), (21, 2)):
        yield Spec("SimKidInside", changes={"NodeNum": node, "NodeCnt": count,
                                          "MapMode": 0, "YardMode": 0})
    for x, y in ((0, 0), (11, 15), (3, 5)):
        for mask in (-1, 0):
            yield Spec("GetMowDir", (x, y), {"GrassMap": [mask] * 12})
            yield Spec("NotMowed", (x, y), {"GrassMap": [mask] * 12})
        yield Spec("GetNearbyPatches", (x, y), {("YMapPopB", x * 16 + y): 40})
        for colony in (0, 1):
            yield Spec("Reproduce", (x, y, colony))
    for xy in ((-1, 0), (0, -1), (11, 15), (12, 16), (0, 16)):
        yield Spec("IsValidYard", xy)
    for kind in range(4):
        yield Spec("MakeBark", (kind, 50), {"MapMode": 0, "YardMode": 0, "DogBarkDelay": 0})
    for active, seed in product((0, 1, 2), SEEDS):
        yield Spec("SimCat", changes={"CatOn": active, "CatX": 260, "CatY": 25, "CatDir": 2,
                                      "CatCycle": 101, "MapMode": 0, "YardMode": 0}, seed=seed)
    for direction in (0, 1):
        yield Spec("FootFall", (18, 18), {**ant(), "BoyDir": direction})
        yield Spec("MowerFall", (18, 18), {**ant(), "MeMode": 2, "CurGameType": direction})
    for count in (0, 3, 60):
        yield Spec("MaintainSwarm", changes={"SwarmCntB": count, "SwarmCntR": count,
                                             "QueenStorageB": 2, "QueenStorageR": 0})
    for pop in (1, 15, 249):
        yield Spec("SimColonies", changes={"YardCycle": 0, ("YMapPopB", 51): pop, ("red_yard_population_tail", 53): 10,
                                          "BpopT": 7, "RpopT": 7, "CurGameType": 1})
    yield Spec("StartMigrate", (226, 106), {("YMapPopB", 3 * 16 + 4): 40})
    for column in (-1, 3):
        yield Spec("EndMigrate", (254, 106), {"MigrateX": column, "MigrateY": 4,
                                               ("YMapPopB", 3 * 16 + 4): 40})


def creature_cases():
    for name in ("InitSow", "DoSow", "AddRandAntLion", "InitPillar"):
        yield Spec(name)
    for count in (0, 3, 11):
        yield Spec("InitAntLions", (count,))
    yield Spec("AddAntLion", (20, 20), {"LionIndex": 0})
    lions = {"LionIndex": 2, "LionListX": [20, 24], "LionListY": [20, 24], "LionListT": [1, 2]}
    for mode in (0, 1, 2, 3):
        yield Spec("DoAntLions", changes={**lions, "LionListM": [mode, 0]})
    one = {**lions, "LionIndex": 1, "LifeA": bytes(8192), "MapA": bytes(8192), "TERRAINset": 0}
    for mode, frame, hold in ((1, 4, 0), (1, 4, 2), (2, 0, 0), (2, 2, 0)):
        yield Spec("DoAntLions", changes={**one, "LionListM": mode, "LionListS": hold,
                                         "LionListT": frame, "AntsEatenByLions": 14})
    for attr in (18, 146):
        yield Spec("DoAntLions", changes={**one, **ant("A", attr), "LionListM": 0}, seed=(4, 1))
    yield Spec("DoAntLions", changes={**one, "LionListM": 0, ("MapA", SITE): 81}, seed=(256, 1))
    yield Spec("DoAntLions", changes={**one, "LionListM": 1, "LifeA": [18] * 8192})
    yield Spec("DoAntLions", changes={"LionIndex": 0, "InitialLions": 1}, seed=(512, 1))
    for name in ("SetAntLion", "KillAntLion"):
        yield Spec(name, (0,), lions)
    for xy in ((20, 20), (5, 5)):
        yield Spec("FindInLionList", xy, lions)
    for direction in range(4):
        state = {"PillarX": 20, "PillarY": 20, "PillDir": direction, "PillarState": 1, "PillarSeg": 4}
        for segment in (1, 5):
            yield Spec("DoPillar", changes={**state, "PillarSeg": segment, "TERRAINset": 0,
                                            "LifeA": bytes(8192)})
        for name in ("DoPillar", "IsPillDead", "MakePillFood"):
            yield Spec(name, changes=state)
        for name in ("StorePillarMap", "ReplacePillarMap", "PillGetLife", "PillFoodTile"):
            yield Spec(name, (20, 20), state)
    for s in (1, 2, 0x8000, 0x8001):
        yield Spec("MakeAPill", seed=(s, 1))
    for terrain, active in ((1, 1), (0, 0), (0, 1)):
        yield Spec("DoPillar", changes={"TERRAINset": terrain, "PillarState": active, "PillarSeg": 4,
                                       "PillDir": 2, "PillarX": 20, "PillarY": 20, "LifeA": [18] * 8192})
    yield Spec("PlacePillTile", (20, 20, 108))
