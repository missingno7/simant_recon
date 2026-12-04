"""Project DOS observations into the public snapshot vocabulary."""
from functools import lru_cache

from dos.acceptance import save_schema

ANT = "ant-model"
WORLD = "world-model"
YARD = "yard-model"
PLANES = {"surface": "A", "black_nest": "B", "red_nest": "R"}
DIRECTIONS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
SURFACE_TRAIL_MODES = {0, 1, 2, 3, 4, 5, 14, 15}
SOURCE_EVIDENCE = {
    "CasteAuto": ("colony_controls.c", "ProcCasteEvent"),
    "casteLevels": ("colony_controls.c", "cvtLevels2IdealCaste"),
    "casteSetLevels": ("colony_controls.c", "ProcCasteEvent"),
    "modeSetLevels": ("colony_controls.c", "ProcModeEvent"),
    "YMapPnt": ("view_commands.c", "XferPatch"),
    "CurEditMode": ("view_commands.c", "SetEditMode"),
    "ShowPercentCaste": ("colony_controls.c", "initControls"),
    "ShowPercentMode": ("colony_controls.c", "initControls"),
}


@lru_cache(maxsize=1)
def records():
    rows = save_schema()
    if len(rows) != 307:
        raise ValueError(f"expected 307 DOS SaveRec entries, found {len(rows)}")
    return {name: (offset, length, size) for _, offset, length, size, name in rows}


def evidence(model, record):
    if record in SOURCE_EVIDENCE:
        file, anchor = SOURCE_EVIDENCE[record]
        return {"file": f"../../src/ui/{file}", "record": anchor}
    return {"file": f"../../evidence/semantic/{model}/fields.json", "record": record}


def documented(schema, model, name, role):
    return {**schema, "x-role": role, "x-evidence": evidence(model, name)}


def obj(fields):
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def array(items, length=None):
    spec = {"type": "array", "items": items}
    if length is not None:
        spec.update(minItems=length, maxItems=length)
    return spec


def integer(bits, signed=False):
    return {"type": "integer", "minimum": -(1 << (bits - 1)) if signed else 0,
            "maximum": (1 << (bits - signed)) - 1}


def nullable(schema):
    return {"anyOf": [schema, {"type": "null"}]}


class Field:
    def __init__(self, symbol, model, encoding="i16", shape=(), *, memory=False,
                 presentation=False, order=None):
        self.symbol = symbol
        self.width = int(encoding[1:]) // 8
        self.signed = encoding[0] == "i"
        self.shape = shape
        self.memory = memory
        spec = integer(self.width * 8, self.signed)
        for length in reversed(shape):
            spec = array(spec, length)
        role = "presentation_only" if presentation else "simulation"
        self.schema = documented(nullable(spec) if memory else spec, model, symbol, role)
        if memory:
            self.schema["x-availability"] = "live_memory"
        if order:
            self.schema["description"] = order

    @property
    def length(self):
        length = self.width
        for dim in self.shape:
            length *= dim
        return length

    def read(self, source):
        data = source.get(self.symbol)
        if data is None and self.memory:
            return None
        if data is None or len(data) != self.length:
            raise ValueError(f"{self.symbol}: expected {self.length} bytes")
        values = (int.from_bytes(data[i:i + self.width], "little", signed=self.signed)
                  for i in range(0, len(data), self.width))

        def shape(dimensions):
            if dimensions:
                return [shape(dimensions[1:]) for _ in range(dimensions[0])]
            return next(values)

        return shape(self.shape)


def fields(model, **names):
    return {key: Field(symbol, model) for key, symbol in names.items()}


def grid(symbol, width, height, order, *, memory=False):
    return Field(symbol, WORLD, "u8", (width, height), order=order, memory=memory)


def plane_grids(prefix, *, memory=False):
    return {plane: grid(prefix + suffix, 128 if suffix == "A" else 64, 64,
                        "[x][y] in tiles. y is the inner axis.", memory=memory)
            for plane, suffix in PLANES.items()}


def colony(suffix, color, egg_location, queen_count):
    return {
        **fields(ANT, population=suffix + "popT", health="Health" + suffix,
                 food_eaten="EatCount" + suffix, strategic_mode="StrategicMode" + suffix,
                 yard_colony_total="ColonyTotal" + color),
        "food": Field("Food" + suffix, WORLD),
        "population_by_caste": Field("CastePop" + suffix, ANT, "i16", (6,)),
        "population_by_mode": Field("ModePop" + suffix, ANT, "i16", (6,)),
        "queen_and_eggs": {
            **fields(ANT, queens=queen_count, stored_queens="QueenStorage" + suffix,
                     flight_cooldown="FlyAway" + suffix),
            "last_egg_tile": Field(egg_location, ANT, "i16", (2,), order="[x, y]"),
        },
    }


