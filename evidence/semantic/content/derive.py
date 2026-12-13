"""Materialize catalogue.json from DOS selectors, headers and decoded relationships.

Run verify.py --write after changing an annotation. No raster, glyph, sample,
label or message data belongs in the catalogue. Array subscripts are zero-based.
"""
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from tools import formats

H, S, A = "HCEGANT", "SHARED", "SOUND"


@lru_cache(None)
def source(path):
    return (ROOT / path).read_text(encoding="utf-8").splitlines()


@lru_cache(None)
def index():
    # Keep one anchor per (function, identifier), including array initializers.
    definitions, uses = {}, defaultdict(list)
    for path in sorted((ROOT / "src").rglob("*.c")):
        path = path.relative_to(ROOT).as_posix()
        fn = None
        seen = set()
        for line, raw in enumerate(source(path), 1):
            m = re.match(r"^(?!extern\b)\w[\w *]*?\b(\w+)\([^;]*(?:\)|,)\s*$", raw)
            if m:
                fn = m[1]
                seen.clear()
                definitions[fn] = dict(path=path, function=fn, line=line)
            elif raw.startswith("}"):
                fn = None
            if raw.lstrip().startswith(("/*", "* ", "//", "extern ")):
                continue
            for symbol in re.findall(r"\b(?:STR|OBJ|WIN|PIC|TILESET|SND|SONG|MENU|MSG|TEXT|HELP|CARD)_[A-Z0-9_]+", raw):
                if (symbol, fn) not in seen:
                    uses[symbol].append(dict(path=path, function=fn, line=line))
                    seen.add((symbol, fn))
    return definitions, uses


def cite(fn, needle=None):
    ref = index()[0][fn].copy()
    if needle:
        for i, line in enumerate(source(ref["path"])[ref["line"]-1:], ref["line"]):
            if needle in line:
                ref["line"] = i
                break
            if line == "}":
                raise ValueError((fn, needle))
    return ref


def refs(*names):
    return [cite(*name) if isinstance(name, tuple) else cite(name) for name in names]


@lru_cache(None)
def headers():
    symbols = {}
    for header in sorted((ROOT / "include").glob("*_ids.h")):
        path = header.relative_to(ROOT).as_posix()
        for line, raw in enumerate(source(path), 1):
            m = re.match(r"#define\s+(\w+)\s+(.+)", raw)
            if not m:
                continue
            value = m[2].split("/*")[0].strip().strip("()")
            if value == "OBJ_FILE_SELECT_DRIVE_A - 'A'":
                number = None
            elif "|" in value:
                win, obj = value.split("|")
                number = symbols[win.strip()]["value"] | int(obj, 0)
            elif re.fullmatch(r"-?(?:0x[\da-fA-F]+|\d+)[Ll]?", value):
                number = int(value.rstrip("Ll"), 0)
            else:
                continue
            symbols[m[1]] = dict(value=number, path=path, line=line)
    symbols["FILE_DRIVE_LETTER_OBJECT_BIAS"]["value"] = symbols["OBJ_FILE_SELECT_DRIVE_A"]["value"] - ord("A")
    return symbols


def constants(prefix):
    return {k: v["value"] for k, v in headers().items() if k.startswith(prefix)}


def num(name):
    return headers()[name]["value"]


@lru_cache(None)
def records():
    assets = ROOT / "assets"
    return {(stem, r.kind, r.id): r for stem in (H, S, A)
            for r in formats.database(*(assets.joinpath(stem + ext).read_bytes()
                                        for ext in (".NDX", ".DAT")), stem)}


def key(stem, kind, ident, **sub):
    return dict(database=stem, kind=kind, id=ident, **sub)


def table(name, path="simulation/tables", offset=None):
    path = "src/" + path + ".c"
    text = "\n".join(source(path))
    m = re.search(r"\b(char|int) (?:(?:near|far) )?" + name + r"((?:\[\d+\])+)\s*=\s*\{([^;]*)\};", text)
    if not m:
        raise ValueError(name)
    entries = [s.strip() for s in m[3].split(",") if s.strip()]
    data = [num(x) if x in headers() else int(x, 0) for x in entries]
    return dict(path=path, line=text.count("\n", 0, m.start()) + 1,
                width=2 if m[1] == "int" else 1, shape=list(map(int, re.findall(r"\d+", m[2]))),
                **({"dgroup": offset} if offset is not None else {}), indices=data)


def selectors():
    tables = {k: table(k) for k in ("AnTab", "UnCarryCaste", "SowTab", "RT3", "RT5", "LTab", "CTab", "HTab", "CTabR",
                                     "bw_LTab", "bw_CTab", "bw_HTab", "bw_CTabR")}
    for name in ("plugV", "plugH", "knob", "penny", "clip"):
        tables[name] = table(name, "simulation/map_patches",
                             dict(plugV=0x2c5a, plugH=0x2c6e, knob=0x2c82, penny=0x2c9c, clip=0x2ca6)[name])
    tables["wallShape"] = table("wallShape", "ui/experiment_tools", 0x2df4)
    tables["hole_border_tile_ids"] = table("hole_border_tile_ids", "simulation/digging")
    tables["lionRing"] = table("lionRing", "simulation/yard_creatures", 0x1b92)
    for line in source("src/simulation/yard.c"):
        m = re.search(r"\b(dog[A-D]|nodeLen|nodeNext\d|kid[FXY]\d+|out[FXY]|outNext|outChance|frameDir|stepAnim|dirFrame)\[.*?/\* ([0-9A-F]+)", line)
        if m:
            tables[m[1]] = table(m[1], "simulation/yard", int(m[2], 16))
    for name, addr in (("g_2ACA", 0x2aca), ("g_2AD2", 0x2ad2)):
        tables[name] = table(name, "ui/yard_window", addr)
    tables["MapPlane2EditTab"] = table("MapPlane2EditTab")
    for name in ("g_1960", "g_1984"):
        tables[name] = table(name, "ui/view_commands", int(name[2:], 16))
    tables["gfx_planar_colour_map"] = table("gfx_planar_colour_map", "platform/video/state/color_translation")
    for name in ("g_1B46", "g_1B4A"):
        tables[name] = table(name, "ui/colony_controls", int(name[2:], 16))
    tables["graphColors"] = table("graphColors", "ui/history_window", 0x2ee8)
    tables["objs"] = table("objs", "ui/edit_view", 0x1aa4)
    tables["g_610C"] = table("g_610C", "startup/dos_config", 0x610c)
    return tables


def life_variants(mapping):
    """Compare replacement functions, including transparent pixels affected by XOR."""
    compact = formats.payload(records()[H, 9, mapping["compact"]])["tiles"]
    result = {}
    lo, hi = mapping["neutral"]
    for bank, mode in enumerate(mapping["masks"]):
        ident = mapping["emsBase"] + bank
        expanded = formats.payload(records()[H, 9, ident])["tiles"]
        different = []
        for slot, (a, b) in enumerate(zip(compact, expanded, strict=True)):
            mask = 0 if lo <= bank * 128 + slot <= hi else mode
            xor = mapping["hiresPrefixXor"][str(mask)]
            if a["replace"] != b["replace"] or any(
                (((x ^ y) if replace else 0) ^ (xor if prefix else 0))
                for x, y, replace, prefix in zip(a["pixels"], b["pixels"], a["replace"], a["prefix"], strict=True)
            ):
                different.append(slot)
        result[str(ident)] = different
    return result


def house_patches():
    """Keep the original cell extents and stamp origins, in overwrite order."""
    body = source("src/simulation/map_patches.c")[cite("MakeHousePatch")["line"]:]
    patches, cases, calls = {}, [], []
    for line in body:
        if line == "}":
            break
        cases.extend(re.findall(r"case (\d+):", line))
        if "default:" in line:
            cases.append("default")
        call = re.search(r"^\s+(\w+)\((.*)\);", line)
        if cases and call:
            calls.append(dict(operation=call[1], args=[int(x, 0) for x in call[2].split(", ") if x]))
        if "break;" in line:
            for n in cases:
                patches[n] = calls
            cases, calls = [], []
    return dict(byPatch={n: [op["operation"] + (f'({op["args"][4]})' if op["operation"].startswith("Fill") else "")
                             for op in steps] for n, steps in patches.items()},
                argumentsByPatch={n: [op["args"] for op in steps] for n, steps in patches.items()})


def yard_indices(name, frame):
    # Indices into the signed-byte view documented in docs/data-adjacency.md.
    # Preserve the cross-object reads, including dog frames 8..11 and 100..103.
    if name == "human":
        if frame < 12:
            return [frame, frame + 12]
        if frame < 24:
            return [frame + 4, frame + 8]
        if frame < 200:
            return [frame - 68, frame - 56]
    elif name == "dog":
        if frame < 12:
            return [56 + frame, 68 + frame]
        return [frame - 20, frame - 16]
    elif name == "cat":
        if frame >= 20:
            return [76 + frame, 86 + frame]
        if frame >= 10:
            return [78 + frame, 82 + frame]


