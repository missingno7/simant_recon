"""Coalesced physical ranges required by the semantic snapshot projection."""
from bisect import bisect_right
from dataclasses import dataclass

from . import decode, snapshot


def projected_records(tree):
    for field in tree.values():
        if isinstance(field, snapshot.Field):
            if not field.memory:
                yield field.symbol
        else:
            yield from projected_records(field)


def selected_records():
    selected = set(projected_records(snapshot.TREE)) | {"OptionStates"}
    for suffix in snapshot.PLANES.values():
        selected.add("ListIndex" + suffix)
        selected.update(suffix + "list" + name for name in "XYTMS")
    return sorted(selected)


def save_spans(binding, base):
    for name in selected_records():
        _, length, _ = snapshot.records()[name]
        symbol, extra = name, 0
        if name.startswith("("):
            symbol, extra = name[1:-1].split(" + ")
        yield name, base + binding.addresses[symbol] + int(extra), length


def coalesce(spans):
    result = []
    for address, length in sorted(spans):
        end = address + length
        if length <= 0 or address < 0 or end > decode.acceptance.DUMP_BYTES:
            raise ValueError(f"Invalid semantic span {address:#x}+{length:#x}")
        if result and address <= result[-1][1]:
            result[-1] = (result[-1][0], max(end, result[-1][1]))
        else:
            result.append((address, end))
    return tuple((start, end - start) for start, end in result)


@dataclass(frozen=True)
class SpanPlan:
    saved: tuple
    live: tuple
    clocks: tuple
    spans: tuple
    starts: tuple
    offsets: tuple
    width: int

    @classmethod
    def from_binding(cls, binding, base):
        saved = tuple(save_spans(binding, base))
        live = tuple((field.symbol, base + binding.addresses[field.symbol], field.length)
                     for field in decode.LIFE)
        clocks = tuple((name, base + offset, length) for name, (offset, length) in binding.runtime.items())
        clocks += (("bios_tick", 0x46c, 4),)
        spans = coalesce((address, length) for _, address, length in saved + live + clocks)
        offsets = []
        width = 0
        for _, length in spans:
            offsets.append(width)
            width += length
        return cls(saved, live, clocks, spans, tuple(a for a, _ in spans), tuple(offsets), width)

    def decode(self, raw, tick):
        if len(raw) != self.width:
            raise ValueError(f"Step {tick} span frame requires {self.width} bytes, got {len(raw)}")

        def read(address, length):
            i = bisect_right(self.starts, address) - 1
            if i < 0 or address + length > self.starts[i] + self.spans[i][1]:
                raise ValueError(f"Unbound semantic span at {address:#x}")
            start = self.offsets[i] + address - self.starts[i]
            return raw[start:start + length]

        state = {name: read(address, length) for name, address, length in self.saved + self.live}
        runtime = {name: int.from_bytes(read(address, length), "little")
                   for name, address, length in self.clocks}
        return snapshot.project(state, phase="after_step", tick=tick, runtime=runtime)
