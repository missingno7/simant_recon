"""Add high-resolution DOS artwork semantics to existing content items.

The table reader and resource resolver come from derive. All indices are local
to a bank. Only geometry and selectors are exported, never decoded samples.
"""
from hashlib import sha256
import re


def geometry(d, record):
    raw = d.records()[record["database"], record["kind"], record["id"]]
    image = d.formats.payload(raw)
    result = dict(sha256=sha256(raw.payload).hexdigest())
    if raw.kind == 9:
        result.update(size=[16, 16], stride=image["stride"], count=len(image["tiles"]),
                      mask={128: "opaque", 160: "replace", 192: "replace_then_prefix_xor"}[image["stride"]])
    elif raw.kind == 15:
        result.update(entries=image["entries"], type=image["type"])
    else:
        mask = "replace" if image.get("type") == 3 else "opaque"
        result.update(size=[image["width"], image["height"]], depth=image.get("depth", image.get("planes")),
                      mask=mask if raw.kind == 2 else "cursor_and" if raw.kind == 7 else "cursor_xor")
    return result


def signed(tables, name):
    return [v - 256 if v >= 128 else v for v in tables[name]["indices"]]


def appendages(d, tables, fn, limbs, phases):
    """Expand actual orientation cases, including asymmetric endpoints.

    Every triple is a polyline (root, joint, tip), expressed as signed pixel
    displacements from SpidX/Y. No assumptions about rotational symmetry.
    """
    ref = d.cite(fn)
    lines = d.source(ref["path"])[ref["line"]:]
    cases = [[] for _ in range(8)]
    for line in lines:
        if line == "}":
            break
        case = re.search(r"case (\d):", line)
        if case:
            direction = int(case[1])
        call = re.search(r"ed_(Move|Line)To\(x (.*), y (.*)\);", line)
        if call:
            if call[1] != ("Move" if len(cases[direction]) % 3 == 0 else "Line"):
                raise ValueError(line)
            cases[direction].append(call.groups()[1:])

    def value(expr, phase):
        sign, name, sub = re.fullmatch(r"([-+]) (\w+)(?:\[(\w+)\])?", expr).groups()
        if sub is None:
            v = int(name)
        else:
            if name not in tables:
                tables[name] = d.table(name)
            n = int(sub) if sub.isdecimal() else {"r": phase, "frame": phase, "other": (phase + 4) % 8}[sub]
            v = signed(tables, name)[n]
        return -v if sign == "-" else v

    if any(len(case) != limbs * 3 for case in cases):
        raise ValueError(fn)
    return dict(shape=[8, phases, limbs, 3, 2], axes=["heading", "phase", "limb", "point", "xy"],
                offsets=[value(expr, p) for case in cases for p in range(phases)
                         for pair in case for expr in pair])


def spider(d, items, tables):
    for name in ("BodX", "BodY", "DBodX", "DBodY", "SeatX", "SeatY", "Dx8", "Dy8"):
        tables[name] = d.table(name)
    for name, prefix in (("live", "Bod"), ("dying", "DBod")):
        row = items["spider." + name]
        row["consumers"] += d.refs("PreDrawSpider", ("DrawSpider", prefix + "X["))
        for r in row["records"]:
            r.update(anchor="surfacePixel", offset=[signed(tables, prefix + axis)[r["frame"]] for axis in "XY"])
    live = items["spider.live"]["mapping"]
    live.update(layers=["body", "legs", "palps"], visible="SpidOn on plane 1",
                legPaths=appendages(d, tables, "DrawLegs", 8, 8),
                palpPaths=appendages(d, tables, "DrawPalps", 2, 4),
                legColour=15, palpColours=dict(normal=15, controlled=1),
                legClock=dict(unit="MoveSpider", phaseMask=7, idle=2, wander=1, pursue=2, evade=2,
                              reverse="Negate wander, pursue and evade increments for RevSpider",
                              feed="Hold phase. On yard terrain below 24 stamp corpse 16 + SCorpseBase + S(4) at SeatX/Y[heading].",
                              controlled="On movement add 2 if MeCmd and d > 2, otherwise 1. Stops may reset to 2."),
                palpClock=dict(unit="DrawPalps", fixed=0, randomExclusive=4),
                states=d.constants("SPIDER_STATE_"))
    items["spider.dying"]["mapping"].update(unit="MoveSpider", initial=0, deathCount=500,
        advance="After decrement, zero removes. Change only on S(1000) < remaining.", above400=[1, 2, 3], otherwise=[2, 3])


