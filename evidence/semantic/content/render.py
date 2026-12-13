"""Indexed pixel checks against original SIMANT.EXE in the repository's 16-bit VM.

python evidence/semantic/content/render.py [--suite PATH] [--previews]
The suite provides state, not screenshots. Reference pixels come from DOS
off-screen compositors. No desktop, port build or image library required.
"""
import argparse
from collections import Counter
from functools import cache
import json
from types import SimpleNamespace

import derive as d
from oracle.conditional import tools


@cache
def decode(stem, kind, ident):
    return d.formats.payload(d.records()[stem, kind, ident])


def asset(r):
    return decode(r["database"], r["kind"], r["id"])


def cell(items, terrain, plane, value, life, player, compact, scent=0):
    """High resolution indexed output, using catalogue rules and decoded samples only."""
    row = items["terrain." + terrain]
    ground = row["mapping"]
    family = "nest" if plane >= 2 else "surface"
    m = items["life." + family]["mapping"]
    index = ((value + ground["nestBias"]) & 255 if family == "nest"
             else ground["scentByIntensity"][scent] or value)
    bg = asset(row["records"][0])["tiles"][index]["pixels"]
    if life == m["empty"]:
        return bytes(bg)
    if life in (m["head"], m["tail"]):
        caste, heading, age = player
        slot = caste * 8 + (heading + m["tailOffset"] if life == m["tail"] else heading if caste else age)
        colour = "player"
    else:
        slot = life & ~m["redBit"]
        colour = "red" if life & m["redBit"] else "black"
    bank = m["bankByColour"][colour]
    fg = decode(d.H, 9, m["compact"] if compact else bank)["tiles"][slot]
    pixels = bytearray(b if replace else a for a, b, replace in zip(bg, fg["pixels"], fg["replace"], strict=True))
    if compact:
        group = bank - m["emsBase"]
        low, high = m["neutral"]
        mask = 0 if low <= group * 128 + slot <= high else m["masks"][group]
        for i, bit in enumerate(fg["prefix"]):
            if bit:
                pixels[i] ^= m["hiresPrefixXor"][str(mask)]
    return bytes(pixels)


def unpack(data, width, height):
    return bytes(d.formats.picture(b"\0\0\4" + bytes(5) + width.to_bytes(2, "little")
                                   + height.to_bytes(2, "little") + data)["pixels"])


def stroke(pixels, width, x, y, u, v, colour):
    # Planar line convention, lines.asm gfx_buffer_line_planar4. The greater
    # axis increases. The last x is excluded except on exact diagonals.
    steep = abs(v-y) > abs(u-x)
    if steep:
        x, y, u, v = y, x, v, u
    if u < x:
        x, y, u, v = u, v, x, y
    length, rise = u-x, abs(v-y)
    diagonal = length == rise
    step = (rise << 16) // (length + diagonal)
    for i in range(length + (steep or diagonal)):
        a = x + i
        b = y + ((65535 + step*i) >> 16) * (1 if v >= y else -1)
        pixels[a*width+b if steep else b*width+a] = colour


