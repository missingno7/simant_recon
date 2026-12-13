"""Check static edition comparisons, local RNG witnesses and save arithmetic."""

import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
from functools import lru_cache


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SAVE_FILE = "src/ui/save_load.c"
SAVE_COUNT = 307
SAVE_BYTES = 48_386
WIN_SAVE_SEGMENT = 8
WIN_SAVE_OFFSET = 0x9570


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def source_lines(root, filename):
    relative = Path(filename)
    require(not relative.is_absolute() and ".." not in relative.parts,
            f"citation must be relative to its checkout: {filename}")
    path = root / relative
    encoding = "latin1" if path.suffix in {".c", ".h", ".asm", ".inc"} else "utf-8"
    return path.read_text(encoding=encoding).splitlines()


def check_source(root, citation):
    filename = citation["file"]
    line = citation["line"]
    lines = source_lines(root, filename)
    require(1 <= line <= len(lines) and citation["anchor"]
            and citation["anchor"] in lines[line - 1],
            f"anchor moved or changed at {filename}:{line}: {citation['anchor']!r}")
    if "extent_sha256" in citation:
        end = citation["end_line"]
        require(line <= end <= len(lines), f"invalid source extent at {filename}:{line}")
        contents = "\n".join(lines[line - 1:end]).encode("latin1")
        require(digest(contents) == citation["extent_sha256"],
                f"compared body changed at {filename}:{line}-{end}")


def check_stamp(image, stamp):
    offset = int(stamp["file_offset"], 16)
    require(offset >= 0 and image.startswith(stamp["text"].encode("ascii") + b"\0", offset),
            f"version stamp changed at file offset {offset:#x}")


def check_dos_instructions(claim, sites):
    """Decode the complete cited interval from the appropriate DOS root or overlay."""
    import context

    base, data = context.exemod.load().unit_bytes(claim["unit"])
    start = claim["seg"] * 16 + claim["off"] - base
    code = data[start:start + claim["size"]]
    lo, hi = (int(sites[i]["at"], 16) for i in (0, -1))
    decoded = [{"at": f"{ins.address:04X}", "mnemonic": ins.mnemonic, "operands": ins.op_str}
               for ins in context.md.disasm(code, claim["off"]) if lo <= ins.address <= hi]
    require(decoded == sites, f"DOS instructions changed at {lo:04X}-{hi:04X}")


