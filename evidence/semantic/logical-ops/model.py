"""Independent state transitions for bounded presentation operations.

Inputs use the domain values named in operations.json. Widths, addresses and
pixel services belong to the DOS adapter in verify.py.
"""
from dataclasses import dataclass, field


@dataclass
class Random:
    s: int
    r: int
    trace: list = field(default_factory=list)

    def draw(self, primitive, limit):
        if primitive == "RRand":
            before = self.r
            self.r = (214013 * before + 2531011) & 0xFFFFFFFF
            value = ((self.r >> 16) & 32767) % limit
            after = self.r
        else:
            before = self.s
            self.s = ((before << 1) & 65535) ^ (0x1BF5 if before & 32768 else 0)
            value = self.s % limit
            after = self.s
        self.trace.append((primitive, limit, before, value, after))
        return value

    def mask(self, limit):
        return self.draw(f"SRand{limit}", limit)

    def range(self, limit):
        return self.draw("SRand1", limit)


@dataclass
class Outcome:
    state: dict
    events: list = field(default_factory=list)
    value: int | None = None

    def sound(self, number, parameter, level):
        self.events.append(("sound", number, parameter, level))


def graphical_yard(s):
    return s["MapMode"] == 0 and s["YardMode"] < 2


def cat(out, rng, clock, args):
    s = out.state
    now = lambda: clock("mac")
    if s["CatOn"] == 0:
        if now() > s["CatDelay"]:
            s["CatDelay"] = now() + 200
            if rng.mask(16) == 0 or s["GlobalKey"] == 0x8D:
                s.update(CatOn=1, CatX=252, CatY=25, CatDir=2, CatFrame=0, CatCycle=0)
        return
    s["CatCycle"] = (s["CatCycle"] + 1) & 4095
    if s["CatOn"] == 2:
        s["CatFrame"] = 11 if s["CatFrame"] + 1 >= 13 else s["CatFrame"] + 1
        s["CatCycle"] += 1
        if s["CatCycle"] > 30:
            s.update(CatCycle=0, CatOn=1, CatFrame=0 if s["CatDir"] == 2 else 3)
        return
    if s["CatOn"] != 1:
        s["CatFrame"] += 1
        if s["CatFrame"] >= 30:
            s.update(CatOn=0, CatFrame=0, CatDelay=now() + 600)
        return
    east = s["CatDir"] == 2
    dx, dy = DIRECTIONS[s["CatDir"]]
    new_x = s["CatX"] + 4 * dx
    if rng.mask(16) != 0 and 252 <= new_x <= 495:
        s["CatX"] = new_x
        s["CatY"] += 4 * dy
        start = 1 if east else 4
        s["CatFrame"] = start if s["CatFrame"] + 1 >= start + 2 else s["CatFrame"] + 1
    else:
        s.update(CatDir=6 if east else 2, CatFrame=4 if east else 1)
    if graphical_yard(s) and rng.mask(64) == 0:
        out.sound(13, 0, 5)
        return
    if rng.mask(16) == 0 and s["CatCycle"] > 100 and s["DogDir"] == 2 and not s["BoyHere"]:
        s.update(CatOn=2, CatCycle=0, CatFrame=10)
        return
    distance_squared = (s["CatX"] - s["DogX"]) ** 2 + (s["CatY"] - s["DogY"]) ** 2
    if s["CatCycle"] > 50 and distance_squared <= 2400:
        s.update(CatOn=3, CatFrame=20)
        if graphical_yard(s):
            out.sound(14, 0, 5)


def bird(out, rng, clock, args):
    s = out.state
    if not s["BirdOn"]:
        if s["main_iteration_count"] > s["BirdDelay"]:
            s["BirdDelay"] = s["main_iteration_count"] + 20
            x, y = s["CurYardPnt"]
            if x >= 5 and rng.mask(2) == 0 and max(s["SwarmCntB"], s["SwarmCntR"]) > 0:
                s.update(BirdOn=1, BirdX=0, BirdY=rng.mask(64) + 4, BirdFrame=0,
                         BirdGoalX=28 * x - 10 * y + 178, BirdGoalY=10 * y + 46)
        return
    arriving = s["BirdOn"] == 1
    s["BirdX"] += 16 if arriving else 8
    delta = s["BirdGoalY"] - s["BirdY"]
    s["BirdY"] += ((4 if abs(delta) >= 4 else 1) * ((delta > 0) - (delta < 0))
                   if arriving else -8)
    s["BirdFrame"] = (s["BirdFrame"] + 1) % 2
    if not (0 <= s["BirdX"] <= 511 and 0 <= s["BirdY"] <= 255):
        s.update(BirdOn=0, BirdDelay=s["main_iteration_count"] + 30)
        return
    if arriving and s["BirdX"] >= s["BirdGoalX"] and abs(s["BirdY"] - s["BirdGoalY"]) <= 4:
        for field in ("SwarmCntB", "QueenStorageB", "SwarmCntR", "QueenStorageR"):
            if s[field] > 0:
                s[field] -= (s[field] + 7) // 8
        if graphical_yard(s) and rng.mask(2) == 0:
            out.sound(7, 0, 6)
        s["BirdOn"] = 2


