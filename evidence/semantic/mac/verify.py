"""Check the evidence coordinates in the static DOS/Win16/Mac rule comparison."""

import argparse
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import struct
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
VERDICTS = {"identical", "different-constants", "different-algorithm", "absent", "open"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def windows_verifier():
    spec = importlib.util.spec_from_file_location(
        "windows_evidence", HERE.parent / "windows" / "verify.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def words(data):
    require(len(data) % 2 == 0, "odd-sized global resource")
    return struct.iter_unpack(">H", data)


def expand_globals(data, zero):
    # CODE 1:005A-006A copies a word and, after zero words, reads a byte
    # count from ZERO. The DBRA pre-test in the loader permits a zero count.
    counts = iter(words(zero))
    expanded = bytearray()
    for (word,) in words(data):
        expanded.extend(word.to_bytes(2, "big"))
        if word == 0:
            (size,) = next(counts)
            expanded.extend(bytes(size))
    require(next(counts, None) is None, "unused ZERO counts")
    return expanded


def check_yard_witnesses(witnesses):
    # Condition on the S word immediately before a scatter coordinate pair.
    # The terrain prefix and whether the stamp passes its tile tests are separate.
    for witness in witnesses:
        state = witness["s_before_pair"]
        draws = []
        for _ in range(2):
            high_bit = state & 0x8000
            state = (state << 1) & 0xFFFF
            if high_bit:
                state ^= 0x1BF5
            draws.append(state)
        require(draws == witness["s_words"], "yard witness S sequence changed")
        for key, limits in (("dos_and_win16", (125, 61)), ("mac", (127, 63))):
            coords = [word % bound + 1 for word, bound in zip(draws, limits)]
            require(coords == witness[key], f"{key}: yard witness coordinates changed")


class MacintoshEvidence:
    def __init__(self, path, provenance):
        from capstone import Cs, CS_ARCH_M68K, CS_MODE_BIG_ENDIAN, CS_MODE_M68K_000

        self.md = Cs(CS_ARCH_M68K, CS_MODE_BIG_ENDIAN | CS_MODE_M68K_000)
        self.md.skipdata = True
        self.check_file(path / "SimAnt.rsrc", provenance["mac_resource_sha256"])
        self.code = {
            int(number): self.check_file(path / "code" / f"CODE_{number}.bin", expected)
            for number, expected in provenance["mac_code_sha256"].items()
        }
        globals_ = {
            name: self.check_file(path / "globals" / f"{name}_0.bin", expected)
            for name, expected in provenance["mac_globals_sha256"].items()
        }
        self.globals = expand_globals(globals_["DATA"], globals_["ZERO"])
        require(len(self.globals) == provenance["mac_below_a5_bytes"],
                "expanded Mac global extent changed")
        self.instruction_count = 0

    @staticmethod
    def check_file(path, expected):
        data = path.read_bytes()
        require(digest(data) == expected, f"Mac oracle hash changed at {path}")
        return data

    def call_target(self, code, operands):
        match = re.fullmatch(r"\$([a-f0-9]+)\((a5|pc)\)|\$([a-f0-9]+)", operands)
        require(match, f"unresolved direct Mac call {operands}")
        address = int(match[1] or match[3], 16)
        if match[2] == "a5":
            base = address - 18
            require(16 <= base <= len(self.code[0]) - 8 and (base - 16) % 8 == 0,
                    f"invalid Mac jump slot {address:04X}")
            offset, push, segment, trap = struct.unpack_from(">4H", self.code[0], base)
            require((push, trap) == (0x3F3C, 0xA9F0), f"non-loader slot {address:04X}")
            return f"{segment}:{offset + 4:04X}"
        return f"{code}:{address:04X}"

    def check(self, citation):
        code, entry = citation["code"], int(citation["entry"], 16)
        data = self.code[code]
        anchors = citation["instructions"]
        end = max(int(anchor[0], 16) for anchor in anchors)
        require(entry % 2 == 0 and 4 <= entry <= end < len(data),
                f"invalid Mac instruction extent {code}:{entry:04X}-{end:04X}")
        decoded = {at: (mnemonic, operands) for at, _, mnemonic, operands in
                   self.md.disasm_lite(data[entry:end + 22], entry)}
        for offset, mnemonic, operands, *target in anchors:
            at = int(offset, 16)
            require(at % 2 == 0 and decoded.get(at) == (mnemonic, operands),
                    f"Mac instruction changed at {code}:{offset}")
            if target:
                require(mnemonic.startswith(("jsr", "bsr", "jmp"))
                        and self.call_target(code, operands) == target[0],
                        f"Mac jump target changed at {code}:{offset}")
            self.instruction_count += 1
        for table in citation.get("switches", []):
            base = int(table["offset"], 16)
            for index, expected in enumerate(table["targets"]):
                (delta,) = struct.unpack_from(">h", self.code[code], base + 2 * index)
                require(f"{base + delta:04X}" == expected,
                        f"Mac case target changed at {code}:{base:04X}[{index}]")
        for table in citation.get("globals", []):
            start = len(self.globals) + table["a5"]
            expected = bytes(table["bytes"])
            require(0 <= start <= start + len(expected) <= len(self.globals)
                    and self.globals[start:start + len(expected)] == expected,
                    f"Mac global bytes changed at A5{table['a5']:+#x}")

    def check_save_chunks(self, layout):
        data = self.code[layout["code"]]
        start = int(layout["start"], 16)
        rewrite = int(layout["length_rewrite_at"], 16)
        writer = f"${int(layout['write_wrapper'], 16):x}(pc)"
        instructions = list(self.md.disasm_lite(data[start:rewrite + 12], start))
        sizes = []
        for index, (at, _, mnemonic, operands) in enumerate(instructions):
            if (mnemonic, operands) != ("jsr", writer):
                continue
            _, _, load, operand = instructions[index - 4]
            immediate = re.fullmatch(r"#\$([a-f0-9]+), -\$114\(a6\)", operand)
            if load == "move.l" and immediate:
                size = int(immediate[1], 16)
            else:
                _, _, load_immediate, source = instructions[index - 5]
                immediate = re.fullmatch(r"#\$([a-f0-9]+), d0", source)
                require((load, operand) == ("move.l", "d0, -$114(a6)")
                        and load_immediate == "moveq" and immediate,
                        f"unresolved save write size at {at:04X}")
                size = int(immediate[1], 16)
            if at == rewrite:
                require(size == 4, "Mac save length backpatch must write one long")
                break
            sizes.append(size)
        else:
            raise ValueError("Mac save length backpatch not found")
        expected = [size for _, repetitions, size in layout["blocks"] for _ in range(repetitions)]
        require(sizes == expected and sum(sizes) == layout["bytes"],
                "Mac serialized block order or total changed")
        return sum(sizes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mac-root", type=Path, help="directory produced by mac_ref.py --extract-disc")
    parser.add_argument("--win-root", type=Path, help="Win16 reference checkout with EXE, SYM and cards")
    args = parser.parse_args()
    doc = read(HERE / "differences.json")
    windows_doc = read(HERE.parent / "windows" / "differences.json")
    provenance = doc["provenance"]
    require(doc["schema"] == "simant-dos-win16-mac-differences-v1", "unknown comparison schema")
    require(provenance["dos_oracle_sha256"] ==
            read(ROOT / "layout/oracle.lock.json")["inputs"]["SIMANT.EXE"]["sha256"],
            "DOS oracle identity changed")
    for key in ("win16_exe_sha256", "win16_sym_sha256"):
        require(provenance[key] == windows_doc["provenance"][key], f"Win16 identity differs for {key}")
    sys.dont_write_bytecode = True
    verifier = windows_verifier()
    win = verifier.WindowsEvidence(args.win_root, provenance) if args.win_root else None
    mac = MacintoshEvidence(args.mac_root, provenance) if args.mac_root else None
    dos_sources = 0
    win_anchors = 0
    mac_save_bytes = 0
    ids = set()
    counts = Counter()
    for record in doc["records"]:
        key, verdict = record["id"], record["verdict"]
        require(key not in ids and verdict in VERDICTS and record["scope"] and record["finding"],
                f"invalid comparison record {key}")
        ids.add(key)
        counts[verdict] += 1
        require(record["dos"] and record["win16"], f"{key}: missing DOS or Win16 coordinates")
        require(record["mac"] or verdict == "open", f"{key}: missing Mac coordinates")
        for source in record["dos"]:
            verifier.check_source(ROOT, source)
            dos_sources += 1
        for citation in record["win16"]:
            require(citation.get("instructions") or citation.get("hex") or citation.get("source"),
                    f"{key}: empty Win16 citation")
            if win:
                win.check(citation)
                win_anchors += len(citation.get("instructions", ()))
        for citation in record["mac"]:
            require(citation["instructions"], f"{key}: empty Mac citation")
            if mac:
                mac.check(citation)
        if record["id"] == "MakeYardPatch":
            check_yard_witnesses(record["witnesses"])
        if mac and "mac_save_chunks" in record:
            mac_save_bytes = mac.check_save_chunks(record["mac_save_chunks"])
    print(f"{len(ids)} rule records, {dos_sources} DOS source citations")
    print(", ".join(f"{key}={value}" for key, value in sorted(counts.items())))
    if win:
        win.check_save_records(verifier.dos_save_records())
        print(f"{win_anchors} Win16 instruction anchors and 307 SaveRec descriptors verified")
    if mac:
        print(f"{mac.instruction_count} Mac instruction anchors, jump targets and table data verified")
        print(f"{mac_save_bytes} bytes in the Mac save's fixed write sequence")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, StopIteration, struct.error) as error:
        sys.exit(f"Verification failed. {error}")