def check_draw_order(row, rng):
    key = row["id"]
    witness = row["draw_order"]
    entry = next((e for e in rng["evaluation_order"] if e["id"] == witness["rng_ref"]), None)
    require(entry and entry["disassembly"].startswith(f"python tools/context.py {key}"),
            f"{key}: wrong DOS RNG comparison")
    dos = row["dos"][0]
    unit, segment, _ = dos["address"].split(":")
    sites = {site: edge["callee"] for edge in rng["original_edges"] if edge["caller"] == key
             for site in edge["sites"]}
    calls = [sites[f"{unit}:{int(segment, 16) * 16 + int(ins['at'], 16):05X}"]
             for ins in dos["instructions"] if ins["mnemonic"] == "lcall"]
    player = key == "InitYelloAnt"
    expected = ["SRand16"] * 2 + ["SRand8"] * 2 if player else ["SRand1"] * 4
    require(calls == expected, f"{key}: wrong DOS S calls")
    words = []
    state = witness["s_before"]
    for _ in range(4):
        state = ((state << 1) & 0xFFFF) ^ (0x1BF5 if state & 0x8000 else 0)
        words.append(state)
    require(words == witness["s_words"], f"{key}: S sequence changed")
    for edition in ("dos", "win16"):
        sample = witness[edition]
        instructions = row[edition][0]["instructions"]
        if player:
            bounds = [16, 16, 8, 8]
            signs = [-1, 1] if edition == "dos" else [1, -1]
            operation = "32 + second - first" if edition == "dos" else "32 + first - second"
            operands = ["di, cx", "bx, word ptr [bp - 0xa]"] if edition == "dos" else ["si, ax", "bx, ax"]
            require([i["operands"] for i in instructions if i["mnemonic"] == "sub"] == operands,
                    f"{key}: missing {edition} subtraction evidence")
            bias = 32
        else:
            # DOS loads the range in a register before PUSH. Win16 pushes immediates.
            if edition == "dos":
                bounds = [int(i["operands"].split(", ")[1], 16) for i in instructions
                          if i["mnemonic"] == "mov" and ", 0x" in i["operands"]]
            else:
                bounds = [int(i["operands"], 16) for i in instructions if i["mnemonic"] == "push"]
            signs, operation, bias = [1, 1], "first + second", 0
        require(len(bounds) == 4 and all(b > 0 for b in bounds)
                and sample["bounds"] == bounds and sample["operation"] == operation,
                f"{key}: {edition} draw order changed")
        values = [word % bound for word, bound in zip(words, bounds)]
        candidate = [bias + signs[0] * values[i] + signs[1] * values[i + 1] for i in (0, 2)]
        require(sample["candidate"] == candidate, f"{key}: {edition} trial coordinates changed")
    # Check every Win16 expansion, including both replacement paths in DoAntLions.
    expansions = {"_InitYelloAnt": 1} if player else {
        "_AddRandAntLion": 1, "_InitAntLions": 1, "_DoAntLions": 2}
    for symbol, copies in expansions.items():
        citation = next((c for c in row["win16"] if c.get("symbol") == symbol), None)
        require(citation, f"{key}: missing Win16 placement site {symbol}")
        code = citation["instructions"]
        targets = [i["targets"] for i in code if i["mnemonic"] == "lcall"]
        require(targets == [["_" + name] for name in expected] * copies,
                f"{key}: wrong Win16 S calls")
        if not player:
            pushes = [int(i["operands"], 16) for i in code if i["mnemonic"] == "push"]
            require(pushes == witness["win16"]["bounds"] * copies, f"{key}: wrong Win16 bounds")


