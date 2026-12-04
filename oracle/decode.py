"""Read the DOS save stream and conventional-memory observations."""
import json
import re
from dataclasses import dataclass
from pathlib import Path

from dos import acceptance, run
from portable.tests.acceptance.capture_dos_steps import capture_addresses
from portable.tests.acceptance.state_schema import memory_base

from .snapshot import TREE, memory_fields, project, records

ROOT = acceptance.ROOT
LIFE = tuple(memory_fields(TREE))


def save_records(data):
    layout = records()
    length = max(offset + size for offset, size, _ in layout.values())
    if len(data) != length:
        raise ValueError(f"DOS SaveRec stream requires {length} bytes; got {len(data)}")
    return {name: data[offset:offset + size] for name, (offset, size, _) in layout.items()}


def decode_save(data):
    return project(save_records(data), phase="save")


def read(data, offset, length, name):
    if offset < 0 or offset + length > len(data):
        raise ValueError(f"{name} lies outside the DOS memory image")
    return data[offset:offset + length]


@dataclass(frozen=True)
class MemoryBinding:
    # All addresses here are image-relative, except the IBM BIOS tick dword.
    addresses: dict
    runtime: dict

    def decode(self, memory, *, tick=None):
        base = memory_base(memory, self.addresses)
        if base < 0 or base % 16:
            raise ValueError(f"invalid DOS MZ load base {base}")
        state = save_records(acceptance.virtual_save(memory, self.addresses))
        for field in LIFE:
            start = base + self.addresses[field.symbol]
            state[field.symbol] = read(memory, start, field.length, field.symbol)
        values = {name: int.from_bytes(read(memory, base + offset, length, name), "little")
                  for name, (offset, length) in self.runtime.items()}
        values["bios_tick"] = int.from_bytes(read(memory, 0x46c, 4, "BIOS tick"), "little")
        return project(state, phase="memory" if tick is None else "after_step",
                       tick=tick, runtime=values)


@dataclass(frozen=True)
class DosImage:
    binding: MemoryBinding
    step_entry: int
    step_return: int
    entry_signature: bytes
    dgroup: int

    def load_base(self, memory):
        base = memory_base(memory, self.binding.addresses)
        if (base < 0 or base % 16
                or read(memory, base + self.step_entry, len(self.entry_signature), "DoAntSim entry")
                != self.entry_signature
                or read(memory, base + self.step_return, 1, "DoAntSim return") != b"\xcb"):
            raise ValueError("DOS memory does not contain the bound resident DoAntSim")
        return base


def instructions(image, start, end=None):
    from capstone import Cs, CS_ARCH_X86, CS_MODE_16

    decoder = Cs(CS_ARCH_X86, CS_MODE_16)
    decoder.detail = True
    result = []
    end = end if end is not None else start + 128
    for ins in decoder.disasm(image[start:end], start):
        result.append(ins)
        if ins.mnemonic == "retf":
            return result
    raise ValueError(f"missing resident far return at image offset {start:#x}")


def direct_mov(instructions, register, *, write=False, segment=None):
    """Unindexed word loads/stores through DS (default) or explicit CS."""
    from capstone.x86 import X86_OP_MEM, X86_OP_REG

    for ins in instructions:
        if ins.mnemonic != "mov" or len(ins.operands) != 2:
            continue
        reg, mem = reversed(ins.operands) if write else ins.operands
        if reg.type != X86_OP_REG or ins.reg_name(reg.reg) != register or mem.type != X86_OP_MEM:
            continue
        addr = mem.mem
        if mem.size == 2 and not addr.base and not addr.index and ins.reg_name(addr.segment) == segment:
            yield addr.disp


def single(values, name):
    values = list(values)
    if len(values) != 1:
        raise ValueError(f"ambiguous DOS operand binding for {name}: {values}")
    return values[0]


def map_frames(map_path):
    frames = {}
    pattern = r"\s*([0-9A-F]{4}):[0-9A-F]{4}\s+Res\s+_(\w+)"
    for line in map_path.read_text(encoding="latin1").splitlines():
        match = re.match(pattern, line)
        if match:
            frames.setdefault(match[2], int(match[1], 16) * 16)
    return frames


def bind_image(build_report=None):
    # The executable pins and source build admission come from the historical runner.
    original = build_report is None
    if original:
        lock = json.loads((ROOT / "layout/oracle.lock.json").read_text())
        raw, _ = run.pinned_resource("SIMANT.EXE", lock)
        path = ROOT / "assets/SIMANT.EXE"
        symbols = json.loads((ROOT / "layout/symbols.json").read_text())
    else:
        _, raw, _, _ = run.diagnostic_image(build_report)
        report = json.loads(build_report.read_text())
        path = ROOT / report["link"]["candidate_executable"]["path"]
        frames = map_frames(path.with_name("SOURCE.MAP"))
    addresses = capture_addresses(original, path)
    image = raw[int.from_bytes(raw[8:10], "little") * 16:]
    entry, next_function = (addresses[name] for name in ("DoAntSim", "DoSmells"))
    step = instructions(image, entry, next_function)
    exit_pc = step[-1].address
    if step[-1].bytes != b"\xcb" or exit_pc + 1 != next_function:
        raise ValueError("DoAntSim no longer has the expected single terminal far return")
    # No alternate early returns: this decodes the complete bounded function.
    get_s = instructions(image, addresses["GetSRandSeed"])
    seed_offset = single(direct_mov(get_s, "ax"), "GetSRandSeed")
    if original:
        dgroup = addresses["simulation_lfsr_state"] - seed_offset
        rand = symbols["runtime"]["_rand"]
        rand_address = rand["seg"] * 16 + rand["off"]
        tick_frame = symbols["code"]["TickCount"]["seg"] * 16
    else:
        dgroup = frames["gfx_screen_clip_list"]
        rand_address = addresses["rand"]
        tick_frame = frames["TickCount"]
    crt = instructions(image, rand_address)
    low = single(direct_mov(crt, "ax", write=True), "rand low word")
    high = single(direct_mov(crt, "dx", write=True), "rand high word")
    tick = instructions(image, addresses["TickCount"])
    tick_low = single(direct_mov(tick, "ax", segment="cs"), "TickCount low word")
    tick_high = single(direct_mov(tick, "dx", segment="cs"), "TickCount high word")
    if dgroup % 16 or high != low + 2 or tick_high != tick_low + 2:
        raise ValueError("DOS RNG or clock storage binding differs")
    runtime = {
        "simulation_lfsr": (dgroup + seed_offset, 2), "runtime_lcg": (dgroup + low, 4),
        "software_tick": (tick_frame + tick_low, 4),
        "outer_iteration": (addresses["main_iteration_count"], 4),
        "outer_phase": (addresses["main_cycle_phase"], 2),
    }
    return DosImage(MemoryBinding(addresses, runtime), entry, exit_pc, image[entry:entry + 5], dgroup)


def decode_memory(data, build_report=None):
    image = bind_image(build_report)
    image.load_base(data)
    return image.binding.decode(data)