def tiles(items):
    def add(name, role, records, mapping, *functions, **extra):
        items[name] = dict(role=role, records=records, mapping=mapping, consumers=refs(*functions), **extra)

    for terrain in ("yard", "house"):
        selector = num("WORLD_TERRAIN_" + terrain.upper())
        ident = 10 - selector
        name = "TILESET_" + terrain.upper()
        add("terrain." + terrain, "Detailed surface and both nests under the active " + terrain + " encoding",
            [key(H, 9, ident, tile=[0, 255])],
            dict(selector=name, CurGndTileID=num(name), TERRAINset=selector, Barrier=[80, 144][selector],
                 record="10 - TERRAINset", surface="MapA", nest="(nestTerrain + nestBias) & 255 where nestTerrain is MapB or MapR",
                 coordinates="Add camera origin. If y > 63, add 64 to x and mask y by 63 once. Mask x by 127 on surface and 63 in nests.",
                 nestBias=-112, nestFloor=[0, 7], nestFood="15 + units (1..4)",
                 smooth="For y > 0 smooth only 32..47 and >=79. Solid neighbours use the same test. Edges count as solid, including north at y=1. Nonzero mask gives 31 + mask plus 47 if wet, zero gives SRand8 floor or open water. Top row below 48 becomes 24.",
                 dryDirt=[32, 47], wetDirtMin=79,
                 flooded="AddWater maps below 32 to 78, else adds 47. DropWater maps 78 to random floor, else subtracts 47.",
                 nestRoles=constants(("WORLD_NEST_", "WORLD_WATER_", "WORLD_SMOOTH_", "WORLD_SOLID_")),
                 food=[[72, 75], [24, 39]][selector], entrance=[[80, 80], [128, 143]][selector],
                 pebbleTestPlane1=[81, 83], scentLayer=constants("EDIT_SCENT_"),
                 scentGrids=["PherMapA", "PherMapBN", "PherMapBT", "PherMapRN", "PherMapRT"],
                 scent="Surface only, grid[x>>1][y>>1] above threshold replaces MapA with (value >> 4) + bias",
                 threshold=16, bias=240),
            "OverlayTileSet", ("edit_load_terrain_tiles", "10 - set"), "DoCalcTile", "edit_draw_ground_tile",
            "edit_copy_ground_tile", "IsItHole", "IsItFood", "IsThisPebble", "SmoothEdgesB", "SmoothEdgesR", "RIsItDirt", "AddWater", "DropWater", "IsItNFood",
            unknowns=["The selector is not a request for SHARED kind 9 despite the numeric overlap.",
                      "Tile identity is exact for every byte. Visual subject of unnamed variants is unresolved."])
    add("terrain.yard.objects", "Terrain stamps and moving occupants written directly to MapA",
        [key(H, 9, 10)], dict(
            ground=[0, 15], wall="wallShape[N + 2*E + 4*S + 8*W] where each neighbour is in 96..103",
            holeBorder="hole_border_tile_ids[direction]",
            corpses="16 + (type != 0) * 4 + SRand4()", rain=[116, 117, 118, 119],
            food="71 + units (1..4)", clusters=[[32, 33, 34, 35], [36, 37], [38, 39], [40]],
            rock="RT3 or RT5 [shape * side + row][column], zero transparent, reject overlap above 16",
            sow="SowTab[SowDir]", lion="48 + lionRing[direction] on clear neighbours, 56 + LionListT at centre",
            lionFrames="Wait 0, activate 1, advance until 4, during hold redraw 3..6 on odd remaining counts, retract 4 down to 0, killed 7",
            PillDir=["N", "E", "S", "W"], pillarHead=[108, 107, 111, 104],
            pillarBody=[109, 105, 109, 105], pillarMovingSegment=[110, 106, 110, 106]),
        "ConnectWall", "WallNeighbors", "DropWall", "HoleBorder", "DeadAntHere", "DoWater", "PlaceDrop", "DropFoodA", "PickupFoodA",
        "MakeYardPatch", "AddRock3", "AddRock5", "DoSow", "AddAntLion", "DoAntLions",
        "SetAntLion", "KillAntLion", "DoPillar")
    add("terrain.house.objects", "House floor, fittings and object stamps in MapA", [key(H, 9, 9)],
        dict(selection="n = (patchX << 4) + patchY. House through 37, else yard. Calls by n in order. Fill arguments denote tile.",
             **house_patches(), stamps="plugV, plugH, knob, penny, clip indexed [row][column]. Only clip skips zero.",
             corpses="8 + floor * 4 + (type != 0) * 2 + SRand1(2), floor 0..3",
             food="24 + floor * 4 + units - 1, units 1..4. DropFoodA increments through group boundaries up to 39.",
             holeByFloor={"0": 134, "2": 138, "3": 138, "94..97": "+34", "102": 133, "104": 132},
             directHole="CreateNewHole writes 89, outside the IsItHole range",
             floor="16-cell squares. Index each floor pair by ((x >> 4) + (y >> 4)) & 1. Every sixteenth row or column uses a seam instead.",
             plain=[1, 0], horizontal=[97, 96], vertical=[95, 94], intersection=[92, 93],
             carpet=3, wall=100, leftTrim=[122, 123], rightTrim=123, overwrittenRightTrim=124,
             lint=[62, 63], furniture=2, scatteredDetail=[56, 60], legCorners=192,
             kitchen=dict(wall=98, floor=0, vertical=102, intersection=103, horizontal=104, bottomJoin=105),
             outlet=dict(interior=99, centre=101, frame=1, sockets="two plugV or two plugH stamps"),
             sink=dict(surround=1, basin=[194, 193], fittings=[77, 78, 67, 68, 69, 72], outerFrame=1, innerFrame=2),
             edges="N E S W", frame1Edges=[84, 91, 81, 90], frame2Edges=[81, 90, 84, 91],
             frameCorners="NW NE SW SE", frame1=[83, 85, 80, 82], frame2=[86, 88, 87, 89]),
        "DeadAntHere", "PickupFoodA", "DropFoodA", "CreateNewHole", "CanBeHouseHole",
        "MakeMap", "MakeHousePatch", "FloorTiles", "MakeLint2", "CarpetFloorL", "CarpetFloorR",
        "MakeKitchenWall", "MakeOutletH", "MakeOutletV", "FillMapLegs", "TileFrame1", "TileFrame2", "MakeSink",
        "MakePlugH", "MakePlugV", "MakeKnob", "MakePenny", "MakeClip")
    for nest in (False, True):
        base, compact = (18, 13) if nest else (15, 14)
        add("life." + ("nest" if nest else "surface"), "Detailed Life overlay above the active terrain",
            [key(H, 9, base + i, tile=[0, 127], colour=c) for i, c in enumerate(("black", "red", "player"))]
            + [key(H, 9, compact, tile=[0, 127], colour="mask selected")],
            dict(planes=[2, 3] if nest else [0, 1], grids=["B", "R"] if nest else ["A", "A"],
                 empty=0, head=255, tail=254, ordinaryBias=512 if nest else 256,
                 playerBias=768 if nest else 896, playerBank=256, tailOffset=8,
                 raw="Ordinary Life + ordinaryBias. Player marker uses playerBias + MeBase + MeType + low.",
                 low="Head with MeType < 8 uses MeEgg, other heads use MeDir, tail uses MeDir + tailOffset.",
                 normalized="n = ordinary Life or playerBank + raw - playerBias. MeBase starts at 0.",
                 ordinary="(red ? 128 : 0) | (caste << 3) | low. Zero alone is empty. Markers override packed interpretation.",
                 caste={k: v for k, v in constants("ANT_CASTE_").items() if k != "ANT_CASTE_MASK"},
                 casteMask=num("ANT_CASTE_MASK"), redBit=num("ANT_COLONY_RED_BIT"), lowMask=num("ANT_DIRECTION_MASK"),
                 direction=constants("WORLD_DIR_"), uncarry="UnCarryCaste[caste] << 3 restores the unloaded type on failed drop at death.",
                 wander="YellowDeath causes 7..9 call AnimYellowInsane. 32 steps if Edit in front, else 8. GetBestDir to random nearby goal from origin, otherwise toward origin. Negative result uses SRand8 in place.",
                 birth="YellowBirth mode 0 uses MeEgg 1..7 then adult facing E if old type 96, else W. Replacement mode uses Life 1..7 under a player queen then player adult facing MeDir ^ 4.",
                 death="AnimYellowFight selects SRand8 heading per iteration. Kind 2 overlays terrain 59,60,61,60,61... Kind 10 alternates original or minus 3 by SRand2 then restores.",
                 queen="MeType 96 also writes tail one step behind at direction xor 4. Same direction, slot offset 8.",
                 phase="Adult low = clockwise heading. Egg low = age 1..7. Fight low = SRand1(7) each step, winner colour in bit 7.",
                 carried="Caste encodes egg, food or dirt. Player rock shares dirt slots 40 and 72. MeEggCarried does not select a frame.",
                 planarEMS="record = emsBase + (n >> 7), tile = n & 127", emsBase=base, emsStride=160,
                 planarCompact="tile = n & 127, mask = masks[n >> 7] except mask 0 on neutral interval",
                 compact=compact, compactStride=192, masks=[0, 3, 1], neutral=[240, 255],
                 composition="Take foreground if replace else background. Compact only, XOR the result at prefix pixels by mask mode.",
                 hiresPrefixXor={"0": 15, "3": 2, "1": 0}, planar320PrefixXor={"0": 6, "3": 10, "1": 0},
                 comparison="differentSlotsByEMSRecord lists local slots where compact high-resolution output differs on at least one background. Includes unused slots.",
                 mono="full n at stride 32, mask offset 12288 - ((n >> 7) << 12)",
                 monoStride=32, tandyStride=72,
                 tandy="same tile and mask as compact, stride 72"),
            "DoCalcTile", "LoadTiles", "edit_prepare_life_tiles", "edit_map_tile_ems_for_plane",
            "edit_draw_life_and_ground_tile", "edit_compose_life_tile", "DoFightA", "DoNestFightB",
            "YellowBirth", "SetMyLife", "SetQueenTail", "AnimYellowFight", "YellowDeath", "AnimYellowInsane", "DoNestFightR", "SimEggB", "PickupMyRock", "DropMyRock", "PickupMyFood",
            unknowns=["No caste interpretation assigned to unlabelled slots. Arbitrary save values can exceed bank bounds."])
        item = items["life." + ("nest" if nest else "surface")]
        item["mapping"]["differentSlotsByEMSRecord"] = life_variants(item["mapping"])
        for driver, suffix, line in (("planar_mode_blits", "hires", 1578), ("planar_mode_blits", "hires", 2384),
                                     ("planar_mode_blits", "ems", 100), ("planar_raster", "320", 3875)):
            item["consumers"].append(dict(path="src/platform/video/" + driver + ".asm",
                                          function="gfx_planar_compose_life_" + suffix, line=line))
    add("map.cells", "Generated colour indices shared by map and minimap, no miniature tile bank", [],
        dict(modes=constants("MAP_MODE_"), plane=constants("MAP_PLANE_"),
             mapScale={"0,3,5,7,8": 4, "2,4": 2}, miniScale={"odd": 2, "even": 1},
             surface="LifeA ? LTab[LifeA >> 3] : (TERRAINset == 1 ? HTab : CTab)[MapA]",
             nest="Empty uses CTabR[terrain >> 2]. Otherwise player 254/255, then colony bit.",
             mono="Prefix tables with bw_ for odd modes", nestColoursBlackRedPlayer={"even": [15, 3, 1], "odd": [35, 37, 39]},
             scentGridsByMapMode={"4":"PherMapBN", "5":"PherMapBT", "6":"PherMapRN", "7":"PherMapRT", "8":"PherMapA"},
             scentEncoding={"even":dict(zero=11, shift=5, base=16), "odd":dict(zero=0, shift=4, base=46)},
             scent="2x2 blocks. Even: value ? (value >> 5) + 16 : 11. Odd: value ? (value >> 4) + 46 : 0.",
             cache="Fresh background may retain old empty cells. MapMode selects red versus black nest even in Mini_DrawMapI."),
        "map_generate_surface_colours", "map_generate_nest_colours", "map_expand_scent_colours",
        "map_render_immediate", "Mini_DrawMapI", "InitMapFunctions", "OpenMiniMapWin",
        unknowns=["No clamp in DOS for arbitrary terrain beyond declared colour tables."])
    add("yard.occupancy", "Strategic patch fill pair", [],
        dict(index=["black only", "both", "red only", "empty"], colours=["g_2ACA", "g_2AD2"]),
        "DrawSimColonies")
    for shape in (0, 1):
        add("cursor." + ("wait" if shape else "default"), "Mouse image with corresponding one-plane mask",
            [key(H, 8, shape), key(H if shape else S, 7, shape)],
            dict(shape=shape, reuse=-1, install="Desktop initialization selects 0. Shape 1 does not replace cursor_nonwait_shape. Missing pair returns 0. SetSimCursor is empty."),
            "mouse_load_builtin_cursor_pairs", "mouse_select_cursor_shape", "input_init_desktop_region", "SetSimCursor",
            "gfx_select_driver_resources", ("IBMInitStuff", "mouse_load_cursor_resources"), "mouse_load_cursor_resources",
            unknowns=["Slots 2..5 are requested but absent from the shipped pair inventory. The separate custom load of 4 at startup cannot supply a pair."])

    def sprite(name, symbol, offsets, rule, *functions, **attrs):
        base = num(symbol)
        add(name, symbol.removeprefix("PIC_").removesuffix("_BASE").replace("_", " ").lower(),
            [key(H, 2, base + i, frame=i) for i in offsets],
            dict(base=symbol, rule=rule, **attrs), *functions)

    sprite("spider.live", "PIC_SPIDER_DIRECTION_FRAME_BASE", range(8),
           "SMode != 5, SpidDir. Leg paths use Scycle & 7, opposite phase +4 mod 8. Palps drawn separately.",
           "DrawSpider", "DrawLegs", "DrawPalps", "MoveSpider", headings=constants("WORLD_DIR_"),
           legs="L for cardinal and D for diagonal. Leg 1..4 uses joint A then tip B indexed by phase, mirrored side by opposite phase. Heading determines axis swaps and reflections.",
           palps="Px/Py T for cardinal, D for diagonal. Use r = 0 if SMode <= 1 and MeSMode < 6, else SRand1(4). Draw both r and second endpoint at r. ConvColor(MeMode == 1 ? 1 : 15).")
    sprite("spider.dying", "PIC_SPIDER_CYCLE_FRAME_BASE", range(4),
           "SMode == 5, Scycle starts at 0. On successful death draw use 2..3, or 1..3 above DeathCnt 400.",
           "DrawSpider", "KillSpider", "MoveSpider")
    sprite("map.spider", "PIC_MAP_SPIDER_FRAME_BASE", range(8), "SpidOn, surface, uncached. SpidDir.",
           "map_render_immediate", "DrawMapSpider")
    sprite("map.foot", "PIC_MAP_FOOT_FRAME_BASE", range(4), "Uncached surface, FootHere, BoyDir. Inside uses frameDir[BoyFrame] for 0..11 else 2.", "map_render_immediate", "DrawMapFoot", "SimKidInside")
    sprite("map.mower", "PIC_MAP_FOOT_ALTERNATE_BASE", range(2), "Uncached surface, FootHere and BoyHere 3/4, BoyDir & 1", "map_render_immediate", "DrawMapFoot")
    sprite("tools.experiment", "PIC_EXPERIMENT_TOOL_ICON_BASE", range(7), "CurExpTool", "MapToolsMenu",
           "win_DrawEditWindow", "win_DrawMapWindow", tools=constants("EXP_TOOL_"))
    sprite("tools.normal", "PIC_NORMAL_TOOL_ICON", [0], "Non-experiment or return slot 7", "win_DrawEditWindow", "win_DrawMapWindow")
    add("yard.placement", "Relative animation anchors independent of the screen origin", [],
        dict(order=["kidX", "kidY", "dogWalkX", "dogWalkY", "catOfs"], dgroup=0x2a56,
             evidence="evidence/canonical/native-yard-offsets/proof.json",
             interpretation="Pair of zero-based signed-byte subscripts for x,y from the start of the contiguous view. Missing pair uses no table. Do not truncate at a declaration boundary.",
             scale="For human, dog, cat and bird, add frame correction before 320-wide downscaling. Same record at both scales."),
        "DrawSimKid", "DrawDog", "DrawSimCat", "DrawSimBird")
    for name, frames, rule, funcs in [
        ("human", [*range(12), *range(20, 24), *range(100, 112), 200, 201, *range(900, 904)],
         "BoyFrame >= 0 and (mode or BoyHere). NodeNum < 38 runs inside unless ForSaleState == 1. Outside skip if FootHere and YardCycle & 3, else dirFrame[BoyDir] + stepAnim[YardCycle & 3], add 100 mowing, replace by 20 + BoyDir standing. Inside increment NodeCnt, beyond nodeLen choose nodeNext0/1/2 by S(3) and reset count. Nodes 0..15,20,21 use kidF{node}[NodeCnt], 30..38 use outF[node-30] then follow outNext[i] if SRand1(outChance[i]) == 0 for i = node-30. Frame -1 suppresses the sprite.",
         ["DrawSimKid", "SimKidInside", "SimKidOutside"]),
        ("dog", [*range(12), *range(100, 104)], "No sale. DogFrame = dogD[DogDir] + (DogDir > 3 ? YardCycle & 1 : dogC[YardCycle & 3])",
         ["DrawDog", "SimDog"]),
        ("bird", range(2), "BirdOn, BirdFrame alternates 0,1", ["DrawSimBird", "SimBird"]),
        ("cat", [*range(6), 10, 11, 12, *range(20, 30)],
         "CatOn 1 east starts 0 loops 1,2, west starts 3 loops 4,5. Turn enters loop directly. State 2 starts 10 loops 11,12. State 3 runs 20..29 then hides.",
         ["DrawSimCat", "SimCat"]),
        ("mower", range(3), "0 parked unless BoyHere 3/4, then 1 for BoyFrame 103..105, 2 for 109..111, otherwise removed", ["DrawMower"]),
    ]:
        sprite("yard." + name, "PIC_YARD_" + name.upper() + "_FRAME_BASE", frames, rule,
               "Draw_SimYard", "DoSimYard", *funcs, yardModes=[0, 1])
        for r in items["yard." + name]["records"]:
            pair = yard_indices(name, r["frame"])
            if pair:
                r["anchorIndices"] = pair
    items["yard.cat"]["mapping"].update(
        walking={"2": dict(enter=0, repeat=[1, 2]), "6": dict(enter=3, repeat=[4, 5])},
        state2=dict(enter=10, repeat=[11, 12]), state3=list(range(20, 30)))
    items["yard.human"]["mapping"].update(standingBase=20, mowerBias=100, hidden=-1,
                                           outsideDirections=["N", "E", "S", "W"])
    items["yard.mower"]["mapping"].update(activeBoyHere=[3, 4], byBoyFrame={"1": [103, 105], "2": [109, 111]})
    for name, rule, fn in (("for_sale", "ForSaleState", "DrawForSale"), ("rain", "RainOn, 14 drops in 15 allocated slots", "DrawRain"),
                           ("black_swarm", "MapMode zero, min(SwarmCntB, QueenStorageB, 16) particles", "DrawSwarm"), ("red_swarm", "MapMode zero, min(SwarmCntR, QueenStorageR, 16) particles", "DrawSwarm")):
        sprite("yard." + name, "PIC_YARD_" + name.upper(), [0], rule, "Draw_SimYard", fn)


