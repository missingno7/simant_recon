"""Run DOS selectors with resource, memory and video boundary probes."""
from functools import lru_cache
import math
from types import SimpleNamespace

import derive
from oracle.conditional import tools


def equal(label, actual, expected):
    if actual != expected:
        raise ValueError(f"{label}: DOS {actual} != catalogue {expected}")


def check(doc):
    b = tools()
    exe = b.exe.load()
    address = lru_cache(None)(b.symbol_address)
    ds = b.match.DGROUP_SEG * 16

    def machine(name):
        return b.Machine(SimpleNamespace(function=b.functions.get(name),
                          vectors={b.exe.MANAGER_SEG * 16 + v.offset: v for v in exe.vectors}))

    vm = machine("DoCalcTile")
    count = 0
    for name, row in doc["tables"].items():
        at = ds + row["dgroup"] if "dgroup" in row else address(name)
        indices = row["indices"]
        equal(name + " extent", len(indices), math.prod(row["shape"]))
        width = row["width"]
        if width == 1 and any(not -128 <= i <= 255 for i in indices):
            raise ValueError(f"{name} outside byte range")
        expected = b.words(*indices) if width == 2 else bytes(i + 256 if i < 0 else i for i in indices)
        equal(name, vm.read(at, len(expected)), expected)
        count += len(indices)

    def word(name, value):
        return address(name), b.words(value)

    def byte(name, value):
        return address(name), bytes([value])

    items = doc["items"]
    ground = items["terrain.yard"]["mapping"]
    for terrain in ("yard", "house"):
        item = items["terrain." + terrain]
        equal(terrain, 10 - item["mapping"]["TERRAINset"], item["records"][0]["id"])
    # Observe the actual kind/object pair at the resource boundary. Use the
    # non-uploading branch for terrain to avoid a video device in this test.
    calls = 0
    for entry in ("OverlayTileSet", "edit_prepare_life_tiles"):
        loader = machine(entry)
        for which in (0, 1):
            requests = []

            def load(vm, args):
                requests.append(tuple(args))
                return (0, 0x8100)

            callbacks = {"res_load_firm_object": b.Callback(2, load),
                         "db_UnhookObject": b.Callback(2, lambda vm, args: None)}
            setup = [byte("displayType", 2), (ds + 0x19d0, b.words(0)),
                     (ds + 0x1a2e, b.words(-1))]
            for handle in ("edit_terrain_tiles_handle", "edit_life_tiles_handle", "edit_life_alt_tiles_handle"):
                setup.append((address(handle), b.words(0, 0)))
            if entry == "OverlayTileSet":
                item = items["terrain." + ("house" if which else "yard")]
                args = [0, item["mapping"]["CurGndTileID"]]
                expected = item["records"][0]["id"]
            else:
                item = items["life." + ("nest" if which else "surface")]
                args = [which]
                expected = item["mapping"]["compact"]
            loader.run(b.Case(entry, args=args, writes=setup, callbacks=callbacks, return_kind="void"))
            equal(entry, requests, [(expected, 9)])
            if entry == "OverlayTileSet":
                for symbol in ("TERRAINset", "Barrier"):
                    equal(symbol, loader.word(address(symbol)), item["mapping"][symbol])
            calls += 1
    # Verify both the loader's bank order and the page table actually chosen
    # at draw time. The EMS handle already exists, so no allocation or real
    # memory manager is needed. Observe calls before the page-frame copy.
    loader = machine("LoadTiles")
    writes = [(ds + 0x19d0, b.words(1)), (ds + 0x1a2e, b.words(0)),
              (address("ems_page_frame_pointer"), b.words(0, 0x8400))]
    callbacks = {name: b.Callback(n, lambda vm, args, value=value: value) for name, n, value in (
        ("res_load_with_alloc_type", 3, (0, 0x8100)), ("mem_Size", 2, (0x5000, 0)),
        ("mem_handle_above_ems_boundary", 2, 0), ("mem_Lock", 2, (0, 0x8200)),
        ("mem_Unlock", 2, None), ("ems_save_handle_map", 1, None), ("ems_restore_handle_map", 1, None),
        ("ems_map_multiple_pages", 4, None), ("_fmemcpy", 5, None), ("db_PurgeObject", 2, None))}
    for mode in (0, 8):
        loader.run(b.Case("stage EMS", writes=writes + [byte("displayType", mode)],
                          callbacks=callbacks, return_kind="void"))
        for fn, expected in (
            ("res_load_with_alloc_type", [[items["life." + family]["mapping"]["emsBase"] + i, 9, 1]
                                           for family in ("surface", "nest") for i in range(3)]),
            ("ems_map_multiple_pages", [[1, 4, offset, b.match.DGROUP_SEG]
                                        for offset in (0x19d2, 0x19e2) for _ in range(3)]),
            ("_fmemcpy", [[i * 0x5000, 0x8400, 0, 0x8200, 0x5000] for i in range(3)] * 2),
        ):
            equal(fn, [row["args"] for row in loader.trace if row["name"] == fn], expected)
        calls += 1
    loader = machine("edit_map_tile_ems_for_plane")
    for plane in range(4):
        loader.run(b.Case("map EMS", writes=writes + [word("MapPlane", plane)], callbacks=callbacks,
                          return_kind="void"))
        equal("EMS plane", loader.trace[-1]["args"], [1, 4, 0x19d2 if plane < 2 else 0x19e2, b.match.DGROUP_SEG])
        calls += 1
    normalized = {}
    for family in ("surface", "nest"):
        mapping = items["life." + family]["mapping"]
        for plane, suffix in zip(mapping["planes"], mapping["grids"], strict=True):
            def calc(terrain, life, raw, *, layer=-1, scent=0, extra=()):
                nonlocal calls
                writes = [(address("MapPnt"), b.words(0, 0)), word("MapPlane", plane),
                          byte("Map" + suffix, terrain), byte("Life" + suffix, life),
                          word("ELayerMode", layer), *extra]
                tile = terrain
                if plane >= 2:
                    tile = (tile + ground["nestBias"]) & 255
                elif layer >= 0:
                    writes.append(byte(ground["scentGrids"][layer], scent))
                    if scent > ground["threshold"]:
                        tile = (scent >> 4) + ground["bias"]
                label = f"DoCalcTile {plane=} {terrain=} {life=} {layer=} {scent=}"
                vm.run(b.Case(label, args=[0, 0], writes=writes, return_kind="void"))
                equal(label, (vm.read(address("grndTile"), 1)[0],
                              vm.word(address("lifeTile"))), (tile, raw))
                calls += 1

            for value in range(256):
                calc(value, 0, 0)
            for value in range(1, mapping["tail"]):
                raw = mapping["ordinaryBias"] + value
                calc(0, value, raw)
                normalized[raw] = family, value
            for slot in range(128):
                caste, low = slot & ~7, slot & 7
                for tail in (False, True):
                    if tail and caste != 0x60:
                        continue
                    offset = slot + (mapping["tailOffset"] if tail else 0)
                    raw = mapping["playerBias"] + offset
                    calc(0, mapping["tail" if tail else "head"], raw,
                         extra=[word("MeBase", 0), word("MeType", caste),
                                word("MeEgg", low if not caste else low ^ 7),
                                word("MeDir", low if caste else low ^ 7)])
                    normalized[raw] = family, mapping["playerBank"] + offset
            if plane == 1:
                for layer in range(5):
                    for value in range(256):
                        calc(77, 0, 0, layer=layer, scent=value)

    # Distinct dummy handles make a surface/nest reversal observable. Only the
    # incoming offsets, segment and mask at each video boundary are compared.
    for entry in ("edit_compose_life_tile", "edit_draw_life_and_ground_tile"):
        vm = machine(entry)
        for driver, mode, kind in (("hires", 0, 1), ("ems", 8, 1), ("320", 4, 1),
                                   ("tandy", 2, 2), ("mono", 3, 3)):
            ems = driver == "ems"
            seen = []
            operation = "compose" if "compose" in entry else "draw"
            name = (f"gfx_planar_{operation}_life_{driver}" if kind == 1
                    else f"gfx_{driver}_{operation}_life_tile")
            callbacks = {name: b.Callback((4 if ems else 5) + (0 if "compose" in entry else 2),
                                          lambda vm, args: seen.append(tuple(args)))}
            setup = [word("edit_tile_renderer_kind", kind), byte("displayType", mode),
                     (address("edit_terrain_tiles_handle"), b.words(8, 0x8100)),
                     byte("grndTile", 0), (ds + 0x19d0, b.words(int(ems))),
                     (address("ems_page_frame_pointer"), b.words(0, 0x8400)),
                     (address("edit_life_tiles_handle"), b.words(0, 0x8100)),
                     (address("edit_life_alt_tiles_handle"), b.words(4, 0x8100)),
                     (0x81000, b.words(0, 0x8200, 0, 0x8300, 0, 0x8500))]
            for raw, (family, n) in normalized.items():
                m = items["life." + family]["mapping"]
                seen.clear()
                label = f"{entry} {raw=} {driver}"
                vm.run(b.Case(label, args=[] if "compose" in entry else [0, 0], callbacks=callbacks,
                              writes=setup + [word("lifeTile", raw),
                                              byte("grndTile", raw & 255)], return_kind="void"))
                equal(label, vm.word(address("lifeTile")), n)
                tile = raw & 255
                seg = 0x8300 if family == "surface" else 0x8200
                planar = ((((tile & 63) - 128) << 7) & 65535, tile >> 6)
                if ems:
                    ptr = planar + (n * m["emsStride"], 0x8400)
                elif kind == 3:
                    ptr = (tile * m["monoStride"], 0x8500, n * m["monoStride"], seg, 12288 - ((n >> 7) << 12))
                else:
                    lo, hi = m["neutral"]
                    stride = m["compactStride" if kind == 1 else "tandyStride"]
                    ptr = (planar if kind == 1 else (tile * stride, 0x8500)) + (
                        (n & 127) * stride, seg, 0 if lo <= n <= hi else m["masks"][n >> 7])
                equal(label, [row[-len(ptr):] for row in seen], [ptr])
                calls += 1
    # Regenerate complete, uncached images. The DOS grids are x-major while
    # the generated image is row-major. Use every defined background input
    # and every possible foreground byte in each run.
    map_data = items["map.cells"]["mapping"]
    callbacks = {"mem_Lock": b.Callback(2, lambda vm, args: (0, 0x8100)),
                 "mem_Unlock": b.Callback(2, lambda vm, args: None)}
    for mode, parity, prefix in ((0, "even", ""), (3, "odd", "bw_")):
        for suffix, tab, selector in (("A", "CTab", "SURFACE"), ("A", "HTab", "SURFACE"),
                                      ("B", "CTabR", "BLACK_NEST"), ("R", "CTabR", "RED_NEST"),
                                      (None, None, "ALARM_SCENT")):
            view = map_data["modes"]["MAP_MODE_" + selector]
            writes = [byte("displayType", mode), word("MapMode", view),
                      (ds + 0x2992, b.words(view, 0))]
            args = []
            if suffix:
                nest = suffix != "A"
                name = "map_generate_" + ("nest" if nest else "surface") + "_colours"
                width = 64 if nest else 128
                bg = doc["tables"][prefix + tab]["indices"]
                fg = doc["tables"][prefix + "LTab"]["indices"]
                colours = map_data["nestColoursBlackRedPlayer"][parity]
                terrain = bytes(i % (len(bg) * (4 if nest else 1)) for i in range(width * 64))
                life = bytes(256) + bytes(range(256)) + bytes(width * 64 - 512)
                writes.extend([word("TERRAINset", int(tab == "HTab")), (address("Map" + suffix), terrain),
                               (address("Life" + suffix), life)])

                def colour(x, y):
                    i = x * 64 + y
                    value = life[i]
                    if not value:
                        return bg[terrain[i] >> (2 if nest else 0)]
                    if nest:
                        return colours[2 if value >= 254 else value >> 7]
                    return fg[value >> 3]
            else:
                name, width = "map_expand_scent_colours", 128
                samples = bytes(range(256)) * 8
                args = [0, 0x8300]
                writes.append((0x83000, samples))
                formula = map_data["scentEncoding"][parity]

                def colour(x, y):
                    value = samples[(x // 2) * 32 + y // 2]
                    return (value >> formula["shift"]) + formula["base"] if value else formula["zero"]

            vm = machine(name)
            label = f"{name} {parity} {suffix} {tab}"
            vm.run(b.Case(label, args=args, writes=writes, callbacks=callbacks, return_kind="void"))
            for i, actual in enumerate(vm.read(0x81000, width * 64)):
                equal(f"{label} cell {i}", actual, colour(i % width, i // width))
            calls += 1
    terrain = check_terrain(doc, b, machine, address)
    sprites = check_sprites(doc, b, machine, word, address, ds)
    phases = check_phases(items, b, machine, address, word, byte)
    cards = check_cards(doc, b, machine("DisplayCard"))
    return dict(original=exe.sha256, table_entries=count, calls=calls, terrain=terrain, sprites=sprites,
                phases=phases, cards=cards)


def check_phases(items, b, machine, address, word, byte):
    """Test animation clocks at the simulation boundary, independent of redraws."""
    calls = 0
    brood = items["life.nest"]["mapping"]["brood"]
    for colony in "BR":
        vm = machine("SimEgg" + colony)
        age = 3 + (128 if colony == "R" else 0)
        for pop in (1, 2, 3):
            mask = brood["fastMask" if pop == 1 or (pop == 2 and colony == "B") else "mask"]
            for cycle in (31, 32, 63, 64, 127, 128):
                writes = [word(colony+"popT", pop), word("Tindex", 0), word("Cycle", cycle),
                          byte(colony+"listT", age), word("SillySoundsOptionStorage", 0)]
                vm.run(b.Case("age", writes=writes, args=[0, 0], return_kind="void"))
                equal("brood phase", vm.read(address("Life"+colony), 1)[0], age + (cycle & mask == 0))
                calls += 1
    vm = machine("SimDog")
    callbacks = {"SRand1": b.Callback(1, lambda vm, args: 1)}
    for heading, seq in enumerate(items["yard.dog"]["mapping"]["byDirection"]):
        for cycle in range(4):
            writes = [word("DogDir", heading), word("YardCycle", cycle), word("DogTurnCnt", 3),
                      word("DogX", 270), word("DogY", 130)]
            vm.run(b.Case("dog", writes=writes, callbacks=callbacks, return_kind="void"))
            equal("dog phase", vm.word(address("DogFrame")), seq[cycle % len(seq)])
            calls += 1
    vm = machine("SimBird")
    bird = items["yard.bird"]["mapping"]
    for state in (1, 2):
        frame = bird["enter"]
        for expected in bird["repeat"]:
            writes = [word("BirdOn", state), word("BirdFrame", frame), word("BirdGoalX", 300),
                      word("BirdX", 50), word("BirdY", 90)]
            vm.run(b.Case("bird", writes=writes, return_kind="void"))
            equal("bird phase", vm.word(address("BirdFrame")), expected)
            frame = expected
            calls += 1
    vm = machine("SimCat")
    cat = items["yard.cat"]["mapping"]
    for direction, walk in cat["walking"].items():
        for state, seq in ((1, walk), (2, cat["state2"]), (3, dict(enter=20, repeat=cat["state3"][1:]))):
            frames = [seq["enter"]] + seq["repeat"] * (1 if state == 3 else 2)
            for i, current in enumerate(frames[:-1]):
                writes = [word("CatOn", state), word("CatDir", int(direction)), word("CatFrame", current),
                          word("CatCycle", i), word("CatX", 300), word("MapMode", 1)]
                vm.run(b.Case("cat", writes=writes, return_kind="void",
                              callbacks={"SRand16": b.Callback(0, lambda vm, args: 1)}))
                equal("cat phase", vm.word(address("CatFrame")), frames[i+1])
                calls += 1
    return calls


def check_terrain(doc, b, machine, address):
    """Cover every floor square, house selector and dry/wet border combination."""
    house = doc["items"]["terrain.house.objects"]["mapping"]
    vm = machine("FloorTiles")
    vm.run(b.Case("floor", return_kind="void"))
    for i, tile in enumerate(vm.read(address("MapA"), 8192)):
        x, y = divmod(i, 64)
        pair = ("plain", "horizontal", "vertical", "intersection")[2 * (x % 16 == 0) + (y % 16 == 0)]
        equal(f"floor {x},{y}", tile, house[pair][((x >> 4) + (y >> 4)) & 1])
    calls = 1
    vm = machine("MakeHousePatch")
    ops = {op.split("(")[0] for steps in house["byPatch"].values() for op in steps}
    callbacks = {fn: b.Callback(5 if fn.startswith("Fill") else 2 if fn in ("MakePenny", "MakeClip") else 0,
                                lambda vm, args: None)
                 for fn in ops | {"InitPillar", "InitAntLions"}}
    for n in range(38):
        vm.run(b.Case(f"patch {n}", args=[n], writes=[(address("TERRAINset"), b.words(1))],
                      callbacks=callbacks, return_kind="void"))
        actual = [r["name"] + (f'({r["args"][4]})' if r["name"].startswith("Fill") else "")
                  for r in vm.trace if r["name"] in ops]
        equal(f"patch {n}", actual, house["byPatch"].get(str(n), house["byPatch"]["default"]))
        arguments = house["argumentsByPatch"]
        equal(f"patch {n} coordinates", [r["args"] for r in vm.trace if r["name"] in ops],
              arguments.get(str(n), arguments["default"]))
        calls += 1
    data = doc["items"]["terrain.yard"]["mapping"]
    vm = machine("CanBeHouseHole")
    for value in range(256):
        result = vm.run(b.Case("hole", args=[value]))
        equal("house hole", result["return"], house["holeTiles"].get(str(value), 0))
        calls += 1
    vm = machine("ConnectWall")
    centre = address("MapA") + 10 * 64 + 10
    for mask, tile in enumerate(doc["items"]["terrain.yard.objects"]["mapping"]["wallByMask"]):
        writes = [(centre, bytes([96]))]
        for bit, offset in enumerate((-1, 64, 1, -64)):
            writes.append((centre+offset, bytes([103 if mask & (1 << bit) else 95])))
        vm.run(b.Case("wall", args=[10, 10], writes=writes, return_kind="void"))
        equal("wall mask", vm.read(centre, 1)[0], tile)
        calls += 1
    ids = data["nestRoles"]
    for colony in ("B", "R"):
        vm = machine("SmoothEdges" + colony)
        centre = address("Map" + colony) + 10 * 64 + 10
        for value in range(256):
            for mask in (range(16) if value in (32, 79) else [5]):
                writes = [(centre, bytes([value]))]
                for bit, offset in zip("NESW", (-1, 64, 1, -64)):
                    writes.append((centre + offset, bytes([32 if mask & ids["WORLD_SOLID_" + bit] else 0])))
                label = f"{colony} nest {value=} {mask=}"
                vm.run(b.Case(label, args=[10, 10], writes=writes, return_kind="void",
                              callbacks={"SRand8": b.Callback(0, lambda vm, args: 6)}))
                target = value
                low, high = data["dryDirt"]
                wet = value >= data["wetDirtMin"]
                if low <= value <= high or wet:
                    target = (ids["WORLD_SMOOTH_DIRT_BASE"] + mask + wet * ids["WORLD_SMOOTH_WET_OFFSET"]
                              if mask else ids["WORLD_NEST_WATER_OPEN"] if wet else 6)
                equal(label, vm.read(centre, 1)[0], target)
                calls += 1
    return calls


def check_sprites(doc, b, machine, word, address, ds):
    """Check record ids and cross-table animation anchors at both display scales."""
    items = doc["items"]
    placement = items["yard.placement"]["mapping"]
    offsets = [i for name in placement["order"] for i in derive.table(name, "ui/yard_window")["indices"]]
    vm = machine("DrawSimKid")
    equal("yard contiguous view", vm.read(ds + placement["dgroup"], len(offsets)), bytes(x & 255 for x in offsets))
    draws = []
    calls = 0

    def add(vm, args):
        draws.append(tuple(args[2:5]))
        return 0

    callbacks = {"hanim_AddAnimObject": b.Callback(6, add)}
    for name, entry, prefix in (("human", "DrawSimKid", "Boy"), ("dog", "DrawDog", "Dog"),
                                ("cat", "DrawSimCat", "Cat"), ("bird", "DrawSimBird", "Bird"),
                                ("mower", "DrawMower", None), ("for_sale", "DrawForSale", None)):
        vm = machine(entry)
        for width in (320, 640):
            setup = [word("gfx_screen_width_pixels", width), word("GamePaused", 1), word("BoyMessOn", 0),
                     word("ForSaleState", 0), (address("map_viewport_rect"), bytes(8))]
            if prefix:
                setup.extend((word(prefix + "X", 100), word(prefix + "Y", 100)))
                cases = [([word(prefix + "Frame", r["frame"])], r) for r in items["yard." + name]["records"]]
            elif name == "mower":
                setup.extend((word("BoyX", 0), word("BoyY", 0)))
                mower = items["yard.mower"]
                active = mower["mapping"]["activeBoyHere"]
                cases = []
                for state in range(6):
                    for frame in range(100, 112):
                        slot = next((int(i) for i, (low, high) in mower["mapping"]["byBoyFrame"].items()
                                     if low <= frame <= high), None) if state in active else 0
                        cases.append(([word("BoyHere", state), word("BoyFrame", frame)],
                                      mower["records"][slot] if slot is not None else None))
            else:
                cases = [([], items["yard.for_sale"]["records"][0])]
            for writes, r in cases:
                draws.clear()
                vm.run(b.Case(entry, writes=setup + writes, callbacks=callbacks, return_kind="void"))
                equal(entry + " picture", [draw[2] for draw in draws], [r["id"]] if r else [])
                if r:
                    x, y = r["offset"]
                    if prefix:
                        x, y = x + 100, y + 100
                    expected = ((x >> 1) + 5, (y >> 1) + 6) if width == 320 else (x, y)
                    if name == "for_sale" and width == 320:
                        expected = (90, 99)
                    equal(f'{entry} anchor {r["frame"]}', draws[0][:2], tuple(v & 65535 for v in expected))
                calls += 1
    for entry in ("DrawMapFoot", "DrawMapSpider"):
        vm = machine(entry)
        callbacks = {"win_DrawBitMap": b.Callback(0, lambda vm, args: draws.append(args),
                                                   register_args=("ax", "dx", "bx"))}
        for width in (320, 640):
            setup = [word("gfx_screen_width_pixels", width), (address("lastMapMapBuf"), bytes(4)),
                     (address("map_viewport_rect"), b.words(10, 20, 300, 180)),
                     word("FootX", 9), word("FootY", 11), word("MowX", 4), word("MowY", 7)]

            def at(name, frame, x, y):
                record = items["map." + name]["records"][frame]
                dx, dy = record["offset"]
                scale = 2 if width == 320 else 4
                return [10 + x*scale + dx, 20 + y*scale + dy, record["id"]]

            for i in range(24 if entry == "DrawMapFoot" else 8):
                draws.clear()
                if entry == "DrawMapFoot":
                    state, heading = divmod(i, 4)
                    args, writes = [], [word("FootHere", 1), word("BoyHere", state), word("BoyDir", heading)]
                    expected = [at("foot", heading, 9, 11)]
                    if state in (3, 4):
                        expected.append(at("mower", heading & 1, 4, 7))
                else:
                    args, writes = [13, 14, i], []
                    expected = [at("spider", i, 13, 14)]
                vm.run(b.Case(entry, args=args, writes=setup + writes, callbacks=callbacks, return_kind="void"))
                equal(entry, draws, expected)
                calls += 1
    # A nonzero viewport and alternating extrema separate x and y. Check
    # both the number of admitted drops and which RNG range each uses.
    draws.clear()
    rain = items["yard.rain"]
    m = rain["mapping"]
    bounds = []

    def roll(vm, args):
        bounds.append(args[0])
        return args[0]-1 if (len(bounds)-1) % 4 in (1, 2) else 0

    setup = [word("gfx_screen_width_pixels", 640), (address("map_viewport_rect"), b.words(10, 20, 600, 300))]
    callbacks = {"hanim_AddAnimObject": b.Callback(6, lambda vm, args: draws.append(args[2:])),
                 "SRand1": b.Callback(1, roll)}
    vm = machine("DrawRain")
    vm.run(b.Case("rain", writes=setup + [(address("yard_rain_anim_indices"), b.words(*([-1]*15)))],
                  callbacks=callbacks, return_kind="void"))
    equal("rain rolls", bounds, [m[k][1]-m[k][0]+1 for k in ("x", "y")] * m["count"])
    equal("rain placement", draws, [[10+m["x"][i%2], 20+m["y"][1-i%2], rain["records"][0]["id"], m["priority"]]
                                    for i in range(m["count"])])
    draws.clear()
    bounds.clear()
    vm = machine("DrawSwarm")
    writes = [word("MapMode", 0), (address("CurYardPnt"), b.words(5, 6))]
    expected = []
    for colour, suffix, stock in (("black", "B", 2), ("red", "R", 3)):
        swarm = items[f"yard.{colour}_swarm"]
        m = swarm["mapping"]
        writes.extend([word("SwarmCnt"+suffix, 4), word("QueenStorage"+suffix, stock),
                       (address(f"yard_{colour}_swarm_anim_indices"), b.words(*([-1]*17))),
                       (address("SwarmX"+suffix), bytes(16)), (address("SwarmY"+suffix), bytes(16))])
        x, y = [m["patchOrigin"][a] + 5*m["stepX"][a] + 6*m["stepY"][a] for a in range(2)]
        for i in range(stock):
            delta = 1 if len(expected) % 2 else -1
            expected.append([10+x+delta, 20+y-delta, swarm["records"][0]["id"], 65535])
    vm.run(b.Case("swarm", writes=setup + writes, callbacks=callbacks, return_kind="void"))
    equal("swarm rolls", bounds, [3, 3]*len(expected))
    equal("swarm placement", draws, expected)
    return calls + 2


def check_cards(doc, b, vm):
    """Use real card payloads. Stop at draw calls, before layout or clipping."""
    count = 0
    for name, item in doc["items"].items():
        if "chunks" not in item:
            continue
        card = item["records"][0]["id"]
        requests, pictures, frames = [], [], []

        def load(vm, args):
            ident, kind, alloc = args
            requests.append((kind, ident))
            record = derive.records().get((derive.S, kind, ident))
            if not record:
                return 0, 0
            # One fresh 4K scratch page per lockable object. The mock handle
            # carries its size in the offset and its data page in the segment.
            seg = 0x8000 + 0x100 * len(requests)
            if seg >= 0x9000 or len(record.payload) > 4096:
                raise ValueError(f"{name} exceeds scratch area")
            vm.write(seg * 16, record.payload)
            return len(record.payload), seg

        def styled(vm, args):
            ident = requests[-1][1]
            frames.append(ident)
            data, _, _ = derive.card_text(ident)
            # Do not publish any text or images, even in a failure message.
            equal(f"{name} compacted TEXT {ident}", vm.read(args[1]*16 + args[0], len(data)) == data, True)
            if args[2] or args[3]:
                style = args[3]*16 + args[2]
                runs = doc["items"][f"info.styled_text.{ident}"]["runs"]
                equal(name + " style count", vm.word(style), len(runs))
                for i, run in enumerate(runs):
                    at = style + 2 + i * 20
                    equal(name + " start", int.from_bytes(vm.read(at, 4), "little"), run["start"])
                    equal(name + " font", 5 if vm.word(at + 10) == 256 else 2, run["font"])

        callbacks = {n: b.Callback(0, lambda vm, args: None) for n in (
            "WinPrintf", "mem_Unlock", "db_PurgeObject", "win_DrawTitle", "win_SetObjFormatStr",
            "clip_SetWin", "clip_SubInclude", "win_SetColorFromObjNum", "debug_message_noop", "font_SetFont")}
        callbacks.update({
            "res_load_with_alloc_type": b.Callback(3, load),
            "mem_Lock": b.Callback(2, lambda vm, args: (0, args[1])),
            "mem_Size": b.Callback(2, lambda vm, args: (args[0], 0)),
            "win_GetObjRect": b.Callback(2, lambda vm, args: vm.write(args[1]*16 + args[0], bytes(8)), pop=4),
            "win_PrintStyleTextInRect": b.Callback(4, styled),
            "win_DrawBitMap": b.Callback(0, lambda vm, args: pictures.append(args[0]), register_args=("bx",))})
        vm.run(b.Case(name, args=[card], callbacks=callbacks, return_kind="void"))
        text_ids = [i for c in item["chunks"] for i in c.get("frames", [])]
        expected = [(17, card), (19, card)] + [(kind, i) for i in text_ids for kind in (10, 21)]
        equal(name + " requests", requests, expected)
        equal(name + " frames", frames, text_ids)
        equal(name + " pictures", pictures, [c["picture"] for c in item["chunks"] if c.get("requested")])
        count += 1
    return count


if __name__ == "__main__":
    print(check(derive.build()))