def check_rules(evidence, windows, original, save):
    provenance = evidence["provenance"]
    coverage = provenance["rule_comparison"]
    manifest = read_json(ROOT / "layout/manifest.json")["modules"]
    claims = {c["name"]: (m["source"], c) for m in manifest.values() for c in m.get("claims", [])}
    simulation = {name for name, (path, _) in claims.items() if path.startswith("src/simulation/")}
    mac = {r["id"] for r in read_json(HERE.parent / "mac/differences.json")["records"]}
    rules = {r["id"]: r for r in evidence["records"] if r.get("classification") == "DIFFERENT-RULE"}
    require(len(simulation) == coverage["simulation_pairs"] and
            len(simulation.intersection(rules)) == coverage["simulation_differences"] and
            len(rules.keys() - simulation) == coverage["other_differences"],
            "rule comparison coverage changed")
    if windows:
        check_stamp(windows.image, provenance["version_stamps"]["win16"])
        for name in simulation:
            target = windows.targets["_" + name]
            require(target["proof"] == "BYTE_MATCHED_RECONSTRUCTION" and
                    (windows.root / target["source"]).is_file(), f"missing Win16 counterpart for {name}")
    if original:
        image = (ROOT / "assets/SIMANT.EXE").read_bytes()
        require(digest(image) == provenance["dos_oracle_sha256"], "DOS EXE hash mismatch")
        check_stamp(image, provenance["version_stamps"]["dos"])
        sys.path.insert(0, str(ROOT / "tools"))
    for name, row in rules.items():
        path, claim = claims[name]
        dos, win = row["dos"][0], row["win16"][0]
        require(dos["symbol"] == name and dos["file"] == path and claim["provenance"].startswith("EXACT")
                and win["symbol"] == "_" + name and win["admission"] == "src/recovery.json"
                and win["proof"] == "BYTE_MATCHED_RECONSTRUCTION", f"{name}: mismatched function pair")
        for key, site in (("dos_ref", dos), ("win_ref", win["source"])):
            ref = f"{name} {site['file']}:{site['line']}-{site['end_line']}"
            require(row[key] == ref and site["extent_sha256"], f"{name}: stale {key}")
        require(row["mac"]["finding"] and set(row["mac"]["refs"]) <= mac,
                f"{name}: missing or unknown Mac evidence")
        require(row["inferred"]["consequence"] and row["inferred"]["assessment"],
                f"{name}: missing interpretation")
        if original and dos.get("instructions"):
            check_dos_instructions(claim, dos["instructions"])
    rng = read_json(HERE.parent / "execution-model/rng.json")
    for name in ("InitYelloAnt", "AddRandAntLion"):
        check_draw_order(rules[name], rng)
    require(save[177] == (2, 1, "LayDownQueenMode"), "queen mode record changed")
    threshold = rules["SaveGame"]["free_space"]
    low_word = (SAVE_BYTES * 125) & 0xFFFF
    require(threshold == {"multiplier": 125, "low_word": low_word, "divisor": 100,
                          "exclusive_minimum": low_word // 100}, "Win16 space threshold changed")
    return len(rules)


def negative_controls(evidence, save):
    """Challenge the joins and arithmetic without modifying source, evidence or images."""
    for name, keys, wrong in (
        ("SpiderScan", ("classification",), "same-body"),
        ("IncFoodHere", ("dos_ref",), "IncFoodHere src/ui/experiment_tools.c:1-2"),
        ("NewGame", ("mac", "refs"), ["unknown"]),
        ("InitYelloAnt", ("draw_order", "win16", "candidate"), [34, 37]),
        ("AddRandAntLion", ("draw_order", "dos", "bounds"), [64, 65, 32, 33]),
        ("SaveGame", ("free_space", "exclusive_minimum"), SAVE_BYTES * 125 // 100),
    ):
        changed = deepcopy(evidence)
        target = next(row for row in changed["records"] if row["id"] == name)
        for key in keys[:-1]:
            target = target[key]
        target[keys[-1]] = wrong
        try:
            check_rules(changed, None, False, save)
        except ValueError:
            continue
        raise ValueError(f"{name}: accepted incorrect {'.'.join(keys)}")


def dos_save_records():
    """Read the explicit SaveRec initializer, including its terminating row."""
    source = "\n".join(source_lines(ROOT, SAVE_FILE))
    _, found, initializer = source.partition("save_record_table[308] = {")
    require(found, "DOS save initializer not found")
    table = initializer.split("};", 1)[0].strip()
    rows = []
    for line in table.splitlines():
        match = re.fullmatch(r"\s*\{\s*(\d+),\s*(\d+),\s*(.*?)\s*\},?\s*", line)
        require(match, f"unrecognized DOS save row: {line}")
        width, count, target = match.groups()
        target = target.removeprefix("(void far *)").removeprefix("&")
        if target == "(HistGraphColors + 20)":
            require(len(rows) == 99, "the history button record moved")
            target = "HistButtStates"
        rows.append((int(width), int(count), target))
    require(rows and rows[-1] == (0, 0, "0"), "invalid DOS save terminator")
    require(len(rows) == SAVE_COUNT + 1 and all(width and count for width, count, _ in rows[:-1]),
            "invalid DOS save record count")
    require(sum(width * count for width, count, _ in rows) == SAVE_BYTES,
            "DOS save length changed")
    return rows


class WindowsEvidence:
    def __init__(self, path, provenance):
        self.root = path.resolve()
        self.image = (self.root / "assets/SIMANTW.EXE").read_bytes()
        symbol_file = (self.root / "assets/SIMANTW.SYM").read_bytes()
        require(digest(self.image) == provenance["win16_exe_sha256"], "Win16 EXE hash mismatch")
        require(digest(symbol_file) == provenance["win16_sym_sha256"], "Win16 SYM hash mismatch")
        # Use the read-only NE and MAPSYM readers from the reference checkout.
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(self.root / "tools"))
        try:
            import mapsym
            import ne
            self.segments = {s["number"]: s for s in ne.parse(self.image)["segments"]}
            self.symbols = {
                (s["number"], x["offset"]): x["name"]
                for s in mapsym.parse(symbol_file)["segments"] for x in s["symbols"]
            }
        finally:
            sys.path.pop(0)
        with (self.root / "evidence/disassembly/cards.jsonl").open(encoding="utf-8") as file:
            self.cards = {card["symbol"]: card for line in file if (card := json.loads(line))}
        self.targets = read_json(self.root / "src/recovery.json")["targets"]
        self.exe_hash = provenance["win16_exe_sha256"]
        self.sym_hash = provenance["win16_sym_sha256"]

    def read(self, segment, offset, length):
        area = self.segments[segment]
        require(0 <= offset <= offset + length <= area["logical_size"],
                f"Win16 segment read exceeds bounds at {segment}:{offset:04X}")
        start = area["file_offset"] + offset
        return self.image[start:start + length]

    def check(self, citation):
        if "file" in citation:
            check_source(self.root, citation)
        elif "hex" in citation:
            segment = citation["segment"]
            offset = int(citation["offset"], 16)
            expected = bytes.fromhex(citation["hex"])
            require(self.read(segment, offset, len(expected)) == expected,
                    f"Win16 data differs at {segment}:{offset:04X}")
        else:
            card = self.cards[citation["symbol"]]
            require(card["exe_sha256"] == self.exe_hash and card["sym_sha256"] == self.sym_hash,
                    f"wrong oracle in Win16 card {citation['symbol']}")
            # The disassembly cards freeze the source and proof at card creation.
            # Later full translation units are admitted through src/recovery.json.
            target = card
            if "admission" in citation:
                require(citation["admission"] == "src/recovery.json" and "source" in citation,
                        "missing or unknown Win16 source admission")
                target = self.targets[citation["symbol"]]
                require((card["segment"], card["offset"]) == (target["segment"], target["offset"]),
                        f"Win16 card and admitted target disagree for {citation['symbol']}")
            require((target["segment"], target["offset"], target["proof"]) ==
                    (citation["segment"], int(citation["entry"], 16), citation["proof"]),
                    f"Win16 function entry or proof changed for {citation['symbol']}")
            if "source" in citation:
                require(target["source"] == citation["source"]["file"],
                        f"Win16 admitted source moved for {citation['symbol']}")
                check_source(self.root, citation["source"])
            instructions = {item["offset"]: item for item in card["disassembly"]}
            for site in citation.get("instructions", []):
                offset = int(site["at"], 16)
                item = instructions[offset]
                names = sorted({name for ref in item["references"] for name in ref.get("names", [])})
                require((item["mnemonic"], item["operands"], names) ==
                        (site["mnemonic"], site["operands"], site["targets"]),
                        f"Win16 instruction changed at {citation['symbol']}:{site['at']}")
                original = bytes.fromhex(item["bytes"])
                require(self.read(card["segment"], offset, len(original)) == original,
                        f"Win16 card byte mismatch at {citation['symbol']}:{site['at']}")

    def check_save_records(self, dos):
        code_segment = self.segments[3]
        require(any(0xA39B in fixup["sites"] and
                    fixup["target"] == {"kind": "internal", "segment": WIN_SAVE_SEGMENT, "offset": 0}
                    for fixup in code_segment["relocations"]),
                "Win16 SaveGame selector does not target descriptor segment")
        fixups = {
            site: fixup["target"]
            for fixup in self.segments[WIN_SAVE_SEGMENT]["relocations"]
            for site in fixup["sites"]
        }
        for index, expected in enumerate(dos):
            offset = WIN_SAVE_OFFSET + index * 8
            width, count, target_offset, selector = struct.unpack(
                "<4H", self.read(WIN_SAVE_SEGMENT, offset, 8))
            if index == SAVE_COUNT:
                require((width, count, target_offset, selector) == (0, 0, 0, 0),
                        "invalid Win16 save terminator")
                continue
            target = fixups[offset + 6]
            # NE uses the segment-start relocation for a selector. The pointer's
            # offset word is the object's offset within that segment.
            require(target["kind"] == "internal" and target["offset"] == 0,
                    f"unsupported Win16 save target for record {index}")
            name = self.symbols[target["segment"], target_offset].removeprefix("_")
            require((width, count, name) == expected,
                    f"record {index} differs: DOS {expected}, Win16 {(width, count, name)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original", action="store_true", help="decode DOS original instruction sites and stamp")
    parser.add_argument("--negative-controls", action="store_true", help="challenge rule and arithmetic checks")
    parser.add_argument("--win16", type=Path, help="read-only reference checkout of simantw_recon")
    args = parser.parse_args()
    evidence = read_json(HERE / "differences.json")
    require(evidence["schema"] == "simant-dos-win16-differences-v1", "unknown registry schema")
    provenance = evidence["provenance"]
    oracle = read_json(ROOT / "layout/oracle.lock.json")["inputs"]
    require(provenance["dos_oracle_sha256"] == oracle["SIMANT.EXE"]["sha256"],
            "DOS oracle identity differs")
    symbols = read_json(ROOT / "layout/symbols.json")["code"]
    known_data_pairs = {
        (pair["dos"], pair["dos_name"], pair["win16"], pair["delta"])
        for pair in read_json(ROOT / "evidence/cross_version/data-alignment/matches.json")
    }
    windows = WindowsEvidence(args.win16, provenance) if args.win16 else None
    for name in ("SHARED.DAT", "SHARED.NDX"):
        fixture = provenance["resource_fixtures"][name]
        require(fixture["dos"] == oracle[name]["sha256"], f"DOS {name} identity differs")
        require(fixture["dos"] != fixture["win16"], f"{name} difference claim no longer holds")
        if windows:
            require(digest((windows.root / "assets" / name).read_bytes()) == fixture["win16"],
                    f"Win16 {name} hash mismatch")
    ids = set()
    counts = Counter()
    for row in evidence["records"]:
        key = row["id"]
        try:
            require(key and key not in ids, f"duplicate or empty record id: {key}")
            ids.add(key)
            require(all(row[k] for k in ("group", "verdict", "summary", "dos", "win16")),
                    "missing bilateral evidence or verdict")
            for citation in row["dos"]:
                check_source(ROOT, citation)
                if "symbol" in citation:
                    data = symbols[citation["symbol"]]
                    address = f"{data['unit']}:{data['seg']:04X}:{data['off']:04X}"
                    require(address == citation["address"], f"DOS address changed for {citation['symbol']}")
                counts["dos"] += 1
            if pair := row.get("data_pair"):
                require(tuple(pair[k] for k in ("dos", "dos_name", "win16", "delta")) in known_data_pairs,
                        "data correspondence moved")
            if windows:
                for citation in row["win16"]:
                    windows.check(citation)
                    counts["windows"] += 1
        except (KeyError, OSError, ValueError) as error:
            raise ValueError(f"{key}: {error}") from error

    save = dos_save_records()
    require("save-records" in ids, "save comparison entry missing")
    save_bytes = json.dumps(save, separators=(",", ":")).encode("ascii")
    require(digest(save_bytes) == provenance["save_schema_sha256"],
            "DOS save record order, widths or target names changed")
    rules = check_rules(evidence, windows, args.original, save)
    if args.negative_controls:
        negative_controls(evidence, save)
    if windows:
        windows.check_save_records(save)
        checked = f"{counts['windows']} Win16 citations and bilateral save records"
    else:
        checked = "Win16 checks available with --win16"
    if args.original:
        checked += ", DOS stamp and original instructions"
    if args.negative_controls:
        checked += ", negative controls"
    print(f"PASS: {len(ids)} records, {rules} static rule differences, 2 draw witnesses, "
          f"{counts['dos']} DOS citations, "
          f"{SAVE_COUNT} DOS save records ({SAVE_BYTES:,} bytes); {checked}.")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, OSError, ValueError) as error:
        sys.exit(f"FAIL: {error}")
