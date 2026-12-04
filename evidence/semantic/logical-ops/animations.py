"""Operation model for bounded animation fixtures on the surface and black nest.

The dig fixtures use isolated interior dirt, with zero adjacent exit
potential. General map building remains a world-model contract.
"""
from model import DIRECTIONS


PLAYER = ("MePlane", "MeLocX", "MeLocY", "MeType", "MeDir")


def frame(out, stage="frame", destination=None):
    s = out.state
    plane, x, y, kind, direction = (s[name] for name in PLAYER)
    map_name = "MapB" if plane == 2 else "MapA"
    values = (stage, plane, x, y, kind, direction, s["MeEgg"],
              s[life_field(plane)][cell(x, y)], s[map_name][cell(x, y)])
    if destination:
        dest_plane, dest_x, dest_y = destination
        values += (s[life_field(dest_plane)][cell(dest_x, dest_y)],)
    out.events.append(values)


def cell(x, y):
    return x * 64 + y


def tail(x, y, direction):
    dx, dy = DIRECTIONS[direction ^ 4]
    return x + dx, y + dy


def life_field(plane):
    return "LifeB" if plane == 2 else "LifeA"


def clear(s, plane, x, y, kind, direction):
    life = s[life_field(plane)]
    if life[cell(x, y)] == 255:
        life[cell(x, y)] = 0
    if kind == 0x60:
        index = cell(*tail(x, y, direction))
        if life[index] == 254:
            life[index] = 0


def dig(s, rng, x, y):
    index = cell(x, y)
    if not 0x20 <= s["MapB"][index] <= 0x2E:
        return False
    # The fixture domain has no adjacent dirt, no exit seed and no
    # shaft or cross-nest admission. Check the boundary on the model.
    if not (1 <= x <= 62 and 2 <= y <= 53):
        raise ValueError("Animation dig fixture must use interior black nest")
    if any(s["MapB"][cell(x + dx, y + dy)] >= 0x20 for dx, dy in DIRECTIONS[::2]):
        raise ValueError("Animation dig fixture must use an isolated dirt cell")
    s["MapB"][index] = rng.mask(8)
    s["TilesDugB"] += 1
    s["TileTotXB"] += x
    s["TileTotYB"] += y
    s["TileMassXB"] = s["TileTotXB"] // s["TilesDugB"]
    s["TileMassYB"] = s["TileTotYB"] // s["TilesDugB"]
    return True


def set_life(out, rng, plane, x, y, value):
    s = out.state
    s[life_field(plane)][cell(x, y)] = value
    if value > 0 and plane == 2 and dig(s, rng, x, y):
        out.sound(0x13, 0, 63)


def set_marker(out, rng, plane, x, y, kind, direction):
    set_life(out, rng, plane, x, y, 255)
    if kind == 0x60:
        set_life(out, rng, plane, *tail(x, y, direction), 254)
    out.state.update(zip(PLAYER, (plane, x, y, kind, direction), strict=True))


def move_marker(out, rng, plane, x, y, kind, direction):
    clear(out.state, *(out.state[name] for name in PLAYER))
    set_marker(out, rng, plane, x, y, kind, direction)


def wait_after(clock, deadline):
    while clock("mac") <= deadline:
        clock.delay(1)


def fight(out, rng, clock, args):
    s = out.state
    plane, x, y, direction, kind, cause = args
    keep_type = s["MeType"]
    set_marker(out, rng, *(s[name] for name in PLAYER))
    frame(out)
    music = s["OptionStates"][1]
    if cause == 0:
        count = 6
    else:
        count = (64 if music else 32) if clock.options.get("front") else 8
    if cause == 10:
        count = 32
    tile = s["MapA"][cell(x, y)]
    paint = 0x3B
    deadline = clock("mac")
    for _ in range(count):
        wait_after(clock, deadline)
        deadline = clock("mac") + 6
        if cause == 0 and rng.mask(2):
            out.sound(0x25, 0x32C8, 126)
        if cause == 10:
            out.sound(0x31, 0x55F0, 127)
            s["MapA"][cell(x, y)] = tile - 3 if rng.mask(2) else tile
        if 0 < cause < 10 and music and clock.options.get("song_done"):
            break
        if cause == 2:
            (s["MapB"] if plane == 2 else s["MapA"])[cell(x, y)] = paint
            paint = 0x3C if paint == 0x3D else paint + 1
        move_marker(out, rng, plane, x, y, kind, rng.mask(8))
        frame(out)
    if cause == 10:
        s["MapA"][cell(x, y)] = tile
    clear(s, plane, x, y, kind, s["MeDir"])
    s.update(zip(PLAYER, (plane, x, y, keep_type, direction), strict=True))