def build():
    items = {}
    tiles(items)
    windows(items)
    pictures(items)
    messages(items)
    cards(items)
    other(items)
    import artwork
    doc = dict(schema="simant-semantic-export-content-v1", vocabulary="Descriptive. Index ranges inclusive. Frame numbers are offsets from the named base.",
               tables=selectors(), items=items, **coverage(items))
    artwork.extend(doc, sys.modules[__name__])
    return doc


def label(symbol):
    return symbol.partition("_")[2].lower().replace("_", " ")


def uses(symbol):
    return index()[1][symbol]


def command(name):
    # Join to the command registry by its coverage keys. It lives on a
    # parallel branch. Never make generation depend on another working tree.
    return {"constant": name, "value": num(name)}


def command_targets(window, index):
    # Literal cases, multi-action routers and consecutive object ranges.
    # All other command selectors use coverage.constants directly.
    if window == 0 and index in (4, 21):
        return ["player.walk", "player.dig", "player.pick_up", "player.drop", "player.attack",
                "player.request_food", "player.center", "player.exchange", "spider.walk", "spider.target",
                "experiment.inspect", "experiment.wall", "experiment.dig", "experiment.add_ant",
                "experiment.add_food", "experiment.scent", "experiment.kill"]
    if window == 5 and index == 2:
        return ["info.follow_link", "info.back", "info.popup"]
    if window == 0:
        targets = {5: "view.minimap", 6: "view.help", 11: "view.focus_player", 12: "view.focus_spider",
                   13: "view.focus_black_queen", 14: "view.focus_red_queen", 15: "simulation.pause_toggle",
                   16: "view.edit_scent", 17: "player.health_warning", 18: "colony.health_warning"}
        if 8 <= index <= 10:
            return ["view.plane"]
        if index in targets:
            return [targets[index]]
    if (window, index) in ((0, 7), (1, 23)):
        return ["experiment.enter", "experiment.select_tool", "experiment.leave"]
    if window == 1 and index == 2:
        return ["view.center_tile", "view.open_edit", *command_targets(0, 4)]
    if window == 1 and index == 14:
        return ["view.map_traces_toggle"]
    if window == 10:
        return ["experiment.enter"]
    if window in (18, 19):
        prefix = "behavior." if window == 18 else "caste."
        if index == 4:
            return [prefix + "automatic"]
        if 6 <= index <= 8:
            return [prefix + "preset"]
        if 15 <= index <= 17:
            return [prefix + "display_toggle"]
    if window == 21 and 3 <= index <= 12:
        return ["history.toggle_series"]
    if window == 22 and 11 <= index <= 18:
        return ["file.navigate"]
    return []


