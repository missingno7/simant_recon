"""Verify DOS content and static edition comparisons. --write only rebuilds the DOS catalogue."""
import argparse
from copy import deepcopy
import json
import re

import derive as d
import cross_edition

CATALOGUE = d.HERE / "catalogue.json"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check_load_sites():
    """Fail closed on new dynamic kind selectors or new callers of the generic loader."""
    loaders = r"DBRecall|db_LoadObject|res_load_firm_object|res_load_with_alloc_type|res_load_required_object"
    forwarding = {"res_load_firm_object", "res_load_with_alloc_type", "res_load_required_object"}
    selectors = set()
    for path in (d.ROOT / "src").rglob("*"):
        if path.suffix not in (".c", ".asm"):
            continue
        lines = d.source(path.relative_to(d.ROOT).as_posix())
        if path.suffix == ".asm":
            require(not re.search(rf"\b_(?:{loaders})\b", "\n".join(lines)), f"Review assembly loads in {path}")
            continue
        for line, raw in enumerate(lines, 1):
            if not raw.startswith((" ", "\t")) or raw.lstrip().startswith(("* ", "/*", "//")):
                continue
            m = re.search(rf"\b({loaders})\((.*)\)", raw)
            if not m:
                continue
            loader, args = m[1], [arg.strip() for arg in m[2].split(",")]
            site = f"{path.name}:{line}"
            if loader == "DBRecall":
                require(path.name == "database_objects.c" and args[1:3] == ["object", "kind"], site)
                continue
            require(loader != "res_load_required_object", f"Review new generic load {site}")
            obj, kind = args[:2]
            if kind == "kind":
                caller = next(k for k, v in d.index()[0].items() if k in forwarding
                              and v["path"].endswith("/" + path.name) and v["line"] < line
                              and "}" not in lines[v["line"]:line-1])
                require(obj == "object" and loader == "db_LoadObject", caller)
                continue
            require(re.fullmatch(r"0x[\da-f]+|\d+", kind), f"Review dynamic kind {site}: {kind}")
            require(int(kind, 0) != 11, f"Review kind 11 load {site}")
            if int(kind, 0) == 9:
                selectors.add((path.name, obj))
    expected = {("game_strings.c", "1000"), ("lifecycle.c", "displayType")}
    expected.update(("font_setup.c", k) for k in ("0x13", "0x14", "0x15"))
    expected.update(("edit_view.c", k) for k in ("10 - set", "13", "14", "i + 15"))
    require(selectors == expected, f"Review HEXA selectors {selectors ^ expected}")


def citation(ref):
    path, line = ref["path"], ref["line"]
    require(path.startswith(("src/", "include/")) and ".." not in path, str(ref))
    lines = d.source(path)
    require(1 <= line <= len(lines) and lines[line-1].strip(), f"Missing anchor {ref}")
    if "function" not in ref:
        return
    name = ref["function"]
    if path.endswith(".asm"):
        before = "\n".join(lines[:line])
        require(re.search(rf"_{name}\s+proc\b", before) and not re.search(rf"_{name}\s+endp\b", before), str(ref))
    else:
        decl = d.cite(name)
        require(path == decl["path"] and decl["line"] <= line and
                "}" not in lines[decl["line"]:line-1], f"Outside function {ref}")