def bark(out, rng, clock, args):
    s = out.state
    kind, level = args
    if graphical_yard(s) and clock("mac") > s["DogBarkDelay"]:
        if 0 <= kind <= 3:
            out.sound((23, 21, 23, 22)[kind], 0, level)
        s["DogBarkDelay"] = clock("mac") + 60 + rng.range(30)


def follow_boy(out, rng, clock, args):
    s = out.state
    dx, dy = s["DogPx"] - s["BoyPx"], s["DogPy"] - s["BoyPy"]
    if dx == dy == 0 and s["BoyIsMowing"]:
        bark(out, rng, clock, (1, 127))
    if max(abs(dx), abs(dy)) < 2:
        out.value = s["YardCycle"] % 4
    elif dy < 0:
        out.value = 2
    elif dy > 1:
        out.value = 0
    elif dx < 0:
        out.value = 1
    elif dx > 1:
        out.value = 3
    else:
        out.value = s["YardCycle"] % 4


def clamp(value, lower, upper):
    return max(lower, min(upper, value))


def dog_frame(out, rng, clock, args):
    s = out.state
    s["DogTurnCnt"] -= 1
    if s["DogTurnCnt"] < 0:
        raise ValueError("Dog frame fixture starts without direction refresh")
    direction = s["DogDir"]
    if direction == 1 and rng.range(10) == 0:
        direction = s["DogDir"] = rng.mask(2) + 4
        s["DogTurnCnt"] = 6
    phase = s["YardCycle"]
    frame = (0, 3, 6, 9, 100, 102)[direction]
    s["DogFrame"] = frame + (phase % 2 if direction > 3 else (0, 1, 2, 1)[phase % 4])
    s["DogX"] += (3, 4, -3, -4, 0, 0)[direction]
    s["DogY"] += (-3, 0, 3, 0, 0, 0)[direction]
    x = s["DogPx"] = clamp(truncdiv(s["DogX"] + s["DogY"] - 200, 28), 0, 11)
    y = s["DogPy"] = clamp(truncdiv(s["DogY"] - 38, 10), 0, 15)
    if y < 1:
        s["DogDir"] = 2
    elif y > 14:
        s["DogDir"] = 0
    if x > 10:
        s["DogDir"] = 3
    elif x < 4:
        s["DogDir"] = 1
    if 100 <= s["DogFrame"] <= 103 and rng.range(6) == 0:
        bark(out, rng, clock, (rng.mask(4), 5))


def rain(out, rng, clock, args):
    # Particle slot order is descending. Coordinates are in the full-size yard.
    for slot in reversed(range(14)):
        out.events.append(("rain", slot, 50 + rng.range(400), rng.range(150)))


def swarms(out, rng, clock, args):
    s = out.state
    if s["MapMode"] != 0:
        return
    x, y = s["CurYardPnt"]
    s["SwarmCentX"], s["SwarmCentY"] = 28 * x - 10 * y + 178, 10 * y + 46
    for colony in "BR":
        xs, ys = s["SwarmX" + colony], s["SwarmY" + colony]
        count = min(16, s["SwarmCnt" + colony], s["QueenStorage" + colony])
        for i in range(count):
            if max(abs(xs[i]), abs(ys[i])) > 15:
                xs[i], ys[i] = (rng.mask(16) - 10, rng.mask(16) - 10) if colony == "B" else (0, 0)
            xs[i] += rng.range(3) - 1
            ys[i] += rng.range(3) - 1


def send_boy(out, rng, clock, args):
    message, = args
    if message <= 22:
        out.state.update(BoyMsgCnt=clock("mac") + 300, BoyMessOn=1, BoyMsgOffset=message)


def boy_expiry(out, rng, clock, args):
    s = out.state
    if not s["GamePaused"] and clock("mac") > s["BoyMsgCnt"]:
        s["BoyMessOn"] = 0


def mower(out, rng, clock, args):
    s = out.state
    if s["BoyHere"] in (3, 4) and not s["GamePaused"]:
        out.sound(0x24, 0, 64)


