"""Check DOS citations and optionally corroborate them with the Win16 checkout."""

import argparse
from collections import Counter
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
            require((card["segment"], card["offset"], card["proof"]) ==
                    (citation["segment"], int(citation["entry"], 16), citation["proof"]),
                    f"Win16 function entry or proof changed for {citation['symbol']}")
            if "source" in citation:
                require(card["source"] == citation["source"]["file"],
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
    if windows:
        windows.check_save_records(save)
        checked = f"{counts['windows']} Win16 citations and bilateral save records"
    else:
        checked = "Win16 checks available with --win16"
    print(f"PASS: {len(ids)} records, {counts['dos']} DOS citations, "
          f"{SAVE_COUNT} DOS save records ({SAVE_BYTES:,} bytes); {checked}.")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, OSError, ValueError) as error:
        sys.exit(f"FAIL: {error}")
