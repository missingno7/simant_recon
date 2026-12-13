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
PACKED_STATE_BASE = -0x1006
PACKED_STATE_SIZE = 3170
PACKED_STATE_LIMIT = PACKED_STATE_BASE + PACKED_STATE_SIZE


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


def step_s(state):
    return ((state << 1) & 0xFFFF) ^ (0x1BF5 if state & 0x8000 else 0)


def check_yard_witnesses(witnesses):
    # Condition on the S word immediately before a scatter coordinate pair.
    # The terrain prefix and whether the stamp passes its tile tests are separate.
    for witness in witnesses:
        state = witness["s_before_pair"]
        draws = []
        for _ in range(2):
            state = step_s(state)
            draws.append(state)
        require(draws == witness["s_words"], "yard witness S sequence changed")
        for key, limits in (("dos_and_win16", (125, 61)), ("mac", (127, 63))):
            coords = [word % bound + 1 for word, bound in zip(draws, limits)]
            require(coords == witness[key], f"{key}: yard witness coordinates changed")


def check_first_patch_stamps(witnesses):
    """Prove first-trial admission in either multi-tile pass, using write footprints."""
    for witness in witnesses:
        seed = witness["patch_seed"]
        r_draw = witness["r_draw"]
        require(0 <= r_draw < 0x7FFF and (r_draw + 0x4000) & 0x7FFF == seed,
                "first-patch seed transform changed")
        state = seed

        def draw(bound):
            nonlocal state
            state = step_s(state)
            return state % bound

        def untouched(x, y, radius=0):
            return all(x + radius < left or x - radius > right
                       or y + radius < top or y - radius > bottom
                       for left, top, right, bottom in footprints)

        for _ in range(128 * 64):
            draw(16)
        rocks = draw(3) + 2
        # Treat every attempted rock rectangle as touched, even if it was rejected.
        footprints = []
        for attempts, size, xmax, ymax in ((6 * rocks, 5, 122, 58),
                                           (12 * rocks, 3, 124, 60)):
            for _ in range(attempts):
                y, x = draw(ymax), draw(xmax)
                footprints.append((x, y, x + size - 1, y + size - 1))

        # RandYard cleared Life and both nests before installing the patch seed.
        lions = []
        for _ in range(draw(4) + 1):
            x, y = draw(64) + draw(65), draw(32) + draw(33)
            require(0 < x < 127 and 0 < y < 63 and untouched(x, y, 1),
                    "first lion trial needs a clear in-bounds neighbourhood")
            footprints.append((x - 1, y - 1, x + 1, y + 1))
            lions.append([x, y])
        sows = []
        for _ in range(2):
            x, y = draw(128), draw(64)
            require(untouched(x, y), "first sow trial needs untouched base terrain")
            sows.append([x, y, draw(8)])
            footprints.append((x, y, x, y))
        two_cell = witness.get("scatter_pass", 1) == 2
        if two_cell:
            for _ in range(20):
                x, y = draw(127) + 1, draw(63) + 1
                require(x < 127 and y < 63, "prefix stamp can cross a map edge")
                footprints.append((x, y, x + 1, y + 1))
        require([rocks, lions, sows, state] ==
                [witness[key] for key in ("rock_groups", "lions", "sows", "s_before_pair")],
                "first-patch scatter prefix changed")

        x, y = draw(127) + 1, draw(63) + 1
        require([x, y] == witness["mac"], "first-patch scatter coordinate changed")
        if two_cell:
            tile = 0x24 + 2 * draw(2)
            footprint = ((0, 0, tile), (1, 0, tile + 1))
        else:
            footprint = ((0, 0, 0x20), (1, 0, 0x21), (0, 1, 0x22), (1, 1, 0x23))
        destinations = []
        outside_allocation = None
        for dx, dy, tile in footprint:
            row, column = x + dx, y + dy
            # MapA and MapB have separate allocations. The next pointer after
            # MapA[127] selects MapB[0]; a column of 64 adds one row's stride.
            if row == 128:
                row, column = divmod(column, 64)
                destinations.append(["MapB", row, column, tile])
            else:
                row, column = divmod(row * 64 + column, 64)
                if row == 128:
                    outside_allocation = len(destinations)
                else:
                    require(untouched(row, column), "stamp test needs untouched base terrain")
                destinations.append(["MapA", row, column, tile])
        require(destinations == witness["destinations"]
                and outside_allocation == witness.get("outside_allocation"),
                "first-patch stamp destinations changed")