def yard(d, items, tables):
    offsets = [v for k in items["yard.placement"]["mapping"]["order"]
               for v in d.table(k, "ui/yard_window")["indices"]]
    names = ["cat", "dog", "human", "mower", "bird", "for_sale", "rain", "black_swarm", "red_swarm"]
    for name in names:
        row = items["yard." + name]
        row["mapping"]["unit"] = "DoSimYard" if name in names[:5] else "Draw_SimYard"
        for r in row["records"]:
            f = r["frame"]
            anchor = name if name in names[:5] else "viewport"
            delta = [offsets[i] for i in r.get("anchorIndices", [])] or [0, 0]
            if name == "bird":
                delta = [-10 + f, -3 + 2*f]
            elif name == "for_sale":
                delta = [170, 186]
            elif name == "mower":
                anchor = "human" if f else "viewport"
                delta = [[98, 181], [19, 15], [-15, 15]][f]
            elif name == "rain":
                anchor = "drop"
            elif name.endswith("_swarm"):
                anchor = "particle"
            r.update(anchor=anchor, offset=delta)
    place = items["yard.placement"]
    objects = d.formats.payload(d.records()[d.H, 0, d.num("WIN_YARD") >> 8])["objects"]
    # Resolve relative to the window, using the type-6 object's origin, not centre.
    def origin(index, axis):
        o = objects[index]
        if not index:
            return 0
        if o["modes"][axis] != axis + 1:
            raise ValueError("Yard bitmap layout no longer additive")
        return o["layout"][axis] + origin(o["operands"][axis] & 255, axis)

    for key, index in (("picture.yard_mode_background_base", 3), ("art.yard.15", 15)):
        for r in items[key]["records"]:
            if r["kind"] == 2:
                r.update(anchor="viewport", offset=[origin(index, a)-origin(2, a) for a in range(2)])
    top = 0
    for r in items["yard.strategic_background"]["records"]:
        r.update(anchor="messageBottomLeft", offset=[0, top])
        top += d.formats.payload(d.records()[d.H, 2, r["id"]])["height"]
    place["consumers"] += d.refs("_win_CalcObjElement", "win_DrawBitMapAtObj")
    place["consumers"] += d.refs(("hanim_AddAnimObject", "obj->pri > pri"), ("hanim_SetObjectPos", "pri = y"),
                                ("hanim_RenderAnimSet", "anim_compose_object_range(objs, 0"),
                                "Draw_SimYard", "DrawAnimYardMessage", "DoSimYard", "DoAntSim", "SetYardMode")
    place["mapping"].update(
        anchors="Actor X,Y are viewport pixels before offsets. Human uses BoyX,Y. Viewport origin is (0,0).",
        backgrounds=["picture.yard_mode_background_base", "art.yard.15"], firstVisit=names, cycleLimit=d.num("YARD_CYCLE_LIMIT"),
        priority="Ascending top + height. Insert after equal keys. Updates can reinsert. Speech and message use 999, rain uses 1000.",
        message=dict(slot=2, align="centre", top=4), speech=dict(slot=2, xFromHumanLeft=4, bottom="BoyY"),
        cadence="DoAntSim calls DoSimYard once, incrementing YardCycle before human, bird, cat, dog, rain and colonies.")
    def cycles(base, phase, dog=False):
        return [[n + p for p in ([0, 1] if dog and i > 3 else tables[phase]["indices"])]
                for i, n in enumerate(tables[base]["indices"])]
    walk = cycles("dirFrame", "stepAnim")
    items["yard.dog"]["mapping"].update(byDirection=cycles("dogD", "dogC", True), phase="YardCycle modulo sequence length",
                                         deltaX="dogA", deltaY="dogB")
    items["yard.human"]["mapping"].update(
        walk=walk, mow=[[100 + f for f in seq] for seq in walk], stand=[20, 21, 22, 23],
        phase="YardCycle modulo 4. FootHere inhibits outside update unless phase zero.",
        indoors={k[4:]: ["kid" + axis + k[4:] for axis in "FXY"] for k in tables if k.startswith("kidF")},
        indoorFields=["frame", "x", "y"], exits=["outF", "outX", "outY"],
        indoorPhase="NodeCnt through nodeLen inclusive. Nodes 30..38 use outF. Node 38 selects outside next step.")
    items["yard.cat"]["mapping"].update(
        advance="Walk increments on accepted move, turn resets to 1 or 4. Sitting increments CatCycle twice, leaves above 30. State 3 hides at 30.",
        delay=dict(unit="MacTickCount", comparison=">", retry=200, afterHide=600))
    items["yard.bird"]["mapping"].update(enter=0, repeat=[1, 0],
        delay=dict(unit="main_iteration_count", retry=20, afterExit=30))
    items["yard.rain"]["mapping"].update(count=14, order="13 down to 0", x=[50, 449], y=[0, 149],
                                         sample="S(400)+50 then S(150) per drop, including paused draws", priority=1000)
    for colony in ("black", "red"):
        row = items["yard." + colony + "_swarm"]
        row["mapping"].update(patchOrigin=[178, 46], stepX=[28, 0], stepY=[-10, 10], limit=16,
                              resetIfAbsAbove=15, reset="S(16)-10 per axis" if colony == "black" else "zero",
                              jitter="Add S(3)-1 to x then y before placement")
        row["consumers"] += d.refs("TooFar")
    tables["yard_screen_origin"] = d.table("yard_screen_origin", "ui/yard_window")
    patches = items["yard.occupancy"]
    patches["consumers"] += d.refs("InvertPatch", "DrawColonyBars", "Draw_SimYard", "TrapFill")
    patches["mapping"].update(shape=[12, 16], stepX=[28, 0], stepY=[-10, 10], polygon="yard_screen_origin",
        cursor="Invert the current patch polygon after rendering", strategicMode=2,
        fill="Top inclusive, bottom exclusive. Interpolate left and right in 16.16 between vertex pairs 0,3 and 1,2. Equal colours use solid, unequal use pattern 32.",
        bars=dict(mode=3, black=[168, 71, 15], red=[180, 71, 35], fields=["left", "bottom", "ConvColor"],
                  width=9, height="(population + 3) >> 2"))