def sprite(r, width, background, origin, pose=None):
    pic = asset(r)
    w, h = r["raster"]["size"]
    pixels = bytearray(background)
    x, y = [a + b for a, b in zip(origin, r["offset"])]
    for i, value in enumerate(pic["pixels"]):
        if value is not None:
            pixels[(y + i//w)*width + x + i%w] = value
    if pose:
        m, phase, palp, controlled = pose
        for path, frame, colour in ((m["legPaths"], phase, m["legColour"]),
                                    (m["palpPaths"], palp, m["palpColours"]["controlled" if controlled else "normal"])):
            _, count, limbs, _, _ = path["shape"]
            start = (r["frame"] * count + frame) * limbs * 6
            for i in range(start, start + limbs*6, 6):
                a, b, c, e, f, g = (path["offsets"][i+j] + origin[j % 2] for j in range(6))
                stroke(pixels, width, a, b, c, e, colour)
                stroke(pixels, width, c, e, f, g, colour)
    return bytes(pixels)


class Original:
    """Supply raw resource memory and hardware boundaries, never catalogue pixels."""
    def __init__(self):
        b = self.b = tools()
        exe = b.exe.load()
        self.vectors = {b.exe.MANAGER_SEG * 16 + v.offset: v for v in exe.vectors}
        self.address = cache(b.symbol_address)
        self.entry = cache(b.functions.get)
        self.sha = exe.sha256

    @cache
    def machine(self, fn):
        return self.b.Machine(SimpleNamespace(function=self.entry(fn), vectors=self.vectors))

    def words(self, **kw):
        return [(self.address(n), self.b.words(v)) for n, v in kw.items()]

    @cache
    def tile(self, terrain, plane, value, life, player, compact, scent):
        b, addr = self.b, self.address
        vm = self.machine("gfx_planar_read_tile_plane")
        suffix = "AABR"[plane]
        caste, heading, egg = player
        writes = self.words(MapPlane=plane, ELayerMode=0, MeType=caste*8, MeEgg=egg, MeDir=heading,
                            MeBase=0, edit_tile_renderer_kind=1, gfx_video_segment=0x9000)
        writes += [(addr("MapPnt"), bytes(4)), (addr("Map" + suffix), bytes([value])),
                   (addr("Life" + suffix), bytes([life])), (addr("PherMapA"), bytes([scent])),
                   (addr("displayType"), bytes([8])), (b.match.DGROUP_SEG*16 + 0x19d0, b.words(not compact))]
        vm.run(b.Case("DoCalcTile", args=[0, 0], writes=writes, return_kind="void"),
               original_entry=self.entry("DoCalcTile"))
        # Emulate only the selected VGA read plane at the address expected
        # after terrain upload. Supply real EMS pages or the two locked banks.
        tile = vm.read(addr("grndTile"), 1)[0]
        raw = d.records()[d.H, 9, 10 if terrain == "yard" else 9].payload
        vm.write(0x9c000 + (tile & 63)*128, raw[tile*128:tile*128+128])
        if vm.word(addr("lifeTile")):
            if compact:
                vm.write(0x7f000, b.words(0, 0x8000, 0, 0x8600))
                vm.write(addr("edit_life_tiles_handle"), b.words(0, 0x7f00))
                vm.write(addr("edit_life_alt_tiles_handle"), b.words(4, 0x7f00))
            else:
                vm.write(addr("ems_page_frame_pointer"), b.words(0, 0x8000))
            fn = "edit_compose_life_tile"
        else:
            fn = "edit_copy_ground_tile"
        vm.run(b.Case(fn, return_kind="void"), preserve=True, original_entry=self.entry(fn))
        if ("out", 0x3cf, 1, tile >> 6) not in vm.io:
            raise ValueError("wrong VGA read plane")
        return unpack(vm.read(addr("gfx_row_scratch"), 128), 16, 16)

    def stage(self, nest, compact):
        # Immutable fixture input outside the loaded executable and overlays.
        first = 18 if nest else 15
        ids = [13, 14] if compact else range(first, first+3)
        data = b"".join(d.records()[d.H, 9, n].payload for n in ids)
        self.machine("gfx_planar_read_tile_plane").cpu.mem_write(0x80000, data)

    def pointer(self, name):
        fn = self.entry(name)
        return self.b.words(fn["off"], fn["seg"])

    def spider(self, dying, direction, phase, palp, controlled):
        """DrawSpider with real tile staging, body lookup, lines and buffer blitters."""
        b, addr = self.b, self.address
        vm = self.machine("gfx_planar_scratch_to_buffer")
        writes = self.words(SpidX=48, SpidY=48, tileWidth=16, tileHeight=16, MapPlane=1,
                            SMode=5 if dying else 2, SpidDir=direction, Scycle=phase, MeMode=int(controlled),
                            SillySoundsOptionStorage=0, ELayerMode=-1, edit_tile_renderer_kind=1,
                            gfx_video_segment=0x9000, spider_redraw_tile_left=0, spider_redraw_tile_top=0)
        writes += [(addr("MapPnt"), bytes(4)), (addr("displayType"), bytes([8])),
                   (addr("spider_composite_bitmap"), b.words(112, 112)),
                   (addr("edit_life_tiles_handle"), bytes(4)),
                   (addr("edit_life_alt_tiles_handle"), b.words(0, 0x7f00)),
                   (0x7f000, b.words(0, 0x8000)), (b.match.DGROUP_SEG*16 + 0x19d0, b.words(0)),
                   (addr("gfx_scratch_to_buffer_hook"), self.pointer("gfx_planar_scratch_to_buffer")),
                   (addr("gfx_set_attributes_hook"), self.pointer("gfx_planar_gsetattrib")),
                   (addr("gfx_mask_to_buffer_hook"), self.pointer("gfx_planar_mask_to_buffer"))]
        for x in range(7):
            writes.extend([(addr("MapA")+64*x, bytes(range(7*x, 7*x+7))),
                           (addr("LifeA")+64*x, bytes([0, 0, 0, 18, 0, 0, 0]))])
        vm.cpu.mem_write(0x9c000, d.records()[d.H, 9, 10].payload[:8192])
        vm.cpu.mem_write(0x80000, d.records()[d.H, 9, 14].payload)

        def load(vm, args):
            ident, kind, alloc = args
            vm.write(0x88000, d.records()[d.H, kind, ident].payload)
            return 0, 0x8800

        callbacks = {"SRand1": b.Callback(1, lambda vm, args: palp),
                     "res_load_with_alloc_type": b.Callback(3, load),
                     "mem_Lock": b.Callback(2, lambda vm, args: (0, args[1])),
                     "mem_Unlock": b.Callback(2, lambda vm, args: None),
                     "mem_mark_discardable_1c82": b.Callback(2, lambda vm, args: None)}
        vm.run(b.Case("DrawSpider", writes=writes, callbacks=callbacks, return_kind="void"),
               original_entry=self.entry("DrawSpider"))
        return unpack(vm.read(addr("spider_composite_bitmap")+4, 112*56), 112, 112)

    def yard(self, mode, state):
        """One first exposure. DOS sorts and composes. Host models handles,
        background capture and clip exclusion at the final screen boundary.
        """
        b, addr = self.b, self.address
        vm = self.machine("Draw_SimYard")
        vm._load_overlay("S00")
        writes = self.words(gfx_screen_width_pixels=640, GamePaused=1, MapMode=0, BoyMessOn=0,
                            ForSaleState=0, RainOn=0, SwarmCntB=0, SwarmCntR=0, **state)
        writes += [(addr("map_viewport_rect"), b.words(1, 0, 514, 256)), (addr("displayType"), bytes([8])),
                   (addr("mapMessage"), bytes(4)), (addr("yardAnimHandle"), bytes(4)),
                   (addr("gfx_buffer_intersection_hook"), self.pointer("gfx_planar_buffer_intersection")),
                   (addr("gfx_mask_to_buffer_hook"), self.pointer("gfx_planar_mask_to_buffer"))]
        # The crop is byte aligned in the left background. The viewport
        # begins one pixel to the right of that bitmap.
        bg = decode(d.H, 2, 7000+mode)
        stride = (bg["width"]+7)//8
        def region(x, y, w, h):
            if x % 8 or w % 8:
                raise ValueError("non-aligned capture")
            return b"".join(bg["raster"][i*stride+x//8:i*stride+(x+w)//8] for i in range(y*4, (y+h)*4))
        dst = bytearray(unpack(region(128, 64, 96, 80), 96, 80))
        used = set()
        def capture(vm, args):
            left, top, right, bottom = [vm.word(args[1]*16+args[0]+2*i) for i in range(4)]
            w, h = right-left, bottom-top
            vm.write(args[3]*16+args[2], b.words(w, h) + region(left, top, w, h))
        def put(vm, args):
            x, y, off, seg = args
            at = 16*seg + off
            w, h = vm.word(at), vm.word(at+2)
            pic = unpack(vm.read(at+4, w*h//2), w, h)
            for i, pixel in enumerate(pic):
                u, v = x-128+i%w, y-64+i//w
                if not (0 <= u < 96 and 0 <= v < 80):
                    raise ValueError("object outside reference crop")
                if (u, v) not in used:
                    dst[v*96+u] = pixel
                    used.add((u, v))
        def size(vm, args):
            raw = d.records()[d.H, 2, args[2]].payload
            vm.write(args[1]*16 + args[0], raw[8:12])
        def load(vm, args):
            vm.write(0x90000, d.records()[d.H, args[1], args[0]].payload)
            return 0, 0x9000
        pages = iter(range(0x8200, 0x9000, 0x200))
        def allocate(vm, args):
            if args[0] > 8192 or args[1]:
                raise ValueError("fixture allocation too large")
            return 0, next(pages)
        callbacks = {name: b.Callback(0, lambda vm, args: None) for name in
                     ("mem_Unlock", "mem_mark_discardable_1c82", "clip_Push", "clip_Pop", "clip_SubExclude",
                      "DrawYardCursor", "EraseYardCursor")}
        callbacks.update({
            "hanim_MakeAnimSet": b.Callback(0, lambda vm, args: (0, 0x8000)),
            "mem_Alloc": b.Callback(2, allocate), "mem_Size": b.Callback(2, lambda vm, args: (8192, 0)),
            "mem_Lock": b.Callback(2, lambda vm, args: (0, args[1])),
            "gr_BitMapSize": b.Callback(3, size), "res_load_with_alloc_type": b.Callback(3, load),
            "anim_capture_screen_rect": b.Callback(4, capture), "GPutPic": b.Callback(4, put)})
        writes.append((0x80000, b.words(0, 0, 0x8100, 12, 0)))
        vm.run(b.Case("Draw_SimYard", args=[mode, 1], writes=writes, callbacks=callbacks, return_kind="void"))
        return dst

    def picture(self, ident, w, h, background, xy):
        b, addr = self.b, self.address
        raw = d.records()[d.H, 2, ident].payload
        if raw[:2] == b"\xff\xff":
            raw = d.formats.lzss(raw[4:], int.from_bytes(raw[2:4], "little"))
        fn = "gfx_planar_mask_to_buffer" if raw[0] == 3 else "gfx_planar_copy_to_buffer"
        vm = self.machine(fn)
        writes = [(0x78000, raw[8:]), (0x85000, b.words(w, h) + background)]
        vm.run(b.Case(fn, args=[0, 0x7800, 0, 0x8500, *xy], writes=writes, return_kind="void",
                      max_instructions=4000000))
        return unpack(vm.read(0x85004, len(background)), w, h)



    def overview(self, plane, terrain, life, house):
        b, addr = self.b, self.address
        width = len(terrain)
        suffix = "ABR"[plane-1]
        entry = "map_generate_surface_colours" if plane == 1 else "map_generate_nest_colours"
        vm = self.machine(entry)
        writes = self.words(MapMode=plane, TERRAINset=int(house))
        writes += [(addr("displayType"), bytes([8])), (b.match.DGROUP_SEG*16 + 0x2992, b.words(plane, 0)),
                   (addr("Map" + suffix), b"".join(map(bytes, terrain))),
                   (addr("Life" + suffix), b"".join(map(bytes, life)))]
        callbacks = {"mem_Lock": b.Callback(2, lambda vm, args: (0, 0x8100)),
                     "mem_Unlock": b.Callback(2, lambda vm, args: None)}
        vm.run(b.Case(entry, writes=writes, callbacks=callbacks, return_kind="void"))
        return vm.read(0x81000, width * 64)

    def scent(self, mode, grid):
        b, addr = self.b, self.address
        vm = self.machine("map_expand_scent_colours")
        writes = self.words(MapMode=mode) + [(addr("displayType"), bytes([8])),
                                            (0x80000, b"".join(map(bytes, grid)))]
        callbacks = {"mem_Lock": b.Callback(2, lambda vm, args: (0, 0x8100)),
                     "mem_Unlock": b.Callback(2, lambda vm, args: None)}
        vm.run(b.Case("map_expand_scent_colours", args=[0, 0x8000], writes=writes,
                      callbacks=callbacks, return_kind="void"))
        return vm.read(0x81000, 128 * 64)

    @cache
    def map_row(self, row, scale):
        fn = f"gfx_planar_map{len(row)}_pack{8//scale}"
        vm = self.machine(fn)
        writes = self.words(gfx_screen_width_pixels=640) + [(0x80000, row)]
        vm.run(self.b.Case(fn, args=[0, 0x8000, 0, 0x8200, len(row), 0], writes=writes, return_kind="void"))
        return unpack(vm.read(0x82000, len(row)*scale*scale//2), len(row)*scale, scale)


def colours(doc, plane, terrain, life, house):
    m = doc["items"]["map.cells"]["mapping"]
    t = doc["tables"]
    bg = t["CTabR" if plane > 1 else "HTab" if house else "CTab"]["indices"]
    fg = t["LTab"]["indices"]
    result = bytearray()
    for y in range(64):
        for x in range(len(terrain)):
            v = life[x][y]
            if not v:
                c = bg[terrain[x][y] >> (2 if plane > 1 else 0)]
            elif plane == 1:
                c = fg[v >> 3]
            else:
                c = m["nestColoursBlackRedPlayer"]["even"][2 if v >= 254 else v >> 7]
            result.append(c)
    return bytes(result)


def expand(row, scale, pairs):
    return bytes(pairs[v][(x * scale + dx + dy) & 1] for dy in range(scale)
                 for x, v in enumerate(row) for dx in range(scale))


class Check:
    def __init__(self, doc, previews):
        self.doc, self.items = doc, doc["items"]
        self.oracle = Original()
        self.output = d.ROOT / "build/workers/art"
        self.output.mkdir(parents=True, exist_ok=True)
        self.previews = previews
        self.counts = Counter()
        self.pixels = 0
        self.checked = set()
        self.raster_only = {}
        self.samples = []
        self.pairs = self.items["map.cells"]["mapping"]["highResolutionPairs"]

    def compare(self, name, actual, expected):
        if actual != expected:
            n = sum(a != b for a, b in zip(actual, expected)) + abs(len(actual)-len(expected))
            raise ValueError(f"{name}: {n} pixel differences")
        self.counts[name] += 1
        self.pixels += len(expected)

    def save(self, name, width, pixels):
        if not self.previews:
            return
        palette = self.items["colour.hardware"]
        raw = asset(next(r for r in palette["records"] if r["mode"] == 8))["values"]
        rgb = bytes((n >> palette["mapping"]["dacRightShift"]) * 255 // 63 for n in raw)
        colours = [rgb[i:i+3] for i in range(0, len(rgb), 3)]
        header = f"P6\n{width} {len(pixels)//width}\n255\n".encode()
        (self.output / (name + ".ppm")).write_bytes(header + b"".join(colours[n] for n in pixels))

    def planes(self, world, player, label):
        family = "house" if world["terrain_set"] else "yard"
        for plane, key in enumerate(("surface", "black_nest", "red_nest"), 1):
            terrain, life = world["terrain"][key], world["life"][key]
            self.oracle.stage(plane > 1, False)
            width = len(terrain)
            @cache
            def tile(t, v):
                return cell(self.items, family, plane, t, v, player, False, 0)
            # Place the DOS compositor's cells directly from column-major
            # storage. The catalogue side emits scanlines in screen order.
            reference = bytearray(width * 16 * 1024)
            for x, column in enumerate(terrain):
                for y, t in enumerate(column):
                    block = self.oracle.tile(family, plane, t, life[x][y], player, False, 0)
                    for j in range(16):
                        start = ((y*16 + j)*width + x)*16
                        reference[start:start+16] = block[16*j:16*j+16]
            pixels = b"".join(tile(terrain[x][y], life[x][y])[dy:dy+16] for y in range(64)
                              for dy in range(0, 256, 16) for x in range(width))
            self.compare("detail plane", pixels, reference)
            self.save(label + "-" + key, width*16, pixels)
            self.samples.append(dict(sample=label, plane=key, terrain=family, size=[width*16, 1024]))
            codes = colours(self.doc, plane, terrain, life, world["terrain_set"])
            reference = self.oracle.overview(plane, terrain, life, world["terrain_set"])
            self.maps(label + "-" + key, width, codes, reference)
        keys = dict(PherMapBN="black_homing", PherMapBT="black_trail", PherMapRN="red_homing",
                    PherMapRT="red_trail", PherMapA="alarm")
        for mode, name in self.items["map.cells"]["mapping"]["scentGridsByMapMode"].items():
            grid = world["pheromones"]["surface"][keys[name]]
            self.scent(label + "-" + keys[name], int(mode), grid)

    def scent(self, label, mode, grid):
        lookup = self.items["map.cells"]["mapping"]["scentByIntensity"]["even"]
        codes = bytes(lookup[grid[x//2][y//2]] for y in range(64) for x in range(128))
        self.maps(label, 128, codes, self.oracle.scent(mode, grid))

    def maps(self, label, width, codes, reference):
        self.compare("overview codes", codes, reference)
        def rows(data):
            return (data[i:i+width] for i in range(0, len(data), width))
        for scale in (4, 1):
            actual = b"".join(expand(row, scale, self.pairs) for row in rows(codes))
            expected = b"".join(self.oracle.map_row(row, scale) for row in rows(reference))
            self.compare("overview" if scale == 4 else "minimap", actual, expected)
            self.save(f"{label}-x{scale}", width*scale, actual)

    def tiles(self):
        for family in ("yard", "house"):
            for value in range(256):
                args = family, 1, value, 0, (0, 0, 0), False, 0
                self.compare("terrain", cell(self.items, *args), self.oracle.tile(*args))
        for plane in (1, 2, 3):
            m = self.items["life." + ("surface" if plane == 1 else "nest")]["mapping"]
            for compact in (False, True):
                self.oracle.stage(plane > 1, compact)
                for symbol, row in m["byCaste"].items():
                    caste = m["caste"][symbol]
                    for phase, slot in enumerate(row["tiles"], row["firstPhase"]):
                        if slot != 8*caste + phase:
                            raise ValueError(symbol)
                        for group in range(3):
                            life = slot + 128*group if group < 2 else m["head"]
                            player = (caste, phase, phase if not caste else 0)
                            if group == 2 and caste == 13:
                                life, player = m["tail"], (12, phase, 0)
                            args = "yard", plane, slot % 16, life, player, compact, 0
                            self.compare("compact" if compact else "EMS", cell(self.items, *args), self.oracle.tile(*args))
                    for phase, slot in enumerate(row.get("playerTiles", [])):
                        args = "yard", plane, 3, m["head"], (caste, phase, 0), compact, 0
                        actual = cell(self.items, *args)
                        if slot != 8*caste + phase:
                            raise ValueError(f"{symbol} player frame {phase}")
                        self.compare("player fight", actual, self.oracle.tile(*args))
        m = self.items["map.cells"]["mapping"]
        self.scent("intensities", 8, [[(x*31 + y) % 256 for y in range(32)] for x in range(64)])
        for n in range(256):
            args = "yard", 1, 9, 0, (0, 0, 0), False, n
            self.compare("detail scent", cell(self.items, *args), self.oracle.tile(*args))
        for width in (64, 128):
            for scale in (1, 4):
                for row in (bytes(i % 25 for i in range(width)), bytes(m["scentByIntensity"]["even"][::256//width])):
                    self.compare("dither", expand(row, scale, self.pairs), self.oracle.map_row(row, scale))

    def yard_scene(self, mode):
        state = dict(CatOn=1, CatFrame=1, CatX=153, CatY=103, DogFrame=9, DogX=160, DogY=99,
                     BoyFrame=104, BoyHere=3, BoyX=159, BoyY=92, BirdOn=1, BirdFrame=0, BirdX=170, BirdY=105)
        place = self.items["yard.placement"]["mapping"]
        bg = self.items[place["backgrounds"][0]]["records"][mode]
        image = asset(bg)
        w = image["width"]
        left, top = 127-bg["offset"][0], 64-bg["offset"][1]
        pixels = b"".join(bytes(image["pixels"][i*w+left:i*w+left+96]) for i in range(top, top+80))
        layers = []
        for name in place["firstVisit"]:
            if name not in ("human", "dog", "bird", "cat", "mower"):
                continue
            item = self.items["yard." + name]
            if name == "mower":
                frame = next(int(i) for i, (a, z) in item["mapping"]["byBoyFrame"].items()
                             if a <= state["BoyFrame"] <= z)
            else:
                frame = state[("Boy" if name == "human" else name.title()) + "Frame"]
            r = next(r for r in item["records"] if r["frame"] == frame)
            prefix = "Boy" if r["anchor"] == "human" else r["anchor"].title()
            xy = state[prefix+"X"] - 127, state[prefix+"Y"] - 64
            layers.append((xy[1]+r["offset"][1]+r["raster"]["size"][1], r, xy))
        for _, r, xy in sorted(layers, key=lambda a: a[0]):
            pixels = sprite(r, 96, pixels, xy)
        self.compare("yard overlap", pixels, self.oracle.yard(mode, state))
        self.save(f"overlap-{mode}", 96, pixels)

    def actors(self):
        spider_bg = b"".join(cell(self.items, "yard", 1, 7*x+y, 18 if y == 3 else 0, (0, 0, 0), True)[dy:dy+16]
                            for y in range(7) for dy in range(0, 256, 16) for x in range(7))
        for name, item in self.items.items():
            if not name.startswith(("spider.", "yard.", "map.", "tools.", "picture.yard_mode_background", "art.yard.15")):
                continue
            for r in item["records"]:
                if r["kind"] != 2:
                    continue
                self.checked.add(name)
                w, h = r["raster"]["size"]
                x, y = r["offset"]
                if name.startswith("spider."):
                    origin = (48, 48)
                    width = height = 112
                    decoded = spider_bg
                else:
                    # Crop around the subject, retaining bit alignment and a border.
                    # The off-screen blitter uses an 8-bit row stride for
                    # vertical offsets (MUL BL). Wide packed strips are
                    # loaded at row zero, as opposed to shifted sprites.
                    origin = (8 - (x & ~7), (0 if w >= 512 else 3)-y)
                    width, height = (w + 31) & ~7, h + 8
                    bg = bytes((i*37 + 1) & 255 for i in range(width*height//2))
                    decoded = unpack(bg, width, height)
                xy = x + origin[0], y + origin[1]
                for phase in range(8 if name == "spider.live" else 1):
                    pose = None
                    if name == "spider.live":
                        pose = (item["mapping"], phase, phase % 4, phase >= 4)
                    if name.startswith("spider."):
                        expected = (self.oracle.spider(False, r["frame"], *pose[1:]) if pose else
                                    self.oracle.spider(True, 0, r["frame"], 0, False))
                    else:
                        expected = self.oracle.picture(r["id"], width, height, bg, xy)
                    actual = sprite(r, width, decoded, origin, pose)
                    self.compare(name, actual, expected)
                    if phase == 0:
                        self.save(f"{name}-{r['id']}", width, actual)

    def pictures(self):
        """Check remaining four-plane pictures without assuming their intended use."""
        for name, item in [*self.items.items(), ("unassigned", {"records": self.doc["unassigned"]})]:
            if name in self.checked:
                continue
            for r in item["records"]:
                if r["kind"] != 2 or r["raster"]["depth"] != 4:
                    continue
                w, h = r["raster"]["size"]
                width, height = (w + 23) & ~7, h + 2
                bg = bytes((i*37 + 1) & 255 for i in range(width*height//2))
                offset = (8, 0)
                expected = self.oracle.picture(r["id"], width, height, bg, offset)
                actual = sprite(dict(r, offset=offset), width, unpack(bg, width, height), (0, 0))
                self.compare("raster only", actual, expected)
                self.raster_only.setdefault(name, []).append(r["id"])

    def report(self):
        skipped = {}
        for name, item in self.items.items():
            if name in self.checked or name.startswith(("life.", "terrain.")):
                continue
            for r in item["records"]:
                if "raster" in r and r["id"] not in self.raster_only.get(name, []):
                    skipped.setdefault(name, []).append([r["database"], r["kind"], r["id"]])
        poses = self.items["life.surface"]["mapping"]["byCaste"].values()
        missing = {who: sorted(set(range(128)).difference(*(p.get(who, p["tiles"]) for p in poses)))
                   for who in ("tiles", "playerTiles")}
        report = dict(oracle=self.oracle.sha, indexedChecks=self.counts, samples=self.samples, comparisons=self.pixels,
                      differences=0, captureFrames=0, untestedRasterReferences=skipped,
                      rasterOnlyNoPlacementProof=self.raster_only,
                      outsideNamedPoseTests=missing,
                      itemUnknowns={k: i["unknowns"] for k, i in self.items.items() if i.get("unknowns")},
                      unassigned=[r for r in self.doc["unassigned"] if "raster" in r],
                      limits=["Off-screen isolated composites, no live frame or RGB comparison.",
                              "Detail planes assemble DOS tiles without viewport, cache or additional overlays. Map strips exclude inset and cursor.",
                              "Wide picture tests use row-zero buffer placement. Packed screen transfers are untested.",
                              "Original selectors checked separately by verify.py. Isolated blitter tests supply id and placement. Spider and Yard overlap use DOS selectors.",
                              "No playback proof of timing, visibility, retained priority changes, cache, clipping or text.",
                              "No strategic polygon, population bar, cursor, status, message or balloon pixel check.",
                              "Named Life poses include synthetic inputs without reachability claims. Alternate databases absent."])
        path = self.output / ("coverage-suite.json" if self.samples else "coverage.json")
        path.write_text(json.dumps(report, indent=2) + "\n")
        print(dict(self.counts))
        print(f"{self.pixels} indexed comparisons, 0 differences, {len(self.samples)} captured planes, 0 screen captures")
        print("Coverage and exclusions:", path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", type=d.Path, help="read suite-83 logical snapshots in place")
    parser.add_argument("--previews", action="store_true")
    args = parser.parse_args()
    doc = json.loads((d.HERE / "catalogue.json").read_bytes())
    if doc != d.build():
        raise ValueError("Stale content registry")
    checks = Check(doc, args.previews)
    checks.tiles()
    checks.actors()
    checks.pictures()
    for mode in (0, 1):
        checks.yard_scene(mode)
    if args.suite:
        for case, terrain in (("brood-carry", 0), ("full-house", 1)):
            with (args.suite / case / "snapshots.jsonl").open("rb") as f:
                # The full-house trace is large. Decode only a matching frame.
                line = next(line for line in f if b'"terrain_set":%d' % terrain in line)
            state = json.loads(line)
            p = state["player"]
            checks.planes(state["world"], (p["caste"], p["direction"], p["egg"]), f"{case}-{state['tick']}")
    checks.report()


if __name__ == "__main__":
    main()
