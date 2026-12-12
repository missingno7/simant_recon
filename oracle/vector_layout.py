"""Translation from image-relative bytes to canonical, typed vector elements."""
from collections import defaultdict
from dataclasses import dataclass
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPORT = ROOT / "build/current/semantic/export"


def document(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def integer(t):
    if t["kind"] != "scalar":
        raise ValueError(f"expected scalar, got {t}")
    name = t["name"]
    if name == "void":
        return name
    for part, bits in (("char", 8), ("long", 32), ("short", 16), ("int", 16)):
        if part in name.split():
            return ("u" if "unsigned" in name else "i") + str(bits)
    raise ValueError(f"unsupported integer {name}")


def width(kind):
    return int(kind[1:]) // 8


@dataclass(frozen=True)
class Cell:
    name: str
    index: int
    field: str
    kind: str
    start: int

    def value(self, memory):
        raw = memory[self.start:self.start + width(self.kind)]
        return int.from_bytes(raw, "little", signed=self.kind.startswith("i"))

    def encode(self, value):
        return value.to_bytes(width(self.kind), "little", signed=self.kind.startswith("i"))


def record_fields(t, records, prefix=""):
    """Only contiguous, extent-checked records. Never infer offsets across padding."""
    if t["kind"] == "scalar":
        return [(prefix, integer(t))]
    if t["kind"] == "array":
        return [leaf for i in range(int(t["dimension"], 0))
                for leaf in record_fields(t["of"], records, f"{prefix}[{i}]")]
    if t["kind"] not in ("struct", "union"):
        raise ValueError("no portable scalar view")
    fields = records[t["record"]]["fields"]
    if t["kind"] == "union":
        # GameTime has two equal-width views. Use its named unsigned member.
        if {integer(f["type"]) for f in fields} != {"i32", "u32"}:
            raise ValueError("ambiguous union")
        fields = [next(f for f in fields if integer(f["type"]) == "u32")]
    result = []
    for field in fields:
        if not field["name"] or field["bits"] is not None:
            raise ValueError("anonymous member or bitfield")
        path = (prefix + "." if prefix else "") + field["name"]
        result.extend(record_fields(field["type"], records, path))
    return result


class Layout:
    def __init__(self, rows, records, symbols):
        self.by_byte, self.by_key = {}, {}
        ambiguous = set()
        for row in rows:
            name = row["name"]
            loc = row["address"]
            if not loc:
                continue
            # File-scope definitions joined into the export are not registered symbols.
            # Their names are not unique across files, so vectors do not bind them.
            if name not in symbols and row["size_bytes"].get("status") == "canonical_file_definition":
                continue
            symbol = symbols[name]
            if (symbol["seg"], symbol["off"]) != (loc["segment"], loc["offset"]):
                raise ValueError(f"{name}: symbol disagrees with semantic export")
            start = symbol["seg"] * 16 + symbol["off"]
            size = row["size_bytes"].get("bytes")
            t = row["type"].get("c_type")
            count = 1
            if not t or not size:
                continue
            try:
                while t["kind"] == "array":
                    count *= int(t["dimension"], 0)
                    t = t["of"]
                leaves = record_fields(t, records)
                if count * sum(width(kind) for _, kind in leaves) != size:
                    raise ValueError("uncertain record extent")
            except (TypeError, ValueError, KeyError):
                continue
            for index in range(count):
                for field, kind in leaves:
                    cell = Cell(name, index, field, kind, start)
                    self.by_key[name, index, field] = cell
                    for at in range(start, start + width(kind)):
                        if at in self.by_byte:
                            ambiguous.update((cell, self.by_byte[at]))
                        self.by_byte[at] = cell
                    start += width(kind)
        for cell in ambiguous:
            for at in range(cell.start, cell.start + width(cell.kind)):
                self.by_byte.pop(at, None)

    def private_tables(self, modules, exe):
        """File-local tables are in the declaration census, outside globals.json.

        Accept a whole _DATA contribution only when every initializer and extent
        agrees with the original, in declaration order with MSC word alignment.
        No matching subsequence search and no assumed values for alignment bytes.
        """
        tables = defaultdict(list)
        census = document(ROOT / "evidence/semantic/declarations/inventory.json")
        for r in census["declarations"]:
            if (r["path"].startswith("src/simulation/") and r["kind"] == "object"
                    and r["scope"] == "file" and "static" in r["storage"]
                    and r["role"] == "definition"):
                tables[r["path"]].append(r)
        for module in modules.values():
            path, slot = module["source"], module["placements"].get("_DATA")
            if path not in tables or not slot:
                continue
            lines = (ROOT / path).read_text(encoding="latin1").splitlines()
            base = slot["seg"] * 16 + slot["off"]
            original = exe.read("S27", base, slot["size"])
            pos, cells = 0, []
            for r in tables[path]:
                pos += pos % 2
                source = "\n".join(lines[r["line"] - 1:]).split(";", 1)[0]
                found = re.search(r"=\s*\{([^}]+)\}", source)
                if not found or r["name"] not in source:
                    break
                values = [int(x, 0) for x in found[1].split(",") if x.strip()]
                count, t = 1, r["type"]
                while t["kind"] == "array":
                    count *= int(t["dimension"], 0)
                    t = t["of"]
                if count != len(values):
                    break
                kind = integer(t)
                for i, value in enumerate(values):
                    cell = Cell(r["symbol"], i, "", kind, base + pos)
                    if cell.encode(value) != original[pos:pos + width(kind)]:
                        raise ValueError(f"{r['symbol']}: private table differs from original")
                    cells.append(cell)
                    pos += width(kind)
            else:
                if pos == len(original):
                    for cell in cells:
                        for at in range(cell.start, cell.start + width(cell.kind)):
                            if at in self.by_byte:
                                raise ValueError(f"ambiguous private table {cell.name}")
                            self.by_byte[at] = cell
                        self.by_key[cell.name, cell.index, ""] = cell

    def patch(self, key, values):
        """A field key is a name or (name, first index[, dotted field])."""
        name, index, field = ((key, 0, "") if isinstance(key, str) else
                              (*key, "") if len(key) == 2 else key)
        if isinstance(values, int):
            values = [values]
        for offset, value in enumerate(values):
            cell = self.by_key[name, index + offset, field]
            if any(self.by_byte.get(cell.start + i) != cell for i in range(width(cell.kind))):
                raise ValueError(f"ambiguous patch {key}")
            try:
                yield cell.start, cell.encode(value)
            except OverflowError as error:
                raise ValueError(f"{key}: {value} outside {cell.kind}") from error


def runs(cells, memory):
    """Run-length addressing only. Every entry remains a typed integer."""
    rows = []
    for cell in sorted(cells, key=lambda c: (c.name, c.field, c.index)):
        if (not rows or row["name"] != cell.name or row.get("field", "") != cell.field
                or row["index"] + len(row["values"]) != cell.index):
            row = dict(name=cell.name, index=cell.index, type=cell.kind, values=[])
            if cell.field:
                row["field"] = cell.field
            rows.append(row)
        row["values"].append(cell.value(memory))
    return rows


def project(layout, reads, writes, initial, final, separate=()):
    """The precondition is byte-precise before projection to element granularity."""
    inputs, outputs = set(), set()
    gaps = defaultdict(list)
    for at in sorted((reads | writes) - set(separate)):
        cell = layout.by_byte.get(at)
        if cell is None:
            gaps[at in reads, at in writes].append(at)
        else:
            if at in reads:
                inputs.add(cell)
            if at in writes:
                outputs.add(cell)
    unbound = []
    for (read, write), addresses in gaps.items():
        end = -1
        for at in addresses:
            if at != end:
                item = dict(segment=at >> 4, offset=at & 15, size=0, read=read, write=write)
                unbound.append(item)
            item["size"] += 1
            end = at + 1
    changed = {c for c in outputs if c.value(initial) != c.value(final)}
    return dict(pre=runs(inputs, initial), post=runs(changed, final),
                unchanged_writes=runs(outputs - changed, final),
                unbound=unbound, portable=not unbound)


def registries(directory):
    program = document(ROOT / "src/program.json")
    symbols = document(ROOT / "layout/symbols.json")
    hashes = document(directory / "index.json")["input_hashes"]
    sources = {r["source"] for r in program["modules"]}
    required = {"src/program.json", "layout/symbols.json", "layout/manifest.json",
                "evidence/semantic/declarations/inventory.json"}
    for path in sorted(required | {p for p in sources if p.startswith("src/simulation/")}):
        if hashes.get(path) != sha((ROOT / path).read_bytes()):
            raise ValueError(f"stale semantic export for {path}, run python tools/export.py")
    functions = {row["name"]: row for row in document(directory / "functions.json")["functions"]}
    records = {r["id"]: r for r in document(directory / "types.json")["records"]}
    rows = document(directory / "globals.json")["globals"]
    for row in functions.values():
        path = row["source"].get("path")
        if path and path.startswith("src/simulation/") and path not in sources:
            raise ValueError(f"noncanonical definition {path}")
    return functions, Layout(rows, records, symbols["data"])
