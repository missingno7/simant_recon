"""Original-code instrumentation on the existing behavior.Machine loader."""
from collections import defaultdict
from types import SimpleNamespace
import struct

from . import conditional, decode
from .vector_blocks import Coverage, linear
from .vector_layout import ROOT, Cell, document, integer, project, registries, sha, width

b = conditional.tools()
SIMULATION = {"core_simulation", "ant_ai", "colony_management", "strategic_yard",
              "world_generation", "statistics_scoring", "player_control"}
# The export groups these dialogs with player commands. Their bodies in
# ui/yellow_commands.c handle window, sound and event presentation only.
PLAYER_DIALOGS = {"YellowDialog", "LionDialog"}
# Runtime support needed by the simulation. Never open the entire CRT to execution.
RUNTIME = {"__aFchkstk", "_rand", "_srand", "__aFlmul", "__aFldiv", "__aFuldiv",
           "__aFlrem", "__aFulrem", "__aFlshl", "__aFlshr", "__aFulshr"}
MASKS = {f"SRand{1 << bits}": (1 << bits) - 1 for bits in range(1, 9)}
# Descriptive interface names. GetRRandSeed reads 046C:0000, distinct from
# the BIOS clock at 0040:006C. Preserve its actual input from the capture.
PLATFORM = {"bios_keyboard_flags": (0x417, 1), "bios_tick_count": (0x46c0, 4)}


def word(data, at):
    return struct.unpack_from("<H", data, at)[0]


def capture(directory, tick, image):
    receipt = document(directory / "receipt.json")
    if (receipt.get("schema"), receipt.get("target"), receipt.get("boundary")) != (
            "simant-semantic-observation-v1", "original", "DoAntSim:before-retf"):
        raise ValueError("need a V1 original DoAntSim capture")
    if not 1 <= tick <= len(receipt["frames"]):
        raise ValueError("step outside capture")
    frame = receipt["frames"][tick - 1]
    path = directory / "guest" / f"exec-post.{tick}.bin"
    memory = path.read_bytes()
    regs = path.with_suffix(".json")
    if (frame["tick"] != tick or frame["dump"] != path.name or len(memory) != decode.acceptance.DUMP_BYTES
            or sha(memory) != frame["dump_sha256"] or sha(regs.read_bytes()) != frame["registers_sha256"]):
        raise ValueError("capture frame identity mismatch")
    meta = document(regs)
    reg = meta["registers"]
    base = image.load_base(memory)
    if (meta["hit"] != tick or int(meta["dump_address"], 16) != 0
            or int(reg["cs"], 16) * 16 + int(reg["eip"], 16) != base + image.step_return
            or int(reg["ds"], 16) * 16 != base + image.dgroup):
        raise ValueError("capture register binding mismatch")
    return memory, base, frame


def parameter_type(t):
    if t["kind"] == "pointer":
        if integer(t["to"]) != "i16":
            raise ValueError("only int output parameters are supported")
        return "ref_i16"
    return integer(t)


def signed(value, kind):
    bits = 8 * width(kind)
    value &= (1 << bits) - 1
    return value - (1 << bits) if kind[0] == "i" and value >> (bits - 1) else value


