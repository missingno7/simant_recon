"""Observe fresh-game presentation incidence in the existing DOSBox-X ideal oracle.

This adds read-only instruction observations to oracle.ideal, not guest rules.
Run with --help; raw game-derived data belongs under ignored build/.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import struct
import subprocess
import sys

from capstone import Cs, CS_ARCH_X86, CS_MODE_16
from oracle import capture, decode, events, ideal, semantic
from oracle.build_observer import replace_once
from tools import exe, functions

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]

# These are observations, not injected values. Widths are checked against the
# canonical data registry before being bound to the original image.
GROUPS = {
    "spider-speech": "SpidBalloonTicks WantSpiderBalloon spider_message_variant LastSMode",
    "ant-speech": "BFightBalloonTicks RFightBalloonTicks EggBalloonTicks QueenBalloonTicks RestBalloonTicks FightBalloonCnt EggBalloonCnt QueenBalloonCnt RestBalloonCnt WantBFightBalloon WantRFightBalloon WantEggBalloon WantQueenBalloon WantRestBalloon",
    "yard-swarms": "SwarmCentX SwarmCentY SwarmXB SwarmYB SwarmXR SwarmYR",
    "yard-human-message": "BoyMessOn",
    "ribbons-and-colony-redraw": "editMessage mapMessage ColonyUpdateFlag",
    "view-commands": "MapPlane OldMapPlane MapMode YardMode MapPnt AMapPnt BMapPnt RMapPnt",
    "tutorial-observations": "TutLesson LessonTemp MeHealth",
    "terrain-resource-setup": "TERRAINset Barrier",
    "cat-view-branch": "CatOn CatCycle CatX CatY DogX DogY DogDir BoyHere",
    "cat-clock": "CatOn CatDelay",
    "bird-and-dog-audio": "DogBarkDelay",
    "bird-clock": "BirdOn BirdDelay SwarmCntB SwarmCntR",
    "human-text-and-audio": "BoyHere BoyIsMowing BoyMessOn BoyMsgOffset BoyMsgCnt",
    "music-service-and-irq": "LastThemeTime LastThemeSong",
    "input-and-controls": "MeCmd MeMode MeMoveMe MeGoalX MeGoalY MeGoalPlane MeType GamePaused",
    "score-dialog": "OverallScore",
}
WATCH = {
    "DrawSpider": "spider-speech", "DrawCurBalloons": "ant-speech",
    "DrawSwarm": "yard-swarms", "DrawSimKid": "yard-human-message",
    "edit_render_viewport": "ribbons-and-colony-redraw",
    "map_render_immediate": "ribbons-and-colony-redraw",
    "yard_update_message": "ribbons-and-colony-redraw",
    "Draw_SimYard": "ribbons-and-colony-redraw",
    **{n: "view-commands" for n in ("SetMapPlane", "SetYardMode", "SetEditMode", "SetMapModeAnt", "edit_scroll_and_redraw", "BoundEditPosition")},
    "GiveLesson": "tutorial-observations", "LessonDone": "tutorial-observations",
    "OverlayTileSet": "terrain-resource-setup", "OverlayOutsideTiles": "terrain-resource-setup",
    "edit_load_terrain_tiles": "terrain-resource-setup",
    "SimCat": "cat-clock", "MakeBark": "bird-and-dog-audio", "SimBird": "bird-clock",
    "SimKidOutside": "human-text-and-audio", "SimKidInside": "human-text-and-audio",
    "DrawMower": "human-text-and-audio", "TryAntTheme": "music-service-and-irq",
    **{n: "input-and-controls" for n in ("ProcCasteEvent", "ProcModeEvent", "ProcYardEvent", "PlaceQueenInYard", "YardArea", "SetPause", "ProcEditEvent", "YellowCommand", "input_dispatch_game_key")},
    "ScoreDialog": "score-dialog", "DrawBalloons": "balloon-composite",
    "AnimYellowFight": "yellow-fight-animation", "AnimYellowInsane": "yellow-insane-animation",
    "YellowBirth": "birth-animation", "DrawSimPayoff": "full-game-payoff-view",
    "EndGameDialog": "outcome-commands", "NewGame": "outcome-commands", "MenuQuit": "outcome-commands",
}
META = "CurGameType GameSpeed GamePaused MapPlane MapMode YardMode RainOn MePlane MeLocX MeLocY MeType MeDir MeHealth MeNestStarted GameTime CurYardPnt OptionStates".split()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def fields():
    symbols = read(ROOT / "layout/symbols.json")["data"]
    # Authoritative definitions carry object extent, unlike the address map.
    from oracle.snapshot import records
    inventory = read(ROOT / "evidence/semantic/declarations/inventory.json")
    sizes = {name: extent for name, (_, extent, _) in records().items()}
    for row in inventory["declarations"]:
        if row.get("role") != "definition" or row["name"] in sizes:
            continue
        typ = row["type"]
        if typ["kind"] == "pointer":
            sizes[row["name"]] = 4
        elif typ["kind"] == "scalar":
            sizes[row["name"]] = 4 if "long" in typ["name"] else 1 if "char" in typ["name"] else 2
    names = sorted(set(META + [n for group in GROUPS.values() for n in group.split()]))
    result = {}
    for name in names:
        row = symbols[name]
        size = sizes[name]
        if not isinstance(size, int) or not 1 <= size <= 256:
            raise ValueError(f"Unexpected observed extent: {name} {size}")
        result[name] = (16 * row["seg"] + row["off"], size)
    return result


def extension(out):
    inputs = ideal.extension(out)
    observer = out / ideal.OBSERVER.name
    source = observer.read_text(encoding="utf-8")
    source = replace_once(source, "static void SemanticLogDispatch(", """static std::vector<SemanticSpan> incidence_fields;
