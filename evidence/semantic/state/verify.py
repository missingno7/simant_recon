"""Verify the state contracts and print derived coverage.

Optional --capture DIR --step N also checks the actual v1 export against
the census and validates the portable document. --report build/... writes
the generated class, reader and omission joins without any captured bytes.
--suite DIR checks occupancy, carrier, pursuit and transfer witnesses in logical-v2 captures.
"""
import argparse
import ast
import hashlib
from collections import Counter, defaultdict
from functools import cache
import json
from pathlib import Path
import re
import sys

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from oracle import capture, checkpoint, decode, portable_state as portable, snapshot

EVIDENCE = ROOT / "evidence/semantic"


def read(path):
    return json.loads(path.read_bytes())


def require(test, message):
    if not test:
        raise ValueError(message)


@cache
def lines(source):
    require(source.startswith(("src/", "oracle/")) and ".." not in Path(source).parts, source)
    return (ROOT / source).read_text(encoding="latin1").splitlines()


def contracts(registry):
    expected = {"gameplay", "presentation", "pending", "input", "rng", "schedule", "machine"}
    require(len(registry["classes"]) == 7 and set(registry["classes"]) == expected, "Class vocabulary")
    seen = {}
    for item in registry["objects"]:
        key = item["id"]
        require(key not in seen and item["class"] in expected and item["fields"] and item["contract"]
                and item["reads"], "Invalid object contract " + key)
        seen[key] = item["class"]
        for source, line, anchor in item["reads"]:
            text = lines(source)
            require(anchor.strip() and 1 <= line <= len(text) and anchor in text[line-1],
                    f"Stale {key} citation {source}:{line} {anchor}")
    for kind, views in registry["private"].items():
        for name, reference in views.items():
            require(seen.get(reference) == kind, "Invalid private citation " + name)
    ops = {row["id"] for row in read(EVIDENCE / "logical-ops/operations.json")["operations"]}
    for name, references in registry["operations"].items():
        require(name in seen and references and set(references) <= ops, "Invalid operation link " + name)
    Draft202012Validator.check_schema(read(portable.SCHEMA))
    return len(seen)