class MacintoshEvidence:
    def __init__(self, path, provenance):
        from capstone import Cs, CS_ARCH_M68K, CS_MODE_BIG_ENDIAN, CS_MODE_M68K_000

        self.md = Cs(CS_ARCH_M68K, CS_MODE_BIG_ENDIAN | CS_MODE_M68K_000)
        self.md.skipdata = True
        self.resource = self.check_file(path / "SimAnt.rsrc", provenance["mac_resource_sha256"])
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
            if "word" in table:
                expected = struct.pack(">H", table["word"])
            else:
                expected = bytes.fromhex(table["hex"]) if "hex" in table else bytes(table["bytes"])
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

    def packed_state_copies(self, start, end):
        data = self.code[8]
        instructions = list(self.md.disasm_lite(data[start:end], start))
        address = r"(-\$[a-f0-9]+)\(a5\)"
        result = []
        sizes = {"move.b": 1, "move.w": 2, "move.l": 4}
        for index, (at, _, mnemonic, operands) in enumerate(instructions):
            if match := re.fullmatch(address + ", " + address, operands):
                require(mnemonic in sizes,
                        f"unrecognized packed state scalar at {at:04X}")
                width = sizes[mnemonic]
                src, dst = match.groups()
            elif (mnemonic, operands) == (".byte", "0xa0, 0x2e"):
                (_, _, load_src, src_op), (_, _, load_dst, dst_op), (_, _, load_size, size_op) = (
                    instructions[index - 3:index])
                src_match = re.fullmatch(address + ", a0", src_op)
                dst_match = re.fullmatch(address + ", a1", dst_op)
                size_match = re.fullmatch(r"#\$([a-f0-9]+), d0", size_op)
                require(load_src == load_dst == "lea.l" and src_match and dst_match
                        and load_size in ("moveq", "move.l") and size_match,
                        f"unrecognized packed state block copy at {at:04X}")
                src, dst = src_match[1], dst_match[1]
                width = int(size_match[1], 16)
            else:
                continue
            source, destination = (int(value.replace("$", "0x"), 16) for value in (src, dst))
            to_buffer = PACKED_STATE_BASE <= destination < PACKED_STATE_LIMIT
            live, packed = (source, destination) if to_buffer else (destination, source)
            require(PACKED_STATE_BASE <= packed <= packed + width <= PACKED_STATE_LIMIT,
                    f"copy outside packed state at {at:04X}")
            result.append(([packed - PACKED_STATE_BASE, width, live], to_buffer))
        return result

    def check_packed_state(self, layout):
        expected = layout["copies"]
        forward = set(layout["load_copies_to_buffer"])
        require(self.packed_state_copies(0x0590, 0x0D84) ==
                [(copy, True) for copy in expected]
                and self.packed_state_copies(0x136A, 0x1B5E) ==
                [(copy, copy[0] in forward) for copy in expected],
                "Mac save and load state copies changed")
        offset = 8  # two RNG longs, whose setter/getter calls are checked separately
        for start, width, _ in expected:
            require(width > 0 and start == offset, "gap or overlap in Mac packed state")
            offset += width
        tail = self.globals[PACKED_STATE_BASE + offset:PACKED_STATE_LIMIT]
        require(offset == layout["end_of_fields"] and len(tail) == PACKED_STATE_SIZE - offset
                and not any(tail),
                "Mac packed state tail extent or initial bytes changed")
        copies = {start: (width, live) for start, width, live in expected}
        require(forward <= copies.keys(), "unknown forward copy in Mac load")
        for extra in layout["mac_only"]:
            require(copies[extra["offset"]] == (extra["bytes"], extra["a5"]),
                    "Mac-only field moved in packed state")