static std::map<std::string, std::pair<uint32_t, std::string>> incidence_guards;
static FILE *incidence_events = nullptr;
static void SemanticLogDispatch(""")
    source = replace_once(source, '        } else if (tag == "RNG") {', '''        } else if (tag == "IFIELD") {
            SemanticSpan field;
            config >> std::hex >> field.address >> field.length;
            if (!field.length || field.address + field.length >= 0xa0000) abort();
            incidence_fields.push_back(field);
        } else if (tag == "IGUARD") {
            std::string label, signature;
            uint32_t address;
            config >> label >> std::hex >> address >> signature;
            incidence_guards[label] = {address, signature};
        } else if (tag == "RNG") {''')
    source = replace_once(source, '        if (match) fprintf(semantic_log,', '''        const auto guard = incidence_guards.find(site.name);
        if (guard != incidence_guards.end()) {
            const auto &signature = guard->second.second;
            for (size_t j = 0; j < signature.size(); j += 2)
                if (mem_readb(guard->second.first + (uint32_t)(j / 2)) != strtoul(signature.substr(j, 2).c_str(), nullptr, 16)) {
                    match = false;
                    break;
                }
        }
        if (match) fprintf(semantic_log,''')
    source = replace_once(source, '        if (match) fprintf(semantic_log,', '''        if (match) {
            if (!incidence_events) incidence_events = fopen("incidence-events.bin", "wb");
            if (!incidence_events) abort();
            uint32_t header[] = {semantic_step, semantic_s_draws, semantic_r_draws};
            if (fwrite(header, sizeof(header), 1, incidence_events) != 1) abort();
            for (const auto &field : incidence_fields) SemanticWrite(incidence_events, field.address, field.length);
            if (site.name.compare(0, 5, "anim.") == 0) {
                static unsigned serial;
                auto path = "animation." + std::to_string(++serial) + "." + site.name + ".bin";
                FILE *image = fopen(path.c_str(), "wb");
                if (!image) abort();
                for (const auto &span : semantic_spans) SemanticWrite(image, span.address, span.length);
                if (fclose(image)) abort();
            }
        }
        if (match) fprintf(semantic_log,''')
    source = replace_once(source, '        if (fclose(semantic_frames) || fclose(semantic_log)) abort();',
                          '        if (incidence_events && fclose(incidence_events)) abort();\n'
                          '        if (fclose(semantic_frames) || fclose(semantic_log)) abort();')
    observer.write_text(source, encoding="utf-8")
    inputs[str(Path(__file__).resolve())] = ideal.ideal_build.sha(Path(__file__))
    return inputs


def sites(base, *, control_endpoints=False):
    """Bind every marker to whole instructions in the immutable original image."""
    effects = read(HERE / "effects.json")["effects"]
    census = read(HERE.parent / "execution-model/rng.json")
    consumers = defaultdict(list)
    for row in census["consumers"]:
        consumers[row["caller"], row["callee"]].append(row["citation"]["line"])
    wanted = {(s["caller"], s["line"], s["callee"]): e["id"]
              for e in effects for s in e.get("rng_sites", [])}
    original = exe.load()
    decoder = Cs(CS_ARCH_X86, CS_MODE_16)
    rows, bindings = [], {}

    def relocated_bytes(unit, address, binary):
        result = bytearray(binary)
        relocs = original.relocs if unit == "root" else original.sections[int(unit[1:])].relocs
        for segment, offset in relocs:
            relative = segment * 16 + offset - address
            if 0 <= relative < len(result) - 1:
                result[relative:relative + 2] = ((int.from_bytes(result[relative:relative + 2], "little") + base // 16) & 65535).to_bytes(2, "little")
        return result

    def add(address, label, binary, **metadata):
        ins = next(decoder.disasm(binary, address), None)
        if ins is None or bytes(ins.bytes) != binary:
            raise ValueError(f"Not one complete instruction: {label}")
        fn = metadata.get("caller", metadata.get("function", "main"))
        f = functions.get(fn)
        relocated = relocated_bytes(f["unit"], address, binary)
        rows.append(f"DRAW {base + address:X} {label} {relocated.hex()}")
        start = f["seg"] * 16 + f["off"]
        guard = original.read(f["unit"], start, min(96, f["size"]))
        rows.append(f"IGUARD {label} {base + start:X} {relocated_bytes(f['unit'], start, guard).hex()}")
        bindings[label] = dict(address=f"{address:X}", bytes=binary.hex(), unit=f["unit"],
                               guard_address=start, guard_bytes=guard.hex(), **metadata)

    for edge in census["original_edges"]:
        caller, callee = edge["caller"], edge["callee"]
        source_lines = consumers[caller, callee]
        chosen = {line: wanted[caller, line, callee] for line in source_lines
                  if (caller, line, callee) in wanted}
        if not chosen:
            continue
        addresses = sorted(edge["sites"], key=lambda s: int(s.split(":")[1], 16))
        if len(addresses) == len(source_lines):
            assignments = [chosen.get(line) for line in source_lines]
        elif len(set(chosen.values())) == 1 and len(chosen) == len(set(source_lines)):
            # RRand's two expressions / YellowDeath's merged branches belong
            # to the same family; no invented one-to-one line correspondence.
            assignments = [next(iter(chosen.values()))] * len(addresses)
        else:
            raise ValueError(f"Ambiguous source/call-site assignment: {edge}")
        for index, (site, family) in enumerate(zip(addresses, assignments, strict=True)):
            if family is None:
                continue
            unit, relative = site.split(":")
            address = int(relative, 16)
            add(address, f"rng.{caller}.{relative}", original.read(unit, address, 5),
                family=family, caller=caller, callee=callee, original_site=site,
                stream="R" if callee == "RRand" else "S",
                source_line=source_lines[index] if len(addresses) == len(source_lines) else None)
    for name, family in WATCH.items():
        f = functions.get(name)
        begin = f["seg"] * 16 + f["off"]
        body = list(decoder.disasm(original.read(f["unit"], begin, f["size"]), begin))
        # The existing snapshot prefix also observes active control transactions.
        # It requests span dumps only; it does not invoke an animation.
        prefix = "anim" if name in ("AnimYellowFight", "AnimYellowInsane", "YellowBirth") or (control_endpoints and family == "input-and-controls") else "fn"
        add(begin, f"{prefix}.{name}.enter", bytes(body[0].bytes), family=family, function=name, phase="enter")
        for ins in body:
            if ins.mnemonic == "retf":
                add(ins.address, f"{prefix}.{name}.return.{ins.address:X}", bytes(ins.bytes),
                    family=family, function=name, phase="return")
    # Natural outer-loop admissions, observed without suppressing any draw.
    f = functions.get("main")
    begin = f["seg"] * 16
    body = {i.address: i for i in decoder.disasm(original.read(f["unit"], begin + f["off"], f["size"]), begin + f["off"])}
    for offset, label in ((0x1ab, "outer"), (0x22b, "redraw")):
        add(begin + offset, "loop." + label, bytes(body[begin + offset].bytes), family="redraw-clock")
    return rows, bindings


def recipe(profile):
    if profile in ("quick-long", "full-yard"):
        doc = read(ROOT / "oracle/scenarios/event-long.json")
        if profile == "full-yard":
            doc["commands"][3] = {"at_ms": 15000, "command": "new_game", "game": "full", "dos": {"dos_route": "keyboard_center", "confirm_ms": 2000}}
            doc["commands"][-1]["when"]["step"] = 1536
            doc["commands"].insert(-1, {"command": "open_view", "view": "yard", "when": {"event": "step", "step": 48}})
        return doc
    if profile == "full-views":
        doc = read(ROOT / "evidence/semantic/scheduling/full-views.json")
        doc["commands"][-1]["when"]["step"] = 512
        return doc
    name = {"full-play": "full-game", "experiment": "experiment", "interactive": "interactive-play"}[profile]
    cutoff = 190000 if profile == "interactive" else 90000
    commands = []
    # Preserve the corpus's physical transitions; only replace its safety exit
    # and remove the long tail of unconditional Enter presses.
    for line in (ROOT / f"dos/scenarios/{name}.scr").read_text().splitlines():
        parts = line.split("#")[0].split()
        if not parts or int(parts[0]) > cutoff or parts[1] == "exit":
            continue
        at, op, *args = parts
        if op in ("key", "keydown", "keyup"):
            commands.append(dict(at_ms=int(at), command="dos_key", key=args[0],
                                 **({"transition": op} if op != "key" else {})))
        elif op == "mouse_move":
            commands.append(dict(at_ms=int(at), command="dos_pointer", delta=list(map(int, args))))
        elif op == "mouse_button":
            commands.append(dict(at_ms=int(at), command="dos_pointer", button=("left", "right", "middle")[int(args[0])], transition=args[1]))
        else:
            raise ValueError(f"Unsupported corpus operation {op}")
    commands.append({"command": "end_replay", "when": {"event": "step", "step": 2000 if profile == "interactive" else 1000}})
    return {"schema": "simant-commands-v2", "commands": commands}


def run_one(out, observer, profile, seed, sound, scalar_controls=False):
    out.parent.mkdir(parents=True, exist_ok=True)
    commands = out.with_suffix(".commands.json")
    capture.write_json(commands, recipe(profile))
    old = semantic.config_text
    field_map = fields()
    bindings = None

    def config(image, base, plan, frames, limit, transitions, conditions, report):
        nonlocal bindings
        text = old(image, base, plan, frames, limit, transitions, conditions, report)
        # Replace the small legacy draw set with the authenticated family sites.
        text = "\n".join(line for line in text.splitlines() if not line.startswith("DRAW ")) + "\n"
        rows, bindings = sites(base, control_endpoints=not scalar_controls and profile in ("full-play", "experiment", "interactive"))
        capture.write_json(out / "incidence-binding.json", {"fields": field_map, "sites": bindings})
        rows += [f"IFIELD {base + address:X} {size:X}" for address, size in field_map.values()]
        return text + "\n".join(rows) + "\n"

    semantic.config_text = config
    try:
        receipt = semantic.record(out, semantic=commands, observer=observer,
                                  seeds=seed, sound_off=not sound, host_seconds=240,
                                  max_steps=10000, full_every=256)
    finally:
        semantic.config_text = old
    capture.write_json(out / "incidence-binding.json", {"fields": field_map, "sites": bindings})
    (out / "commands.json").write_bytes(commands.read_bytes())
    return dict(profile=profile, seed=seed, sound=sound, directory=str(out.relative_to(ROOT)), receipt=receipt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-observer", type=Path)
    parser.add_argument("--observer", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--profiles", nargs="+", default=["quick-long", "full-yard", "full-views", "full-play", "experiment", "interactive"])
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--one", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--seed", nargs=2, type=int)
    parser.add_argument("--sound", type=int, choices=(0, 1))
    parser.add_argument("--scalar-controls", action="store_true", help="Observe control scalar fields only (for the read-only snapshot repeat control)")
    args = parser.parse_args()
    if args.build_observer:
        ideal.ideal_build.build(args.build_observer.resolve(), extension=extension)
        return
    if args.one:
        print(json.dumps(run_one(args.out.resolve(), args.observer.resolve(), args.profiles[0], tuple(args.seed), args.sound, args.scalar_controls)))
        return
    args.out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(20261205)
    seeds = [(s, rng.getrandbits(32)) for s in rng.sample(range(1, 65536), args.samples)]
    jobs = [(profile, index, seed, sound) for profile in args.profiles for index, seed in enumerate(seeds) for sound in (0, 1)]

    def job(item):
        profile, index, seed, sound = item
        out = args.out / f"{profile}-{index}-sound{sound}"
        with out.with_suffix(".log").open("w") as log:
            command = [sys.executable, "-m", "evidence.semantic.presentation.incidence", "--one", "--out", str(out), "--observer", str(args.observer), "--profiles", profile, "--seed", *map(str, seed), "--sound", str(sound)]
            if args.scalar_controls:
                command.append("--scalar-controls")
            status = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, timeout=420).returncode
        print(f"{out.name}: {'complete' if not status else 'FAILED'}", flush=True)
        return dict(profile=profile, seed=seed, sound=sound, directory=str(out), status=status)

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(job, jobs))
    capture.write_json(args.out / "cohort.json", results)


if __name__ == "__main__":
    main()