def history():
    return {
        **fields(YARD, count="HistCnt", next_slot="HistStart"),
        **{key: Field(symbol, YARD, "i16", (64,), order="History ring slot order.")
           for key, symbol in {
               "black_expired": "H_ADead", "black_food": "H_BFood",
               "black_health": "H_BHeal", "black_population": "H_BPop",
               "black_killed": "H_FDead", "surface_food": "H_FoodA",
               "black_eaten": "H_PDead", "red_food": "H_RFood",
               "red_health": "H_RHeal", "red_population": "H_RPop",
           }.items()},
    }


PHEROMONES = {
    key: grid(symbol, 64, 32, "[surface_x >> 1][surface_y >> 1].")
    for key, symbol in {
        "alarm": "PherMapA", "black_homing": "PherMapBN", "red_homing": "PherMapRN",
        "black_trail": "PherMapBT", "red_trail": "PherMapRT",
    }.items()
}

TREE = {
    "world": {
        "terrain": plane_grids("Map"),
        "life": plane_grids("Life", memory=True),
        "pheromones": {"surface": PHEROMONES},
        "nest_exit_distance": {p: grid("ExitMap" + s, 64, 64, "[x][y] in tiles.")
                               for p, s in PLANES.items() if s != "A"},
        "nest_holes": {p: Field("HoleMap" + s, WORLD, "u8", (64,))
                       for p, s in PLANES.items() if s != "A"},
        **fields(WORLD, terrain_set="TERRAINset", surface_food="FoodA",
                 water_table="WaterTable", barrier_tile="Barrier"),
        "last_food_drop": Field("LastFoodDrop", WORLD, "i16", (2,), order="[x, y]"),
        "next_food_threshold": Field("NextFeed", ANT),
    },
    "colonies": {
        "black": colony("B", "Black", "LastBlackEgg", "BlkQueens"),
        "red": colony("R", "Red", "LastRedEgg", "RedQueens"),
        "defender_target": fields(ANT, x="FuzLocX", y="FuzLocY"),
        "red_initiator": fields(ANT, x="RedLocX", y="RedLocY", plane="RedPlane",
                                goal_x="RedDestX", goal_y="RedDestY", task="RedTask",
                                initialized="RedInitOn"),
        "allocation": {
            "caste": Field("casteLevels", ANT, "u16", (3,), order="[reproductive, worker, soldier]."),
            "mode": Field("modeLevels", ANT, "u16", (3,), order="[forage, dig, nest]."),
            "caste_presets": Field("casteSetLevels", ANT, "u16", (4, 3)),
            "mode_presets": Field("modeSetLevels", ANT, "u16", (4, 3)),
            "ideal_caste": Field("IdealCaste", ANT, "i16", (4,), order="[worker, soldier, male, new queen]."),
            **fields(YARD, automatic_caste="CasteAuto"),
            **fields(ANT, automatic_mode="ModeAuto"),
        },
    },
    "player": {
        **fields(ANT, x="MeLocX", y="MeLocY", plane="MePlane", direction="MeDir", caste="MeType",
                 colony="MeColor", mode="MeMode", command="MeCmd", moving="MeMoveMe",
                 health="MeHealth", health_countdown="MeHealthCntDwn", scent="MeScent",
                 goal_x="MeGoalX", goal_y="MeGoalY", goal_plane="MeGoalPlane",
                 target_slot="MeTargIndex", target_life="MeTargLife",
                 target_x="MeTargLifeX", target_y="MeTargLifeY", target_plane="MeTargLifePlane",
                 last_x="MeLastX", last_y="MeLastY", carrying_egg="MeEggCarried",
                 egg="MeEgg", nest_started="MeNestStarted", steps="MeSteps",
                 drop_alarm="MeDropAlarm", started_fight="MeStartedFight", wants_food="MeWantFood",
                 special_mode="MeSMode", warning_health="MeWarnHealth", died="YellowDied"),
    },
    "creatures": {
        "spider": fields(YARD, x="SpidX", y="SpidY", direction="SpidDir", present="SpidOn",
                         mode="SMode", animation_phase="Scycle", scan_phase="Scycle2",
                         target="Starg", target_life="StargLife", revenge="SpidRevenge",
                         chase="ChaseSpid", death_count="DeathCnt", eat_count="EatCnt",
                         burp_count="SpidBurpCnt", user_x="SuserX", user_y="SuserY",
                         reverse="RevSpider"),
        "bird": {**fields(YARD, x="BirdX", y="BirdY", goal_x="BirdGoalX", goal_y="BirdGoalY",
                          active="BirdOn", frame="BirdFrame"), "deadline": Field("BirdDelay", YARD, "i32")},
        "cat": {**fields(YARD, x="CatX", y="CatY", direction="CatDir", active="CatOn",
                         frame="CatFrame", cycle="CatCycle"), "deadline": Field("CatDelay", YARD, "i32")},
        "dog": {**fields(YARD, x="DogX", y="DogY", pixel_x="DogPx", pixel_y="DogPy",
                         direction="DogDir", frame="DogFrame", turn_count="DogTurnCnt"),
                "bark_deadline": Field("DogBarkDelay", YARD, "i32")},
        "boy": fields(YARD, x="BoyX", y="BoyY", pixel_x="BoyPx", pixel_y="BoyPy",
                       direction="BoyDir", frame="BoyFrame", present="BoyHere",
                       mowing="BoyIsMowing", wait="BoyWait", turn_count="BoyTurnCnt",
                       stand_count="BoyStandCnt", script_node="NodeNum", script_sample="NodeCnt"),
        "foot": fields(YARD, x="FootX", y="FootY", present="FootHere", toggle="FootTog"),
        "ant_lions": {
            **fields(YARD, limit="LionIndex", ants_eaten="AntsEatenByLions"),
            **{name: Field("LionList" + letter, YARD, "u8", (10,))
               for name, letter in {"x": "X", "y": "Y", "mode": "M", "phase": "T", "scratch": "S"}.items()},
        },
        "pillar": {
            **fields(YARD, x="PillarX", y="PillarY", direction="PillDir",
                     present="PillarState", phase="PillarSeg"),
            "covered_tiles": Field("PillarMap", YARD, "i16", (6,)),
        },
        "sow_bugs": {name: Field(symbol, YARD, "i16", (3,))
                     for name, symbol in {"x": "SowX", "y": "SowY", "direction": "SowDir",
                                          "covered_tile": "SowSave"}.items()},
    },
    "yard": {
        "active_patch": Field("CurYardPnt", YARD, "i16", (2,), order="[x, y]"),
        "viewed_patch": Field("YMapPnt", YARD, "i16", (2,), order="[x, y]"),
        "generation_seeds": Field("YMapSeeds", YARD, "u16", (16, 12), order="[y][x] in yard patches."),
        **{key: Field("YMapPop" + suffix, YARD, "u8", (12, 16), order="[x][y] in yard patches.")
           for key, suffix in {"black_populations": "B", "red_populations": "R"}.items()},
        **fields(YARD, house_colonies="HouseColonies", for_sale="ForSaleState",
                 colony_update="ColonyUpdateFlag", rain_on="RainOn", rain_count="RainCnt",
                 mower_x="MowX", mower_y="MowY", last_mowed_patch_x="LastMowX",
                 last_mowed_patch_y="LastMowY"),
        "swarm": {
            **fields(YARD, center_x="SwarmCentX", center_y="SwarmCentY"),
            **{color: {
                **fields(YARD, count="SwarmCnt" + suffix, delay="SwarmDelay" + suffix),
                "x": Field("SwarmX" + suffix, YARD, "i8", (50,)),
                "y": Field("SwarmY" + suffix, YARD, "i8", (50,)),
            } for color, suffix in {"black": "B", "red": "R"}.items()},
        },
    },
    "history": history(),
    "score": {
        "overall": Field("OverallScore", YARD, "i32"),
        **{color: {
            **fields(YARD, colonies_started=suffix + "ColoniesStarted",
                     colonies_killed=suffix + "ColoniesKilled"),
            "tiles_dug": Field("TilesDug" + suffix, WORLD),
            **{event: Field(suffix + tail, ANT, "i32") for event, tail in
               {"ants_eaten": "AntsEaten", "ants_expired": "AntsExpired", "ants_killed": "AntsKilled"}.items()},
        } for color, suffix in {"black": "B", "red": "R"}.items()},
        "black_eggs_laid": Field("TotalEggsLaidB", ANT, "i32"),
        "black_eggs_died": Field("TotalEggsDiedB", ANT, "i32"),
    },
    "game": {
        **fields(YARD, type="CurGameType", edit_mode="CurEditMode", tool="CurGameTool",
                 experiment_tool="CurExpTool", map_mode="MapMode", viewed_plane="MapPlane",
                 yard_mode="YardMode", over="IsGameOver", black_won="BlackWon"),
        **fields(ANT, black_lost="BlackLost", red_lost="RedLost", patch_transfer="JustXfered"),
        "tutorial": fields(YARD, lesson="TutLesson", given="TutGiven", polls="TutHowLong",
                           lesson_state="LessonTemp", phase="TutorCnt"),
    },
    "options": {
        **fields(YARD, paused="GamePaused", speed="GameSpeed"),
        **fields(ANT, always_healthy="AlwaysHealthy", never_hungry="NeverHungry", invincible="Invincible"),
    },
    "clocks": {
        "game_time": Field("GameTime", YARD, "u32"),
        "cycle": Field("Cycle", ANT),
        "yard_cycle": Field("YardCycle", YARD),
    },
    "presentation": {
        "player_sprite_base": Field("MeBase", ANT, presentation=True),
        "show_caste_percent": Field("ShowPercentCaste", YARD, presentation=True),
        "show_mode_percent": Field("ShowPercentMode", YARD, presentation=True),
    },
}

