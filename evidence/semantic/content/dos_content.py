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
        expected = b.words(*indices) if width == 2 else bytes(indices)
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
            setup = [byte("gfx_display_mode", 2), (ds + 0x19d0, b.words(0)),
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
        loader.run(b.Case("stage EMS", writes=writes + [byte("gfx_display_mode", mode)],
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
                equal(label, (vm.read(address("edit_current_terrain_tile"), 1)[0],
                              vm.word(address("edit_current_life_tile"))), (tile, raw))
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
            setup = [word("edit_tile_renderer_kind", kind), byte("gfx_display_mode", mode),
                     (address("edit_terrain_tiles_handle"), b.words(8, 0x8100)),
                     byte("edit_current_terrain_tile", 0), (ds + 0x19d0, b.words(int(ems))),
                     (address("ems_page_frame_pointer"), b.words(0, 0x8400)),
                     (address("edit_life_tiles_handle"), b.words(0, 0x8100)),
                     (address("edit_life_alt_tiles_handle"), b.words(4, 0x8100)),
                     (0x81000, b.words(0, 0x8200, 0, 0x8300, 0, 0x8500))]
            for raw, (family, n) in normalized.items():
                m = items["life." + family]["mapping"]
                seen.clear()
                label = f"{entry} {raw=} {driver}"
                vm.run(b.Case(label, args=[] if "compose" in entry else [0, 0], callbacks=callbacks,
                              writes=setup + [word("edit_current_life_tile", raw),
                                              byte("edit_current_terrain_tile", raw & 255)], return_kind="void"))
                equal(label, vm.word(address("edit_current_life_tile")), n)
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
            writes = [byte("gfx_display_mode", mode), word("MapMode", view),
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
    cards = check_cards(doc, b, machine("DisplayCard"))
    return dict(original=exe.sha256, table_entries=count, calls=calls, terrain=terrain, sprites=sprites, cards=cards)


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
    callbacks = {fn: b.Callback(5 if fn.startswith("Fill") else 0, lambda vm, args: None)
                 for fn in ops | {"InitPillar", "InitAntLions"}}
    for n in range(38):
        vm.run(b.Case(f"patch {n}", args=[n], writes=[(address("TERRAINset"), b.words(1))],
                      callbacks=callbacks, return_kind="void"))
        actual = [r["name"] + (f'({r["args"][4]})' if r["name"].startswith("Fill") else "")
                  for r in vm.trace if r["name"] in ops]
        equal(f"patch {n}", actual, house["byPatch"].get(str(n), house["byPatch"]["default"]))
        calls += 1
    data = doc["items"]["terrain.yard"]["mapping"]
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
                if prefix and name != "bird":
                    x, y = (offsets[i] + 100 for i in r["anchorIndices"]) if "anchorIndices" in r else (100, 100)
                    expected = ((x >> 1) + 5, (y >> 1) + 6) if width == 320 else (x, y)
                    equal(f'{entry} anchor {r["frame"]}', draws[0][:2], expected)
                calls += 1
    for entry in ("DrawMapFoot", "DrawMapSpider"):
        vm = machine(entry)
        callbacks = {"win_DrawBitMap": b.Callback(0, lambda vm, args: draws.append(args[0]), register_args=("bx",))}
        for width in (320, 640):
            setup = [word("gfx_screen_width_pixels", width), (address("map_generated_buffer_handle"), bytes(4))]
            for i in range(24 if entry == "DrawMapFoot" else 8):
                draws.clear()
                if entry == "DrawMapFoot":
                    state, heading = divmod(i, 4)
                    args, writes = [], [word("FootHere", 1), word("BoyHere", state), word("BoyDir", heading)]
                    expected = [items["map.foot"]["records"][heading]["id"]]
                    if state in (3, 4):
                        expected.append(items["map.mower"]["records"][heading & 1]["id"])
                else:
                    args, writes = [10, 10, i], []
                    expected = [items["map.spider"]["records"][i]["id"]]
                vm.run(b.Case(entry, args=args, writes=setup + writes, callbacks=callbacks, return_kind="void"))
                equal(entry, draws, expected)
                calls += 1
    return calls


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
