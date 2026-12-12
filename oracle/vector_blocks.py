"""Static DOS control flow and aggregation of executed Unicorn translation spans."""
from collections import defaultdict
import struct


def linear(row):
    return row["seg"] * 16 + row["off"]


def graph(exe, row, dispatch):
    """Descend from the registered entry. Calls have a distinct continuation.

    Keep table bytes out of the denominator. Use the reviewed inventory's switch
    extents rather than guessing the count from the text preceding a jump.
    """
    from capstone import Cs, CS_ARCH_X86, CS_MODE_16
    decoder = Cs(CS_ARCH_X86, CS_MODE_16)
    unit, base = row["unit"], row["seg"] * 16
    start, limit = linear(row), linear(row) + row["size"]
    data = exe.read(unit, start, row["size"])
    tables = {t["site"]: t for t in row.get("jump_tables", [])}
    heads = {start}
    pending = [start]
    edges = defaultdict(list)
    instructions = {}
    fallthrough = set()
    comparisons = {}
    while pending:
        pc = pending.pop()
        while start <= pc < limit and pc not in instructions:
            ins = next(decoder.disasm(data[pc-start:pc-start+16], pc - base, count=1), None)
            if ins is None or pc + ins.size > limit:
                raise ValueError(f"{row['name']}: undecoded instruction at {pc:x}")
            op = ins.mnemonic
            after = pc + ins.size
            instructions[pc] = after
            if op in ("cmp", "test", "or"):
                comparisons[after] = f"{op} {ins.op_str}"
            if op in ("retf", "ret", "iret", "ljmp"):
                break
            if op == "jmp" and "cs:[" in ins.op_str and pc not in tables:
                # Reviewed gap entries can predate the jump_tables field.
                # Apply the same MSC table probe as the inventory builder.
                import inventory
                probe, destinations = {}, []
                inventory.Inventory().jump_table(unit, row["seg"], pc, ins, destinations, probe)
                if (destinations and min(destinations) == after + 2 * len(destinations)
                        and max(destinations) < limit and probe["jump_tables"][0]["table"] == after):
                    tables[pc] = probe["jump_tables"][0]
            if pc in tables:
                table = tables[pc]
                if (op != "jmp" or "cs:[" not in ins.op_str or table["table"] != after
                        or after + 2 * table["count"] > limit):
                    raise ValueError(f"{row['name']}: unexpected dispatch layout at {pc:x}")
                words = struct.unpack_from(f"<{table['count']}H", data, table["table"] - start)
                dispatch[pc] = (after, tuple(base + value for value in words))
                paths = [(base + value, f"switch index {i}") for i, value in enumerate(words)]
            elif op.startswith(("j", "loop")):
                if not ins.op_str.startswith("0x") and not ins.op_str.isdigit():
                    raise ValueError(f"{row['name']}: indirect jump without inventory at {pc:x}")
                paths = [(base + int(ins.op_str, 0), op)]
                if op != "jmp":
                    paths.append((after, op + " not taken"))
            elif op in ("call", "lcall"):
                paths = [(after, "call returns")]
            else:
                fallthrough.add(pc)
                pc = after
                continue
            for dest, condition in paths:
                if start <= dest < limit:
                    heads.add(dest)
                    pending.append(dest)
                    test = comparisons.get(pc)
                    edges[dest].append((pc, f"{test}, {condition}" if test and op != "jmp" else condition))
            break
    for pc in fallthrough:
        if instructions[pc] in heads:
            edges[instructions[pc]].append((pc, "fall through"))
    blocks = {}
    for head in sorted(heads):
        end = instructions[head]
        while end in instructions and end not in heads:
            end = instructions[end]
        blocks[head] = (end, sorted(edges[head]))
    return blocks


class Coverage:
    def __init__(self, exe):
        self.exe = exe
        self.graphs = {}
        self.dispatch = defaultdict(dict)
        self.hits = defaultdict(set)
        self.direct = defaultdict(int)
        self.portable = defaultdict(int)
        self.bindings = {}

    def blocks(self, row):
        name = row["name"]
        if name not in self.graphs:
            self.graphs[name] = (row, graph(self.exe, row, self.dispatch[name]))
        return self.graphs[name][1]

    def switch(self, row, site, address, destination):
        """Resolve a single word read at an executable CS-relative jump.

        All three addresses have been normalized to the original function.
        Non-jump reads, even of the same word, remain ordinary data accesses.
        """
        blocks = self.blocks(row)
        name = row["name"]
        tables = self.dispatch[name]
        if site not in tables:
            return None
        start, targets = tables[site]
        index, partial = divmod(address - start, 2)
        if partial or not 0 <= index < len(targets):
            return None
        if targets[index] != destination or destination not in blocks:
            raise ValueError(f"{name}: switch destination disagrees with original")
        return dict(function=name, table=sorted(tables).index(site), index=index,
                    block=list(blocks).index(destination))

    def record(self, machine, case):
        target = machine.pair.function["name"]
        ids = {}
        traced = defaultdict(set)
        for name, row in machine.executed.items():
            blocks = self.blocks(row)
            # One Unicorn translation block can span the *fall-through*
            # entry of several static blocks. A hook on starts alone misses them.
            spans = machine.spans[row["unit"]]
            traced[row["unit"]].update(range(linear(row), linear(row) + row["size"]))
            visited = []
            for index, head in enumerate(blocks):
                if any(pc <= head < pc + size for pc, size in spans.items()):
                    visited.append(index)
            if not visited or visited[0] != 0:
                raise ValueError(f"{name}: entry missing from block trace")
            self.hits[name].update(visited)
            ids[name] = visited
        for unit, spans in machine.spans.items():
            for pc, size in spans.items():
                if pc not in traced[unit] or pc + size - 1 not in traced[unit]:
                    raise ValueError(f"{target}: execution outside registered entries at {unit}:{pc:05X}")
        self.direct[target] += 1
        self.portable[target] += int(case["portable"])
        return ids

    def report(self, functions):
        by_file = {}
        results = {}
        for name, (row, blocks) in sorted(self.graphs.items()):
            prefix = f"{row['unit']}:{row['seg']:04X}:"

            def location(addr):
                return prefix + f"{addr - row['seg'] * 16:04X}"

            missing = []
            for index, (head, (end, incoming)) in enumerate(blocks.items()):
                if index not in self.hits[name]:
                    missing.append(dict(id=index, start=location(head), end_exclusive=location(end),
                                        incoming=[dict(site=location(pc), condition=condition)
                                                  for pc, condition in incoming]))
            source = functions.get(name, {}).get("source", {}).get("path") or "compiler runtime"
            tables = [dict(site=location(pc), start=location(start), words=len(targets))
                      for pc, (start, targets) in sorted(self.dispatch[name].items())]
            results[name] = dict(source=source, cases=self.direct[name], portable=self.portable[name],
                                 blocks_total=len(blocks), blocks_covered=len(self.hits[name]),
                                 starts=[location(h) for h in blocks], dispatch_tables=tables, uncovered=missing)
            if self.direct[name]:
                summary = by_file.setdefault(source, dict(functions=[], cases=0, portable=0,
                                                          blocks_total=0, blocks_covered=0))
                summary["functions"].append(name)
                for key in ("cases", "portable", "blocks_total", "blocks_covered"):
                    summary[key] += results[name][key]
        return dict(functions=results, by_source=by_file, bindings=self.bindings)