def check_death_sites(registry, graph):
    """Walk every source return path, including calls merged by MSC.

    Check coverage and resume order, not feasibility of each path in a new game.
    """
    contract = next(item for item in registry["objects"] if item["id"] == "death-continuation")
    cited = {(path, line) for path, line, text in contract["reads"] if text.startswith("YellowDeath(")}
    functions = {row["id"]: row for row in graph["functions"]}
    incoming = defaultdict(list)
    outgoing = defaultdict(list)
    callees = defaultdict(set)
    writers = defaultdict(set)
    for edge in graph["edges"]:
        if edge["kind"] == "call":
            caller = functions[edge["source"]]["name"]
            target = functions[edge["target"]]["name"]
            callees[caller].add(target)
            for line in edge["evidence"].get("source", []):
                incoming[target].append((caller, line))
                outgoing[caller].append((line, target))
        elif edge["kind"] == "write":
            writers[edge["target"]].add(functions[edge["source"]]["name"])

    # A reset of any of these in a transfer descendant changes which slots
    # run, how the partial tally combines or which draw comes next.
    reached = set()
    pending = {"SpecialXfer"}
    while pending:
        name = pending.pop()
        reached.add(name)
        pending.update(callees[name] - reached)
    for field in ("Tindex", "TemBModePop", "TemRModePop", "FlyAwayB", "FlyAwayR",
                  "GameTime", "YardCycle", "BoyIsMowing", "MeStartedFight"):
        require(writers[field] and not writers[field] & reached, "Transfer clobber: " + field)
    for field, owner in (("Cycle", "RandWorld"), ("SpidDir", "InitSpider"), ("MeSMode", "InitSpider")):
        require(writers[field] & reached == {owner}, "Unexpected transfer writer: " + field)

    def paths(target, stack=()):
        if target == "DoAntSim":
            yield stack
            return
        require(incoming[target] and all(name != target for name, _ in stack[1:]),
                f"Unexpected death root or cycle at {target}")
        for frame in incoming[target]:
            yield from paths(frame[0], (frame,) + stack)

    def calls_after(name, line):
        return [callee for site, callee in sorted(outgoing[name]) if site > line]

    yard = calls_after("DoSimYard", 237)
    order = contract["suffix"]["order"]
    require(order == yard + calls_after("DoAntSim", 199), "Death suffix order")
    require(incoming["SpecialXfer"] == [("YellowDeath", 691)], "Unexpected choice entry")
    death_sites = contract["sites"]
    files = {f["name"]: f["source"] for f in functions.values()}
    actual = incoming["YellowDeath"]
    require(len({name for name, _ in actual}) == 8 and len(actual) == 12
            and {(files[name], line) for name, line in actual} == cited
            and {f"{name}:{line}" for name, line in actual} == set(death_sites),
            "YellowDeath continuations")
    for name, line in actual:
        site = death_sites[f"{name}:{line}"]
        require(f'YellowDeath({site["cause"]});' in lines(files[name])[line-1]
                and site["VERIFIED"], f"Death cause at {name}:{line}")

    # Each choice must unwind to the next call, never restart an active list.
    fight = defaultdict(set)
    feet = set()
    stacks = list(paths("YellowDeath"))
    require(len(stacks) == 52, "Review changed DoAntSim to YellowDeath paths")
    for stack in stacks:
        caller, line = stack[-1]
        site = death_sites[f"{caller}:{line}"]
        phase = dict(outgoing["DoAntSim"])[stack[0][1]]
        if caller == "FootFall":
            name, number = stack[-2]
            feet.add(f"{name}:{number}")
        if caller == "YellowFight":
            require(site["next"] == "combat", "Missing combat dispatch")
            name, number = stack[-2]
            fight[phase].add(f"{name}:{number}")
            site = contract["combat"][phase]
        following = yard if phase == "DoSimYard" else calls_after("DoAntSim", stack[0][1])
        require(site["next"] == following[0], f"Wrong return phase for {stack}")
        if phase in ("DoAntSimA", "DoAntSimB", "DoAntSimR"):
            live = ["Tindex", "return_variant"]
        elif caller == "DoAntLions":
            live = ["i"]
        elif caller == "FootFall" and line == 1082:
            live = ["i", "j", "x", "y", "x2", "y2"]
        elif caller == "MoveSpider" and line == 342:
            live = ["x", "y"]
        else:
            live = []
        require(site["live"] == live, f"Wrong suspended operands for {stack}")
    require(feet == set(contract["foot_returns"]), "FootFall parents")
    require(fight == {name: set(row["calls"]) for name, row in contract["combat"].items()},
            "YellowFight parents")

    # The loiter cases in both nests share DoRand with other modes. Identify
    # them by the dispatch site, not by reading M after the fight.
    for phase in ("DoAntSimA", "DoAntSimB", "DoAntSimR"):
        variants = contract["combat"][phase]["variants"]
        actual = set()
        for tag in variants:
            caller, numbers = tag.split(":")
            actual.update((caller, int(n)) for n in numbers.split(","))
        if phase == "DoAntSimA":
            expected = {(caller, n) for caller in ("DoRepoLoit", "DoRepoExit")
                        for n, callee in outgoing[caller] if callee in ("DoRandAntAA", "DoToNestAnt")}
        else:
            caller = "DoNestAnt" + phase[-1]
            expected = {(caller, n) for n, callee in outgoing[caller]
                        if callee == "DoRand" + phase[-1]
                        and "FlyAway" in lines(files[caller])[n]}
        require(actual == expected and expected, "Missing reproductive return in " + phase)