def windows(items):
    typenames = {0: "filled frame", 1: "region", 2: "fill", 4: "list", 5: "button", 6: "bitmap",
                 8: "vertical slider", 9: "text", 12: "underlined title", 15: "outline",
                 16: "formatted text", 17: "formatted button", 18: "formatted title",
                 19: "horizontal outline", 21: "filled horizontal outline"}
    handlers = {
        0: "ProcEditEvent", 1: "ProcMapEvent", 2: "DoScenario", 3: "ShowIntro", 4: "EndGameDialog",
        5: "ProcInfoEvent", 6: "EditScentMenu", 7: "AntMenu", 8: "AntMenu", 9: "DoExpMenu",
        10: "EditToolsMenu", 11: "EditToolsMenu", **dict.fromkeys(range(12, 18), "DoExpMenu"),
        18: "ProcModeEvent", 19: "ProcCasteEvent", 20: "OpenMiniMapWin", 21: "ProcHistoryEvent",
        22: "FileSelect", 23: "DrawCastePopUp", 24: "ScoreDialog", 25: "ProcYardEvent",
        26: "YellowDialog", 29: "MagnifyMenu", 30: "PictureDialog", 31: "AboutDialog",
        32: "AntMenu", 33: "ui_prompt_save_discard_cancel",
    }
    # DOS Edit has literal low-byte event codes (WIN_EDIT == 0).
    edit = "viewport minimap help tools surface black_nest red_nest player spider black_queen red_queen pause scent player_warning black_warning".split()
    menus = {6: "EDIT_SCENT_", 9: "EXP_TOOL_", 12: "EXP_WALL_", 13: "EXP_SCENT_",
             14: "EXP_KILL_", 15: "EXP_DIG_", 16: "EXP_ANT_", 17: "EXP_FOOD_"}
    arrays = {7: "nestCmds", 8: "antCmds", 32: "spiderCmds"}
    menu_source = "\n".join(source("src/ui/editor_menus.c"))
    cmd_arrays = {k: re.findall(r"YELLOW_CMD_\w+", re.search(n + r"\[\d+\] = \{(.*?)\}", menu_source)[1])
                  for k, n in arrays.items()}
    items["windows.model"] = dict(
        role="Packed window and object identifiers, resource loading and field interpretation",
        records=[key(H, 0, i) for i in (128, 131)] + [key(H, 9, 0)],
        consumers=refs("win_LoadAllWindows", "win_LoadWindow", "win_ObjAddr", "win_Recalc",
                       "_win_CalcObjElement", "win_DrawObjectI", "win_DoProxMenu", "win_activate_pointer_regions", "DoEvent"),
        mapping=dict(identifiers={s: num(s) for s in ("OBJ_INDEX_MASK", "WIN_ID_MASK", "FILE_DRIVE_LETTER_OBJECT_BIAS")},
                     packed="window id << 8 | zero-based object index", types={str(k): v for k, v in typenames.items()},
                     window="Header +0c count, +1c flags. Screen layout at +00 outer bounds, +18/+1a resize minima, +20/+22 grid, +24 zoom geometry. +10 also supplies arguments. Other header words unresolved.",
                     layout="Bounds, layout base, operands and modes at +00..1f are DOS positioning. Kind 9 by display mode overrides window offsets. Pointer slots and stride are storage.",
                     meaning="Group +20, type +21, flags +24, normal and selected colour rows +26/+27. Payload +28 depends on type. Text starts at +2a, formatted text +2e.",
                     flags=constants(("WIN_FLAG_", "OBJ_FLAG_")),
                     metadata="128 counts windows, colours and groups. 131 zero preloads and unhooks that window. Offset record 9:0 is mode 0 only. Mode 8 has no offset override.",
                     text="Types 5,9,12 use inline text. Types 16..18 use a live handle at +2a when available. Without it, inline percent formats are suppressed unless the bypass flag is set.",
                     commands="Resolve command.ids by id, otherwise join command.constant to commands[].coverage.constants in evidence/semantic/commands/catalogue.json. Routers may invoke further operations depending on input. Handler names DOS dispatch. Selectability alone does not establish an action.",
                     proximity="win_DoProxMenu returns object index minus 2, or -1. AntMenu shift changes recruit ten to thousand, alt changes hunt to laser."))
    items["windows.selection"] = dict(role="Shared plane, scent and yard view selection", records=[],
        consumers=refs("SetMapPlane", "SetEditMode", "SetMapModeAnt", "SetYardMode", "win_DrawYardWindow"),
        mapping=dict(edit="MapPlane2EditTab as little-endian words by MapPlane", editModes=constants("EDIT_MODE_"),
                     map="MapMode 4..8 forces surface and selects g_1960[mode-4]. Repeat returns to surface and clears group 2.",
                     yard="Select g_1984[YardMode] for 0..3. Mode 4 restores OldMapPlane directly.",
                     yardArt="0 and 1 choose the yard or house background plus the common auxiliary bitmap on wide displays. 2 and 3 hide both and use the strategic background."))
    symbols = {v: k for k, v in constants("OBJ_").items()
               if headers()[k]["path"].endswith("windows_ids.h") and k != "OBJ_INDEX_MASK"}
    for win, packed in constants("WIN_").items():
        if not headers()[win]["path"].endswith("windows_ids.h") or win == "WIN_ID_MASK":
            continue
        w = packed >> 8
        name = "window." + win[4:].lower()
        handler = handlers.get(w)
        consumers = refs(handler) if handler else refs("win_LoadWindow")
        if w in (0, 1):
            consumers += refs("processEdit", "processSpider", "processExp", "SetGoalsY", "ExchangeLives", "CenterAnt")
        if w == 0:
            consumers += refs("EditToolsMenu", "EditScentMenu")
        if w == 1:
            consumers += refs("MapAreaEvent", "MapToolsMenu")
        if w in (10, 11):
            consumers += refs("MapToolsMenu")
        if w == 25:
            consumers += refs("SetYardMode", "win_DrawYardWindow")
        if w == 26:
            consumers += refs("LionDialog", "SpiderDialog", "DrawSimPayoff", "YellowHelp")
        if w in (18, 19):
            consumers += refs("DrawControlLevels")
        rows = []
        resource = formats.window(records()[H, 0, w].payload)
        for obj in resource["objects"]:
            j, t = obj["index"], obj["type"]
            symbol = symbols.get(packed + j)
            role = label(symbol) if symbol else typenames[t]
            if t == 6 and not symbol:
                role = {(1, 4): "map toolbar", (3, 1): "upper title panel", (3, 2): "lower title panel",
                        (25, 4): "yard toolbar"}.get((w, j), "menu artwork" if win.endswith("_MENU") else "background")
            if w == 33 and j == 2:
                role = "region with no established use"
            action = None
            cmd = symbol
            if w == 0:
                if 4 <= j <= 18:
                    action = edit[j-4]
                if j in (4, 21):
                    action = "dispatch click to processEdit"
                    role = "viewport"
                if j == 7:
                    action = "open tools by game type"
                role = {1: "edit title", 2: "help", 3: "background", 17: "player health",
                        18: "black health", 19: "red health"}.get(j, role if j in (4, 21) else action or role)
            elif w == 1 and j == 2:
                action = "drag to centre, double click to open Edit, modified click to processEdit"
            elif w == 1 and j == 14:
                action = role = "toggle cached background"
            elif w in menus and j >= 2:
                cmd = next(k for k, v in constants(menus[w]).items() if v == j - (3 if w == 6 else 2))
                action = role = label(cmd)
            elif w in cmd_arrays and j >= 2:
                cmd = cmd_arrays[w][j-2]
                action = role = label(cmd)
            elif w == 10 and j == 2:
                action = role = "switch quick to experiment"
            elif w in (18, 19):
                if j == 4:
                    action = role = "automatic allocation"
                if 6 <= j <= 8:
                    action = role = f"manual preset {j-6}"
                if 9 <= j <= 11:
                    role = f"allocation label {j-9}"
                if j == 12:
                    role = "allocation bars"
                if 15 <= j <= 17:
                    action = role = f"toggle counts and percentages, slot {j-15}"
            elif w == 21 and 3 <= j <= 12:
                action = role = f"toggle history series {((j-3) & 1)*5 + ((j-3) >> 1)}"
            elif w == 22 and 11 <= j <= 18:
                action = role = "select drive " + chr(j - 11 + 65)
            elif w == 24 and 2 <= j <= 9:
                role = "score " + ["mean black health", "black food share", "egg survival", "BlackLost share",
                                   "black colony starts share", "black starts over starts and losses",
                                   "yard occupied", "house occupied"][j-2]
            if symbol and ((w == 1 and (j == 2 or 5 <= j <= 24)) or w == 2 or (w == 5 and j == 2)
                           or (w in (18, 19) and j in (3, 5, 13)) or w == 20
                           or (w == 21 and j in (13, 14)) or (w == 22 and j in (4, 8, 9, 19, 20))
                           or (w == 24 and j == 12) or (w == 25 and j in (2, 7, 8, 9, 10, 11, 13, 14, 16, 17))
                           or (w == 33 and j in (3, 4, 5))):
                action = action or role
            row = dict(id=f"{name}.{symbol.lower() if symbol else role.lower().replace(' ', '_').replace(',', '') + '_' + str(j)}",
                       index=j, type=t, group=obj["group"], role=role, flags=obj["flags"], colours=obj["colors"])
            if symbol:
                row["symbol"] = symbol
            if action:
                row.update(action=action, handler=handler)
                targets = command_targets(w, j)
                if cmd or targets:
                    row["command"] = command(cmd) if cmd else {}
                    if targets:
                        row["command"]["ids"] = targets
            elif obj["flags"] & num("OBJ_FLAG_SELECTABLE"):
                row["unknown"] = "Selectable flag, no specific command established"
            if t in (5, 9, 12, 16, 17, 18):
                row["font"] = obj["payload"][0]
            if t == 8:
                row["linkedObject"] = int.from_bytes(obj["payload"][:2], "little")
            if t == 6:
                pic = int.from_bytes(obj["payload"][:2], "little")
                row["picture"] = pic
                if (H, 2, pic) in records():
                    items[f"art.{win[4:].lower()}.{j}"] = dict(
                        role=f"{label(win)} {role}", records=[key(H, 2, pic), key(H, 0, w, object=j)],
                        consumers=refs("win_DrawObjectI") + consumers, mapping=dict(initialBitmap=pic))
                else:
                    row["unknown"] = "Initial bitmap absent, check dynamic replacement or display-specific draw"
            rows.append(row)
        items[name] = dict(role=label(win), records=[key(H, 0, w)], symbol=win,
                           flags=int.from_bytes(resource["header"][28:30], "little"), consumers=consumers, objects=rows)
        if w == 33:
            items[name]["mapping"] = dict(text="TEXT id = (65 - which) * 2 in object 1", keys={"discard": ["Enter", "D"], "save": ["S"], "cancel": ["Esc", "C"]})
        if w == 24:
            items[name]["mapping"] = dict(continueRule="Any non-system event exits. Last four percentages only in full. Experiment replaces overall score with MiscStrs[17,18].")
        if not handler:
            items[name]["unknowns"] = ["No specific event handler established"]