def check(doc):
    records = d.records()
    for ref in doc["artwork"]["consumers"]:
        citation(ref)
    used, skipped, controls = set(), set(), set()
    packed = {}
    linked = []
    for name, item in doc["items"].items():
        require(re.fullmatch(r"[a-z0-9._]+", name) and item["role"] and item["consumers"], name)
        for ref in item["consumers"]:
            citation(ref)
        if "definition" in item:
            citation(item["definition"])
        for r in item["records"]:
            k = r["database"], r["kind"], r["id"]
            require(k in records, f"{name}: unknown record {k}")
            used.add(k)
            if "string" in r:
                require(r["string"] == [0, len(d.formats.string_list(records[k].payload))-1], name)
            if "tile" in r:
                require(r["tile"] == [0, len(d.formats.payload(records[k])["tiles"])-1], name)
            if "object" in r:
                require(0 <= r["object"] < len(d.formats.window(records[k].payload)["objects"]), name)
            if "frame" in r:
                base = item.get("mapping", {}).get("base", item.get("symbol"))
                if base:
                    require(d.num(base) + r["frame"] == r["id"], f"Wrong frame {name}")
        if "objects" in item:
            win = item["records"][0]["id"]
            resource = d.formats.window(records[d.H, 0, win].payload)
            require(item["flags"] == int.from_bytes(resource["header"][28:30], "little"), name)
            source = resource["objects"]
            for o, dos in zip(item["objects"], source, strict=True):
                require(o["id"] not in controls and o["id"].startswith(name + "."), "Duplicate or misplaced control")
                packed[win << 8 | o["index"]] = o
                if dos["type"] == 8:
                    require(o["linkedObject"] == int.from_bytes(dos["payload"][:2], "little"), o["id"])
                    linked.append(o["linkedObject"])
                if dos["type"] == 6:
                    require(o["picture"] == int.from_bytes(dos["payload"][:2], "little"), o["id"])
                if dos["type"] in (5, 9, 12, 16, 17, 18):
                    require(o["font"] == dos["payload"][0], o["id"])
                controls.add(o["id"])
                require(all(o[k] == dos[k] for k in ("type", "index", "group", "flags")), o["id"])
                require(o["colours"] == dos["colors"], o["id"])
                if "symbol" in o:
                    require(d.num(o["symbol"]) == (win << 8) | o["index"], o["id"])
                if "action" in o:
                    require(o.get("command"), f"Unlinked action {o['id']}")
                    require(o["handler"] in [ref["function"] for ref in item["consumers"]], o["id"])
        for row in item.get("objects", []) + item.get("options", []):
            command = row.get("command", {})
            if "constant" in command:
                require(d.num(command["constant"]) == command["value"], f"Wrong selector {name}")
        for run in item.get("runs", []):
            if "popup" in run:
                require(f"info.popup.{run['popup']}" in doc["items"], name)
    require(all(i in packed and packed[i]["type"] == 4 for i in linked), "Slider without list")
    for table, window in (("g_1960", "WIN_MAP"), ("g_1984", "WIN_YARD")):
        for i in doc["tables"][table]["indices"]:
            require(i in packed and i & d.num("WIN_ID_MASK") == d.num(window) and "action" in packed[i],
                    f"{table}: missing selector {i}")
    for r in doc["unassigned"]:
        k = r["database"], r["kind"], r["id"]
        require(k in records and k not in skipped and r["reason"].strip(), f"Invalid exclusion {r}")
        skipped.add(k)
    require(not used & skipped and used | skipped == set(records), "Incomplete or overlapping coverage")
    for ref in doc["lookupScope"]["consumers"]:
        citation(ref)
    for name, row in doc["tables"].items():
        citation(row)
        require(name + "[" in d.source(row["path"])[row["line"]-1], name)
    expected = set()
    for family in ("pictures", "strings", "windows"):
        path = f"include/{family}_ids.h"
        for line, raw in enumerate(d.source(path), 1):
            m = re.match(r"#define\s+(\w+)\s+\S+", raw)
            if not m:
                continue
            symbol = m[1]
            expected.add(symbol)
            require(symbol in doc["bindings"], f"Missing binding {symbol}")
            row = doc["bindings"][symbol]
            require((row["path"], row["line"], row["value"]) == (path, line, d.num(symbol)), symbol)
            require(all(item in doc["items"] for item in row["items"]), symbol)
            require(row["items"] or any(r.get("symbol") == symbol for r in doc["unassigned"]), symbol)
    require(set(doc["bindings"]) == expected, "Extra header binding")
    return len(used), len(skipped), len(controls)


def check_commands(doc, path):
    registry = json.loads(path.read_bytes())
    ids = {c["id"] for c in registry["commands"]}
    constants = {s for c in registry["commands"] for s in c["coverage"]["constants"]}
    count = 0
    for name, item in doc["items"].items():
        for row in item.get("objects", []) + item.get("options", []):
            if "command" not in row:
                continue
            link = row["command"]
            if "ids" in link:
                require(link["ids"] and set(link["ids"]) <= ids, f"Missing command {name} {link}")
            else:
                require(link["constant"] in constants, f"Missing selector {name} {link}")
            count += 1
    print(f"Resolved {count} control and menu links against {path}")


