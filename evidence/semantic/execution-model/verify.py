"""Verify the execution-model registries against the current source.

Run with --oracle to cross-check the original DOS direct calls, using the
repository's inventory walker and the hash-locked assets/SIMANT.EXE.
"""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ENTRIES = frozenset({
    "SRand1", "SRand2", "SRand4", "SRand8", "SRand16", "SRand32", "SRand64",
    "SRand128", "SRand256", "SGIRand", "SGRand", "SGSRand", "RRand", "rand",
    "srand", "SeedSRand", "SeedRRand", "SetSRandSeed", "GetSRandSeed",
    "SetRRandSeed", "GetRRandSeed", "RandTurn", "Bounce", "GetRandDir",
})
LITERALS = re.compile(r'''/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*' ''',
                      re.DOTALL | re.VERBOSE)
IDENTIFIER = re.compile(r"\b[A-Za-z_]\w*\b")
DECL_PREFIX = re.compile(r"\s*(?:(?:extern|static|far|near|unsigned|long|int|void)\s+)+")


def scan_source():
    """Count occurrences by line and callee, including multiple calls per line."""
    sites = Counter()
    indirect = []
    symbols = json.loads((ROOT / "layout/symbols.json").read_text(encoding="utf-8"))
    canonical = {name.lower(): name for name in ENTRIES}
    canonical.update({name.lower(): row["alias_of"] for name, row in symbols["code"].items()
                      if row.get("alias_of") in ENTRIES})
    names = "|".join(map(re.escape, sorted(canonical)))
    c_entry = re.compile(r"\b_?(" + names + r")\s*\(", re.IGNORECASE)
    asm_entry = re.compile(r"\b(?:call|jmp)\s+(?:(?:far|near|ptr)\s+)*_?("
                           + names + r")\b", re.IGNORECASE)
    for path in sorted((ROOT / "src").rglob("*")):
        if path.suffix not in {".c", ".h", ".asm", ".inc"}:
            continue
        rel = path.relative_to(ROOT).as_posix()
        source = path.read_text(encoding="latin1")
        # Preserve offsets so a multiline comment or string cannot shift a citation.
        clean = LITERALS.sub(lambda m: re.sub(r"[^\n]", " ", m[0]), source)
        is_asm = path.suffix in {".asm", ".inc"}
        if is_asm:
            clean = re.sub(r";[^\n]*", lambda m: " " * len(m[0]), clean)
        if rel == "src/simulation/random.c":
            # These canonical macro uses generate the eight function definitions.
            clean = re.sub(r"(?m)^[ \t]*SRAND_MASK\([^\n]*",
                           lambda m: " " * len(m[0]), clean)
        starts = [0] + [m.end() for m in re.finditer("\n", clean)]
        known = set()
        if not is_asm:
            for match in c_entry.finditer(clean):
                line = bisect_right(starts, match.start(1))
                prefix = clean[starts[line - 1]:match.start()]
                if not prefix.strip() and line > 1:
                    prefix = clean[starts[line - 2]:match.start()]
                # Declarations and definitions have a return type before the name.
                if not DECL_PREFIX.fullmatch(prefix):
                    sites[rel, line, canonical[match[1].lower()]] += 1
                known.add(match.start(1))
        for match in asm_entry.finditer(clean):
            line = bisect_right(starts, match.start(1))
            sites[rel, line, canonical[match[1].lower()]] += 1
            known.add(match.start(1))
        for match in IDENTIFIER.finditer(clean):
            name = match[0].lstrip("_").lower()
            if name in canonical and match.start() + match[0].startswith("_") not in known:
                line = bisect_right(starts, match.start())
                before = clean[starts[line - 1]:match.start()].strip().lower()
                if not (is_asm and before in {"public", "extrn", "extern"}):
                    indirect.append((rel, line, match[0]))
    return sites, indirect


def oracle_calls():
    tools_path = str(ROOT / "tools")
    sys.path.insert(0, tools_path)
    import inventory
    import symbols

    inv = inventory.Inventory().run()
    registry = symbols.load()
    by_address = {}
    targets = {}
    for scope in ("code", "runtime"):
        for name, row in registry[scope].items():
            if row.get("alias_of"):
                continue
            coordinate = (row["unit"], row["seg"] * 16 + row["off"])
            by_address.setdefault(coordinate, name)
            if name.lstrip("_") in ENTRIES:
                targets[coordinate] = name.lstrip("_")

    edges = defaultdict(list)
    for unit, site, target_unit, target, kind in sorted(set(inv.call_sites)):
        if (target_unit, target) in targets:
            owner = inv.insn_owner.get((unit, site))
            if owner is None:
                raise ValueError(f"Unowned original call at {unit}:{site:05X}")
            caller = by_address.get(owner, f"{owner[0]}:{owner[1]:05X}")
            edges[caller, targets[target_unit, target]].append(f"{unit}:{site:05X}")
    return dict(edges)