def human_outdoors(out, rng, clock, args):
    s = out.state
    phase = s["YardCycle"] % 4
    if s["FootHere"] and phase:
        return
    if not s["BoyIsMowing"]:
        s["BoyTurnCnt"] -= 1
        if s["BoyTurnCnt"] < 0:
            s["BoyDir"] = (s["BoyDir"] + rng.range(3) - 1) % 4
            s["BoyTurnCnt"] = 4
    elif (s["LastMowX"], s["LastMowY"]) != (s["BoyPx"], s["BoyPy"]):
        raise ValueError("Mowing fixture starts on the last mowing patch")
    mode = s["BoyHere"]
    if mode == 1:
        if rng.range(900) == 0:
            send_boy(out, rng, clock, [1])
            s["BoyHere"] = 2
        elif rng.range(600) == 0 or s["CurGameType"] in (0, 3):
            send_boy(out, rng, clock, [2])
            s["BoyHere"] = 5
        else:
            if rng.range(200) == 0:
                send_boy(out, rng, clock, [7 + rng.range(8)])
            if s["RainOn"]:
                s["BoyHere"] = 5
    elif mode == 3:
        if rng.range(100) == 0:
            send_boy(out, rng, clock, [3 + rng.range(3)])
        if rng.range(200) == 0:
            send_boy(out, rng, clock, [6])
            s["BoyHere"] = 4
        s.update(LastMowX=s["BoyPx"], LastMowY=s["BoyPy"], BoyIsMowing=1)
    else:
        raise ValueError("Fixture expects an outdoor speech state")
    d = s["BoyDir"]
    s["BoyFrame"] = d * 3 + (0, 1, 2, 1)[phase]
    if s["BoyIsMowing"]:
        s["BoyFrame"] += 100
    elif s["BoyStandCnt"] == 0:
        if rng.mask(32) == 0:
            s["BoyStandCnt"] = 20
    else:
        s["BoyStandCnt"] -= 1
        s["BoyFrame"] = d + 20
    if s["BoyIsMowing"] or s["BoyFrame"] < 20:
        s["BoyX"] += (4, 6, -4, -6)[d]
        s["BoyY"] += (-4, 0, 4, 0)[d]
    x = s["BoyPx"] = clamp(truncdiv(s["BoyX"] + s["BoyY"] - 200, 28), 0, 11)
    y = s["BoyPy"] = clamp(truncdiv(s["BoyY"] - 38, 10), 0, 15)
    if not (4 <= x <= 10 and 1 <= y <= 14 and [x, y] != s["CurYardPnt"]):
        raise ValueError("Outdoor speech fixture must stay away from yard edges and active patch")
    s.update(FootHere=0, FootTog=int(not s["FootTog"]))
    if s["BoyIsMowing"]:
        for field in ("YMapPopB", "YMapPopR"):
            index = 16 * x + y
            s[field][index] -= s[field][index] // 4


def human_indoors(out, rng, clock, args):
    s = out.state
    if s["ForSaleState"] == 1:
        return
    s["NodeCnt"] += 1
    if s["NodeNum"] == 8:
        if s["NodeCnt"] != 6:
            raise ValueError("Node 8 fixture exercises its next-node transition")
        s["NodeCnt"] = 0
        s["NodeNum"] = (14, 14, 20)[rng.range(3)]
        if s["NodeNum"] == 14:
            send_boy(out, rng, clock, [15 + rng.range(3)])
    poses = {
        (14, 0): (0, 196, 56), (20, 0): (6, 192, 60), (20, 3): (900, 172, 73),
        (20, 6): (6, 174, 93), (21, 1): (903, 172, 73), (21, 3): (1, 186, 68),
    }
    node, count = s["NodeNum"], s["NodeCnt"]
    frame, x, y = poses[node, count]
    s.update(BoyX=x, BoyY=y, BoyFrame=frame,
             BoyHere=int((node == 20 and count > 2) or (node == 21 and count < 3)))
    if frame in (900, 903) or (node, count) in ((20, 6), (21, 3)):
        if graphical_yard(s):
            out.sound(24, 0, 0)
    s.update(BoyPy=truncdiv(y - 38, 10), BoyPx=truncdiv(x + y - 200, 28),
             FootHere=0, FootTog=int(not s["FootTog"]))
    if [s["BoyPx"], s["BoyPy"]] == s["CurYardPnt"]:
        raise ValueError("Indoor speech fixture uses a non-player patch")


def yard_update(out, rng, clock, args):
    s = out.state
    mode, _force = args
    if mode > 1:
        s["ColonyUpdateFlag"] = 0
        return
    if (mode or s["BoyHere"]) and s["BoyFrame"] >= 0:
        boy_expiry(out, rng, clock, [])
    mower(out, rng, clock, [])
    if s["RainOn"]:
        rain(out, rng, clock, [])
    swarms(out, rng, clock, [])


def yard_redraw(out, rng, clock, args):
    s = out.state
    if clock.options["yard_open"]:
        s["newMapForce"] = 0
        yard_ribbon(out, rng, clock, [])
        yard_update(out, rng, clock, (s["YardMode"], 1))
        s["map_yard_redraw_pending"] = s["newMapForce"]