def negative_controls(doc, original, comparison):
    def fail_if_accepted(label, corrupt, test, source=doc):
        altered = deepcopy(source)
        corrupt(altered)
        try:
            test(altered)
        except ValueError:
            return
        raise ValueError(f"Accepted negative control: {label}")

    for label, corrupt in (
        ("invented Help context", lambda x: next(t for t in x["help"]["topics"]
                                                if t["context"] is None).update(context=0xfd49)),
        ("missing lesson variant", lambda x: x["tutorial"]["lists"].pop(-2)),
        ("truncated DOS card", lambda x: next(t for t in x["other_differences"]
                                              if t["id"] == 802)["dos"].update(bytes=44)),
        ("missing notice", lambda x: x["notice_ids"].pop()),
        ("wrong attack slot", lambda x: next(r for r in x["records"]
                                             if r["id"] == "StartAttack")["selector"].update(index=4)),
        ("bookmark count", lambda x: next(r for r in x["records"]
                                           if r["id"] == "view.bookmarks").update(slots=8)),
        ("network command index", lambda x: next(r for r in x["records"]
                                                 if r["id"] == "cheat.serv").update(case=25)),
        ("moved source anchor", lambda x: x["records"][0]["dos"][0].update(line=1)),
    ):
        fail_if_accepted(label, corrupt, lambda x: cross_edition.check(x, doc), comparison)
    fail_if_accepted("missing reason", lambda x: x["unassigned"][0].update(reason=""), check)
    fail_if_accepted("orphan record", lambda x: x["unassigned"].pop(), check)
    fail_if_accepted("header", lambda x: x["bindings"].pop("WIN_MAP"), check)
    fail_if_accepted("wrong function", lambda x: x["items"]["terrain.yard"]["consumers"][0].update(line=1), check)
    fail_if_accepted("window", lambda x: x["items"]["window.edit"].update(flags=0), check)
    fail_if_accepted("control", lambda x: x["items"]["window.edit"]["objects"][1].update(group=999), check)
    fail_if_accepted("slider", lambda x: x["items"]["window.file_select"]["objects"][8].update(linkedObject=0), check)
    fail_if_accepted("wrong window", lambda x: x["tables"]["g_1960"]["indices"].__setitem__(1, 0), check)
    fail_if_accepted("frame", lambda x: x["items"]["spider.live"]["records"][1].update(frame=7), check)
    if original:
        import dos_content
        fail_if_accepted("exe table", lambda x: x["tables"]["LTab"]["indices"].__setitem__(1, 0), dos_content.check)
        fail_if_accepted("nest bias", lambda x: x["items"]["terrain.yard"]["mapping"].update(nestBias=112),
                         dos_content.check)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--win16", type=d.Path, help="Also recheck Win16 sources, SHARED and SIMANT.HLP read-only")
    parser.add_argument("--commands", type=d.Path, help="Check links against a separate commands catalogue")
    parser.add_argument("--negative-controls", action="store_true")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--original", action="store_true", help="Run the DOS sweep (default)")
    parser.add_argument("--static-only", action="store_true", help="Check the catalogue without Unicorn")
    args = parser.parse_args()
    expected = d.build()
    doc = expected if args.write else json.loads(CATALOGUE.read_text(encoding="utf-8"))
    used, skipped, controls = check(doc)
    check_load_sites()
    commands = args.commands or d.HERE.parent / "commands" / "catalogue.json"
    if args.commands or commands.exists():
        check_commands(doc, commands)
    require(doc == expected, "Stale content catalogue, review changes and regenerate with --write")
    comparison = json.loads(cross_edition.REGISTRY.read_bytes())
    cross_edition.check(comparison, doc, args.win16)
    print("Cross-edition content: 339 Help titles, 57 tutorial lists, 36 notices. "
          + ("Win16 sources and assets checked." if args.win16 else "Win16 checks available with --win16."))
    original = args.original or not args.static_only
    if original:
        import dos_content
        print("DOS selectors", dos_content.check(doc))
    if args.negative_controls:
        negative_controls(doc, original, comparison)
        print("Negative controls rejected")
    if args.write:
        CATALOGUE.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Content: {len(doc['items'])} items, {used} assigned + {skipped} unassigned, "
          f"{controls} objects, {len(doc['bindings'])} bindings")


if __name__ == "__main__":
    main()
