"""Recheck the static DOS/Win16 content comparisons, optionally with both originals."""
from collections import Counter
import json
import re

import derive as d
import winhelp
from evidence.semantic.windows.verify import check_source, digest, require, source_lines


REGISTRY = d.HERE / "cross-edition.json"
KINDS = (4, 10, 17, 19, 21)


def describe(record):
    row = dict(database=record.database, bytes=len(record.payload), sha256=digest(record.payload))
    if record.kind == 4:
        row["strings"] = len(d.formats.string_list(record.payload))
    return row


def dos_records():
    # Six tutorial lists come from the DOS display database. Their Windows
    # counterparts live in SHARED like all other lists in this comparison.
    rows = [r for (bank, kind, _), r in d.records().items()
            if kind == 4 or bank == d.S and kind in KINDS]
    keyed = {(r.kind, r.id): r for r in rows}
    require(len(keyed) == len(rows), "Ambiguous DOS resource")
    return keyed


def check_menu(record):
    entries = d.formats.menu(record.payload)[4]
    labels = [s.strip().replace(b"&", b"").split(b"\t")[0] for s in entries]
    require(labels[3:5] == [b"Events", b"Messages"], "Menu/Help order")


def windows_records(root, fixtures):
    assets = root / "assets"
    for name in ("SHARED.DAT", "SHARED.NDX", "SIMANT.HLP", "SIMANTW.EXE"):
        require(digest((assets / name).read_bytes()) == fixtures[name], f"Wrong Win16 {name}")
    shared = list(d.formats.database((assets / "SHARED.NDX").read_bytes(),
                                     (assets / "SHARED.DAT").read_bytes(), d.S))
    check_menu(next(r for r in shared if r.kind == 6 and r.id == 0))
    rows = [r for r in shared if r.kind in KINDS]
    keyed = {(r.kind, r.id): r for r in rows}
    require(len(keyed) == len(rows), "Ambiguous Win16 resource")
    return keyed


def check_resources(doc, catalogue, windows):
    dos = dos_records()
    check_menu(d.records()[d.S, 6, 0])
    lessons = doc["tutorial"]["lists"]
    items = catalogue["items"]
    expected = {name for name in items if name.startswith("strings.tutorial_")}
    require(len(lessons) == len(expected) == 57 and {r["item"] for r in lessons} == expected,
            "Tutorial list coverage")
    for row in lessons:
        item = items[row["item"]]
        require(row["lesson"] == item["mapping"]["step"] and row["id"] == item["records"][0]["id"],
                f"Lesson selector {row['item']}")
    require(Counter(row["lesson"] for row in lessons) == Counter([*range(1, 57), 55]),
            "Expected both outcomes for lesson 55")
    notices = sorted(item["records"][0]["id"] for name, item in items.items()
                     if name.startswith("strings.") and 10000 <= item["records"][0]["id"] < 11000)
    require(len(notices) == 36 and doc["notice_ids"] == notices, "Assigned notice coverage")

    changes = {}
    for row in lessons + doc["other_differences"]:
        key = row.get("kind", 4), row["id"]
        require(row["dos"] == describe(dos[key]), f"DOS payload {key}")
        peer = row["win16"]
        require(peer["database"] == d.S and peer["bytes"] > 0 and
                re.fullmatch("[0-9a-f]{64}", peer["sha256"]), f"Win16 identity {key}")
        if windows is not None:
            require(peer == describe(windows[key]), f"Win16 payload {key}")
        changed = peer["sha256"] != row["dos"]["sha256"]
        require(changed == bool(row["difference"]), f"Difference label {key}")
        if changed:
            require(key not in changes, f"Duplicate change {key}")
            changes[key] = row
        else:
            require("lesson" in row and dict(row["dos"], database=d.S) == peer, f"Equal payload {key}")
    require(len([row for row in lessons if row["difference"]]) == 14, "Changed tutorial count")
    require(changes[4, 11084]["win16"]["strings"] == 0, "Lesson 43 should be empty in Win16")
    require(not any((4, i) in changes for i in notices), "Changed notice")
    require([changes[10, 802][side]["bytes"] for side in ("dos", "win16")] == [692, 44],
            "Card 169 text extent")
    require(items["info.facts_c"]["chunks"][-1]["frames"] == [802]
            and d.card_text(802)[2] == 47 and dos[10, 802].payload.index(0) == 43,
            "Card 169 embedded NUL or selector")
    require(items["strings.advice"]["records"][0]["string"] == [0, 5]
            and (4, 1020) not in changes, "Advice list")
    require(sum(len(d.formats.string_list(dos[4, i].payload)) for i in range(1200, 1261, 10)) == 95,
            "Balloon entry count")
    require(Counter(k for k, _ in dos) == {4: 119, 10: 94, 17: 53, 19: 53, 21: 88},
            "Resource coverage")
    require(Counter(k for k, _ in changes) == {4: 17, 10: 9, 19: 1}, "Changed resource counts")
    if windows is not None:
        require(dos.keys() == windows.keys(), "Unpaired resource")
        require({k for k in dos if dos[k].payload != windows[k].payload} == changes.keys(),
                "Unrecorded or missing difference")
        require(dos[10, 802].payload.startswith(windows[10, 802].payload), "Card 169 prefix")
        old, new = (d.formats.string_list(rows[4, 1010].payload) for rows in (dos, windows))
        require([i for i, (x, y) in enumerate(zip(old, new)) if x != y] == [3, 5, 8, 15, 16, 17, 21]
                and new[len(old):] == [b""], "Window prompt differences")