def pictures(items):
    mapped = {item["mapping"]["base"] for item in items.values() if "base" in item.get("mapping", {})}
    sequences = {
        "PIC_YARD_MODE_BACKGROUND_BASE": (2, "YardMode 0 yard or 1 house"),
        "PIC_ANT_LION_DIALOG_FRAME_BASE": (4, "0 background, then 1,2,3,2,3... at 30 Mac ticks"),
        "PIC_SPIDER_DIALOG_FRAME_BASE": (3, "Little-endian word view of AnTab at indices 1,2,3,0 repeated every 8 Mac ticks"),
        "PIC_PAYOFF_FRAME_BIAS": (3, "Six positions each show rows 1,2,0 repeated every 8 Mac ticks after 30"),
    }
    conditions = {
        "PIC_YELLOW_ANT_HELP": "MeMode == 0 and MeType != 64",
        "PIC_YELLOW_QUEEN_HELP": "MeMode == 0 and MeType == 64",
        "PIC_SPIDER_HELP": "MeMode != 0",
        "PIC_YELLOW_DIALOG_EATING": "Draw background, delay 45, draw overlay if still open, delay 45",
        "PIC_YELLOW_BIRTH_DIALOG": "Draw promptIndex + PROMPT_ANT_KILLED, delay 300",
        "PIC_YELLOW_DEATH_DIALOG": "After spider or lion death, prompt PROMPT_ANT_KILLED, delay 300",
    }
    for symbol, ident in constants("PIC_").items():
        if symbol in mapped:
            continue
        count, role = sequences.get(symbol, (1, label(symbol)))
        rows = [key(H, 2, ident + j, frame=j) for j in range(count) if (H, 2, ident + j) in records()]
        item = dict(role=role, symbol=symbol, records=rows, consumers=uses(symbol).copy())
        if symbol in ("PIC_YELLOW_ANT_HELP", "PIC_YELLOW_QUEEN_HELP", "PIC_SPIDER_HELP"):
            item["mapping"] = dict(window="WIN_ANIMATION_DIALOG")
        if symbol in conditions:
            item.setdefault("mapping", {})["rule"] = conditions[symbol]
        if symbol == "PIC_SPIDER_DIALOG_FRAME_BASE":
            tab = table("AnTab")["indices"]
            item["mapping"] = dict(order=[tab[2*i] + 256*tab[2*i+1] for i in (1, 2, 3, 0)])
        if symbol == "PIC_PAYOFF_FRAME_BIAS":
            item["mapping"] = dict(order=[1, 2, 0], firstTick=30, step=8, deadline=600)
        if symbol == "PIC_ANT_LION_DIALOG_FRAME_BASE":
            item["mapping"] = dict(initial=[0, 1], repeat=[2, 3], step=30, deadline=300)
        if not rows:
            item["unknowns"] = [{
                "PIC_NONE": "No-picture sentinel", "PIC_KEEP_CURRENT": "Retain current bitmap sentinel",
                "PIC_HUMAN_BALLOON_BUFFER": "Runtime speech buffer",
                "PIC_YARD_MESSAGE_BUFFER": "Runtime message buffer",
                "PIC_TUTORIAL_MAP_OVERVIEW": "GiveLesson requests 17014, absent from both picture databases",
                "PIC_YARD_DRAW_BACKGROUND": "7002 requested on narrow or mono displays. Not in HCEGANT.",
            }[symbol]]
        items["picture." + symbol[4:].lower()] = item
    for ident, role in [(100, "close"), (101, "event f088"), (102, "restore"), (103, "zoom"),
                        (105, "lower"), (112, "resize"), (109, "scroll up"), (111, "scroll down")]:
        items["frame." + role.replace(" ", "_")] = dict(
            records=[key(H, 2, ident)], role="Window " + role,
            consumers=refs("win_draw_vertical_slider") if ident in (109, 111)
            else refs(("win_draw_frame_controls", hex(ident)), "win_set_frame_hit_rects"))
    items["yard.strategic_background"] = dict(role="Wide colour strategic and graphic views, stacked strips",
        records=[key(H, 2, i, frame=i-7020) for i in range(7020, 7023)],
        consumers=refs(("win_DrawYardWindow", "0x1b6c")))
    items["startup.splash"] = dict(role="Pre-menu startup picture", mapping=dict(byMode="g_610C[displayType]",
        absentModes=[2, 3, 4, 5, 7]), records=[key(H, 2, 28000, mode=0), key(H, 2, 28003, mode=8)],
        consumers=refs(("IBMInitStuff", "g_610C")))