def check_resource_slices(slices, oracle, windows_doc, win, mac):
    """Compare the payload installed as the sine quadrant by the three builds."""
    dos = ROOT / "assets/SHARED.DAT"
    expected = slices["sha256"]
    for platform, path, identity in (
        ("dos", dos if dos.is_file() else None, oracle["SHARED.DAT"]["sha256"]),
        ("win16", win.root / "assets/SHARED.DAT" if win else None,
         windows_doc["provenance"]["resource_fixtures"]["SHARED.DAT"]["win16"]),
    ):
        if path:
            data = MacintoshEvidence.check_file(path, identity)
            start = slices[platform]
            require(digest(data[start:start + 128]) == expected,
                    f"{platform} sine-quadrant payload changed")
    if mac:
        start = slices["mac"]
        require(digest(mac.resource[start:start + 128]) == expected,
                "Mac sine-quadrant payload changed")


def check_yard_heap(mac, directory, witness):
    """Bind the one-past address in a retained Mac reference startup snapshot."""
    manifest = MacintoshEvidence.check_file(directory / "snapshot.json", witness["manifest_sha256"])
    snapshot = json.loads(manifest)
    memory = MacintoshEvidence.check_file(directory / "memory.bin", witness["memory_sha256"])
    require(snapshot["memory_sha256"] == witness["memory_sha256"]
            and snapshot["machine_model"] == witness["machine_model"]
            and snapshot["image_sha256"] == witness["image_sha256"], "Mac heap snapshot identity changed")
    for number in (3, 8):
        image, = (row for row in snapshot["code_ranges"] if row["resource_id"] == number)
        base, length, offset = (image[k] for k in ("runtime_base", "size", "resource_offset"))
        require(memory[base:base + length] == mac.code[number][offset:offset + length],
                f"Mac reference CODE {number} differs from the extracted resource")
    a5 = snapshot["runtime"]["a5"]
    surface, = struct.unpack_from(">I", memory, a5 - 0x3072)
    black_nest, = struct.unpack_from(">I", memory, a5 - 0x2e72)
    rows = struct.unpack_from(">128I", memory, a5 - 0x3072)
    require(rows == tuple(range(surface, surface + 8192, 64)),
            "Mac snapshot surface row allocation changed")
    one_past = surface + 8192
    require(one_past == black_nest and memory[one_past] == witness["one_past_byte"] < 0x18,
            "Mac snapshot corner-gate bytes changed")
    print(f"Mac reference snapshot: MapA end aliases MapB[0][0] at {one_past:#x}, byte {memory[one_past]:#04x}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mac-root", type=Path, help="directory produced by mac_ref.py --extract-disc")
    parser.add_argument("--win-root", type=Path, help="Win16 reference checkout with EXE, SYM and cards")
    parser.add_argument("--yard-heap-snapshot", type=Path, help="retained Mac reference startup snapshot")
    args = parser.parse_args()
    if args.yard_heap_snapshot and not args.mac_root:
        parser.error("--yard-heap-snapshot requires --mac-root")
    doc = read(HERE / "differences.json")
    windows_doc = read(HERE.parent / "windows" / "differences.json")
    provenance = doc["provenance"]
    require(doc["schema"] == "simant-dos-win16-mac-differences-v1", "unknown comparison schema")
    oracle = read(ROOT / "layout/oracle.lock.json")["inputs"]
    require(provenance["dos_oracle_sha256"] == oracle["SIMANT.EXE"]["sha256"],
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
            check_first_patch_stamps(record["first_patch_stamps"])
            if args.yard_heap_snapshot:
                check_yard_heap(mac, args.yard_heap_snapshot, record["mac_reference_heap"])
        if mac and "mac_save_chunks" in record:
            mac_save_bytes = mac.check_save_chunks(record["mac_save_chunks"])
            mac.check_packed_state(record["mac_packed_state"])
        if "sine_quadrant" in record:
            check_resource_slices(record["sine_quadrant"], oracle, windows_doc, win, mac)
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
