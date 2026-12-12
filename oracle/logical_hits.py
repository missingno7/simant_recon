"""First-hit bindings for the original logical-v2 guest. No candidate addresses."""
from pathlib import Path
from collections import defaultdict
from types import SimpleNamespace
import hashlib
import json
import re
import struct

ROOT = Path(__file__).resolve().parents[1]
RNG = ROOT / "evidence/semantic/execution-model/rng.json"
INPUTS = ("oracle/logical_observer.inc", "oracle/logical_v2.py", "oracle/logical_hits.py",
          "oracle/logical_suite.py", "oracle/semantic.py", "oracle/semantic_observer.inc",
          "oracle/ideal.py", "layout/manifest.json", "layout/symbols.json",
          "src/program.json", "src/ui/save_load.c", "dos/acceptance.py", "oracle/snapshot.py",
          RNG.relative_to(ROOT).as_posix(), "evidence/semantic/commands/catalogue.json",
          "tools/compiler.py", "tools/modules.py", "tools/records.py", "tools/modctx.py",
          "tools/coverage.py", "layout/toolchain.json",
          "evidence/semantic/execution-model/schedule.json", "evidence/semantic/scheduling/profile.json",
          *(f"evidence/semantic/{model}-model/state-machines.json" for model in ("ant", "world", "yard", "game")))


def source_lines(text, profile, wanted):
    """Translate LINNUM's expanded line numbers back to the unmodified C file.

    Follow the compiler's include policy, including repeated headers and blank
    lines consumed by INCLUDE_RE. Never infer a line from its neighbours.
    """
    from tools import compiler
    expanded = compiler.expand_includes(text, profile).splitlines()
    seen, changes = set(), []
    for match in compiler.INCLUDE_RE.finditer(text):
        body = compiler.expand_includes(match[0], profile, seen)
        changes.append((text.count("\n", 0, match.end()) + 1, body.count("\n") - match[0].count("\n")))
    result = {}
    for n, line in enumerate(text.splitlines(), 1):
        if n not in wanted or line.lstrip().startswith(("#", "/*", "*", "//")):
            continue
        index = n + sum(delta for end, delta in changes if end < n)
        if expanded[index-1] != line:
            raise ValueError(f"Expanded source line mismatch at {n}")
        result[index] = n
    return result


def cited_sites():
    """Re-prove C functions once per suite and bind direct, interior statement PCs.

    LINNUM maps a statement to its first instruction. It cannot establish
    which way a test went, or that all effects of a statement completed.
    """
    from tools import records, coverage, modules
    wanted = defaultdict(set)
    baseline = defaultdict(set)
    rows, _ = coverage.registry_rows([], [])
    for row in rows:
        if row["kind"] in ("transition", "schedule"):
            for ref in row["source_citations"]:
                if ref["direct"] and ref["line"] and ref["line"] == ref["last"]:
                    wanted[ref["path"]].add(ref["line"])
                    if not ref.get("statement_probe"):
                        baseline[ref["path"]].add(ref["line"])
    manifest = json.loads((ROOT / "layout/manifest.json").read_text())
    for module in manifest["modules"].values():
        path = module["source"]
        if path not in wanted or module["lang"] != "c":
            continue
        # A diagnostic build may supply missing LINNUM records. Keep exactly
        # the same extent/fixup test against DOS for each function below.
        diagnostic = not {"/Zi", "/Zd"}.intersection(module["flags"])
        if diagnostic:
            module = dict(module, flags=[*module["flags"], "/Zi"])
        text = (ROOT / path).read_text(encoding="ascii")
        if hashlib.sha256(text.encode()).hexdigest() != module["source_sha256"]:
            raise ValueError(f"Changed source for DOS lines: {path}")
        lines = source_lines(text, records.compiler.verify_profile(module["profile"]), wanted[path])
        claims = module["claims"]
        collected = {}
        proof = modules.verify_module(text, module, claims, collect=collected, man=manifest)
        if not proof["compile_ok"]:
            raise ValueError(f"Line binding compile failed for {path}: {proof['log']}")
        raw = collected["object"]
        obj = records.modctx.read_obj(raw)
        frame = records.modctx.FrameMap(SimpleNamespace(functions=claims), obj)
        segment = records.modctx.code_segment_index(obj, frame.segment)
        _, groups = records.omf_stream(raw, segment)
        by_offset = defaultdict(set)
        for group in groups:
            for line, offset in group:
                by_offset[offset].add(line)
        for start, original, name, size, extent in frame.anchors:
            if size != extent or not proof["claims"].get(name, {}).get("exact"):
                continue
            for offset, entries in by_offset.items():
                if not start < offset < start + extent or len(entries) != 1:
                    continue
                line = lines.get(next(iter(entries)))
                if line is not None:
                    pc = module["seg"] * 16 + original + offset - start
                    suffix = ":extra" if diagnostic or line not in baseline[path] else ""
                    yield module["unit"], pc, f"line:{path}:{line}:{module['unit']}:{pc:X}{suffix}"


def probes(image, claims, base, addresses, lines=()):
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

    for unit, pc, label in lines:
        yield from bind(unit, pc, label)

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