def terrain(d, items, tables):
    for family in ("yard", "house"):
        row = items["terrain." + family]
        m = row["mapping"]
        row["consumers"] += d.refs("RandWorld", "DropPebble", "IsThisPebble")
        m.update(initialDirt=d.num("WORLD_NEST_DIRT_LAST"),
                 initialTop={"yard": [28, 29, 30, 31], "house": [30], "houseMapKindAbove3": [28, 29]},
                 topSelection="Independent uniform S per colony and column for non-singletons.",
                 nestByRole={k.removeprefix("WORLD_NEST_").lower(): (v + m["nestBias"]) % 256
                             for k, v in m["nestRoles"].items() if k.startswith("WORLD_NEST_") and k != "WORLD_NEST_WIDTH"},
                 nestBySolidMask=dict(bits=["N", "E", "S", "W"], northSolidThroughY=1,
                     dry=[[144 + i for i in range(8)]] + [[175 + mask] for mask in range(1, 16)],
                     wet=[[222 + mask] for mask in range(16)]),
                 pebbleDrop=dict(surface=81, underground=48, plugged=49),
                 scentByIntensity=[(v >> 4) + m["bias"] if v > m["threshold"] else None for v in range(256)])
    obj = items["terrain.yard.objects"]
    obj["consumers"] += d.refs("DoAntSim", "SimRain", "MakeAPill", "MakePillFood", "PillFoodTile", "DropPebble",
                               "InitSow", ("DoWater", "MapA[x][y]++"), ("DoPillar", "--PillarSeg"))
    obj["mapping"].update(
        unit="DoAntSim", groundChoice="S(16) per cell, x outer, then rocks, lions, pillar initialization and scatter",
        scatter=dict(attempts=[20, 30, 100, 128], size=[[2, 2], [2, 1], [1, 1], [1, 1]],
                     choices=[[[32, 33, 34, 35]], [[36, 37], [38, 39]], [[40]], [[81]]],
                     origin="1+S(125),1+S(61)", acceptBelow=24, order="row major, S(2) for accepted pairs"),
        wallByMask=tables["wallShape"]["indices"], borderByHeading=tables["hole_border_tile_ids"]["indices"],
        border="Only in bounds where current terrain < 80",
        lionByHeading=[48 + n for n in tables["lionRing"]["indices"]],
        lionCycle=dict(wait=56, start=[57, 58, 59, 60], hold=dict(prey=d.num("LION_PREY_HOLD"),
                       obstacle=d.num("LION_OBSTACLE_HOLD"), oddAfterDecrement=[59, 60, 61, 62]),
                       rule="Tile below 60 advances one instead of consuming hold. Seven occupied neighbours kill.",
                       retract=[60, 59, 58, 57, 56], killed=63),
        sowByHeading=tables["SowTab"]["indices"],
        sowClock="Odd Cycle, yard only. Skip on S(4)==0, else turn by S(3)-1 on second S(4)==0. Move onto unoccupied terrain <16.",
        pillarClock=dict(unit="odd Cycle on yard", initial=4, repeat=[4, 3, 2, 1, 0],
                         death="Restore six cells from head backwards, replacing restored terrain below 24 with 75.",
                         placement="Decrement segment first. Stamp moving tile that many cells behind head, restore tail at 4. At 0 advance head, replace previous head by body and reset to 5.",
                         blocked="Life ahead holds phase or triggers conversion to food"),
        rainfall=dict(slots=100, startDuration="150 + S(150)", initialPosition="R(128),R(64), stamp only below 14",
                      advance="Per slot in order increment 116..118. Otherwise replace 119 with S(14) and retry placement. Clear remaining drops with S(14) when rain stops. Yard only."))
    house = items["terrain.house.objects"]["mapping"]
    house.update(arguments="Parallel to byPatch. Fill operations use inclusive x1,x2,y1,y2,tile, stamps use x,y.",
                 lintChoice="S(200)==0 then 62+S(2)", legs="S(20)==0 then 56+S(5), then solid 4x4 corners",
                 holeTiles={"0": 134, "2": 138, "3": 138, "94": 128, "95": 129, "96": 130, "97": 131,
                            "102": 133, "104": 132})