def check_absences(registry, rows, saved):
    """A missing SaveRec name alone cannot exclude an overlapping record."""
    views = {row["id"]: row for row in rows}
    for item in registry["objects"]:
        for name in item.get("absent_from_save", []):
            require(name in views, "Unknown unsaved global " + name)
            row = views[name]
            require(not checkpoint.save_coverage(row["image_relative"], row["length"], saved),
                    "SaveRec overlaps " + name)


def extent_ids(rows, registry):
    """Derive the full-frame view universe without requiring a capture in git."""
    binding = decode.bind_image().binding
    saved = tuple(checkpoint.saved_spans(binding, 0))
    check_absences(registry, rows, saved)
    ids = {"save:" + name for name, _, _ in saved}
    ids.update("live:" + f.symbol for f in decode.LIFE)
    ids.update("runtime:" + name for name in binding.runtime)
    for row in rows:
        size = row["length"]
        require(size and size > 0, "Unbound " + row["id"])
        ids.add(row["id"])
        view = dict(id=row["id"], bytes=size, address=row["image_relative"], hex="", group=row["group"],
                    save_coverage=checkpoint.save_coverage(row["image_relative"], size, saved))
        ids.update(x["id"] for x in checkpoint.unsaved_fragments([view]))
    # v1 has no public descriptor table for frame-local and private records.
    # Derive its literal field names directly, excluding module keys and PCs.
    tree = ast.parse((ROOT / "oracle/checkpoint.py").read_text())
    for func in tree.body:
        if isinstance(func, ast.FunctionDef) and func.name in {"export", "heap_fields"}:
            for node in ast.walk(func):
                if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                        and re.fullmatch(r"[a-z]+:[a-z_]+", node.value)):
                    ids.add(node.value)
    return ids


def inherited_readers(graph, rows):
    """Resolve existing citations without inferring a read from a write or address."""
    import export  # checkpoint.inventory has already loaded tools/export.py
    topic = export.function_topic(graph, read(EVIDENCE / "declarations/inventory.json"),
                                  read(ROOT / "layout/symbols.json"), read(ROOT / "layout/manifest.json"))
    locations = {row["id"]: row["source"] for row in topic["functions"]}
    funcs = {f["id"]: f for f in graph["functions"]}
    records = list(snapshot.records())
    result = {}
    for row in rows:
        name = row["id"]
        reads = []
        for edge in row["users"]:
            if edge["kind"] not in ("read", "address"):
                continue
            fn = funcs[edge["source"]]
            location = locations[fn["id"]]
            source = location["path"]
            runtime = location["status"] == "runtime_library_member"
            text = [] if runtime else lines(source)
            evidence = edge["evidence"]
            require(edge["target"] == name and evidence and
                    (fn.get("member") if runtime else 0 < location["line"] <= len(text)),
                    "Invalid graph citation " + name)
            for key, places in evidence.items():
                for index in places:
                    if key == "source":
                        valid = 1 <= index <= len(text) and name.lower() in text[index-1].lower()
                    elif key == "save_record":
                        valid = 0 <= index < len(records) and name in records[index]
                    else:
                        valid = (key in {"bound_fixup", "dos_operand"} and
                                 fn["off"] <= index < fn["off"] + fn["size"])
                    require(valid, f"Bad {key} citation {name} {fn['id']} {index}")
            reads.append(dict(kind=edge["kind"], function=fn["name"], path=source,
                              line=location["line"], evidence=evidence))
        if any(e["kind"] == "read" for e in reads):
            status = "read"
        elif reads:
            status = "address_without_direct_read"
        elif row["users"]:
            status = "write_only"
        else:
            status = "no_graph_edge"
        result[name] = dict(status=status, citations=reads)
    return result