def record(kind, ident, **sub):
    stem, = [a for a, k, i in records() if (k, i) == (kind, ident)]
    return key(stem, kind, ident, **sub)


def messages(items):
    menu = formats.menu(records()[S, 6, 0].payload)
    by_code = {v: k for k, v in constants("MENU_CMD_").items()}
    options = []
    for m, group in enumerate(menu[1:]):
        for j, text in enumerate(group):
            cmd = by_code.get(16*m+j+1)
            row = dict(title=m, list=m+1, index=j)
            if text[1:2] == b"-":
                row["role"] = "separator"
            else:
                row.update(role=label(cmd), command=command(cmd))
            options.append(row)
    items["menu.bar"] = dict(role="Main menu", records=[key(S, 6, 0)], options=options,
        consumers=refs("IBMInitStuff", "menu_load_and_register", "menu_track_popup", "menu_printf_label", "ProcMenu", "SetMenuEntries"),
        mapping=dict(selector="At width 320 try menu 1 first, then fall back to menu 0. Only menu 0 shipped.", titles="list 0", code="16 * title + index + 1", disabled="bit 7 of first byte",
                     separator="byte 1 is hyphen", state="16 checked, 32 clear"))
    items["text.rendering"] = dict(role="String interpretation by consumer", records=[],
        consumers=refs("LoadStringAnt", "PictureDialog", "MakeBalloon", "win_PrintTextInRect",
                       "DisplayCard", "win_PrintStyleTextInRect", "font_PrintStr", "font_MakeImage",
                       "font_InitFonts", "font_SetFont") + [
                           dict(path="src/graphics/bitmap_text.asm", function="GPutStr", line=163)],
        mapping=dict(lists="Kind 4 Pascal entries become NUL-terminated strings, followed by a null pointer. PictureDialog centres one entry per line.",
            balloons="Literal backslash followed by n splits lines before proportional measurement.",
            wrapped="NUL ends. LF or CR ends a line, then consume one break. Wrap before spaces/open brackets and after ! ) , - . ? ] }. Skip spaces at next line.",
            cards="Title underscores become spaces. DisplayCard scans before the final four bytes for NUL and removes runs of signed bytes below space there, shifting subsequent style positions. See its reuse of off and k before inferring runtime traversal.",
            controls="Bytes 1, 9 and 26 in TEXT have no separate command branch in the style loop or font_MakeImage. Outside removed runs, proportional glyph lookup uses owTable and substitutes the missing glyph for -1.",
            fixed="GPutStr on planar drivers copies at most 79 characters. Width 8 indexes directly, small glyphs fold high bytes through text_small_font_fold_table.",
            fonts="0 large and 1 small fixed, swapped at width 320. Slots 2..5 load files FONT1..FONT4 in order. Other requests fall back to 2.",
            styles="After FlipWords and XFlipLong, face 256 selects font 5, others select 2. At a run boundary the previous highlighted fragment is stripped of leading spaces and uppercased for exact glossary lookup. Only recorded card text creates these hotspots."),
        files=[dict(name=f"FONT{i}", slot=i+1) for i in range(1, 5)])
    graphs = re.findall(r"H_\w+", re.search(r"HistGraphs\[20\] = \{([^}]+)", "\n".join(
        source("src/simulation/tables.c")))[1])
    castes = items["life.surface"]["mapping"]["caste"]
    mappings = {
        "WINDOW_TITLES": ("MapMode or 9 + YardMode", ["SetMapTitle"], {
            **constants("MAP_MODE_"), **{k: 9 + v for k, v in constants("YARD_VIEW_").items() if v < 4}}),
        "SCENARIO_NAMES": ("CurGameType", ["ScoreDialog", "EndGameDialog", "SetEditWinTitle"], constants("GAME_TYPE_")),
        "WINDOW_PROMPTS": ("PROMPT index. YellowDialog adds promptIndex to PROMPT_ANT_KILLED",
                           ["SetDefaultWindPrompt", "ProcYardEvent", "YellowDialog", "ScoreDialog"], constants("PROMPT_")),
        "ADVICE": ("Feedback selects the first applicable warning (0..4). StartAttack independently requests index 5 once for Edit and Map, duration 120, mode 0.", ["Feedback", "StartAttack", "EditMessage"],
                   ["critical hunger", "below player threshold", "below colony threshold", "undug", "crowded", "attack"]),
        "HISTORY_GRAPH_LABELS": ("(buttonOffset & 1)*5 + (buttonOffset >> 1)", ["drawHistGraph", "ToggleHistButton"],
                                 dict(primary=graphs[:10], alternate=graphs[10:])),
        "EGG_STAGES": ("Life & 7 when caste zero", ["MagnifyMenu"], {}),
        "CASTE_NAMES": ("(Life & 120) >> 3 when nonzero. Markers use 15, index 16 unreachable", ["MagnifyMenu"], castes),
        "CARRIED_LOAD_NAMES": ("(Life & 120) >> 3. Markers use 15, index 16 unreachable", ["MagnifyMenu"], castes),
        "ACTIVITY_NAMES": ("Plane 1..3 matching list mode, default 0. No switch case for plane 0", ["MagnifyMenu"], constants("ANT_MODE_")),
        "HUMAN_BALLOONS": ("BoyMsgOffset = message, until MacTickCount + 300",
                           ["SendBoyMsg", "DrawSimKid", "SimRain", "SimKidInside", "SimKidOutside", "GetMowDir"],
                           dict(rain=0, seekMower=1, returnInside=2, mowing=[3, 5], stopMowing=6, walking=[7, 14],
                                byNextNode={"6": 21, "7": 22, "14": [15, 17], "16": [18, 19], "33": 20})),
        "SPIDER_BALLOONS": ("Stable SMode 0..4 only. SMode * 5 + spider_message_variant, increment variant mod 5 on selection",
                             ["DrawSpider"], {k: 5*v for k, v in constants("SPIDER_STATE_").items() if v <= 4}),
        "END_GAME_RATINGS": ("Count thresholds reached by score (full game divide by five), add 5 on loss",
                              ["EndGameDialog"], [214220, 428440, 642660, 856880]),
        "MISCELLANEOUS": ("Direct subscripts. No consumer established for 0..12", ["ScoreDialog", "SetEditWinTitle"],
                          {"13": "score title prefix", "14": "score title suffix", "15": "edit title",
                           "16": "score fallback", "17": "overall label", "18": "overall value"}),
        "CREDITS": ("Scrolling lines in list order", ["AboutDialog"], {}),
    }
    for family, wait, jitter, chance in (("BLACK_FIGHT", 60, 32, 2), ("RED_FIGHT", 60, 32, 2),
                                         ("EGG", 170, 32, 4), ("QUEEN", 180, 32, 4), ("REST", 120, 64, 2)):
        mappings[family + "_BALLOONS"] = (
            "While running with silly sounds and no scent overlay, advance timer by wait + SRand(jitter) from TickCount. If SRand(chance) == 0 preincrement index, wrap on null pointer.",
            ["DrawCurBalloons", "AddMsgBalloon"], dict(wait=wait, jitter=jitter, chance=chance))
    lesson = None
    lessons = {}
    for line in source("src/simulation/tutorial.c"):
        case = re.search(r"case (LESSON_\w+):", line)
        if case:
            lesson = case[1]
        pair = re.search(r"PictStrnDialog\((PIC_\w+), (STR_\w+),", line)
        if pair:
            lessons[pair[2]] = dict(lesson=lesson, step=num(lesson), picture=pair[1])
            if lesson == "LESSON_ENTERED_RED_NEST":
                lessons[pair[2]]["LessonTemp"] = "nonzero" if pair[2].endswith("FAILED") else "zero"
    for symbol, ident in constants("STR_").items():
        if not uses(symbol):
            continue
        row = record(4, ident)
        n = len(formats.string_list(records()[row["database"], 4, ident].payload))
        row["string"] = [0, n-1]
        consumers = uses(symbol).copy()
        mapping = lessons.get(symbol, {})
        if symbol[4:] in mappings:
            rule, functions, values = mappings[symbol[4:]]
            mapping = dict(index=rule, values=values)
            consumers += refs(*functions)
        else:
            consumers += refs("PictStrnDialog", "PictureDialog")
            for ref in uses(symbol):
                line = source(ref["path"])[ref["line"]-1]
                pair = re.search(r"PictStrnDialog\((PIC_\w+|0),", line)
                if pair:
                    mapping["picture"] = pair[1] if pair[1] != "0" else "PIC_NONE"
            if symbol in ("STR_DEATH_ATTACK_FAILED", "STR_DEATH_ENEMY_ATTACK"):
                mapping.update(picture="PIC_DEATH_FIGHT_OR_ELECTROCUTION", startedFight=symbol.endswith("FAILED"))
            if symbol.startswith("STR_DEATH_SPIDER_"):
                mapping.update(picture="PIC_NONE", random2=int(symbol.endswith("VENOM")))
        items["strings." + symbol[4:].lower()] = dict(role=label(symbol), symbol=symbol, records=[row],
                                                       mapping=mapping, consumers=consumers)
    for symbol, ident in constants("TEXT_").items():
        items["text." + symbol[5:].lower()] = dict(role=label(symbol), symbol=symbol, records=[key(S, 10, ident)],
            consumers=refs("ui_prompt_save_discard_cancel" if ident <= 130 else "CustomerIDDialog"))