def ribbon_message(out, rng, clock, args):
    s = out.state
    text, duration, mode = args
    if mode == 0 and (not s["OptionStates"][4] or s["editMessage"]):
        if text or s["edit_message_deadline"] != 0x7FFFFFFF:
            return
    for field, deadline, dirty in (
        ("editMessage", "edit_message_deadline", "edit_message_dirty"),
        ("mapMessage", "map_message_deadline", "map_yard_redraw_pending"),
    ):
        s[deadline] = clock("soft") + duration * 3 // 2 if duration >= 0 else 0x7FFFFFFF
        if s[field] != text:
            s[field], s[dirty] = text, 1


def yard_ribbon(out, rng, clock, args):
    s = out.state
    if s["mapMessage"] and clock("soft") > s["map_message_deadline"]:
        s.update(mapMessage=0, map_yard_redraw_pending=1)


def map_ribbon(out, rng, clock, args):
    s = out.state
    if s["MapMode"] == 0:
        out.events.append(("map-to-yard",))
        return
    s["newMapForce"] = 0
    if s["mapMessage"] and clock("soft") > s["map_message_deadline"]:
        s["mapMessage"] = 0
    s["map_yard_redraw_pending"] = 0


def edit_ribbon(out, rng, clock, args):
    s = out.state
    if s["editMessage"] and clock("soft") > s["edit_message_deadline"]:
        s["editMessage"] = 0
    s["edit_message_dirty"] = 0


def theme(out, rng, clock, args):
    s = out.state
    if clock("soft") >= s["LastThemeTime"] + 7200:
        s["LastThemeTime"] = clock("soft")
        s["LastThemeSong"] += 1
        if s["LastThemeSong"] > 2:
            s["LastThemeSong"] = 0
        out.events.append(("song", 10003 + s["LastThemeSong"], 126))


def score(out, rng, clock, args):
    s = out.state

    def word(value):
        return (value + 32768) % 65536 - 32768

    def quotient(value, divisor):
        return abs(value) // divisor * (1 if value >= 0 else -1)

    def percent(numerator, denominator, default=100, narrow=False):
        scaled = numerator * 100
        return quotient(word(scaled) if narrow else scaled, denominator) if denominator > 0 else default

    count = s["HistCnt"]
    slots = [(s["HistStart"] - count + i) % 64 for i in range(count)]
    black_food = word(sum(s["H_BFood"][i] for i in slots))
    red_food = word(sum(s["H_RFood"][i] for i in slots))
    scores = [
        quotient(word(sum(s["H_BHeal"][i] for i in slots)), count) if count else 0,
        percent(black_food, word(black_food + red_food), 0),
        percent(s["TotalEggsLaidB"] - s["TotalEggsDiedB"], s["TotalEggsLaidB"]),
        percent(s["BlackLost"], word(s["BlackLost"] + s["RedLost"]), narrow=True),
    ]
    if s["CurGameType"] in (2, 3):
        started = s["BColoniesStarted"]
        counts = [0, 0]
        for i, population in enumerate(s["YMapPopB"]):
            row, col = divmod(i, 16)
            counts[int(row < (3 if col < 5 else 2))] += bool(population)
        scores.extend([
            percent(started, word(started + s["RColoniesStarted"])),
            percent(started, word(started + s["BColoniesKilled"])),
            percent(counts[0], 155), percent(counts[1], 37),
        ])
    now = s["GameTime"]
    total = s["MeHealth"] + sum(51 * p * w for p, w in zip(scores, (13, 17, 19, 23, 29, 31, 37, 41)))
    full = s["CurGameType"] == 2
    if not full:
        total = quotient(total * 29, 10)
    scale = 81 if full else 41
    if now < 100 * scale:
        total = quotient(max(1, quotient(now, 100)) * total, scale)
    s["OverallScore"] = now + (5 if full else 1) * total
    for i, value in enumerate(scores[:4]):
        out.events.append(("score-percentage", i, value))
    if full:
        for i, value in enumerate(scores[4:], 4):
            out.events.append(("score-percentage", i, value))