def omissions(ids):
    names = read(ROOT / "layout/symbols.json")["data"]
    history = {event["was"]: key for key, entry in names.items() for event in entry.get("history", [])}
    first = read(EVIDENCE / "verification/checkpoint-v1.json")
    second = read(EVIDENCE / "verification/checkpoint-2.json")
    require(len(first["omissions"]) == first["bank"]["non_saved_omission_views"], "Omission count")
    result = {}
    for fixture, ledger in {"first": first["omissions"], **second["omissions"]}.items():
        for item in ledger:
            key = item["id"]
            if key not in ids:
                key = history.get(key, key)
            require(key in ids and fixture not in result.setdefault(key, {}), "Unknown or duplicate omission " + key)
            detail = dict(status=item["status"])
            if item["status"] == "EXECUTED":
                # Semantic and field equality are different outcomes. Keep
                # the first difference location without copying game data.
                for kind in ("semantic", "fields"):
                    detail[kind] = {k: v for k, v in item[kind].items()
                                    if k in {"status", "tick", "step", "field", "ids"}}
            result[key][fixture] = detail
    return result


def transfers():
    """Check receipt consistency and scenario identities. Replay requires transfer.py."""
    from evidence.semantic.state.transfer import CASES
    receipt = read(EVIDENCE / "state/transfers.json")
    original = read(ROOT / "layout/oracle.lock.json")["inputs"]["SIMANT.EXE"]
    require(receipt["oracle_sha256"] == original["sha256"] and receipt["clock"] == "ideal-v1"
            and receipt["boundary"] == read(portable.SCHEMA)["properties"]["boundary"]["const"]
            and receipt["resumable"] is False, "Transfer scope differs")
    cases = receipt["cases"]
    require(set(cases) == {row[0] for row in CASES}, "Transfer cases differ")
    following = frames = 0
    for case, step, recipe, _, _ in CASES:
        row = cases[case]
        scenario = ROOT / "oracle/scenarios" / (recipe + ".json")
        require(row["command_sha256"] == capture.sha(scenario) and row["step"] == step
                and row["witness"], "Stale transfer " + case)
        require(0 < row["spans"] <= row["writes"] and row["changed_bytes"] > 0
                and step < row["control"]["first_difference"] <= row["end"],
                "Missing contrasting control " + case)
        a, b = row["sha256"]
        require(a == b and re.fullmatch("[0-9a-f]{64}", a) and row["end"] - step == row["equal_following"]
                and row["equal_frames_including_boundary"] == 1 + row["equal_following"] // (16 if case == "quick" else 1),
                "Invalid comparison " + case)
        following += row["equal_following"]
        frames += row["equal_frames_including_boundary"]
    return dict(cases=len(cases), following=following, frames=frames)


def validate_views(doc, classes, registry):
    """Check the scalar write boundary independently of the schema's shape."""
    declared = read(EVIDENCE / "declarations/inventory.json")["declarations"]
    pointers = set()
    for row in declared:
        if row["kind"] == "object" and row["scope"] == "file":
            typ = row["type"]
            while typ["kind"] == "array":
                typ = typ["of"]
            if typ["kind"] == "pointer":
                pointers.add(row["name"])
    require(not {p for p in pointers if p in classes and classes[p] != "machine"},
            "Pointer-bearing global projected as a scalar")
    require(set(registry["unsaved_storage"]) <= {k.split(":")[1] for k in classes if k.startswith("unsaved:")},
            "Stale unsaved extent")
    lengths = {f["id"]: f["bytes"] for f in doc["fields"]}
    for name, length in registry["scalar_prefix_bytes"].items():
        require(0 < length < lengths.get(name, 0), "Stale scalar extent " + name)
    touched = set()
    saved = set()
    names = set()
    for kind, name, raw, field in portable.scalar_views(doc, classes, registry):
        start = field["address"]
        span = range(start, start+len(raw))
        require(kind != "machine" and raw and not touched.intersection(span), "Overlap at " + name)
        require(name not in names, "Duplicate scalar " + name)
        names.add(name)
        touched.update(span)
        if field["id"].startswith("save:"):
            saved.add(name)
    require(saved == snapshot.records().keys(), "Missing saved range")
    # Compare physical spans too. A scalar with a different name can overlap
    # a platform pointer. Private container views intentionally contain their
    # decoded fields and are not themselves global aliases.
    for field in doc["fields"]:
        key = field["id"]
        if ":" not in key and classes[key] == "machine":
            start = field["address"]
            require(touched.isdisjoint(range(start, start + field["bytes"])), "Machine alias " + key)
    return len(names)