def life(d, items, tables):
    # The low bits are overloaded. Build rows only for named castes. A
    # full bank remains addressable, including slots lacking a known writer.
    for family in ("surface", "nest"):
        row = items["life." + family]
        row["consumers"] += d.refs(("MagnifyMenu", "EggStr["), "SimEggA", "SimEggR", "DoAntSim",
                                    ("AnimYellowFight", "MacTickCount() + 6"), ("YellowBirth", "MacTickCount() + 10"),
                                    "myDelay", "WaitedEnough", ("YellowFight", "AnimYellowFight("))
        m = row["mapping"]
        slots = {}
        for symbol, caste in m["caste"].items():
            role, _, cargo = symbol[10:].lower().partition("_with_")
            frames = range(1, 8) if caste == 0 else range(7 if caste == 14 else 8)
            slots[symbol] = dict(role=role, cargo=cargo or None, firstPhase=frames.start,
                                 phase={0: "stage", 14: "fight"}.get(caste, "heading"),
                                 tiles=[8*caste + phase for phase in frames])
            if caste == 14:
                slots[symbol]["playerTiles"] = [8*caste + phase for phase in range(8)]
        m.update(byCaste=slots, bankByColour={c: m["emsBase"] + i for i, c in enumerate(("black", "red", "player"))},
                 mode="No separate mode lookup. Use resulting caste and phase even for stationary, recruitment and flight modes.",
                 modes=d.constants("ANT_MODE_"), cargoLayer=False, playerStoneAs="dirt",
                 tailCell=[[-x, -y] for x, y in zip(signed(tables, "Dx8"), signed(tables, "Dy8"))],
                 brood=dict(stageLabels=d.key(d.S, 4, d.num("STR_EGG_STAGES")), casteLabels=d.key(d.S, 4, d.num("STR_CASTE_NAMES")),
                            stageByAge=[None, "new_egg", "egg", "instar_1", "instar_2", "instar_3", "pupa", "hatching_pupa"],
                            unit="Cycle", mask=127, fastMask=31, fastBlack="BpopT <= 2", fastRed="RpopT == 1",
                            advance="In SimEggB/R when Cycle & mask is zero. At 8 hatch facing E or die. SimEggA holds age, removes on S(200)==0."),
                 fight=dict(unit="DoFightA or DoNestFightB/R", selection="S(7)", finish="S(16)==0 restores winner immediately"),
                 playerWander=dict(unit="MacTickCount", firstDelta=0, subsequentDelta=3, comparison=">", front=32, background=8),
                 playerBirth=dict(firstDelay=dict(unit="TickCount", delta=15, call="myDelay(45)", interrupt="event or dialog"),
                                  replacement="Before stage 1 wait for song, event or 300 TickCount. After 7 wait for song.",
                                  subsequent=[2, 3, 4, 5, 6, 7],
                                  unit="MacTickCount", deadlineDelta=10, interrupt="event"),
                 playerFight=dict(unit="MacTickCount", firstDelta=0, subsequentDelta=6, comparison=">",
                                  selection="S(8) on each displayed iteration. Kind 0 uses caste 14, death uses the supplied type.",
                                  count={"0": 6, "10": 32, "otherBackground": 8, "otherFront": [32, 64]},
                                  interrupt="Kinds 1..9 can end at song completion"))
        row["records"][-1]["paletteRule"] = "hiresPrefixXor[masks[colour index]], mask 0 on neutral interval"