def truncdiv(value, divisor):
    return (abs(value) // divisor) * (-1 if value < 0 else 1)


def visible(s, plane, x, y):
    left, top = s["MapPnt"]
    return (plane == s["MapPlane"] and left <= x < left + s["edit_view_columns_tiles"]
            and top + 3 <= y < top + s["edit_view_rows_tiles"])


def queue(s, x, y, plane, style, text):
    if style == 10:
        tx, ty = truncdiv(x, s["tileWidth"]), truncdiv(y, s["tileHeight"])
    else:
        tx, ty = x, y
        x, y = x * s["tileWidth"] + 8, y * s["tileHeight"] + 8
    i = s["message_balloon_count"]
    if i < 6 and visible(s, plane, tx, ty):
        s["CurBalloonPnts"][2 * i:2 * i + 2] = [x, y]
        s["CurBalloonPlane"][i] = plane
        s["CurBalloonFlags"][i] = style
        s["CurBalloonMsgs"][i] = text
        s["message_balloon_count"] += 1


def report(out, rng, clock, args):
    s = out.state
    x, y, plane, channel = args
    if s[channel + "BalloonCnt"] or not visible(s, plane, x, y):
        return
    if (s["Cur" + channel + "Pnt"], s["Cur" + channel + "Plane"]) == ([x, y], plane):
        s[channel + "BalloonCnt"] += 1
    else:
        s["Last" + channel + "Pnt"], s["Last" + channel + "Plane"] = [x, y], plane


def ant_speech(out, rng, clock, args):
    s = out.state
    if not s["SillySoundsOptionStorage"] or s["ELayerMode"] != -1:
        return
    channels = (
        ("Fight", ("BFight", "RFight"), 60, 32, 2),
        ("Egg", ("Egg",), 170, 32, 4),
        ("Queen", ("Queen",), 180, 32, 4),
        ("Rest", ("Rest",), 120, 64, 2),
    )
    for channel, speakers, base, spread, coin in channels:
        count = channel + "BalloonCnt"
        point = s["Last" + channel + "Pnt"]
        if s[count] == 0 and min(point) >= 0:
            s["Cur" + channel + "Pnt"] = point.copy()
            s["Cur" + channel + "Plane"] = s["Last" + channel + "Plane"]
            s[count] += 1
            for speaker in speakers:
                s[speaker + "BalloonTicks"] = 0
                if channel != "Fight":
                    s["Want" + speaker + "Balloon"] = 0
        if s[count] <= 0:
            continue
        for speaker in speakers:
            deadline, want = speaker + "BalloonTicks", "Want" + speaker + "Balloon"
            index = "egg_message_index" if speaker == "Egg" else speaker + "BalloonIndex"
            messages = s[speaker + "Msgs"]
            if not s["GamePaused"] and s[deadline] < clock("soft"):
                s[deadline] = clock("soft") + base + rng.mask(spread)
                s[want] = int(rng.mask(coin) == 0)
                if s[want]:
                    s[index] = s[index] + 1 if messages[s[index] + 1] else 0
        for speaker in speakers:
            if s["Want" + speaker + "Balloon"]:
                index = "egg_message_index" if speaker == "Egg" else speaker + "BalloonIndex"
                style = {"BFight": 0, "RFight": 1}.get(speaker, 2)
                queue(s, *s["Cur" + channel + "Pnt"], s["Cur" + channel + "Plane"],
                      style, s[speaker + "Msgs"][s[index]])


def composite(out, rng, clock, args):
    s = out.state
    for i in range(s["message_balloon_count"]):
        message = s["CurBalloonMsgs"][i]
        if not message:
            break
        x, y = s["CurBalloonPnts"][2 * i:2 * i + 2]
        if visible(s, s["CurBalloonPlane"][i], truncdiv(x, s["tileWidth"]), truncdiv(y, s["tileHeight"])):
            out.events.append(("balloon", message))
            break
    s["message_balloon_count"] = 0


def palps(out, rng, clock, args):
    s = out.state
    variant = rng.range(4) if s["SMode"] > 1 or s["MeSMode"] >= 6 else 0
    if args:
        x, y, direction = args
        if direction != 0:
            raise ValueError("Palp projection fixture uses north-facing spider")
        # Two line endpoints distinguish all four variants at direction zero.
        first = ((6, -16), (7, -16), (8, -16), (9, -15))[variant]
        second = ((3, -15), (3, -17), (5, -18), (6, -18))[variant]
        for side in (1, -1):
            for dx, dy in (first, second):
                out.events.append(("palp-end", x + side * dx, y + dy))


def admit_spider(out, rng, clock, args):
    s = out.state
    s["spider_composite_rect"][1] = -32768
    s["spider_redraw_tile_left"] = s["spider_redraw_tile_top"] = 500
    if not s["SpidOn"] or s["MapPlane"] != 1:
        return
    x, y = s["MapPnt"]
    width, height = s["tileWidth"], s["tileHeight"]
    sx, sy = s["SpidX"], s["SpidY"]
    if s["gfx_display_mode"] == 2:
        sx, sy = truncdiv(sx * 3, 4), truncdiv(sy * 3, 4)
    if (x * width <= sx <= (x + s["edit_view_columns_tiles"]) * width
            and y * height <= sy <= (y + s["edit_view_rows_tiles"]) * height):
        s["spider_composite_bitmap"] = [width * 7, height * 7]
        s["spider_redraw_tile_left"] = truncdiv(s["SpidX"], 16) - x - 3
        s["spider_redraw_tile_top"] = truncdiv(s["SpidY"], 16) - y - 3


def spider(out, rng, clock, args):
    s = out.state
    mode, direction = s["SMode"], s["SpidDir"]
    if mode != 5:
        palps(out, rng, clock, [])
    if not s["SillySoundsOptionStorage"]:
        return
    if not s["GamePaused"] and s["SpidBalloonTicks"] < clock("soft"):
        s["SpidBalloonTicks"] = clock("soft") + 180 + rng.mask(64)
        s["WantSpiderBalloon"] = int(rng.mask(2) == 0)
        if s["WantSpiderBalloon"]:
            s["spider_message_variant"] = (s["spider_message_variant"] + 1) % 5
    if mode != s["LastSMode"] or mode > 4:
        s.update(SpidBalloonTicks=clock("soft") + 30 + rng.mask(32),
                 WantSpiderBalloon=0, LastSMode=mode)
    elif s["WantSpiderBalloon"]:
        dx, dy = DIRECTIONS[direction]
        variant = s["spider_message_variant"]
        queue(s, s["SpidX"] + 8 * dx, s["SpidY"] + 8 * dy, 1, 10, s["SpiderMsgs"][5 * mode + variant])


DIRECTIONS = ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))


