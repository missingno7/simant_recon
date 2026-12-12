"""First-hit bindings for the original logical-v2 guest. No candidate addresses."""
from pathlib import Path
import json
import re
import struct

ROOT = Path(__file__).resolve().parents[1]
RNG = ROOT / "evidence/semantic/execution-model/rng.json"
INPUTS = ("oracle/logical_observer.inc", "oracle/logical_v2.py", "oracle/logical_hits.py",
          "oracle/logical_suite.py", "oracle/semantic.py", "oracle/semantic_observer.inc",
          "oracle/ideal.py", "layout/manifest.json", "layout/symbols.json",
          "src/program.json", "src/ui/save_load.c", "dos/acceptance.py", "oracle/snapshot.py",
          RNG.relative_to(ROOT).as_posix())


def probes(image, claims, base, addresses):
    """Match the loaded instruction and following bytes against relocated DOS code.

    Only bind sites distinguishable at that PC from every other overlay. The
    labels are copied from the registry, never derived from a C line ordinal.
    """
    units = {}
    for unit in image.units():
        start, data = image.unit_bytes(unit)
        loaded = bytearray(data)
        for pos in image.reloc_sites(unit):
            offset = pos - start
            word, = struct.unpack_from("<H", loaded, offset)
            struct.pack_into("<H", loaded, offset, (word + base // 16) & 65535)
        units[unit] = start, loaded

    def bind(unit, pc, label):
        start, data = units[unit]
        sig = data[pc-start:pc-start+32]
        if not sig:
            raise ValueError(f"Outside original image: {label}")
        for other in image.unit_for_linear(pc):
            if other == unit:
                continue
            origin, memory = units[other]
            other_sig = memory[pc-origin:pc-origin+len(sig)]
            if sig.startswith(other_sig):
                return
        yield f"PROBE {base+pc:X} {label} {len(sig)} {sig.hex(' ')}"

    for name, claim in claims.items():
        pc = 16 * claim["seg"] + claim["off"]
        yield from bind(claim["unit"], pc, "fn:" + name)

    # S09:031A and S09:0104 call the CRT once per SaveRec, with the
    # buffer and size still on the stack at the next instruction.
    from .snapshot import records
    for name, (_, size, _) in records().items():
        match = re.fullmatch(r"\((\w+) \+ (\d+)\)", name)
        symbol, extra = (match[1], int(match[2])) if match else (name, 0)
        yield f"RECORD {base + addresses[symbol] + extra:X} {size}"
    for action, caller, offset in (("save", "SaveGame", 0x31a), ("load", "LoadGame", 0x104)):
        claim = claims[caller]
        pc = 16 * claim["seg"] + offset
        if image.read(claim["unit"], pc, 1) != b"\x9a":
            raise ValueError(f"Expected original {action} record call")
        yield from bind(claim["unit"], pc + 5, action)
    for edge in json.loads(RNG.read_text())["original_edges"]:
        for site in edge["sites"]:
            unit, relative = site.split(":")
            pc = int(relative, 16)
            if image.read(unit, pc, 1) not in (b"\x9a", b"\xe8"):
                raise ValueError(f"Expected original RNG call at {site}")
            yield from bind(unit, pc, "rng:" + site)