def verify(registry, capture_dir=None, step=None):
    count = contracts(registry)
    graph, rows = checkpoint.inventory()
    check_death_sites(registry, graph)
    ids = extent_ids(rows, registry)
    require(len(rows) == len({row["id"] for row in rows}) == len(graph["data"]), "Global coverage")
    classes = portable.classify(rows, [{"id": name} for name in ids], registry)
    require(classes.keys() == ids, "Stale private record")
    readers = inherited_readers(graph, rows)
    results = omissions(ids)
    if capture_dir:
        doc = checkpoint.export(capture_dir, step)
        require(len(doc["fields"]) == len(ids) and {f["id"] for f in doc["fields"]} == ids,
                "Captured v1 extent set differs from census")
        portable.project(doc, (capture_dir / f"guest/semantic-full.{step}.bin").read_bytes())
    else:
        # Exercise the same physical alias selection on zero-valued static views.
        binding = decode.bind_image().binding
        spans = tuple(checkpoint.saved_spans(binding, 0))
        data = bytes(capture.DUMP_SIZE)
        fields = [checkpoint.field(data, "save:" + n, a, size, "", "", spans) for n, a, size in spans]
        fields.extend(checkpoint.field(data, r["id"], r["image_relative"], r["length"], "", "", spans)
                      for r in rows)
        fields.extend(list(checkpoint.unsaved_fragments(fields)))
        doc = dict(fields=fields)
    scalar_count = validate_views(doc, classes, registry)
    summary = dict(globals=len(rows), saved=len(snapshot.records()), extents=len(ids), objects=count,
                   classes=Counter(classes.values()), omissions=sum(map(len, results.values())),
                   transfers=transfers(),
                   global_readers=Counter(row["status"] for row in readers.values()))
    summary["captured_scalar_views" if capture_dir else "static_scalar_views"] = scalar_count
    return dict(summary=summary, classes=classes, global_citations=readers, omissions=results)


def original_frames(suite, case, steps):
    """Stream the entire pinned file, decoding only the requested post-step frames."""
    pin = read(EVIDENCE / "scheduling/logical-results.json")[case]
    directory = suite / case
    require(read(directory / "receipt.json")["target"] == "original", "Wrong lane " + case)
    digest = hashlib.sha256()
    frames = {}
    with (directory / "snapshots.jsonl").open("rb") as stream:
        for step, line in enumerate(stream, 1):
            digest.update(line)
            if step in steps:
                frame = json.loads(line)
                require(frame["phase"] == "after_step" and frame["tick"] == step, "Wrong step")
                frames[step] = frame
    require(digest.hexdigest() == pin["snapshots_sha256"] and frames.keys() == set(steps),
            "Stale or incomplete capture " + case)
    return frames