class Environment:
    def __init__(self, export, directory, tick):
        self.functions, self.layout = registries(export)
        self.exe = b.exe.load()
        self.image = decode.bind_image()
        self.coverage = Coverage(self.exe)
        self.vectors = {b.exe.MANAGER_SEG * 16 + v.offset: v for v in self.exe.vectors}
        self.entries = defaultdict(dict)
        self.targets = {}
        for row in b.functions.table()["functions"]:
            if row["region"] == "msc_runtime_text":
                # Layout rows are member extents. rand and srand have distinct entries.
                offsets = {e["off"] for e in row.get("entries", [])}
                for entry in row.get("entries", []):
                    if entry["name"] in RUNTIME:
                        off = entry["off"]
                        end = min((o for o in offsets if o > off), default=row["off"] + row["size"])
                        self.entries["root"][row["seg"] * 16 + off] = dict(
                            row, name=entry["name"], off=off, size=end - off)
        for name, info in self.functions.items():
            if info["category"] == "compiler_runtime_linker":
                continue
            unit, seg, off = info["id"].split(":")
            key = unit, int(seg, 16), int(off, 16)
            row = b.functions.by_address()[key]
            self.targets[name] = self.entries[unit][linear(row)] = dict(row, name=name)
        self.seeds = dict(S=self.image.binding.runtime["simulation_lfsr"],
                          R=self.image.binding.runtime["runtime_lcg"])
        self.seed_bytes = {a + i for a, size in self.seeds.values() for i in range(size)}
        self.const = {}
        self.modules = document(ROOT / "layout/manifest.json")["modules"]
        self.module_for = {claim["name"]: key for key, module in self.modules.items()
                           for claim in module["claims"]}
        self.layout.private_tables(self.modules, self.exe)
        self.loaded = set()
        self.code_limit = self.exe.sections[27].load_linear
        self.stack_limit = self._stack_limit()
        if directory:
            self.memory, base, self.frame = capture(directory, tick, self.image)
            # Only resident data, BSS and live storage come from the capture.
            # Code and overlays always come from the hash-locked loader.
            data = bytearray(self.memory[base:])
            self.relocated = set()
            for at in self.exe.reloc_sites("S27"):
                original = word(self.exe.read("S27", at, 2), 0)
                if word(data, at) == (original + base // 16) & 65535:
                    struct.pack_into("<H", data, at, original)
                    self.relocated.add(at)
            # fracSIN uses the captured far pointer as int[64]. Keep the canonical
            # pointer name for its indexed referent. No host/DOS pointer is exported.
            self.sine = b.symbol_address("sine_quadrant_resource")
            off, seg = struct.unpack_from("<HH", self.memory, base + self.sine)
            address = seg * 16 + off - base
            if not self.image.dgroup + 0xA500 <= address <= len(data) - 128:
                raise ValueError("capture lacks a bound sine quadrant")
            struct.pack_into("<H", data, self.sine + 2, seg - base // 16)
            for i in range(64):
                at = address + 2 * i
                cell = Cell("sine_quadrant_resource", i, "", "i16", at)
                self.layout.by_byte[at] = self.layout.by_byte[at + 1] = cell
            # StartAttack, DoAntMoveY and EatMyFood pass these string references
            # to EditMessage. Only the table is indexed. The text stays opaque.
            self.string_slots = {}
            for name, indices in (("AdviceStrs", (5,)), ("WindPromptStrs", (4, 11, 12, 13))):
                ptr = b.symbol_address(name)
                off, seg = struct.unpack_from("<HH", self.memory, base + ptr)
                for index in indices:
                    slot = seg * 16 + off - base + index * 4
                    if not self.image.dgroup + 0xA500 <= slot <= len(data) - 4:
                        raise ValueError(f"capture lacks a bound {name} list")
                    self.string_slots[slot] = (name, ptr, index)
                struct.pack_into("<H", data, ptr + 2, seg - base // 16)
            self.data = bytes(data[self.code_limit:])
        else:
            # Original-only tests of register/seed contracts need no capture.
            self.data, self.frame, self.relocated = None, None, set()
            self.sine = None

    def _stack_limit(self):
        from capstone import Cs, CS_ARCH_X86, CS_MODE_16
        from capstone.x86 import X86_OP_MEM
        entry = self.entries["root"][b.symbol_address("__aFchkstk")]
        decoder = Cs(CS_ARCH_X86, CS_MODE_16)
        decoder.detail = True
        insns = decoder.disasm(self.exe.read("root", linear(entry), entry["size"]), linear(entry))
        check, = [i for i in insns if i.mnemonic == "cmp" and i.op_str.startswith("bx, ")
                  and i.operands[1].type == X86_OP_MEM]
        self.stack_check_pc = check.address
        return self.image.dgroup + (check.operands[1].mem.disp & 65535)

    def object_bytes(self, key):
        """Only for binding names and authenticating the cross-check module."""
        module = self.modules[key]
        digest = module["object_sha256"]
        cache = ROOT / "build/scratch/vector-bindings" / (digest + ".obj")
        raw = cache.read_bytes() if cache.is_file() else None
        if raw is not None and sha(raw) == digest:
            return raw
        source = (ROOT / module["source"]).read_text(encoding="latin1")
        result = b.compiler.compile_c(source, module["profile"], module["flags"])
        if not result.ok or sha(result.obj) != digest:
            raise ValueError(f"{key}: cannot authenticate current module")
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(result.obj)
        return result.obj

    def bind_const(self, machine):
        """Map *address* reads through live, relocated MSC CONST words.

        Name each base16 reference using its matching whole-module OMF, without
        inferring a global from segment membership. Any other read stays visible.
        """
        wanted = self.relocated.intersection(machine.inputs) - machine.written
        if not wanted:
            return
        for row in machine.executed.values():
            key = self.module_for.get(row["name"])
            if key in self.loaded or key not in self.modules:
                continue
            module = self.modules[key]
            slot = module.get("placements", {}).get("CONST")
            if not slot or not any(linear(slot) <= a < linear(slot) + slot["size"] for a in wanted):
                continue
            # Only the historical relocation target names come from this object.
            # Its digest is pinned by the manifest. Never use it to execute a case.
            obj = b.modctx.read_obj(self.object_bytes(key))
            for fix in obj.fixups:
                if (fix["segment"] != "CONST" or fix["loc"] != "base16"
                        or fix["target_kind"] != "external"):
                    continue
                at = linear(slot) + fix["offset"]
                if at not in self.relocated:
                    continue
                symbol = b.match.symbols().get(fix["target"])
                if (symbol and symbol["kind"] == "data"
                        and symbol["seg"] == word(self.exe.read("S27", at, 2), 0)):
                    self.const[at] = b.match.c_name(fix["target"])
            self.loaded.add(key)

    def arguments(self, name):
        sig = self.functions[name]["signature"]
        params = sig["type"]["parameters"]
        # Sole K&R unsigned char definition in life_tiles.c.
        types = ["u8" if name == "IsThisEgg" and p["kind"] == "old_style_parameter"
                 else parameter_type(p) for p in params]
        return list(zip(sig["parameter_names"][:len(types)], types, strict=True))

    def simulation(self, name):
        return self.functions[name]["category"] in SIMULATION and name not in PLAYER_DIALOGS

    def run(self, spec, candidate=None):
        name = spec.name
        if not self.simulation(name) and name != "GetRRandSeed":
            raise ValueError(f"{name}: not a simulation target")
        if self.data is None and (name == "GetRRandSeed" or
                                  self.functions[name]["source"]["path"] != "src/simulation/random.c"):
            raise ValueError(f"{name}: original capture required")
        pair = candidate or SimpleNamespace(function=self.targets[name], vectors=self.vectors)
        vm = Trace(self, pair, candidate is not None)
        case = vm.evaluate(spec)
        if not candidate:
            case["blocks"] = self.coverage.record(vm, case)
        return case


class Canonical:
    """Reuse conditional.prepare's complete linked TU across its public entries."""

    def __init__(self, env):
        self.env = env
        self.compiled = {}

    def prepare(self, name):
        key = self.env.module_for[name]
        if key not in self.compiled:
            pair = conditional.prepare(name)
            raw = self.env.object_bytes(key)
            if sha(raw) != pair.identity["object_sha256"]:
                raise ValueError(f"{key}: canonical compilation and binding object differ")
            self.compiled[key] = pair, b.modctx.resolve(func=name), b.modctx.read_obj(raw)
        pair, ctx, obj = self.compiled[key]
        active = {name, *conditional.PEERS.get(name, ())}
        entries = pair.candidate_entries
        for target in active:
            row = self.env.targets[target]
            if target not in entries or target not in {claim["name"] for claim in ctx.claims}:
                raise ValueError(f"{target}: missing exact entry in {key}")
            match, _ = b.modctx.bind_function(ctx, obj, row)
            if match is None or not match.exact:
                raise ValueError(f"{target}: strict whole-module check failed")
        return SimpleNamespace(
            function=self.env.targets[name], code=pair.code, vectors=pair.vectors,
            candidate_entry=(b.CODE_SEG, entries[name] - b.CODE_SEG * 16),
            candidate_entries=entries, active={entries[n]: self.env.targets[n] for n in active},
            delegate={pc: b.symbol(n) for n, pc in entries.items() if n not in active},
            identity={**pair.identity, "compiled_entries": sorted(active)})


class Trace(b.Machine):
    """Single-use machine. Initial and final images replace per-write rollback."""
    def __init__(self, env, pair, candidate):
        super().__init__(pair, candidate)
        self.env = env
        if env.data is not None:
            self.cpu.mem_write(env.code_limit, env.data)
            if candidate:
                self.cpu.mem_write(b.CODE_SEG * 16, pair.code)
        self.inputs = set()
        self.executed = {}
        self.spans = defaultdict(dict)
        self.allowed = defaultdict(set)
        self.effects, self.draws = [], []
        self.reply_index = defaultdict(int)
        self.pending = None
        self.guard = False
        self.address_inputs = {}
        self.physical = set()
        self.dispatch = []
        self.next_jump = None
        # A read hook on RETF's stack operands can disturb CS:IP restoration
        # in Unicorn 2.1.4. Exclude exactly the private interval set by run().

    def _remember(self, address, size):
        pass  # no second invocation on this VM

    def _record_write(self, address, size):
        if self.stack_bounds[0] <= address and address + size <= self.stack_bounds[1]:
            return
        self.written.update(range(address, address + size))

    def _on_write(self, cpu, access, address, size, value, userdata):
        if self.active:
            self._record_write(address, size)

    def _switch_read(self, address):
        cs = self.reg("cs") * 16
        site = cs + self.reg("ip")
        dest = cs + self.word(address)
        # A freshly compiled entry can move, even within the same TU. Match
        # offsets from each authenticated entry, never from the module base.
        for row in self.executed.values():
            if self.current_unit == "candidate":
                start = self.pair.candidate_entries.get(row["name"])
                if start not in self.pair.active:
                    continue
            elif row["unit"] == self.current_unit:
                start = linear(row)
            else:
                continue
            if start <= site < start + row["size"]:
                delta = start - linear(row)
                event = self.env.coverage.switch(row, site - delta, address - delta, dest - delta)
                if event is not None:
                    self.next_jump = dest
                    self.dispatch.append(event)
                    return True
        return False

    def _on_read(self, cpu, access, address, size, value, userdata):
        if self.stack_bounds[0] <= address and address + size <= self.stack_bounds[1]:
            return
        if (address == self.env.stack_limit and size == 2
                and self.reg("cs") * 16 + self.reg("ip") == self.env.stack_check_pc):
            self.guard = True
            return
        # Materialize only the proven literal reads, never an address range.
        if ((address == 0x417 and size == 1 and self.reg("es") == 0)
                or (address in (0x46c0, 0x46c2) and size == 2 and self.reg("es") == 0x46c
                    and self.spec.name == "GetRRandSeed")):
            name = "bios_keyboard_flags" if address == 0x417 else "bios_tick_count"
            offset = address - PLATFORM[name][0]
            cpu.mem_write(address, self.platform[name][offset:offset + size])
            self.physical.update(range(address, address + size))
            return
        if size == 2 and (address < self.env.code_limit or
                          self.candidate and b.CODE_SEG * 16 <= address < b.CODE_SEG * 16 + len(self.pair.code)):
            if self._switch_read(address):
                return
        for at in range(address, address + size):
            if at not in self.written:
                self.inputs.add(at)

    def _on_out(self, cpu, port, size, value, userdata):
        raise ValueError("unexpected hardware output")

    def _begin_draw(self, name):
        if self.pending is not None:
            if name == "_rand" and self.pending[1]["primitive"] == "RRand":
                return  # one R advance, report the caller-visible reduction
            raise ValueError(f"nested primitive {name}")
        stack = self.reg("ss") * 16 + self.reg("sp")
        dest = self.word(stack + 2) * 16 + self.word(stack)
        row = dict(stream="S" if name.startswith("S") else "R", primitive=name)
        if name in MASKS:
            row["mask"] = MASKS[name]
        elif name == "_rand":
            row["mask"] = 32767
        else:
            row["range"] = signed(self.word(stack + 4), "i16" if name == "RRand" else "u16")
        self.pending = dest, row

    def _end_draw(self, address):
        if self.pending and self.pending[0] == address:
            row = self.pending[1]
            row["result"] = signed(self.reg("ax"), "i16")
            self.draws.append(row)
            self.pending = None

    def _on_block(self, cpu, address, size, userdata):
        if self.next_jump is not None:
            if address != self.next_jump:
                raise ValueError("execution did not take the recorded dispatch target")
            self.next_jump = None
        if self.overlay_frames and address == self.overlay_frames[-1]["return"]:
            return super()._on_block(cpu, address, size, userdata)
        self._end_draw(address)
        if address == b.SENTINEL_LINEAR or address in self.pair.vectors:
            return super()._on_block(cpu, address, size, userdata)
        if self.candidate and address in self.pair.delegate:
            return super()._on_block(cpu, address, size, userdata)
        if address < len(self.env.exe.image):
            unit = "root"
        elif self.candidate and b.CODE_SEG * 16 <= address < b.CODE_SEG * 16 + len(self.pair.code):
            unit = "candidate"
        else:
            unit, = [u for u in self.loaded_units
                     if self.env.exe.sections[int(u[1:])].load_linear <= address <
                     self.env.exe.sections[int(u[1:])].load_linear + len(self.env.exe.sections[int(u[1:])].data)]
        self.current_unit = unit
        row = self.env.entries[unit].get(address)
        if unit == "candidate":
            row = self.pair.active.get(address)
        if row:
            name = row["name"]
            if name not in RUNTIME and name != self.pair.function["name"] and not self.env.simulation(name):
                self.external(name)
                return
            if unit != "candidate" and address not in self.allowed[unit]:
                self.allowed[unit].update(range(address, address + row["size"]))
            self.executed[name] = row
            if name in MASKS or name in ("SRand1", "RRand", "_rand"):
                self._begin_draw(name)
        if unit != "candidate" and address not in self.allowed[unit]:
            raise ValueError(f"unregistered code entry at {unit}:{address:05X}")
        spans = self.spans[unit]
        spans[address] = max(spans.get(address, 0), size)
        super()._on_block(cpu, address, size, userdata)

    def external(self, name):
        info = self.env.functions[name]
        typ = info["signature"]["type"]
        stack = self.reg("ss") * 16 + self.reg("sp") + 4
        pop = 0
        supplied = {}
        if name in ("TickCount", "MacTickCount"):
            args = []
            ret = self.spec.clock
            if not 0 <= ret <= 0xffffffff:
                raise ValueError(f"{name}: expected an unsigned 32-bit clock")
        elif name == "BlockMove":
            # DOS service, used to compact parallel byte columns. Supply a
            # snapshot of the caller's source run at this exact call boundary.
            src, dst = [self.word(p) + self.word(p + 2) * 16 for p in (stack, stack + 4)]
            length = self.word(stack + 8)
            args = []
            for ptr in (src, dst):
                cell = self.env.layout.by_byte[ptr]
                if (cell.kind != "u8" or any(self.env.layout.by_byte[ptr + i].name != cell.name
                                             for i in range(length))):
                    raise ValueError("BlockMove outside a named byte array")
                args.append(dict(name=cell.name, index=cell.index))
            args.append(length)
            self._on_read(self.cpu, None, src, length, None, None)
            supplied["out"] = list(self.read(src, length))
            if length:
                self.write(dst, bytes(supplied["out"]))
            ret = None
        elif name == "gr_BitMapSize":
            ptr = self.word(stack) + self.word(stack + 2) * 16
            if ptr != b.symbol_address("knobSize"):
                raise ValueError("unknown bitmap size destination")
            args = [{"out": "knobSize"}, self.word(stack + 4)]
            supplied["out"] = [self.word(ptr), self.word(ptr + 2)]
            self.write(ptr, b.words(*supplied["out"]))
            ret = 1
        elif name == "win_GetObjRect":
            ptr = self.word(stack) + self.word(stack + 2) * 16
            if not self.stack_bounds[0] <= ptr <= self.stack_bounds[1] - 8:
                raise ValueError("expected local rect")
            args = [self.reg("ax"), {"out": "local"}]
            supplied["out"] = [0, 0, 0, 0]
            self.write(ptr, bytes(8))
            pop, ret = 4, None
        elif name == "EditMessage":
            matches = [(slot, table, ptr, index)
                       for slot, (table, ptr, index) in self.env.string_slots.items()
                       if self.read(stack, 4) == self.read(slot, 4)
                       and all(at + i in self.inputs for at in (ptr, slot) for i in range(4))]
            if len(matches) != 1:
                raise ValueError("unresolved string argument in EditMessage")
            slot, table, ptr, index = matches[0]
            self.address_inputs[ptr] = self.address_inputs[slot] = table
            args = [dict(name=table, index=index),
                    int.from_bytes(self.read(stack + 4, 4), "little", signed=True),
                    signed(self.word(stack + 8), "i16")]
            ret = None
        else:
            if typ["kind"] != "function":
                raise ValueError(f"no external ABI for {name}")
            fast = "fastcall" in typ["returns"].get("qualifiers", [])
            args = []
            for i, t in enumerate(typ["parameters"]):
                kind = integer(t)
                size = max(width(kind), 2)
                if fast:
                    if i >= 2 or size != 2:
                        raise ValueError(f"unsupported fastcall {name}")
                    raw = self.reg(("ax", "dx")[i])
                else:
                    raw = int.from_bytes(self.read(stack, size), "little")
                    stack += size
                args.append(signed(raw, kind))
            if name == "myBeginSong" and len(args) == 1:
                # Simulation callers pass two words (the definition uses one).
                args.append(self.word(stack))
            kind = integer(typ["returns"])
            ret = None if kind == "void" else self.spec.returns.get(name)
            if isinstance(ret, list):
                index = self.reply_index[name]
                if index == len(ret):
                    raise ValueError(f"{name}: controlled return sequence exhausted")
                self.reply_index[name] += 1
                ret = ret[index]
            if kind != "void" and (ret is None or signed(ret, kind) != ret):
                raise ValueError(f"missing or invalid controlled {kind} return for {name}")
            if name == "OverlayTileSet":
                if set(self.spec.overlay) != {"TERRAINset", "Barrier"}:
                    raise ValueError("OverlayTileSet requires controlled TERRAINset and Barrier")
                supplied["writes"] = []
                for key, value in sorted(self.spec.overlay.items()):
                    cell = self.env.layout.by_key[key, 0, ""]
                    self.write(cell.start, cell.encode(value))
                    supplied["writes"].append(dict(name=key, type=cell.kind, index=0, values=[value]))
        if ret is not None:
            self.set_reg("ax", ret)
            self.set_reg("dx", ret >> 16)
            supplied["return"] = ret
        self.effects.append(dict(callee=name, arguments=args, supplied=supplied))
        self._return_far(pop)

    def evaluate(self, spec):
        self.spec = spec
        self.platform = {}
        if spec.inputs.keys() - PLATFORM.keys():
            raise ValueError("unknown platform input")
        if self.env.data is not None:
            for name, (at, size) in PLATFORM.items():
                raw = self.env.memory[at:at + size]
                if name in spec.inputs:
                    if not 0 <= spec.inputs[name] < 1 << (size * 8):
                        raise ValueError(f"{name}: platform input out of range")
                    raw = spec.inputs[name].to_bytes(size, "little")
                self.platform[name] = raw
        signature = self.env.functions[spec.name]["signature"]["type"]
        ret = integer(signature["returns"])
        arguments, words, pointers = [], [], []
        for (name, kind), value in zip(self.env.arguments(spec.name), spec.args, strict=True):
            if value != signed(value, "i16" if kind == "ref_i16" else kind):
                raise ValueError(f"{spec.name}: argument {name} outside {kind}")
            arguments.append(dict(name=name, type=kind, value=value))
            if kind == "ref_i16":
                # An output home above the call frame, within its reserved tail.
                offset = 0xA460 + len(pointers) * 2
                pointers.append((name, self.env.image.dgroup + offset))
                words.extend((offset, b.match.DGROUP_SEG))
            else:
                words.append(value)
                if width(kind) == 4:
                    words.append(value >> 16)
        if pointers:
            words += [0] * (48 - len(words) - 2) + [spec.args[i] for i, a in enumerate(arguments)
                                                  if a["type"] == "ref_i16"]
        for key, values in spec.changes.items():
            for at, raw in self.env.layout.patch(key, values):
                self.cpu.mem_write(at, raw)
        for stream, (at, size) in self.env.seeds.items():
            if not 0 <= spec.seeds[stream] < 1 << (size * 8):
                raise ValueError(f"{spec.name}: invalid {stream} state")
            self.cpu.mem_write(at, spec.seeds[stream].to_bytes(size, "little"))
        initial = self.read(0, b.MEMORY_SIZE)
        call = b.Case(spec.label, args=words, return_kind=ret.replace("i", "s") if ret != "void" else ret,
                      max_instructions=12_000_000, max_blocks=2_000_000)
        sp = self.env.image.dgroup + 0xA400
        self.cpu.hook_add(b.uc.UC_HOOK_MEM_READ, self._on_read, begin=0, end=sp - call.stack_bytes - 1)
        self.cpu.hook_add(b.uc.UC_HOOK_MEM_READ, self._on_read,
                          begin=sp + 4 + len(words) * 2, end=b.MEMORY_SIZE - 1)
        result = self.run(call)
        self._end_draw(b.SENTINEL_LINEAR)
        if self.next_jump is not None:
            raise ValueError("unobserved switch destination")
        if self.pending:
            raise ValueError("missing RNG return")
        for at in self.physical:
            if any(pc <= at < pc + size for pc, size in self.spans["root"].items()):
                raise ValueError("physical data and code overlap")
        inputs = []
        for name, (at, size) in PLATFORM.items():
            region = set(range(at, at + size))
            if region <= self.physical and not region & self.written:
                inputs.append(dict(name=name, width=8 * size, value=int.from_bytes(self.platform[name], "little")))
            else:
                self.inputs.update(region & self.physical)
        final = self.read(0, b.MEMORY_SIZE)
        self.env.bind_const(self)
        separate = set(self.env.seed_bytes)
        refs = set()
        for at, name in self.address_inputs.items():
            if not self.written.intersection(range(at, at + 4)):
                separate.update(range(at, at + 4))
                refs.add(name)
        for addr in self.env.const.keys() & self.inputs:
            if addr + 1 in self.inputs and not self.written.intersection((addr, addr + 1)):
                separate.update((addr, addr + 1))
                refs.add(self.env.const[addr])
                self.env.coverage.bindings[f"CONST:{addr:05X}"] = self.env.const[addr]
        if self.guard:
            self.env.coverage.bindings[f"stack:{self.env.stack_limit:05X}"] = "__aFchkstk"
        if self.env.sine in self.inputs:
            ptr = set(range(self.env.sine, self.env.sine + 4))
            if ptr <= self.inputs and not ptr & self.written:
                refs.add("sine_quadrant_resource")
                separate.update(ptr)
        after = {key: int.from_bytes(final[at:at+size], "little")
                 for key, (at, size) in self.env.seeds.items()}
        return dict(id=spec.label, arguments=arguments, inputs=inputs, dispatch=self.dispatch,
                    outputs={name: signed(self.word(at), "i16") for name, at in pointers},
                    rng_before=spec.seeds, rng_after=after, draws=self.draws, effects=self.effects,
                    executed=list(self.executed), references=sorted(refs), stack_check=self.guard,
                    **{"return": result["return"], "return_type": ret},
                    **project(self.env.layout, self.inputs, self.written, initial, final, separate))