OPTION_NAMES = ("auto_center", "music", "sound_effects", "event_dialogs", "feedback", "silly_sounds")


def decode_tree(tree, source):
    return {name: field.read(source) if isinstance(field, Field) else decode_tree(field, source)
            for name, field in tree.items()}


def memory_fields(tree):
    for field in tree.values():
        if isinstance(field, dict):
            yield from memory_fields(field)
        elif field.memory:
            yield field


def unpack_type(packed):
    caste = (packed >> 3) & 15
    return {"colony": "red" if packed & 128 else "black", "caste": caste,
            "direction": DIRECTIONS[packed & 7] if caste else None,
            "egg_age": packed & 7 if not caste else None}


def ant_lists(source):
    planes = {}
    for plane, suffix in PLANES.items():
        limit = int.from_bytes(source["ListIndex" + suffix], "little", signed=True)
        columns = [source[suffix + "list" + name] for name in "XYTMS"]
        if not 0 <= limit <= min(map(len, columns)):
            raise ValueError(f"{plane} ant slot bound {limit} exceeds the available list")
        slots = []
        for x, y, packed, mode, raw in zip(*(column[:limit] for column in columns)):
            if not packed:
                slots.append(None)
                continue
            scratch = {"value": raw, "meaning": "unresolved", "winner": None,
                       "nesting_phase": None, "carried_egg_age": None}
            ant = unpack_type(packed)
            fight_frame = None
            if mode == 10:
                scratch.update(meaning="fight_winner", winner=unpack_type(raw))
                ant["direction"] = None
                fight_frame = packed & 7
            elif (plane == "black_nest" and mode == 1 and ant["colony"] == "black"
                  and ant["caste"] in (1, 2)):
                scratch.update(meaning="black_nesting", nesting_phase=raw >> 3)
                if ant["caste"] == 1:
                    scratch["carried_egg_age"] = raw & 7
            elif mode == 6 and plane in ("surface", "black_nest"):
                scratch["meaning"] = "possible_recruitment_cell"
            elif plane == "surface" and mode in SURFACE_TRAIL_MODES:
                scratch["meaning"] = "possible_surface_scent"
            slots.append({"plane": plane, "x": x, "y": y, "mode": mode,
                          **ant, "fight_frame": fight_frame, "scratch": scratch})
        planes[plane] = slots
    return planes


