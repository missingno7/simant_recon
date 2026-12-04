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