def terrain(out, rng, clock, args):
    s = out.state
    if not args:
        s["Barrier"] = 0x50
        return
    kind, resource = args
    if kind == 0 and resource in (1000, 1001):
        selection = resource - 1000
        if s["terrain_cache"] != selection:
            s["terrain_cache"] = s["TERRAINset"] = selection
            out.events.append(("tiles", 10 - selection, 9))
        s["Barrier"] = 0x50 if selection == 0 else 0x90


def map_mode(out, rng, clock, args):
    s = out.state
    mode, = args
    if mode == s["MapMode"] and 4 <= mode <= 8:
        mode = 1
    if 0 <= mode <= 8:
        s["MapMode"] = mode
        if mode == 0:
            yard_mode(out, rng, clock, [s["YardMode"]])


def yard_mode(out, rng, clock, args):
    s = out.state
    mode, = args
    if mode == 4:
        out.events.append(("restore-plane", s["OldMapPlane"]))
        return
    s["YardMode"] = mode
    if not clock.options.get("yard_open") and clock.options.get("map_open"):
        out.events.append(("swap", 0x100, 0x1900))
    out.events.append(("yard-update",))


def bound_edit(out, rng, clock, args):
    s = out.state
    width = 128 if s["MapPlane"] <= 1 else 64
    x, y = s["MapPnt"]
    if x < 0:
        x = 0
    else:
        x = min(x, width - s["edit_view_columns_tiles"])
    if y < 0:
        y = 0
    else:
        y = min(y, 64 - s["edit_view_rows_tiles"])
    s["MapPnt"] = [x, y]