def project(source, *, phase="memory", tick=None, runtime=None):
    snapshot = {"schema": "simant-snapshot-v1", "phase": phase, "tick": tick,
                "ants": ant_lists(source), **decode_tree(TREE, source)}
    options = source["OptionStates"]
    snapshot["options"].update({name: int.from_bytes(options[2 * i:2 * i + 2], "little", signed=True)
                                for i, name in enumerate(OPTION_NAMES)})
    player = snapshot["player"]
    player["caste"] = (player["caste"] >> 3) & 15
    player["colony"] = "red" if player["colony"] & 128 else "black"
    runtime = runtime or {}
    for group, items in LIVE.items():
        values = {name: runtime.get(name) for name in items}
        snapshot.setdefault(group, {}).update(values)
    return snapshot


EXEC = "../../evidence/semantic/execution-model/"
LIVE = {
    "clocks": {
        "outer_iteration": (32, EXEC + "schedule.json", "main_iteration_count"),
        "outer_phase": (16, EXEC + "schedule.json", "main_cycle_phase"),
        "software_tick": (32, EXEC + "schedule.json", "TickCount"),
        "bios_tick": (32, EXEC + "schedule.json", "BIOS tick"),
    },
    "rng": {
        "simulation_lfsr": (16, EXEC + "rng.json", "S stream"),
        "runtime_lcg": (32, EXEC + "rng.json", "R stream"),
    },
}