def direction_to(s, x, y, goal_x, goal_y):
    threshold = (x - goal_x) ** 2 + (y - goal_y) ** 2
    best = fallback = -1
    for i, (dx, dy) in enumerate(DIRECTIONS):
        nx, ny = x + dx, y + dy
        tile = s["MapB"][cell(nx, ny)]
        distance = (nx - goal_x) ** 2 + (ny - goal_y) ** 2
        if tile > 24 or distance >= threshold:
            continue
        if tile < 8 and s["LifeB"][cell(nx, ny)] == 0:
            best = i
        else:
            fallback = i
        threshold = distance
    return best if best >= 0 else fallback


def insanity(out, rng, clock, args):
    s = out.state
    plane, x, y, direction, kind = args
    origin_x, origin_y, keep_type = x, y, s["MeType"]
    set_marker(out, rng, *(s[name] for name in PLAYER))
    frame(out)
    count = 32 if clock.options.get("front") else 8
    deadline = clock("mac")
    for remaining in reversed(range(count)):
        wait_after(clock, deadline)
        deadline = clock("mac") + 3
        goal_x, goal_y = origin_x, origin_y
        if (x, y) == (origin_x, origin_y) and remaining:
            goal_y += rng.draw("RRand", 7) - 3
            goal_x += rng.draw("RRand", 7) - 3
        step = direction_to(s, x, y, goal_x, goal_y)
        if step >= 0:
            dx, dy = DIRECTIONS[step]
            x, y = x + dx, y + dy
        else:
            step = rng.mask(8)
        move_marker(out, rng, plane, x, y, kind, step)
        frame(out)
    clear(s, plane, x, y, kind, s["MeDir"])
    s.update(zip(PLAYER, (plane, origin_x, origin_y, keep_type, direction), strict=True))


def birth(out, rng, clock, args):
    s = out.state
    plane, x, y, kind, mode = args
    destination = (plane, x, y)
    keep_effects = s["OptionStates"][0]
    keep_type = s["MeType"]
    s["OptionStates"][0], s["MeMode"] = 0, 0
    if mode == 0:
        s["MeEgg"] = 1
        set_marker(out, rng, plane, x, y, 0, s["MeDir"])
    else:
        clear(s, *(s[name] for name in PLAYER))
        set_marker(out, rng, s["MePlane"], s["MeLocX"], s["MeLocY"], 0x60, s["MeDir"])
    frame(out, "edit-map-frame", destination)
    if mode:
        out.events.append(("song", 0x4E20, 126))
        clock("soft")
        set_life(out, rng, plane, x, y, 1)
        frame(out, "edit-map-frame", destination)
    s["OptionStates"][0] = keep_effects
    out.sound(0x1C, 0, 126)
    clock.delay(45)
    s.update(MeGoalPlane=s["MePlane"], MeLastX=s["MeLocX"], MeGoalX=s["MeLocX"],
             MeLastY=s["MeLocY"], MeGoalY=s["MeLocY"], MeCmd=0, MeMoveMe=0,
             MeDis=0, MePrevDis=0, MeSteps=0, MeCrazyCnt=-2,
             MeNestStarted=1, MeHealth=100, MeHealthCntDwn=0, MeWantFood=int(s["MeWarnHealth"] >= 100))
    if mode == 0:
        s["MeDir"] = 2 if keep_type == 0x60 else 6
    for age in range(2, 8):
        deadline = clock("mac") + 10
        if mode == 0:
            s["MeEgg"] = age
            set_marker(out, rng, s["MePlane"], s["MeLocX"], s["MeLocY"], 0, s["MeDir"])
        else:
            set_life(out, rng, plane, x, y, age)
        frame(out, destination=destination)
        while clock("mac") < deadline:
            if clock.options.get("event"):
                break
            clock.delay(1)
    out.sound(0x31, 0, 126)
    if mode == 0:
        set_marker(out, rng, s["MePlane"], s["MeLocX"], s["MeLocY"], kind, s["MeDir"])
    else:
        clear(s, *(s[name] for name in PLAYER))
        direction, queen_x, queen_y = s["MeDir"], s["MeLocX"], s["MeLocY"]
        tail_x, tail_y = tail(queen_x, queen_y, direction)
        for i, (qx, qy) in enumerate(((queen_x, queen_y), (tail_x, tail_y))):
            j = s["ListIndexB"]
            attribute = 0x60 + direction + 8 * i
            for column, value in zip("XYTMS", (qx, qy, attribute, 9, 0), strict=True):
                s["Blist" + column][j] = value
            s["ListIndexB"] += 1
            s["LifeB"][cell(qx, qy)] = attribute
        s["BlkQueens"] += 1
        s["CastePopB"][5] += 1
        set_marker(out, rng, s["MePlane"], x, y, kind, direction ^ 4)
        s["CastePopB"][1] += 1
        s["CastePopB"][4] -= 1
        s["BpopT"] += 1
    frame(out, destination=destination)
    out.events.append(("song", 0x4E21 if mode else 0x2AFD, 126))
    out.events.append(("birth-dialog", 0x238D, mode + 1))