def scroll_edit(out, rng, clock, args):
    s = out.state
    dx, dy = args
    out.value = int(bool(dx or dy))
    if not out.value:
        return

    def rounded(delta, span):
        carry = ((abs(delta) << 16) // span) * span >> 16
        return carry if delta >= 0 else -carry

    # One component advances each iteration. The minor component advances
    # only when the fixed-point accumulator carries into bit 16.
    if abs(dy) >= abs(dx):
        dx = rounded(dx, abs(dy))
    else:
        dy = rounded(dy, abs(dx))
    x, y = s["MapPnt"]
    s["MapPnt"] = [x + dx, y + dy]
    bound_edit(out, rng, clock, [])
    out.events.append(("edit-update",))


def set_edit_mode(out, rng, clock, args):
    out.state["CurEditMode"] = args[0]


def set_yard_plane(out, rng, clock, args):
    s = out.state
    # The yard-plane path enters SetMapPlaneLocation after storing MapPlane=0.
    # The second old-plane assignment consequently remembers zero.
    s.update(MapPlane=0, OldMapPlane=0, hScrollMax=64 - s["EditColumns"],
             CurEditMode=0, YMapPnt=s["CurYardPnt"].copy())
    map_mode(out, rng, clock, [0])
    map_mode(out, rng, clock, [0])
    out.events.append(("edit-update",))


def tutorial_poll(out, rng, clock, args):
    s = out.state
    s["TutorCnt"] = (s["TutorCnt"] + 1) if s["TutorCnt"] < 1024 else 0
    if s["TutorCnt"] & 7:
        return
    s["TutHowLong"] += 1
    # Directed scroll lesson cases. Its completion can short-circuit the clock.
    if not s["TutGiven"]:
        out.events.append(("tutorial-card", 0, 0x2B08, 1))
        s.update(TutGiven=1, TutHowLong=0, LessonTemp=sum(s["MapPnt"]), TimeTemp=clock("mac") + 600)
        return
    if sum(s["MapPnt"]) != s["LessonTemp"] or clock("mac") > s["TimeTemp"]:
        s["TutLesson"] += 1
        s["TutGiven"] = 0
    elif s["TutHowLong"] > 15 and clock("mac") > s["TimeTemp"]:
        s["TutGiven"] = 0


def pause(out, rng, clock, args):
    s = out.state
    value, = args
    s["GamePaused"] = value
    if not value:
        ribbon_message(out, rng, clock, (0, -2, 1))


def allocation_control(out, rng, clock, args):
    s = out.state
    family, action = args
    automatic = family.capitalize() + "Auto"
    if action == "automatic":
        s[automatic] = 1
        return
    if action != "manual":
        low = 3 * s[family + "Set"]
        presets = s[family + "SetLevels"]
        presets[low:low + 3] = s[family + "Levels"]
        s[family + "Set"] = action
        s[family + "Levels"] = presets[3 * action:3 * action + 3]
        out.events.append(("control-refresh", 3))
    s[automatic] = 0


def yard_area(out, rng, clock, args):
    s = out.state
    h, v, modifiers = args
    left, top, _, _ = s["map_viewport_rect"]
    x, y = h - left, v - top
    if s["gfx_screen_width_pixels"] == 320:
        x, y = (x + 2) * 2, (y - 8) * 2
    y = truncdiv(y - 67, 10)
    x = truncdiv(10 * y + x - 169, 28)
    if 0 <= x < 12 and 0 <= y < 16:
        s["YMapPnt"] = [x, y]
        if modifiers & 0x6000:
            out.events.append(("transfer-patch", x, y))


def yard_control(out, rng, clock, args):
    action, = args
    mode = out.state["YardMode"]
    if action == 8:
        mode = mode ^ 1 if mode < 2 else 0
    else:
        mode = action - 7
    yard_mode(out, rng, clock, [mode])


def spider_popup(out, rng, clock, args):
    out.sound(0x2D, 0, 126)
    clock("mac")
    clock("mac")
    # The fixture dismisses at the first event poll.
    text = 0x2740 if rng.range(2) else 0x273F
    out.events.append(("story", 0, text, 1))


def yellow_death(out, rng, clock, args):
    s = out.state
    cause, = args
    pose = tuple(s[name] for name in ("MePlane", "MeLocX", "MeLocY", "MeDir", "MeType"))
    if cause in (7, 8, 9):
        out.events.append(("insanity", *pose, cause))
    if cause in (0, 1, 2, 5, 6, 7, 8, 9):
        out.events.append(("song", 0x4E27 + rng.range(5), 126))
    if cause in (3, 4):
        out.sound(1, 0, 126)
    if cause in (1, 2):
        s["BAntsEaten"] += 1
    if cause in (1, 2, 10):
        out.events.append(("fight", *pose, cause))
    if cause in (3, 4, 5, 6, 7, 9, 10):
        s["BAntsKilled"] += 1
    if cause == 8:
        s["BAntsExpired"] += 1
    # Fixtures are Quick Game fatalities with no ant available for transfer.
    s.update(IsGameOver=1, BlackWon=0)


def result_dialog(out, rng, clock, args):
    s = out.state
    if s["OptionStates"][1]:
        out.events.append(("song", 0x2718 if s["BlackWon"] else 0x271A, 126))
    played = False
    for i, completed in enumerate(clock.options["song_polls"]):
        if i == clock.options.get("close_at"):
            out.events.append(("close-result", 0x400))
        if completed and not played:
            played = True
            out.events.append(("song", 10003 + rng.mask(2), 126))
    out.events.append(("new-game", 0))
    if clock.options["scenario_result"] < 0:
        out.events.append(("quit",))


def payoff(out, rng, clock, args):
    s = out.state
    # The fixture already has the Yard open, so MapToYard has no window to swap.
    if s["YardMode"]:
        yard_mode(out, rng, clock, [0])
    if s["MapPlane"]:
        set_yard_plane(out, rng, clock, [0])
    out.events.append(("yard-update",))
    clock.delay(150)
    next_frame = clock("mac") + 30
    deadline = clock("mac") + 600
    song, row = 0x4E23, 1
    for advance in clock.options.get("payoff_wait", ()):
        clock.advance(advance)
        if clock("mac") >= deadline:
            break
        if song < 0x4E25:
            out.events.append(("song", song, 126))
            song += 1
        if clock("mac") >= next_frame:
            next_frame = clock("mac") + 8
            out.events.extend([("payoff-frame", row)] * 6)
            row = (row + 1) % 3
    clock.delay(300)


def water(out, rng, clock, args):
    s = out.state
    if s["TERRAINset"]:
        return
    if not s["RainOn"]:
        raise ValueError("This DoWater fixture covers active rain or house terrain")
    if rng.range(50) == 0:
        out.sound(0x29, 0, 64)
    s["ClearRainFlag"] = 1
    if rng.range(10) == 0 and s["WaterTable"] > 4:
        raise ValueError("Choose a fixture below the flood gate")
    # All drops are sampled at a distinct intermediate splash cell.
    for x, y in zip(s["RxTab"], s["RyTab"], strict=True):
        i = x * 64 + y
        if not 0x74 <= s["MapA"][i] < 0x77:
            raise ValueError("Fixture must start each rain splash in progress")
        s["MapA"][i] += 1


def wall(out, rng, clock, args):
    s = out.state
    x, y, tx, ty = args
    if (x, y) != (tx, ty):
        raise ValueError("Wall fixture places one unconnected tile")
    i = x * 64 + y
    if s["MapA"][i] < 0x50 and not s["LifeA"][i]:
        s["MapA"][i] = 0x51 + rng.range(3)
    out.sound(0x0A, rng.range(10000) + 2000, 126)


def kill_tool(out, rng, clock, args):
    s = out.state
    x, y = args
    for _ in range(8):
        if s["ExpSubStates"][6] == 0:
            tx, ty = x + rng.range(9) - 4, y + rng.range(9) - 4
            parameter = rng.range(1000) + 0x278F
        else:
            tx, ty, parameter = x, y, 0
        out.sound(9, parameter, 126)
        if (s["LifeA"][tx * 64 + ty] or 0x38 <= s["MapA"][tx * 64 + ty] <= 0x3E
                or (s["SpidX"] // 16, s["SpidY"] // 16) == (tx, ty)):
            raise ValueError("Kill-tool fixture must use vacant square")


def lion_prey(out, rng, clock, args):
    s = out.state
    x, y = s["LionListX"][0], s["LionListY"][0]
    prey = s["LifeA"][64 * x + y]
    if rng.mask(8) == 0:
        out.events.append(("lion-hook", 0x26, 0, 0, 0, 6000, 0, 10))
    s["RAntsEaten" if prey & 128 else "BAntsEaten"] += 1
    s["LionListS"][0], s["LionListM"][0], s["LionListT"][0] = 50, 1, 1
    s["MapA"][64 * x + y] = 0x39


def clear_history(out, rng, clock, args):
    s = out.state
    if args[0] == 1:
        s.update(OverallScore=0, BColoniesStarted=1, RColoniesStarted=1, BColoniesKilled=0, RColoniesKilled=0)
    s.update(HistStart=63, HistCnt=0, BAntsEaten=0, BAntsExpired=0, BAntsKilled=0,
             RAntsEaten=0, RAntsExpired=0, RAntsKilled=0, TotalEggsLaidB=0, TotalEggsDiedB=0)
    for field in ("H_BPop", "H_RPop", "H_BFood", "H_RFood", "H_BHeal", "H_RHeal",
                  "H_FoodA", "H_ADead", "H_PDead", "H_FDead"):
        s[field] = [0] * 64


def spider_feed(out, rng, clock, args):
    s = out.state
    s["Scycle2"] = (s["Scycle2"] + 1) & 1023
    if s["EatCnt"] > 0:
        s["EatCnt"] -= 1
        if not s["EatCnt"] % 10 and rng.mask(2):
            out.sound(0x2C, (rng.mask(256) << 3) + 0x2777, 65531)
    else:
        s["SpidBurpCnt"] -= 1
        if s["SpidBurpCnt"] == 0:
            s["SpidBurpCnt"] = 10
            if s["OptionStates"][5] and rng.mask(2) == 0:
                out.sound(0x0A, 0, 10)
        i = (s["DdPtr"] + 1) % 100
        dx, dy = DIRECTIONS[s["SpidDir"]]
        x, y = (s["SpidX"] // 16 + dx) % 128, (s["SpidY"] // 16 + dy) % 64
        s["DdPtr"], s["DeadX"][i], s["DeadY"][i] = i, x, y
        s["LifeA"][x * 64 + y] = 0
        s["SMode"] = 0


def outer_pass(out, rng, clock, args):
    s = out.state
    flags = clock.options
    out.events.append(("service-sound",))
    s["main_iteration_count"] += 1
    deadline = clock("mac")
    speed = s["GameSpeed"]
    if not s["GamePaused"] or (s["MeMoveMe"] and s["CurGameTool"] < 10):
        deadline += (21, 7, 0, -1)[speed]
        out.events.append(("step", s["main_iteration_count"]))
    stamp = flags["yard_stamp"]
    if speed != 3 or s["main_cycle_phase"] % 4 == 0:
        if flags.get("map_open"):
            phase = s["map_background_redraw_phase"]
            if phase >= 0 and not flags.get("front") and speed != 3:
                if not s["map_background_redraw_blocked"]:
                    if phase % 2:
                        out.events.append(("map-draw",))
                    s["map_background_redraw_phase"] ^= 1
            else:
                out.events.extend([("map-regenerate", 0), ("map-draw",)])
                s["map_background_redraw_phase"] = 0
        if flags.get("yard_open"):
            expired = clock("soft") < stamp or stamp + 72 <= clock("soft")
            if expired:
                stamp = clock("soft")
            if expired or s["YardMode"] <= 2:
                out.events.append(("yard-update",))
            else:
                out.events.append(("yard-ribbon",))
        if flags.get("edit_open"):
            out.events.append(("edit-update",))
        while True:
            out.events.append(("pump",))
            clock.advance(1)
            if clock("mac") >= deadline:
                break
    out.events.append(("pump",))
    clock.advance(1)
    s["main_cycle_phase"] = (s["main_cycle_phase"] + 1) % 64
    out.events.append(("yard-stamp", stamp))