def snapshot_schema():
    def schema_for(tree):
        return {name: field.schema if isinstance(field, Field) else obj(schema_for(field))
                for name, field in tree.items()}

    properties = schema_for(TREE)
    properties["player"]["properties"]["caste"] = documented(integer(4), ANT, "MeType", "simulation")
    properties["player"]["properties"]["colony"] = documented(
        {"enum": ["black", "red"]}, ANT, "MeColor", "simulation")
    for group, items in LIVE.items():
        spec = properties.setdefault(group, obj({}))
        for name, (bits, file, record) in items.items():
            spec["properties"][name] = {
                **nullable(integer(bits)), "x-role": "simulation", "x-availability": "live_memory",
                "x-evidence": {"file": file, "record": record},
            }
            spec["required"].append(name)
    for i, name in enumerate(OPTION_NAMES):
        spec = properties["options"]
        spec["properties"][name] = documented(integer(16, True), YARD, f"OptionStates[{i}]", "simulation")
        spec["required"].append(name)

    ant_type = {
        "colony": documented({"enum": ["black", "red"]}, ANT, "ant.T.colony", "simulation"),
        "caste": documented(integer(4), ANT, "ant.T.caste", "simulation"),
        "direction": documented(nullable({"enum": list(DIRECTIONS)}), ANT,
                                "ant.T.direction_or_egg_age", "simulation"),
        "egg_age": documented(nullable(integer(3)), ANT, "ant.T.direction_or_egg_age", "simulation"),
    }
    scratch = obj({
        "meaning": {"enum": ["unresolved", "fight_winner", "black_nesting",
                             "possible_recruitment_cell", "possible_surface_scent"]},
        "value": integer(8), "winner": nullable(obj(ant_type)),
        "nesting_phase": nullable(integer(5)), "carried_egg_age": nullable(integer(3)),
    })
    scratch["x-evidence"] = [evidence(ANT, "ant.S." + item) for item in
                             ("fight_winner", "black_nesting_phase", "black_nesting_egg_age",
                              "surface_scent", "recruitment_cell")]
    properties["ants"] = obj({
        plane: {**array(nullable(obj({
            "plane": {"const": plane},
            "x": documented(integer(8), ANT, suffix + "listX", "simulation"),
            "y": documented(integer(8), ANT, suffix + "listY", "simulation"),
            "mode": documented(integer(8), ANT, suffix + "listM", "simulation"),
            **ant_type, "fight_frame": documented(nullable(integer(3)), ANT,
                                                   "ANT_MODE_FIGHT", "simulation"),
            "scratch": scratch,
        }))), "maxItems": 1000 if suffix == "A" else 500,
                "x-evidence": evidence(ANT, "ListIndex" + suffix)}
        for plane, suffix in PLANES.items()
    })
    properties["ants"]["description"] = "List slots up to each iteration bound. Null slots are tombstones."
    properties["ants"]["x-role"] = "simulation"
    return {"$schema": "https://json-schema.org/draft/2020-12/schema",
            "title": "SimAnt semantic snapshot v1",
            **obj({"schema": {"const": "simant-snapshot-v1"},
                   "phase": {"enum": ["save", "memory", "after_step"]},
                   "tick": {"description": "One-based observation ordinal within this replay.",
                            **nullable({"type": "integer", "minimum": 1})},
                   **properties}),
            "if": {"properties": {"phase": {"const": "after_step"}}},
            "then": {"properties": {"tick": {"type": "integer"}}},
            "else": {"properties": {"tick": {"type": "null"}}}}
