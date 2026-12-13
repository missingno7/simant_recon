"""Check presentation evidence and resolve its coverage against the DOS semantic graph."""

import argparse
from collections import Counter, defaultdict, deque
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import struct
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
KINDS = {"stream", "rule", "presentation"}
VERDICTS = {"intended mechanic", "architectural artifact", "undetermined"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def lines(path):
    return path.read_text(encoding="latin1").splitlines()


def check_citation(citation, root=ROOT):
    path, line, anchor = (citation[key] for key in ("file", "line", "anchor"))
    relative = Path(path)
    require(not relative.is_absolute() and ".." not in relative.parts, f"Bad citation path: {path}")
    source = lines(root / path)
    require(anchor and 0 < line <= len(source) and anchor in source[line - 1],
            f"Source citation changed: {path}:{line} {anchor!r}")
    if "function" in citation:
        # Both trees use an unindented closing brace at the end of a C function.
        start = next((i + 1 for i in range(line - 2, -1, -1) if source[i].startswith("}")), 0)
        name = re.escape(citation["function"])
        # Include the following lines if the anchor is the function header itself.
        end = line + 5 if re.match(rf"^\w[\w *]*\b{name}\(", source[line - 1]) else line
        require(re.search(rf"\b{name}\s*\([^;{{}}]*\)\s*\{{", "\n".join(source[start:end])),
                f"Wrong enclosing function: {path}:{line} {name}")


def all_effects(doc):
    # The original 27 IDs also define the pinned incidence and logical-operation cohorts.
    return doc["effects"] + doc["additional_effects"]


def check_overview(doc, rng):
    classes = doc["inferred_classes"]
    require(set(classes) == set("12345") and all(classes.values()), "Missing class definitions")
    counts = Counter(row["inferred_class"] for row in all_effects(doc))
    require(set(counts) == set(range(1, 6)), "Unknown or missing presentation class")
    summary = (f"The registry covers {sum(counts.values())} cases. "
               f"The {len(doc['effects'])} original families have DOS incidence records. "
               f"The {len(doc['additional_effects'])} additional cases are static comparisons.")
    overview = (ROOT / "docs/presentation-effects.md").read_text(encoding="utf-8")
    require(summary in " ".join(overview.split()), "Presentation overview coverage changed")
    for number, name in classes.items():
        require(f"{number}. {name} ({counts[int(number)]})" in overview.splitlines(),
                f"Presentation overview class {number} changed")
    ambiguous = {r["id"] for r in all_effects(doc) if r["inferred_class"] == 5}
    require(all(f"`{key}`" in overview for key in ambiguous),
            "Missing ambiguous case in presentation overview")
    # One census entry can cover several calls to the same helper on a source line.
    ui = [r for r in rng["consumers"] if r["citation"]["file"].startswith("src/ui/")]
    callers = {name for row in all_effects(doc) for name in row["functions"]}
    for site in ui:
        require(site["caller"] in callers, f"Unclassified UI random caller: {site['caller']}")
        check_citation(site["citation"])
    calls = sum(r.get("count", 1) for r in ui)
    files = len({r["citation"]["file"] for r in ui})
    require(f"{calls} direct random call expressions across {files} DOS UI files" in overview,
            "UI random call census changed")


def check_registry(doc):
    em = read(HERE.parent / "execution-model/presentation-effects.json")
    schedule = read(HERE.parent / "execution-model/schedule.json")
    windows_doc = read(HERE.parent / "windows/differences.json")
    mac_ids = {row["id"] for row in read(HERE / doc["references"]["mac"])["records"]}
    require(re.fullmatch("[0-9a-f]{40}", doc["references"]["win16_revision"]),
            "Missing Win16 source revision")
    measurements = read(HERE / "measurements.json")
    if "probe_measurements" in doc["references"]:
        probes = read(HERE / doc["references"]["probe_measurements"])
        require(probes["schema"] == "simant-presentation-measurements-v2",
                "Unknown presentation probe schema")
        for key in ("ordinary", "stocked", "clock_fixture", "animations", "cat_conditional_partition"):
            require(key in probes and key not in measurements, f"Missing or duplicate probe result {key}")
            measurements[key] = probes[key]
    if "active_animation_measurements" in doc["references"]:
        active = read(HERE / doc["references"]["active_animation_measurements"])
        require(active["schema"] == "simant-active-animations-v1" and not active["failures"],
                "Active animation measurement requires a complete cohort")
        for key in ("fight", "insanity", "birth"):
            require(any(rows[key]["entries"] for rows in active["rates"].values()),
                    f"Active animation measurement missed {key}")
            measurements[f"active_{key}"] = active["rates"]
    rng = read(HERE.parent / "execution-model/rng.json")
    check_overview(doc, rng)
    rng_sites = {(row["caller"], row["citation"]["line"], row["callee"]): row["citation"]
                 for row in rng["consumers"]}
    legacy = {row["id"]: row for row in em["effects"]}
    windows = {row["id"]: row for row in windows_doc["records"]}
    clocks = {row["id"]: row for section in schedule.values() if isinstance(section, list)
              for row in section if isinstance(row, dict) and "id" in row}
    original = {row["id"] for row in doc["effects"]}
    effects = {row["id"]: row for row in all_effects(doc)}
    require(len(effects) == len(all_effects(doc)), "Duplicate effect identifier")
    if "ordinary_incidence_measurements" in doc["references"]:
        from incidence_evidence import check
        check(read(HERE / doc["references"]["ordinary_incidence_measurements"]), original)
    require(legacy.keys() <= {row["execution_model"] for row in effects.values()},
            "Some execution-model effects are missing")
    for key, row in effects.items():
        kinds = set(row["kind"])
        require(kinds and kinds <= KINDS, f"{key}: unknown kind")
        if key in original and "rule" in kinds:
            require(row["intent"][0] in VERDICTS and row["intent"][1],
                    f"{key}: missing reason for intent verdict")
        require(row["dos"] and row["dependencies"] and (key not in original or row["alternative"]),
                f"{key}: incomplete effect")
        require(row["win16"] and row["win16_citations"] and row["mac_summary"],
                f"{key}: incomplete cross-edition comparison")
        require(any(c.get("function") for c in row["citations"]), f"{key}: missing DOS function")
        for c in row["win16_citations"]:
            require(c["function"] and c["file"].startswith("src/") and c["line"] > 0 and c["anchor"],
                    f"{key}: invalid Win16 source reference")
        if key not in original:
            require(row["measurement"] is None and not row.get("rng_sites"),
                    f"{key}: static comparison cannot extend pinned DOS measurements")
        citations = list(row["citations"])
        if row["execution_model"]:
            citations.extend(legacy[row["execution_model"]]["citations"])
        for name in row.get("schedule_records", []):
            citations.extend(clocks[name]["citations"])
        for site in row.get("rng_sites", []):
            slot = (site["caller"], site["line"], site["callee"])
            require(slot in rng_sites, f"{key}: RNG census citation missing {slot}")
            citations.append(rng_sites[slot])
        require(citations, f"{key}: missing DOS citation")
        for citation in citations:
            check_citation(citation)
        for ref in row["win16_records"]:
            require(ref in windows, f"{key}: unknown Win16 record {ref}")
            for citation in windows[ref]["dos"]:
                check_citation(citation)
        for ref in (row["measurement"] or "").split():
            require(ref in measurements, f"{key}: unknown measurement {ref}")
        records, shared = row.get("mac_records", []), row.get("mac_effects", [])
        require(set(records) <= mac_ids and set(shared) <= original, f"{key}: bad Mac references")
        require(row["mac_status"] in {"open", "partial", "branch-compared"} and
                bool(row["mac"] or records or shared) == (row["mac_status"] != "open"),
                f"{key}: missing Mac comparison status")
    return effects


def coverage(doc, effects, program):
    functions = {row["id"]: row for row in program["functions"]}
    data = {row["id"]: row for row in program["data"]}
    call_edges = defaultdict(set)
    write_edges = defaultdict(set)
    for edge in program["edges"]:
        a, b = edge["source"], edge["target"]
        if edge["kind"] in {"call", "tail_call"}:
            call_edges[a].add(b)
        if edge["kind"] == "write" and data[b].get("save_records"):
            write_edges[a].add(b)

    settings = doc["graph"]
    roots = {k for k, row in functions.items() if row["category"] in settings["categories"]}
    runtime = settings["runtime_boundary"]
    cuts = {(b["caller"], b["callee"]): b["effect"] for b in settings["boundaries"]}
    delegates = {(b["caller"], b["callee"]): b["effect"] for b in settings["delegated_edges"]}
    names = {row["name"] for row in functions.values()}
    require(runtime in names, "Stack-check graph boundary moved")
    known_ids = {row["name"]: key for key, row in functions.items()}
    for name in ("StartMigrate", "EndMigrate"):
        require(not any(known_ids[name] in targets for targets in call_edges.values()),
                f"Reassess migration reachability: resolved caller of {name}")
    for a, b in cuts.keys() | delegates.keys():
        require(known_ids[b] in call_edges[known_ids[a]], f"Graph edge moved: {a} -> {b}")

    rng = read(HERE.parent / "execution-model/rng.json")
    rng_targets = {row["callee"] for row in rng["original_edges"]} | {
        "SeedRRand", "SeedSRand", "SetSRandSeed", "_srand", "_rand"}
    named_effects = defaultdict(set)
    for key, row in effects.items():
        for name in row["functions"]:
            require(name in names, f"{key}: invalid graph endpoint {name}")
            named_effects[name].add(key)

    def visit(seeds, omit_session):
        paths = {key: (functions[key]["name"],) for key in sorted(seeds)}
        queue = deque(paths)
        while queue:
            a = queue.popleft()
            for b in sorted(call_edges[a] - paths.keys()):
                name = functions[b]["name"]
                if name == runtime or (omit_session and (functions[a]["name"], name) in cuts):
                    continue
                paths[b] = paths[a] + (name,)
                queue.append(b)
        return paths

    presentation = visit(roots, True)
    commands = {effect: visit({known_ids[b] for (a, b), e in cuts.items() if e == effect}, False)
                for effect in set(cuts.values())}
    full = visit(roots, False)
    rows = []
    for key, path in full.items():
        name = functions[key]["name"]
        terminals = [("write", target) for target in write_edges[key]]
        terminals.extend(("rng", functions[target]["name"]) for target in call_edges[key]
                         if functions[target]["name"] in rng_targets
                         or any(entry["name"] in rng_targets for entry in functions[target].get("entries", [])))
        for kind, target in sorted(terminals):
            refs = set(named_effects[name])
            if (name, target) in delegates:
                refs.add(delegates[name, target])
            if key not in presentation:
                refs.update(effect for effect, paths in commands.items() if key in paths)
            require(refs and refs <= effects.keys(),
                    f"Uncovered {kind} along {' -> '.join(path)}: {target}")
            rows.append({"caller": name, "target": target, "kind": kind, "path": path,
                         "effects": sorted(refs), "presentation_path": key in presentation,
                         "dos_entry": key})
    return sorted(rows, key=lambda row: (row["caller"], row["kind"], row["target"], row["dos_entry"]))


def check_mac(doc, mac_root):
    from capstone import Cs, CS_ARCH_M68K, CS_MODE_BIG_ENDIAN, CS_MODE_M68K_000

    references = doc["references"]
    require(hashlib.sha256((mac_root / "SimAnt.rsrc").read_bytes()).hexdigest()
            == references["mac_resource_sha256"], "Mac resource identity changed")
    bounds = read(mac_root / "mpw-export-boundaries.json")
    require(bounds["source_sha256"] == references["mac_export_plan_sha256"], "Mac export plan changed")
    extents = {(r["resource_id"], r["entry_resource_offset"]): r["end_resource_offset"]
               for r in bounds["functions"]}
    codes = {}
    for number, expected in references["mac_code_sha256"].items():
        code = (mac_root / "code" / f"CODE_{number}.bin").read_bytes()
        require(hashlib.sha256(code).hexdigest() == expected, f"Mac CODE {number} changed")
        codes[int(number)] = code
    for operand, expected in references["mac_direct_references"].items():
        word = bytes.fromhex(operand)
        sites = [f"{number}:{at:04X}" for number, code in sorted(codes.items())
                 if number != 0 for at in range(4, len(code) - 1, 2)
                 if code[at:at + 2] == word]
        require(sites == expected, f"Mac direct operand census changed: {operand}")
    for resource in references.get("mac_string_resources", []):
        blob = (mac_root / "strings" / f"STRHASH_{resource['id']}.bin").read_bytes()
        require(hashlib.sha256(blob).hexdigest() == resource["sha256"],
                f"Mac STR# {resource['id']} changed")
    md = Cs(CS_ARCH_M68K, CS_MODE_BIG_ENDIAN | CS_MODE_M68K_000)
    md.skipdata = True
    for rng in references["mac_s_rng"]:
        slot = int(rng["slot"], 16)
        offset, load, segment, trap = struct.unpack_from(">4H", codes[0], slot - 18)
        require((load, segment, trap, offset + 4) == (0x3F3C, 2, 0xA9F0, int(rng["target"], 16)),
                f"Mac CODE 0 jump-table binding changed: {rng['name']}")
        body = list(md.disasm(codes[segment][offset + 4:offset + 26], offset + 4))
        require(any(i.mnemonic == "eori.w" and i.op_str == "#$1bf5, d0" for i in body),
                f"Mac S feedback instruction changed: {rng['name']}")
        suffix = rng["name"].removeprefix("SRand")
        operation = ("divu.w", "$4(a7), d0") if suffix == "1" else ("andi.w", f"#${int(suffix)-1:x}, d0")
        require((body[-1].mnemonic, body[-1].op_str) == operation,
                f"Mac S output reduction changed: {rng['name']}")
    for entry in references.get("mac_other_rng", []) + references.get("mac_app_entry_slots", []):
        slot = int(entry["slot"], 16)
        offset, load, segment, trap = struct.unpack_from(">4H", codes[0], slot - 18)
        require((load, segment, trap, offset + 4)
                == (0x3F3C, entry["code"], 0xA9F0, int(entry["target"], 16)),
                f"Mac CODE 0 jump-table binding changed: {entry['slot']}")
    count = 0
    for row in all_effects(doc):
        for evidence in row["mac"]:
            code = evidence["code"]
            start, end = (int(evidence[key], 16) for key in ("export", "end"))
            if "direct_caller" in evidence:
                caller = evidence["direct_caller"]
                at = int(caller["at"], 16)
                parsed = next(md.disasm(codes[code][at:at + 8], at), None)
                require(parsed and parsed.mnemonic == "jsr" and parsed.op_str == f"${start:x}(pc)",
                        f"Mac local entry call changed: {code}:{at:04X}")
                require(codes[code][end - 2:end] == b"\x4e\x75",
                        f"Mac local routine terminal return changed: {code}:{end:04X}")
            elif "entry_slot" in evidence:
                slot = int(evidence["entry_slot"], 16)
                offset, load, segment, trap = struct.unpack_from(">4H", codes[0], slot - 18)
                require((load, segment, trap, offset + 4) == (0x3F3C, code, 0xA9F0, start),
                        f"Mac CODE 0 routine entry changed: {code}:{start:04X}")
                require(codes[code][end - 2:end] == b"\x4e\x75",
                        f"Mac routine terminal return changed: {code}:{end:04X}")
            else:
                require(extents[code, start] == end, f"Mac export extent changed: {code}:{start:04X}")
            body = {f"{i.address:04X}": [i.mnemonic, i.op_str] for i in md.disasm(codes[code][start:end], start)}
            for at, expected in evidence["instructions"].items():
                require(body.get(at) == expected, f"Mac instruction changed: {code}:{at}")
                count += 1
            for table, cases in evidence.get("jump_tables", {}).items():
                base = int(table, 16)
                for index, target in cases.items():
                    delta, = struct.unpack_from(">h", codes[code], base + 2 * int(index))
                    require(base + delta == int(target, 16),
                            f"Mac jump-table target changed: {code}:{table}[{index}]")
    print(f"Verified {count} Macintosh instructions and the shared S jump-table bindings.")


def check_win(doc, win_root):
    windows = read(HERE.parent / "windows/differences.json")
    expected = windows["provenance"]["win16_exe_sha256"]
    require(hashlib.sha256((win_root / "assets/SIMANTW.EXE").read_bytes()).hexdigest() == expected,
            "Win16 executable identity changed")
    with (win_root / "evidence/disassembly/cards.jsonl").open(encoding="utf-8") as file:
        cards = {row["symbol"]: row for line in file if (row := json.loads(line))}
    targets = read(win_root / "src/recovery.json")["targets"]
    count = source_count = 0
    for row in all_effects(doc):
        for citation in row["win16_citations"]:
            name = citation["function"]
            require(any(targets.get(symbol, {}).get("source") == citation["file"]
                        for symbol in (name, "_" + name, name.upper())),
                    f"Win16 source mapping changed: {name}")
            check_citation(citation, win_root)
            source_count += 1
        for evidence in row["win16_extra"]:
            card = cards[evidence["entry"]]
            require(card["exe_sha256"] == expected, f"Win16 card image changed: {card['symbol']}")
            require(evidence["coordinate"] == f"{card['segment']}:{card['offset']:04X}",
                    f"Win16 card entry moved: {card['symbol']}")
            calls = {name for call in card["calls"] for name in call.get("names", [])}
            require(set(evidence["calls"]) <= calls, f"Win16 calls changed: {card['symbol']}")
            count += 1
    print(f"Verified {count} additional Win16 entries and {source_count} source citations.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--program", type=Path, default=ROOT / "build/current/semantic/program.json")
    parser.add_argument("--coverage-out", type=Path)
    parser.add_argument("--mac-root", type=Path)
    parser.add_argument("--win-root", type=Path)
    parser.add_argument("--incidence-root", type=Path,
                        help="Also reconstruct incidence counts from retained raw captures under this repository root")
    args = parser.parse_args()
    doc = read(HERE / "effects.json")
    effects = check_registry(doc)
    if args.incidence_root:
        from incidence_evidence import check
        check(read(HERE / doc["references"]["ordinary_incidence_measurements"]),
              {r["id"] for r in doc["effects"]}, args.incidence_root)
    rows = coverage(doc, effects, read(args.program))
    if args.coverage_out:
        args.coverage_out.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    direct = [row for row in rows if row["presentation_path"]]
    for label, group in (("Presentation paths", direct), ("Including session commands", rows)):
        print(f"{label}: {sum(r['kind'] == 'rng' for r in group)} RNG edges, "
              f"{sum(r['kind'] == 'write' for r in group)} saved-state write edges.")
    if args.mac_root:
        check_mac(doc, args.mac_root)
    if args.win_root:
        check_win(doc, args.win_root)
    print(f"Verified {len(effects)} effect records.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError) as exc:
        print(f"presentation evidence: {exc}", file=sys.stderr)
        raise SystemExit(1)