def card_text(ident):
    """DisplayCard compacts embedded controls, leaving the last four bytes alone."""
    data = records()[S, 10, ident].payload
    style = records().get((S, 21, ident))
    styles = formats.style(style.payload) if style else []
    off = None
    while (start := data.find(b"\0", 0, len(data) - 4)) >= 0:
        off = start
        while off < len(data) - 4 and not 32 <= data[off] < 128:
            off += 1
        data = data[:start] + data[off:]
        for run in styles:
            if run["position"] >= off:
                run["position"] -= off - start
    return data, styles, off


def cards(items):
    # Decode the reference graph only. Keep neither the title nor the
    # dictionary spelling or highlighted phrase in the materialized data.
    glossary = {name.encode(): int(value) for name, value in re.findall(
        r'\{ "([A-Z]+)", (\d+) \}', "\n".join(source("src/ui/info_cards.c"))) if value != "0"}
    popups = set(glossary.values())
    themes = """navigation start index anatomy head thorax abdomen societies ants termites bees wasps
                caste worker soldier replete male young_queen queen behaviour construction signalling
                trails combat aphids species weaver harvester army leafcutter lifecycle vision antennae
                mouth individual_cycle colony_cycle food_exchange brood carpenter fire facts_a facts_b
                facts_c forage strategy objectives gathering keyboard war campaign flow experiment bees_more""".split()
    for ident, theme in enumerate(themes, 127):
        rec = [key(S, 17, ident), key(S, 19, ident)]
        chunks, unknown = [], []
        resume = None
        for j, part in enumerate(formats.card(records()[S, 17, ident].payload)["chunks"]):
            if "picture" in part:
                pic = part["picture"]
                links = [row[-1] for row in part["links"]]
                if resume is not None:
                    unknown.append(f"Picture {pic} is declared but skipped after the text scan replaces off with {resume}")
                elif (S, 2, pic) in records() or (H, 2, pic) in records():
                    rec.append(record(2, pic, chunk=j))
                else:
                    unknown.append(f"Picture {pic} requested but absent")
                popups.update(-v for v in links if v < 0)
                for v in links:
                    if v > 1 and (S, 17, v) not in records():
                        unknown.append(f"Link {v} has no shipped card")
                chunks.append(dict(picture=pic, links=links, requested=resume is None))
            else:
                chunks.append(dict(frames=part["frames"]))
                for i in part["frames"]:
                    _, _, resume = card_text(i)
                    if resume is not None:
                        # In the shipped corpus each overwritten cursor lies
                        # past the end or on an unrecognized chunk tag.
                        base = records()[S, 17, ident].payload
                        if base[resume:resume+1] in (b"P", b"T"):
                            raise ValueError(f"Review resumed card parse {ident}")
                        chunks[-1]["resumeOffset"] = resume
                    rec.append(key(S, 10, i, chunk=j))
                    if (S, 21, i) in records():
                        rec.append(key(S, 21, i, chunk=j))
        item = dict(role="Information " + theme.replace("_", " "), records=rec, chunks=chunks,
                    consumers=refs("DisplayCard", "ProcInfoEvent"))
        if unknown:
            item["unknowns"] = unknown
        items["info." + theme] = item
    items["info.navigation_rules"] = dict(role="Card link interpretation", records=[],
        consumers=refs("OpenInfoWindow", "DisplayCard", "ProcInfoEvent", "PopUpInfoWindow", "win_PrintStyleTextInRect"),
        mapping=dict(start=128, links="Picture hotspot order. 1 back through 16-slot history, other positive target card, negative opens held popup at absolute id. Picture hits precede text.",
                     frames="Same id TEXT plus optional STYLE. One frame per text chunk here. Run start is the effective byte index after DisplayCard compaction. Popup text has no compaction. Highlight links are candidates before wrapping, clipping and later hotspot resets.",
                     traversal="DisplayCard overwrites the next chunk offset during embedded NUL cleanup. resumeOffset records this replacement. requested marks actual DOS picture dispatch before resource availability checks.",
                     glossary="fd_4EE5_0500 maps exact normalized fragments to popup TEXT ids."))
    for i in sorted(popups):
        rec = [key(S, 10, i)]
        if (S, 21, i) in records():
            rec.append(key(S, 21, i))
        items[f"info.popup.{i}"] = dict(role="Held glossary explanation", records=rec,
                                       consumers=refs("ProcInfoEvent", "PopUpInfoWindow"))
    for (stem, kind, i), r in records().items():
        if kind != 21:
            continue
        data = records()[S, 10, i].payload
        if i in popups:
            styles = formats.style(r.payload)
        else:
            data, styles, _ = card_text(i)
        runs = []
        for j, style in enumerate(styles):
            run = dict(index=j, start=style["position"], font=5 if style["face"] == 256 else 2)
            if run["font"] == 5 and j+1 < len(styles) and i not in popups:
                phrase = data[style["position"]:styles[j+1]["position"]].lstrip(b" ").upper()
                if phrase in glossary:
                    run["popup"] = glossary[phrase]
            runs.append(run)
        items[f"info.styled_text.{i}"] = dict(role="Style runs for matching text", runs=runs,
            records=[key(S, 10, i), key(S, 21, i)], consumers=refs(
                "PopUpInfoWindow" if i in popups else "DisplayCard", "win_PrintStyleTextInRect"))