def citations(value):
    if isinstance(value, dict):
        if {"file", "line", "anchor"} <= value.keys():
            yield value
        for child in value.values():
            yield from citations(child)
    elif isinstance(value, list):
        for child in value:
            yield from citations(child)


def zero_state_cases():
    """Run original CRT, patch loop, reseed and retry paths. Stop before stack exhaustion."""
    import runpy
    events = runpy.run_path(str(HERE.parent / "events/verify.py"))
    b, machine = events["b"], events["machine"]
    addr, words = b.symbol_address, b.words
    s = addr("simulation_lfsr_state")
    r = b.match.DGROUP_SEG * 16 + 0x7BBE  # pinned rand.c member
    assert {((x << 1) & 65535) ^ (0x1BF5 if x & 32768 else 0)
            for x in range(65536)} == set(range(65536))

    def observe(vm, name, fn):
        pc = addr(name)
        vm.cpu.hook_add(b.uc.UC_HOOK_CODE, lambda *_: fn(), begin=pc, end=pc)

    def args(vm, count):
        base = vm.reg("ss") * 16 + vm.reg("sp") + 4
        return [vm.word(base + 2*i) for i in range(count)]

    def bounded(vm, case):
        try:
            vm.run(case)
        except b.ExecutionError as error:
            assert "edge sample complete" in str(error), error
        else:
            raise AssertionError("retry path returned")

    def clock(tick):
        vm = machine("SeedRRand")
        assert vm.word(s) == 0
        vm.run(b.Case("startup", callbacks={"TickCount": b.Callback(0, lambda *_: (tick, 0))}))
        seed = tick ^ 0x3751
        warm = ((seed << 1) & 65535) ^ (0x1BF5 if seed & 32768 else 0)
        assert vm.word(s) == warm
        state = tick
        for _ in range(warm & 127):
            state = (214013 * state + 2531011) & 0xFFFFFFFF
        assert vm.read(r, 4) == state.to_bytes(4, "little")
        return vm.read(r, 4)

    # Conditional census, not a distribution for actual startup times.
    # Precompute the affine CRT advances for 108 + (0..127) calls.
    advances = [(1, 0)]
    for _ in range(108 + 127):
        mul, add = advances[-1]
        advances.append((214013*mul & 0xffffffff, (214013*add + 2531011) & 0xffffffff))
    zero_ticks = []
    for tick in range(65536):
        seed = tick ^ 0x3751
        count = ((seed << 1) ^ (0x1bf5 if seed & 32768 else 0)) & 127
        mul, add = advances[108 + count]
        if ((mul*tick + add) >> 16) & 32767 == 16384:
            zero_ticks.append(tick)
    assert zero_ticks == [35873]

    clock(0x3751)
    clock(0x3750)
    for entry, tick, index in (("RandYard", 35873, 107), ("DoPreLoadInits", 35873, 107),
                               ("RandYard", 167, 24), ("RandYard", 185, 154)):
        initial = clock(tick)
        state = int.from_bytes(initial, "little")
        expected = []
        for _ in range(192):
            state = (214013 * state + 2531011) & 0xFFFFFFFF
            expected.append((((state >> 16) & 32767) % 32767 - 0xC000) & 32767)
        assert expected[index] == 0
        vm = machine(entry)
        cb = {"initControls": b.Callback(0, lambda *_: 0)}
        writes = [(r, initial), (addr("CurGameType"), words(2)), (addr("TERRAINset"), words(0))]
        if index != 107:
            cb["RandWorld"] = b.Callback(5, lambda *_: 0)
            vm.run(b.Case("generate", writes=writes, callbacks=cb))
            assert vm.raw_trace[-1]["args"] == [expected[107], 0, 1, 11, 8]
            seeds = vm.read(addr("YMapSeeds"), 384)
            assert seeds == words(*expected)
            if index == 24:
                # The zero house transfer is continued by logical-ops/special_xfer.
                continue
            vm = machine("XferPatch")
            writes += [(addr("YMapSeeds"), seeds), (addr("CurYardPnt"), words(11, 8)),
                       (addr("YMapPnt"), words(10, 12)), (addr("ColonyTotalBlack"), words(2)),
                       (addr("YMapPopB") + 10*16 + 12, b"\x01")]
            cb = {n: b.Callback(0, lambda *_: 0)
                  for n in ("myBeginSong", "DrawMap", "InvalQueenStorageDisp")}
        draws, seeds_set, sow = [], [], []
        observe(vm, "SetSRandSeed", lambda: seeds_set.append(args(vm, 1)[0]))
        observe(vm, "InitSow", lambda: sow.append(vm.word(s)))

        def draw():
            if sow:
                draws.append((args(vm, 1)[0], vm.word(s)))
                if len(draws) == 10:
                    raise ValueError("edge sample complete")

        observe(vm, "SRand1", draw)
        bounded(vm, b.Case(entry, writes=writes, callbacks=cb, max_instructions=2000000,
                           max_blocks=500000))
        assert vm.read(addr("YMapSeeds"), 384) == words(*expected)
        assert seeds_set == sow == [0] and draws == [(128, 0), (64, 0)] * 5
        assert vm.read(addr("MapA"), 1) == b"\x38"

    for side in "BR":
        name = "GetOut" + side
        vm = machine(name)
        trace = []

        def visit():
            trace.append((name, args(vm, 1)[0]))
            if len(trace) == 16:
                raise ValueError("edge sample complete")

        observe(vm, name, visit)
        for mask in (2, 8):
            observe(vm, "SRand" + str(mask), lambda mask=mask: trace.append((mask, vm.word(s))))
        bounded(vm, b.Case(name, args=[63], writes=[(s, words(0))]))
        assert trace == [(name, 63), (2, 0), (8, 0)] * 5 + [(name, 63)]
    print("PASS: S permutation, clock seeds, yard/load/transfer zero and bounded sow/exit retries")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--oracle", action="store_true")
    args = parser.parse_args()
    registries = {name: json.loads((HERE / f"{name}.json").read_text(encoding="utf-8"))
                  for name in ("schedule", "rng", "presentation-effects")}
    source_lines = {}
    errors = []
    citation_count = 0
    for registry in registries.values():
        for citation in citations(registry):
            citation_count += 1
            file, line, anchor = (citation[key] for key in ("file", "line", "anchor"))
            path = ROOT / file
            if file not in source_lines:
                try:
                    source_lines[file] = path.read_text(encoding="latin1").splitlines()
                except OSError:
                    source_lines[file] = []
            lines = source_lines[file]
            if not (anchor and 0 < line <= len(lines) and anchor in lines[line - 1]):
                errors.append(f"{file}:{line} anchor missing: {anchor!r}")

    rng = registries["rng"]
    expected = Counter()
    for row in rng["consumers"]:
        loc = row["citation"]
        expected[loc["file"], loc["line"], row["callee"]] += row.get("count", 1)
        if not (row["caller"] and row["subsystem"] and row["condition"]):
            errors.append(f"Incomplete RNG annotations at {loc['file']}:{loc['line']}")
    actual, indirect = scan_source()
    for label, delta in (("Unregistered", actual - expected), ("Stale", expected - actual)):
        for (file, line, callee), count in sorted(delta.items()):
            errors.append(f"{label} RNG call {file}:{line} {callee} ({count})")
    for file, line, spelling in indirect:
        errors.append(f"Review RNG reference {file}:{line} {spelling}")

    if args.oracle:
        zero_state_cases()
        recorded = {(row["caller"], row["callee"]): row["sites"] for row in rng["original_edges"]}
        original = oracle_calls()
        for key in sorted(recorded.keys() | original.keys()):
            if recorded.get(key) != original.get(key):
                errors.append(f"Original call edge differs {key}: {original.get(key)}")
        source_counts = Counter()
        for row in rng["consumers"]:
            source_counts[row["caller"], row["callee"]] += row.get("count", 1)
        changes = source_counts.keys() ^ original.keys()
        explained = {(row["caller"], row["callee"]) for row in rng["edge_explanations"]}
        if changes != explained:
            errors.append(f"Unreconciled source/original edges: {sorted(changes ^ explained)}")
        observed_counts = {(caller, callee, source_counts[caller, callee], len(original[caller, callee]))
                           for caller, callee in source_counts.keys() & original.keys()
                           if source_counts[caller, callee] != len(original[caller, callee])}
        recorded_counts = {(row["caller"], row["callee"], row["source_calls"], row["original_instructions"])
                           for row in rng["instruction_count_explanations"]}
        if observed_counts != recorded_counts:
            errors.append(f"Unreconciled source/original counts: {sorted(observed_counts ^ recorded_counts)}")
        print(f"Original graph: {len(original)} caller/callee pairs, "
              f"{sum(map(len, original.values()))} call instructions")

    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"Verified {citation_count} source anchors and {sum(actual.values())} RNG calls "
          f"on {len(actual)} line/callee pairs.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