def check_witnesses(suite):
    pursuit = original_frames(suite, "full-founding-flight", {580, 581, 582})
    for step, mode, target in ((580, 2, 7), (581, 2, 7), (582, 0, -2)):
        spider = pursuit[step]["creatures"]["spider"]
        slots = pursuit[step]["ants"]["surface"]
        require((spider["mode"], spider["target"], spider["target_life"]) == (mode, target, 39)
                and len(slots) == 11, "Spider pursuit at step " + str(step))
        if step == 580:
            require((slots[7]["colony"], slots[7]["caste"], slots[7]["direction"]) ==
                    ("black", 4, "N"), "Live prey")
        else:
            require(slots[7] is None, "Expected tombstone")
    relocation = original_frames(suite, "full-relocation", {44, 45})
    for step, patch, old_population, cycle in ((44, [11, 8], 1, 44), (45, [8, 6], 0, 0)):
        frame = relocation[step]
        yard = frame["yard"]
        require(yard["active_patch"] == patch and yard["viewed_patch"] == [8, 6]
                and yard["black_populations"][11][8] == old_population
                and yard["black_populations"][8][6] == 7 and frame["game"]["patch_transfer"] == 0
                and frame["clocks"]["cycle"] == cycle and frame["clocks"]["game_time"] == step,
                "Transfer latch at step " + str(step))
    before, after = relocation[44], relocation[45]
    old = before["creatures"]["ant_lions"]
    new = after["creatures"]["ant_lions"]
    require((old["limit"], old["x"][1], old["y"][1], old["mode"][1]) == (2, 56, 29, 0)
            and before["world"]["life"]["surface"][56][29] == 255
            and (new["limit"], new["x"][1], new["y"][1]) == (4, 43, 19)
            and (new["scratch"][1], new["mode"][1], new["phase"][1]) == (50, 1, 1)
            and after["world"]["terrain"]["surface"][43][19] == 0x39,
            "DoAntLions must stamp the regenerated slot at the old index")
    player = after["player"]
    egg = after["ants"]["black_nest"][2]
    require(after["creatures"]["spider"]["scan_phase"] == 1
            and (player["plane"], player["health"]) == (2, 99)
            and (egg["x"], egg["y"], egg["egg_age"]) == (player["x"], player["y"], 1)
            and after["world"]["life"]["black_nest"][player["x"]][player["y"]] == 255,
            "Pending spider, queen and player work on the cycle-zero patch")
    frames = original_frames(suite, "brood-carry", {91, 92, 93, 95, 96, 97, 137})
    for plane, step, x, y, color in (("red_nest", 92, 40, 11, "red"),
                                      ("black_nest", 96, 35, 9, "black")):
        for tick in (step - 1, step, step + 1):
            frame = frames[tick]
            life = frame["world"]["life"][plane]
            before = tick < step
            direction = "E" if before else "W"
            for slot, col in enumerate((x + int(before), x + int(not before))):
                ant = frame["ants"][plane][slot]
                require((ant["x"], ant["y"], ant["caste"], ant["colony"], ant["mode"],
                         ant["direction"]) == (col, y, 12 + slot, color, 9, direction),
                        f"Queen slot {plane} {tick} {slot}")
                packed = (128 if color == "red" else 0) | ((12 + slot) << 3) | snapshot.DIRECTIONS.index(direction)
                expected = 0 if tick == step and slot == 0 else packed
                require(life[col][y] == expected, f"Queen occupancy {plane} {tick} {slot}")
            require(frame["player"]["caste"] != 12 and
                    (frame["player"]["x"], frame["player"]["y"]) != (x, y), "Player overlay")
    ant = frames[137]["ants"]["surface"][2]
    require((ant["x"], ant["y"], ant["caste"], ant["mode"]) == (121, 31, 8, 14)
            and frames[137]["world"]["life"]["surface"][121][31] == 0, "Surface occupancy")
    for tick, frame in original_frames(suite, "colony-starvation", {259, 260}).items():
        carrier = frame["ants"]["black_nest"][3]
        require((carrier["x"], carrier["y"], carrier["colony"], carrier["caste"],
                 carrier["direction"], carrier["mode"]) == (35, 9, "black", 1, "N", 1)
                and frame["world"]["life"]["black_nest"][35][9] == 8
                and carrier["scratch"]["value"] == (7 if tick == 259 else 15), "Carrier phase")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--step", type=int)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--suite", type=Path)
    args = parser.parse_args()
    if (args.capture is None) != (args.step is None):
        parser.error("--capture and --step must be used together")
    result = verify(read(portable.REGISTRY), args.capture, args.step)
    if args.suite:
        check_witnesses(args.suite)
        print("PASS: original pursuit, relocation, queen reversals, surface occupancy and carrier phase")
    if args.report:
        out = capture.run.observation_path(args.report)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x") as f:
            json.dump(result, f, indent=2, sort_keys=True)
    print(json.dumps(result["summary"], sort_keys=True))


if __name__ == "__main__":
    main()