def other(items):
    items["display.selection"] = dict(role="Graphics variants and configuration", records=[], files=["SIMANT.CFG"],
        consumers=refs("ReadConfig", "IBMInitStuff", "gfx_select_driver_resources", "LoadTiles", "InitMapFunctions"),
        mapping=dict(database="Driver prefix plus configured name, after SHARED. Modes 2 and 4 also request LRSHARE.",
                     prefixes=re.findall(r'"(\w+)"', re.search(r"gfx_resource_prefixes\[9\] = \{([^}]+)",
                        "\n".join(source("src/platform/video/driver_select.c")))[1]),
                     shipped="HCEGANT is shared by modes 0 (640x350) and 8 (640x480). Both use the same planar art and tile identities. No independent zoom bank.",
                     recommendation="Mode 8 for DAC colours, EMS Life banks for separate colour artwork. Keep mode 0 palette and splash as alternatives.",
                     planar=[0, 4, 8], mono=[3, 5, 7], tandy=2,
                     tileSize="16 except 12 in mode 2. Mode 4 is planar compact. Only 0 and 8 attempt tile EMS."),
        unknowns=["Other driver databases are absent. Modes 1 and 6 have no LoadTiles renderer case. Do not equate numerically matching ids in unshipped databases."])
    items["colour.hardware"] = dict(role="Startup palette alternatives",
        records=[key(H, 15, 1, mode=0), key(H, 15, 0, mode=8)],
        consumers=refs("IBMInitStuff", "win_SetPalette"),
        mapping=dict(mode0="Type 1 EGA registers", mode8="Type 0 DAC triplets, border 15",
                     fallback="Mode 0 can quantize type 0 to EGA registers"))
    items["colour.windows"] = dict(role="Indexed interface colours and health indicators",
        records=[key(H, 0, 129)] + [key(H, 0, 0, object=i) for i in range(17, 20)]
                + [key(H, 0, 1, object=i) for i in range(27, 31)],
        consumers=refs("win_LoadAllWindows", "win_SetColorFromObj", "win_SetColorNum", "win_DrawButtonBorder",
                       "DrawEditGraphs", "DrawColonyBars", "drawHistGraph", "ToggleHistButton",
                       "DrawControlLevels", "DrawMapData", "win_DrawHBar", "win_RectFill",
                       "IBMInitStuff", "menu_set_state_colours", "win_set_desktop_colours") + [
                           dict(path="src/platform/video/planar_raster.asm", function="gfx_planar_init_320x200", line=3835),
                           dict(path="src/platform/video/tandy_raster.asm", function="gfx_tandy_init_tandy", line=265),
                           dict(path="src/platform/video/bios_bitmap.asm", function="ConvColor", line=363)],
        mapping=dict(row="Use colours[1] when selected, colours[0] otherwise. Six-byte row: foreground and pattern at 0, background at 2 (odd mode 3), button border also uses 1.",
                     fill="Even mode and bytes 2 and 3 differ: pattern fill with 3 over 2. Otherwise solid byte 2.",
                     menuBackgroundTextDisabled={"320": [8, 11, 0], "wide": [7, 14, 12]},
                     desktopFillPair={"320": [0, 0], "wide": [7, 7]},
                     map="HealthB and HealthR over 100, red zero when RpopT is zero. Populations scaled by max(1,BpopT,RpopT). Horizontal foreground fraction then background.",
                     allocation="First three slots of g_1B46 for caste, g_1B4A for behavior. ConvColor(15) outline, ConvColor(64) remainder.",
                     health=["MeHealth", "HealthB", "HealthR"], healthFill="Object foreground, remainder background. MeWarnHealth line ConvColor(15), BlkWarnHealth inverted.",
                     yardBarsBlackRed=[15, 35], historySlots="graphColors[histColor[buttonOffset]]. First free slot 0..3, releasing the oldest if full", healthObjects="objs[i]",
                     translation="ConvColor preserves upper nibble and translates low nibble through gfx_colour_translation. Identity initially, gfx_planar_colour_map in mode 4 and equivalent Tandy table in mode 2."),
        unknowns=["No universal interpretation assigned to row bytes 4 and 5."])
    items["math.sine"] = dict(role="Sine quadrant", records=[key(S, 9, 1000)], consumers=refs("initStuff"))
    for name in ("YARD", "HOUSE"):
        items["terrain." + name.lower()]["symbol"] = "TILESET_" + name
    # Effect index -> note.instrument -> device descriptor -> Sample.object.
    path = "src/sound/instruments.c"
    text = "\n".join(source(path))
    samples = {}
    for m in re.finditer(r"static struct Sample (s_\w+) = \{[^}]*,\s*(\d+)\s*\};", text):
        name, ident = m[1], int(m[2])
        samples[name] = ident
        items["sample." + name[2:]] = dict(role="Sample descriptor " + name,
            records=[key(A, 5, ident)], consumers=refs("snd_load_sample_resource"),
            definition=dict(path=path, line=text.count("\n", 0, m.start())+1))
    notes = re.search(r"snd_effect_note_table\[56\] = \{(.*?)\};", text, re.S)[1]
    instruments = [int(x) for x in re.findall(r"\{\s*\d+,\s*\d+,\s*(\d+),", notes)]
    for m in re.finditer(r"struct Instr (\w+)\[56\] = \{(.*?)\};", text, re.S):
        bank = re.findall(r"\{[^{}]+\}", m[2])
        if len(bank) != 55 or len(instruments) != 56:
            raise ValueError(m[1])
        ids = [next((samples[k] for k in re.findall(r"\bs_\w+", bank[i]) if k in samples), None)
               for i in instruments]
        items["sound." + m[1]] = dict(role="Configured effects by backend, null for non-sample descriptors",
            consumers=refs("myBeginSound", "snd_start_configured_effect", "snd_load_sample_resource"),
            records=[key(A, 5, i) for i in sorted(set(ids) - {None})],
            definition=dict(path=path, line=text.count("\n", 0, m.start())+1),
            mapping=dict(byEffect=ids, symbols={k: v for k, v in constants("SND_").items()
                                              if headers()[k]["path"].endswith("audio_ids.h")}))
    songs = {v: k for k, v in constants("SONG_").items()}
    variations = {"SONG_DEATH_VARIATION_BASE": (5, "YellowDeath SRand1(5)"),
                  "SONG_ANT_THEME_BASE": (3, "TryAntTheme advances LastThemeSong modulo 3"),
                  "SONG_HUMANS_LEAVE_AND_PAYOFF_BASE": (2, "DrawSimPayoff advances before SONG_FULL_GAME_WIN")}
    for (db, kind, i), r in records().items():
        if kind != 18:
            continue
        midi = formats.payload(r)["midi_id"]
        symbol = songs.get(i)
        name = "music." + (symbol[5:].lower() if symbol else f"song_{i}")
        item = items[name] = dict(
            role=label(symbol) if symbol else "Song descriptor",
            records=[key(db, kind, i), key(db, 20, midi)],
            consumers=refs("snd_load_song_resources") + (uses(symbol) if symbol else []),
            mapping=dict(midi=midi, transpose="Signed big-endian word at offset 6"))
        for base, (limit, rule) in variations.items():
            offset = i - num(base)
            if 0 <= offset < limit:
                item["role"] = label(base).removesuffix(" base") + f" variation {offset}"
                item["mapping"].update(base=base, offset=offset, selector=rule)
                if offset:
                    item["consumers"] += refs({"SONG_DEATH_VARIATION_BASE": "YellowDeath",
                                               "SONG_ANT_THEME_BASE": "TryAntTheme",
                                               "SONG_HUMANS_LEAVE_AND_PAYOFF_BASE": "DrawSimPayoff"}[base])
        if not symbol and "base" not in item["mapping"]:
            item["unknowns"] = ["Descriptor and MIDI pair established. Specific gameplay trigger unresolved."]


def coverage(items):
    assigned = {(r["database"], r["kind"], r["id"]) for item in items.values() for r in item["records"]}
    unassigned = []
    for stem, kind, i in sorted(records().keys() - assigned):
        if kind == 2:
            reason = ("No matching shipped card picture request or traced direct consumer" if stem == S else
                      "No frame-control or slider draw using this id" if i < 114 else
                      "Outside traced human frame sequences" if i == 8905 else "No matching death dialog branch")
        elif kind == 4:
            role = {1030: "Legacy tutorial", 1300: "Spider defeat", 1310: "Ant lion defeat",
                    1350: "Death lines", 2000: "File errors", 2100: "Font names", 10044: "Ant lion death"}[i]
            reason = role + " list, no traced LoadStringAnt or dialog selector"
        elif kind == 9 and i == 1001:
            reason = "Opaque HEXA. No traced kind 9 load of 1001. OverlayTileSet maps this selector to HCEGANT 9:9."
        elif kind == 11:
            reason = ("Opaque FONT encoding" if i < 2 else "Decodable FONT") + ". No DOS kind 11 load. font_InitFonts uses files."
        elif kind == 10 and i == 129:
            reason = "Registration text. Save prompt selects only even ids, customer dialog loads 131 and 132."
        else:
            raise ValueError(f"Unclassified record {(stem, kind, i)}")
        unassigned.append(dict(**key(stem, kind, i), reason=reason))
    # Bind every header identifier, including sentinels, range bases, and
    # aliases for objects whose packed number also serves as a window id.
    bindings = {}
    for symbol, row in headers().items():
        if not row["path"].endswith(("pictures_ids.h", "strings_ids.h", "windows_ids.h")):
            continue
        targets = [name for name, item in items.items() if symbol in (
            item.get("symbol"), item.get("mapping", {}).get("base")) or
            any(o.get("symbol") == symbol for o in item.get("objects", []))]
        if symbol in ("OBJ_INDEX_MASK", "WIN_ID_MASK", "FILE_DRIVE_LETTER_OBJECT_BIAS"):
            targets = ["windows.model"]
        if not targets:
            missing = next(r for r in unassigned if r["kind"] == 4 and r["id"] == row["value"])
            missing["symbol"] = symbol
        bindings[symbol] = dict(**row, items=targets)
    return dict(bindings=bindings, unassigned=unassigned,
        lookupScope=dict(consumers=refs("db_LoadObject", "res_load_firm_object", "res_load_with_alloc_type", "res_load_required_object",
            "initStuff", "font_InitFonts", "gfx_select_driver_resources", "gfx_load_fonts_hercules", "gfx_load_fonts_mono_480",
            "gfx_load_fonts_mono_350_400", "gfx_load_fonts_tandy", "gfx_load_font_planar_320", "gfx_load_fonts_vga256",
            "win_LoadAllWindows", "OverlayTileSet", "edit_load_terrain_tiles", "LoadTiles", "edit_prepare_life_tiles"),
            kind9="All reviewed calls use 1000 for sine, display mode for offsets, 10-set for terrain, 13..20 for Life or 19..21 for other drivers' fonts.",
            kind11="No typed selector found. Generic kind forwarding in database helpers is not itself a request.",
            limits="No reader means no selector in the reconstructed DOS resource calls. This excludes other executables and does not prove arbitrary dynamic requests impossible."))