def map_pairs(d):
    """Reduce 25 four-plane patterns to colour indices, without storing bitmap bytes."""
    lines = d.source("src/platform/video/planar_minimap.asm")
    start = next(i for i, line in enumerate(lines) if line.startswith("_gfx_planar_pack2_patterns"))
    data = []
    for line in lines[start:]:
        if "db" not in line:
            break
        data.extend(int(x.strip().rstrip("h"), 16) for x in line.split("db")[1].split(","))
    if len(data) != 100 or set(data) - {0, 85, 170, 255}:
        raise ValueError("changed high-resolution map dither")
    return [[sum(((data[i+p] >> shift) & 1) << p for p in range(4)) for shift in (7, 6)]
            for i in range(0, len(data), 4)]


def extend(doc, d):
    items, tables = doc["items"], doc["tables"]
    spider(d, items, tables)
    yard(d, items, tables)
    terrain(d, items, tables)
    life(d, items, tables)
    for name in ("spider", "foot", "mower"):
        for r in items["map." + name]["records"]:
            r.update(anchor=name + "Cell", offset=[-3, -3] if name == "spider" else [0, 0])
    overview = items["map.cells"]
    overview["consumers"] += d.refs("DrawMapSpider", "DrawMapFoot", "DrawMapCursor")
    for line, width, pack in [(125, 128, 2), (245, 64, 2), (641, 128, 8), (863, 64, 8)]:
        overview["consumers"].append(dict(path="src/platform/video/planar_minimap.asm",
                                          line=line, function=f"gfx_planar_map{width}_pack{pack}"))
    overview["mapping"].update(nestInsetCells=32, spiderCell="SpidX,Y >> 4",
        cursor="Invert two-pixel viewport outline at scaled origin plus nest inset",
        highResolutionPairs=map_pairs(d), pairIndex="4x4 checkerboard (x+y)&1 inside each cell. Mini uses x&1 only.",
        layers=["generated colours", "map.spider", "map.foot", "map.mower", "cursor"],
        scentByIntensity={key: [v["base"] + (n >> v["shift"]) if n else v["zero"] for n in range(256)]
                          for key, v in overview["mapping"]["scentEncoding"].items()})
    text = items["text.rendering"]
    text["consumers"] += d.refs("font_ReadFont", "DrawCurBalloons", "AddMsgBalloon", "DrawBalloons", "MagnifyMenu",
                                 "BalloonIsVisible", "_font_FontHeight", "ConvertMonoMaskToColor", "DrawSpider")
    text["consumers"].extend(dict(path="src/platform/video/planar_raster.asm", function=fn, line=line)
                             for fn, line in (("gfx_planar_select_small_font", 3224), ("gfx_planar_select_big_font", 3240)))
    text.setdefault("unknowns", []).append("Fixed font glyphs depend on the video BIOS. The DAT files do not supply them.")
    for f in text["files"]:
        data = (d.ROOT / "assets" / f["name"]).read_bytes()
        f.update(sha256=sha256(data).hexdigest(), metrics=d.formats.font(data)["header"])
    text["mapping"].update(
        glyph="Use byte as index, substitute missing for ow=-1. Source starts at row 1, loc[ch] to loc[ch+1] exclusive. Height fRectHeight-1.",
        bios=dict(interrupt=16, ax=4400, slots={"0": dict(bh=2, size=[8, 14]), "1": dict(bh=3, size=[8, 8])}),
        bearing="kernMax < 0 uses zero and adds one to advance, otherwise kernMax + high byte of ow. Proportional (fontType & 8192 clear) uses low byte, otherwise widMax.",
        balloon=dict(font=2, queue=6, draw="first visible", anchor=[8, 8], offset=[4, -4], align="bottom left",
                     visibility="Same plane and in viewport, at least three tile rows below top.",
                     width="Round widest line plus 16 up to a multiple of 8",
                     height="Lines times (fRectHeight - 1), plus 14 for one line or 15 otherwise",
                     colour="Type 3, next mono plane is mask, invert first plane and repeat in all four colour planes.",
                     clock=dict(unit="TickCount on running redraw", comparison=">", fields=["base", "S jitter bound", "show if S(bound)==0"],
                                spider=[180, 64, 2], blackFight=[60, 32, 2], redFight=[60, 32, 2],
                                egg=[170, 32, 4], queen=[180, 32, 4], rest=[120, 64, 2]),
                     messages={k[4:-9].lower(): v for k, v in d.constants("STR_").items() if k.endswith("_BALLOONS")},
                     spider="SpidX,Y plus 8 times heading delta instead of cell centre"),
        magnify=dict(font=2, offsetCells=[1, -1], overflow="move left of cell or up to bottom screen edge",
                     labels=dict(database=d.S, kind=4, activityByMode=d.num("STR_ACTIVITY_NAMES"),
                                 loadByCaste=d.num("STR_CARRIED_LOAD_NAMES")), duration="button held"))
    items["yard.strategic_background"]["role"] = "Wide colour strategic and population views, stacked below message"
    items["colour.hardware"]["mapping"]["cycling"] = "No world call found to win_SetPalette. Colony differences use bank selection or prefix XOR."
    items["colour.hardware"]["mapping"]["dacRightShift"] = 2
    items["colour.hardware"]["consumers"].append(dict(path="src/platform/video/bios_bitmap.asm",
                                                       function="gfx_set_dac_palette", line=651))
    for k in ("tools.normal", "tools.experiment"):
        for r in items[k]["records"]:
            r.update(anchor="objectTopLeft", offset=[0, 0])
    live = items["spider.live"]
    live["mapping"]["line"] = dict(major="increasing", accumulator=65535, shift=16,
        rule="Add floor((minorDelta << 16)/majorDelta) after plotting. On carry advance minor. Exclude last x on shallow lines. Include both ends on steep lines. For equal deltas increase divisor and point count by one.")
    live["consumers"].append(dict(path="src/graphics/lines.asm", function="gfx_buffer_line_planar4", line=381))
    # Add metadata to existing references, including exclusions. No second index.
    cache = {}
    for name, item in [*items.items(), ("unassigned", dict(records=doc["unassigned"]))]:
        for record in item["records"]:
            k = record["database"], record["kind"], record["id"]
            if k[1] in (2, 7, 8, 15) or (k[0] == d.H and k[1] == 9 and k[2] != 0):
                if k not in cache:
                    cache[k] = geometry(d, record)
                record["raster"] = cache[k]
                if k[1] == 9:
                    record.update(anchor="cell", offset=[0, 0])
                if name.startswith("art.") and k[1] == 2 and "anchor" not in record:
                    record.update(anchor="objectTopLeft", offset=[0, 0])
    doc["artwork"] = dict(version=1, status="VERIFIED", scope="HCEGANT modes 0 and 8. Geometry and selectors, not reachability or screen captures.",
        units="Pixels right and down. Offset adds to anchor to give image top left. Cell means upper left. Size is width,height.",
        source="raster and metrics from decoded records. sha256 covers recalled payload or entire font file. Offsets and selectors computed from cited consumers and tables.",
        palette="colour.hardware", depth1="Logical bits, colour depends on draw attributes",
        mask="replace: one copies the source, zero preserves destination. Cursor AND then XOR. Compact Life applies prefix XOR after replacement.",
        detail=["terrain including objects and rain", "scent replaces terrain above threshold", "Life", "spider", "balloon"],
        consumers=d.refs("edit_render_viewport", "DrawSpider", "DrawBalloons", "DoCalcTile", "hanim_RenderAnimSet"),
        unknowns=["No fixed real-time duration for event, song, redraw or polling gates.",
                  "Detailed foot and mower rectangle helper has no established call here.",
                  "Unnamed slots and unassigned records have no established semantic use. See unassigned and item unknowns."])
    # Force review on changes inside cited functions, even when line numbers stand still.
    refs = [*doc["artwork"]["consumers"]]
    for name, item in items.items():
        if name.startswith(("spider.", "map.", "terrain.", "life.", "yard.", "colour.", "text.", "tools.")):
            refs.extend(item["consumers"])
    digest = sha256()
    for path, fn in sorted({(r["path"], r["function"]) for r in refs if r["path"].endswith(".c")}):
        lines = d.source(path)
        start = d.cite(fn)["line"] - 1
        digest.update(("\n".join(lines[start:lines.index("}", start)+1]) + "\n").encode())
    doc["artwork"]["consumerSha256"] = digest.hexdigest()