def check_help(help_index, windows):
    topics = help_index["topics"]
    by_id = {row["id"]: row for row in topics}
    require(len(topics) == len(by_id) == 339, "WinHelp title count")
    offsets = [row["offset"] for row in topics]
    require(offsets == sorted(set(offsets)), "WinHelp title offsets")
    for ident, row in by_id.items():
        require(row["title"].strip() and row["context"] == (None if ident in (0xfd49, 0xfd4a) else ident)
                and row["bytes"] > 0 and row["records"] >= 1 and re.fullmatch("[0-9a-f]{64}", row["sha256"]),
                f"WinHelp topic {ident:x}")
    require({i for i, row in by_id.items() if row["context"] is None} == {0xfd49, 0xfd4a},
            "WinHelp title-only identifiers")
    require(sum(row["records"] for row in topics) == 350 and len(help_index["empty_headers"]) == 5,
            "WinHelp record counts")
    require((help_index["keywords"], help_index["keyword_references"]) == (128, 196), "Keyword index")
    require(set(range(0x103, 0x13d)) | set(range(0x1d3, 0x1f0)) <= by_id.keys(),
            "Glossary or strategy gap")
    require((by_id[0xfd34]["title"], by_id[0xfd35]["title"]) == ("Messages", "Events"),
            "Events/Messages Help identifiers")
    if windows:
        require(winhelp.index((windows / "assets/SIMANT.HLP").read_bytes()) == help_index,
                "WinHelp index or expanded topic text changed")


def check_ribbon(records, topics, windows):
    buttons = records["view.user-buttons"]
    bookmarks = records["view.bookmarks"]
    profile = records["option.profile"]
    scent = records["view.ribbon-scent"]
    require(buttons["slots"] == len(buttons["defaults"]) == 8 and
            len(buttons["actions"]) == len(buttons["help_contexts"]) == 16 and
            set(buttons["help_contexts"]) <= {t["context"] for t in topics if t["context"]},
            "User buttons or their Help contexts")
    require(bookmarks["slots"] == 7 and bookmarks["unset_plane"] == -1, "Bookmark slots")
    require(len(profile["options"]) == 6 and len(profile["buttons"]) == 2, "Profile keys")
    require(buttons["actions"][12:14] == profile["options"][3:5] == ["events", "messages"]
            and buttons["help_contexts"][12:14] == [0xfd35, 0xfd34], "Option button topics")
    if not windows:
        return

    def excerpt(row, name):
        refs = [ref for ref in row["win16"] if ref.get("function", ref.get("symbol")) == name]
        return "\n".join("\n".join(source_lines(windows, ref["file"])[ref["line"]-1:ref["end_line"]])
                         for ref in refs)

    for row in (buttons, bookmarks):
        for field, function in (("patch_first", "ProcMapRibbonEvent"), ("yard_first", "ProcYardRibbonEvent")):
            ids = [int(x, 16) for x in re.findall(r"case (0x\w+):", excerpt(row, function))]
            require(ids == list(range(row[field], row[field] + row["slots"])), f"{function} slots")
    defaults = re.findall(r"\[8\] = \{([^}]*)\}", excerpt(buttons, "mapUserButton"))
    require([list(map(int, a.split(","))) for a in defaults] == [buttons["defaults"]] * 2,
            "Ribbon defaults")
    mapping = re.findall(r"(0x[0-9a-f]+)UL", excerpt(buttons, "userButtonHelpId"))
    require([int(i, 16) for i in mapping] == buttons["help_contexts"], "Ribbon Help table")
    code = excerpt(scent, "ProcMapRibbonEvent")
    cases = re.findall(r"case (0x\w+):\s+SetMapModeAnt\((\d+)\);\s+"
                       r"ELayerMode = \(MapMode == \2\) \? (\d+) : -1;", code)
    require([(int(obj, 16), int(mode), int(layer)) for obj, mode, layer in cases] ==
            list(zip(range(scent["first"], scent["first"] + 5), scent["map_modes"], scent["edit_layers"],
                     strict=True)), "Coupled scent buttons")
    code = excerpt(profile, "WINMAIN")
    for fn in ("GetProfileInt", "WriteProfileString"):
        keys = re.findall(fn + r'\("([^"]+)", "([^"]+)"', code)
        require(keys == [(profile["section"], key) for key in profile["options"]], "Profile option keys")
    require(re.findall(r'sprintf\(buttonText, "([^"]+)", i\)', code) == profile["buttons"] * 2,
            "Per-bar profile keys")


def check_lesson_selectors(records, catalogue, windows):
    source = next(ref["file"] for ref in records["lesson-material"]["win16"]
                  if ref.get("function") == "GiveLesson")
    code = "\n".join(source_lines(windows, source))
    values = {k: int(v, 0) for k, v in re.findall(r"#define ((?:STR|LESSON)_\w+) (\w+)", code)}
    for symbol, value in values.items():
        require(value == d.num(symbol), f"Win16 tutorial constant {symbol}")
    expected = {item["symbol"] for name, item in catalogue["items"].items()
                if name.startswith("strings.tutorial_")}
    require({s for s in values if s.startswith("STR_TUTORIAL_")} == expected,
            "Win16 tutorial list definitions")
    selected = re.findall(r"PictStrnDialog\(PIC_\w+, (STR_TUTORIAL_\w+), 1\)", code)
    require(len(selected) == 56 and set(selected) == expected - {"STR_TUTORIAL_OPEN_HELP"},
            "Win16 tutorial dialog selectors")


def check_sources(doc, catalogue, windows):
    records = {row["id"]: row for row in doc["records"]}
    require(len(records) == len(doc["records"]), "Duplicate content comparison")
    if windows:
        recovery = json.loads((windows / "src/recovery.json").read_bytes())
        targets = recovery["targets"]
        scripts = recovery["resources"]["source_identity"]["files"]
    for ident, row in records.items():
        require(row["summary"] and row["dos"] and row["win16"] and row["evidence"] in ("STATIC", "INFERRED"),
                f"Missing bilateral evidence for {ident}")
        for side, root in (("dos", d.ROOT), ("win16", windows)):
            for ref in row[side]:
                require(ref["file"].startswith("src/") and ref["line"] > 0
                        and ref["anchor"] and ("function" in ref or "symbol" in ref), str(ref))
                if side == "win16" and root:
                    name = ref.get("function", ref.get("symbol"))
                    path = ref["file"]
                    if name == "ACCELERATORTABLE":
                        require(path in scripts and digest((root / path).read_bytes()) == scripts[path]["sha256"],
                                f"{ident}: wrong Win16 resource script")
                    else:
                        target = targets.get("_" + name) or targets.get(name)
                        require(target and target["source"] == path,
                                f"{ident}: {name} is not the selected Win16 source")
                if root:
                    check_source(root, ref)
                    if "function" in ref:
                        lines = source_lines(root, ref["file"])
                        before = "\n".join(lines[:ref["line"]]).rsplit("\n}", 1)[-1]
                        require(re.search(r"^\w[^;\n]*\b" + re.escape(ref["function"]) + r"\(", before, re.M),
                                f"Wrong function at {ref}")
    check_ribbon(records, doc["help"]["topics"], windows)
    require(records["help.score"]["cutoffs"] == catalogue["items"]["strings.end_game_ratings"]["mapping"]["values"],
            "Result score cutoffs")
    require(records["option.profile.dos"]["evidence"] == "INFERRED", "DOS profile inference")
    attack = records["StartAttack"]["selector"]
    require(attack == dict(kind=4, id=d.num("STR_ADVICE"), index=5, duration=120, mode=0)
            and all(any(r["anchor"] == "EditMessage(AdviceStrs[5], 120L, 0);" for r in records["StartAttack"][side])
                    for side in ("dos", "win16")), "Red attack advice selector")
    special = records["tutorial-file"]["selector"]
    require(special["basename"].encode("ascii") == d.formats.string_list(
            d.records()[d.S, special["kind"], special["id"]].payload)[special["index"]], "Tutorial basename")
    codes = ("data", "serv", "clie")
    for i, code in enumerate(codes, 23):
        row = records["cheat." + code]
        require(row["case"] == i and row["code"] == code and
                any(ref.get("function") == "CheatKeys" and ref["anchor"] == f"case {i}:"
                    for ref in row["win16"]), f"Win16 command {code}")
    dos = d.table("Cheats")["indices"]
    require(len(dos) == 96 and dos[-4:] == [0] * 4, "DOS cheat table")
    if windows:
        check_lesson_selectors(records, catalogue, windows)
        table = next(r for r in records["codes"]["win16"] if r.get("symbol") == "Cheats")
        raw = "\n".join(source_lines(windows, table["file"]))
        keys = "".join(re.findall(r"~'(.)'", raw))
        require(keys == "".join(chr(c ^ 255) for c in dos[:-4]) + "".join(codes), "Win16 cheat table")


def check(doc, catalogue, windows=None):
    require(doc["schema"] == "simant-dos-win16-content-v1", "Unknown content comparison schema")
    fixtures = doc["provenance"]
    oracle = json.loads((d.ROOT / "layout/oracle.lock.json").read_bytes())["inputs"]
    for name, sha in fixtures["dos"].items():
        require(oracle[name]["sha256"] == sha == digest((d.ROOT / "assets" / name).read_bytes()),
                f"DOS {name} identity")
    peer = windows_records(windows, fixtures["win16"]) if windows else None
    check_resources(doc, catalogue, peer)
    check_help(doc["help"], windows)
    check_sources(doc, catalogue, windows)
