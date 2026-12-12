"""Portable logical projection of verified, original ideal-v1 foreground frames.

Only this reader knows the historical encodings. Never copy a mixed record
(e.g. a window, the yard ID bank or a sample channel) as an opaque value.
"""
import json
import shlex
import struct
from pathlib import Path

from . import checkpoint as v1
from . import decode

REGISTRY = v1.ROOT / "evidence/semantic/state/portable-state.json"
SCHEMA = v1.ROOT / "oracle/schema/checkpoint-v2-draft.json"


def by_class(groups):
    result = {}
    for kind, names in groups.items():
        for name in names:
            if name in result:
                raise ValueError(f"Duplicate state assignment for {name}")
            result[name] = kind
    return result


def decoded_globals(registry):
    for item in registry["objects"]:
        for name in item.get("decoded_globals", ()):
            yield name, item["class"]


def classify(inventory, fields, registry):
    """Classify access views. Referents of machine views have separate contracts."""
    overrides = by_class(registry["override"])
    for name, kind in decoded_globals(registry):
        if name in overrides:
            raise ValueError(f"Duplicate state assignment for {name}")
        overrides[name] = kind
    classes = by_class(registry["private"])
    for row in inventory:
        name = row["id"]
        kind = overrides.get(name, registry["categories"].get(
            row["category"], registry["inherit"].get(row["group"])))
        if name in classes or kind not in registry["classes"] or not row["length"]:
            raise ValueError(f"Invalid global assignment or extent for {name}")
        classes[name] = kind
    if overrides.keys() - classes.keys():
        raise ValueError("Stale global override")
    for field in fields:
        name = field["id"]
        if name.startswith(("save:", "live:", "unsaved:")):
            root = name.split(":")[1]
            if root.startswith("("):
                root = root[1:-1].split(" + ")[0]
            storage = name.startswith("unsaved:") and root in registry["unsaved_storage"]
            classes[name] = "machine" if storage else classes[root]
        if classes.get(name) not in registry["classes"]:
            raise ValueError("Unclassified checkpoint view " + name)
    return classes


def words(data, start=0, count=1):
    return list(struct.unpack_from(f"<{count}h", data, start))


def number(data):
    return int.from_bytes(data, "little")


def string(data):
    end = data.find(b"\0")
    if end < 0:
        raise ValueError("Unterminated DOS string")
    return data[:end].decode("latin1")


def phase(guard):
    """Decode CheckpointExternal in checkpoint_ideal.inc. Keep recipe indices,
    never the PIC counter, phase guard string or a guest return address."""
    if not guard:
        raise ValueError("Missing ideal phase guard")
    tokens = iter(shlex.split(guard))

    def expect(name):
        if next(tokens) != name:
            raise ValueError("Unexpected ideal phase component " + name)

    def count():
        n = int(next(tokens))
        if not 0 <= n <= 1000000:
            raise ValueError("Invalid phase extent")
        return range(n)

    try:
        expect("ideal-phase-1")
        now, target, quantum = (int(next(tokens)) for _ in range(3))
        next(tokens)  # PIC_FullIndex
        next(tokens)  # PIT0_GetAssignedCounter
        latch, stamp = int(next(tokens)), int(next(tokens))
        if now != target or any(int(next(tokens)) for _ in range(8)):
            raise ValueError("Active clock, interrupt or dispatch scope")
        repeat = None
        if int(next(tokens)):
            repeat = dict(key=int(next(tokens)), due=int(next(tokens)), name=next(tokens))
        expect("due")
        due = [dict(tick=int(next(tokens)), transition=int(next(tokens))) for _ in count()]
        expect("delivery")
        delivery = [int(next(tokens)) for _ in count()]
        expect("admitted")
        admitted = [int(next(tokens)) for _ in count()]
        expect("occurrences")
        occurrences = [dict(event=next(tokens), value=int(next(tokens)), count=int(next(tokens)))
                       for _ in count()]
        expect("windows")
        windows = [int(next(tokens)) for _ in count()]
        expect("pause")
        pause = int(next(tokens))
        expect("load")
        if int(next(tokens)) or next(tokens, None) is not None:
            raise ValueError("Load still active or unknown phase suffix")
    except StopIteration as exc:
        raise ValueError("Truncated phase guard") from exc
    return (dict(elapsed_ns=now, quantum_ns=quantum, video_written=latch, video_write_ns=stamp),
            dict(repeat=repeat, due=due, delivery=delivery, admitted=admitted,
                 occurrences=occurrences, previous_windows=windows, previous_pause=pause))


def event(data):
    # Event.pad00 is unwritten. ES is not a portable event field.
    return dict(zip(("shift", "tick_low", "modifiers", "x", "y", "code"),
                    struct.unpack_from("<HHHhhH", data, 2)))


def queue(values):
    count, write, read = words(values["input_event_ring_state"], 0, 3)
    size = number(values["input_event_ring_modulus"])
    data = values["input_queue"]
    if not (size * 16 == len(data) and 0 <= read < size and 0 <= count < size
            and (read + count) % size == write):
        raise ValueError("Inconsistent input ring")
    return [event(data[16 * ((read + i) % size):]) for i in range(count)]


def keyboard(data):
    # 0040:17 through 0040:3d, inclusive. Head/tail are offsets in segment 40.
    head, tail = words(data, 3, 2)
    if any(x % 2 or not 30 <= x < 62 for x in (head, tail)):
        raise ValueError("Unsupported BIOS keyboard queue")
    return dict(modifiers=number(data[:2]), keys=[
        number(data[i:i+2]) for i in
        (7 + (head - 30 + delta) % 32 for delta in range(0, (tail-head) % 32, 2))])


class Frame:
    def __init__(self, document, memory):
        if v1.sha(memory) != document["provenance"]["memory_sha256"]:
            raise ValueError("Capture changed during projection")
        self.memory = memory
        self.fields = {f["id"]: f for f in document["fields"]}
        self.values = {k: bytes.fromhex(f["hex"]) for k, f in self.fields.items()}
        heap = document["machine"]["heap"]
        self.table = heap["master_table_start"]
        self.limit = self.table + 4 * heap["capacity"]
        self.blocks = {b["address"] + 32: b for b in heap["blocks"] if b["type"] in (0, 1, 2, 3)}
        self.base = document["identity"]["load_base"]
        self.manifest = json.loads((v1.ROOT / "layout/manifest.json").read_text())["modules"]

    def private(self, module, offset, length):
        placement = self.manifest[module]["placements"]["_DATA"]
        if not placement["off"] <= offset <= placement["off"] + placement["size"] - length:
            raise ValueError("Private field outside module")
        return decode.read(self.memory, self.base + 16 * placement["seg"] + offset,
                           length, module)

    def block(self, raw):
        if not number(raw):
            return None
        # CHECKH in ralloc.c accepts both a slot and a reverse ordinal.
        slot = (self.limit - 4 * (1 + number(raw[:2])) if number(raw[2:]) == 0xf0f
                else v1.far_address(raw))
        if not self.table <= slot < self.limit or (slot - self.table) % 4:
            raise ValueError("Object outside conventional master table")
        at = v1.far_address(self.memory[slot:slot+4])
        block = self.blocks.get(at)
        if not block or block["requested_bytes"] > block["paragraphs"] * 16 - 32:
            raise ValueError("Missing or inconsistent object payload")
        return decode.read(self.memory, at, block["requested_bytes"], "object")

    def message(self, raw):
        """Recover the borrowed string's identity, including equal-text entries.

        PrepareStrings installs null-terminated pointer lists. EditMessage
        compares the entry identity before marking either ribbon dirty.
        """
        if not number(raw):
            return None
        for name in ("WindPromptStrs", "AdviceStrs", "SpiderMsgs", "BFightMsgs",
                     "RFightMsgs", "EggMsgs", "QueenMsgs", "RestMsgs"):
            base = v1.far_address(self.values[name])
            if not base:
                continue
            if base not in self.blocks:
                raise ValueError("Missing string table " + name)
            size = self.blocks[base]["requested_bytes"]
            entries = decode.read(self.memory, base, size, name)
            if size < 4 or size % 4 or number(entries[-4:]):
                raise ValueError("Unterminated string table " + name)
            for offset in range(0, size-4, 4):
                if entries[offset:offset+4] == raw:
                    return dict(source=name, index=offset//4)
        raise ValueError("Message is outside the known resource lists")

    def control(self, data):
        kind = data[33]
        if kind > 22:
            raise ValueError("Unsupported window object type")
        result = dict(type=kind, rect=words(data, 0, 4), layout=words(data, 8, 4),
                      operand=words(data, 16, 4), mode=words(data, 24, 4),
                      group=data[32], flags=number(data[36:38]), colors=list(data[38:40]))
        if len(data) > 40:
            result["parameter"] = number(data[40:42])
        if kind == 13:
            result["alternate"] = number(data[42:44])
        if kind in (5, 9, 12):
            result["label"] = string(data[42:])
        if kind in (16, 17, 18):
            result["format"] = string(data[46:])
            value = self.block(data[42:46])
            result["text"] = None if value is None else string(value)
        if kind in (4, 10) and len(data) >= 56:
            visible, count, top = words(data, 42, 3)
            packed = self.block(data[52:56])
            rows = []
            for _ in range(count):
                if not packed:
                    raise ValueError("Incomplete list text")
                line = string(packed)
                if not line:
                    raise ValueError("Unexpected end of packed list")
                rows.append(dict(flags=ord(line[0]), text=line[1:]))
                packed = packed[len(line)+1:]
            result["list"] = dict(visible=visible, top=top, rows=rows)
        return result

    def window(self, index, data):
        count = number(data[12:14])
        pos = 44 + count * 4  # RepointObjects, including unlocked/resident windows
        controls = []
        args = {}
        for _ in range(count):
            stride = number(data[pos+34:pos+36])
            if stride < 40 or pos + stride > len(data):
                raise ValueError("Invalid packed control extent")
            item = self.control(data[pos:pos+stride])
            for mode, operand in zip(item["mode"], item["operand"]):
                if mode == 5:
                    if not 0 <= operand < 4:
                        raise ValueError("Window argument outside four supplied words")
                    args[str(operand)] = words(data, 16 + 2 * operand)[0]
            controls.append(item)
            pos += stride
        # Unused variadic arguments can be unrelated caller words.
        return dict(number=index, rect=words(data, 0, 4), arguments=args,
                    minimum=words(data, 24, 2), flags=number(data[28:30]),
                    grid=words(data, 32, 2), zoom=words(data, 36, 4), controls=controls)

    def windows(self):
        order = words(self.values["clip_window_z_order"], 0, 32)
        order = order[:order.index(-32768)]
        table = self.values["win_handles"]
        resident = {}
        for offset in range(0, len(table), 4):
            data = self.block(table[offset:offset+4])
            if data is not None:
                resident[offset // 4] = self.window(offset // 4, data)
        if len(set(order)) != len(order) or any(win % 256 or win >> 8 not in resident for win in order):
            raise ValueError("Open windows differ from resident resources")
        return dict(front_to_back=[win >> 8 for win in order], resident=list(resident.values()))

    def menu(self):
        base = v1.far_address(self.values["menu_resource_tables"])
        if not base:
            return []
        if base not in self.blocks:
            raise ValueError("Missing menu resource")
        block = self.blocks[base]
        end = base + block["requested_bytes"]

        def vector(at):
            while base <= at <= end - 4:
                p = v1.far_address(self.memory[at:at+4])
                if not p:
                    return
                if not base <= p < end:
                    raise ValueError("Menu entry outside resource")
                yield p
                at += 4
            raise ValueError("Unterminated menu table")

        return [[string(self.memory[p:end]) for p in vector(group)] for group in vector(base)]

    def animations(self):
        sets = {}
        for name in ("yard", "caste", "mode"):
            header = self.block(self.values[name + "AnimHandle"])
            if header is None:
                continue
            count = number(header[:2])
            objects = self.block(header[2:6]) or b""
            if count > number(header[6:8]) or count * 46 > len(objects):
                raise ValueError("Inconsistent animation set extent")
            roles = {}
            if name == "yard":
                bank = self.values["logical:yard_animation_ids"]
                # DS:2A36 and 2A3A are bitmap handles, never two pairs of IDs.
                roles.update(zip(("human", "cat", "bird", "dog", "mower", "sale",
                                  "speech", "ribbon"), words(bank, 0, 6) + words(bank, 20, 2)))
                # Removal examines rain slot 14 too. Swarm walks stop at 16.
                for group, n in (("rain", 15), ("black_swarm", 16), ("red_swarm", 16)):
                    indices = self.values[f"yard_{group}_anim_indices"]
                    roles.update((f"{group}.{i}", value) for i, value in enumerate(words(indices, 0, n)))
            else:
                key = "caste_knob_anim_object_id" if name == "caste" else "mode_knob_anim_index"
                roles["knob"] = words(self.values[key])[0]
            entries = []
            ids = [words(objects, 46*i+32)[0] for i in range(count)]
            if any(k < 0 for k in ids) or len(set(ids)) != count or set(roles.values()) - {-1} - set(ids):
                raise ValueError("Unbound or ambiguous animation role")
            for i in range(count):
                obj = objects[46*i:46*(i+1)]
                x, y, width, height = words(obj, 22, 4)
                entries.append(dict(roles=[r for r, k in roles.items() if k == ids[i]],
                                    x=x, y=y, width=width, height=height, visible=obj[0],
                                    remove=obj[5], priority=words(obj, 38)[0], picture=number(obj[40:42])))
            sets[name] = entries
        return sets

    def messages(self):
        data = self.values
        count = number(data["message_balloon_count"])
        if count > 6:
            raise ValueError("Balloon queue exceeds six entries")
        return [dict(point=words(data["CurBalloonPnts"], 4*i, 2),
                     plane=words(data["CurBalloonPlane"], 2*i)[0],
                     style=words(data["CurBalloonFlags"], 2*i)[0],
                     text=self.message(data["CurBalloonMsgs"][4*i:4*i+4])) for i in range(count)]

    def input_phase(self):
        # Code state in input_timer.asm. Anchor both ends of the interval
        # containing tick_phase, kbd_hook_on and tick_count_on.
        tick = self.fields["runtime:software_tick"]["address"]
        if tick != self.fields["timer_wait_countdown_units"]["address"] + 12:
            raise ValueError("Unexpected input timer layout")
        phase, enabled, counting = struct.unpack_from("<HBB", self.memory, tick-4)
        busy, _, mouse, timer, shift, previous = self.memory[tick+4:tick+10]
        if busy or mouse or timer:
            raise ValueError("Active guest input handler")
        return (dict(enabled=enabled, shift=shift, previous_shift=previous),
                dict(repeat_phase=phase, counting=counting))

    def audio_phase(self):
        # Convert the active service and the next sample service to roles.
        # The installed timer can differ from the selected mixer while idle.
        roles = {"timer_input_interrupt": "input", "snd_slow_timer_interrupt": "sequencer",
                 "snd_timer_mix_two_channels": "mix2", "snd_timer_mix_four_channels": "mix4"}
        handlers = {self.base + 16 * f["seg"] + f["off"]: roles[f["name"]]
                    for key in ("root:1B73", "root:28BC") for f in self.manifest[key]["claims"]
                    if f["name"] in roles}
        active = handlers.get(v1.far_address(self.memory[32:36]))
        selected = self.private("root:28BC", 0x74bc, 4)
        mixer = handlers.get(v1.far_address(selected))
        if not active or (number(selected) and mixer not in ("mix2", "mix4")):
            raise ValueError("Unknown sound service")
        remaining, reload = struct.unpack("<HH", self.private("root:28BC", 0x6b3e, 4))
        fast, slow, fast_period, slow_period = struct.unpack("<4H", self.private("root:28BC", 0x74a5, 8))
        return dict(active=active, mixer=mixer, service_remaining=remaining, service_reload=reload,
                    mixer_chain_reload=fast, sequencer_chain_reload=slow,
                    mixer_period=fast_period, sequencer_period=slow_period)

    def sound(self):
        def sample(raw):
            if not number(raw):
                return None
            record = decode.read(self.memory, v1.far_address(raw), 31, "Sample")
            return dict(resource=number(record[29:31]), loaded=number(record[12:14]))

        # Song-pinned and releasable samples can outlive a channel. Multiple
        # instrument numbers can select the same sample (resource_loading.c).
        resident = {}
        instruments = self.values["snd_instrument_descriptors"]
        for i in range(0, len(instruments), 6):
            if number(instruments[i:i+2]) != 1:
                continue
            entry = sample(instruments[i+2:i+6])
            if entry is not None and entry["loaded"]:
                resource = entry["resource"]
                if resident.setdefault(resource, entry) != entry:
                    raise ValueError("Inconsistent sample lifetime")
        channels = []
        data = self.values["snd_sample_channel_records"]
        for pos in range(0, len(data), 20):
            row = data[pos:pos+20]
            owner = sample(row[16:20])
            channels.append(None if owner is None else dict(
                owner=owner, playing=sample(row[2:6]), position=number(row[:2]),
                end=number(row[6:8]), start=number(row[8:10]), step=number(row[10:12]),
                volume=((number(row[12:14]) - number(self.values["snd_volume_table_offset"])) & 65535) >> 8,
                fraction=row[14], flags=row[15]))
        count = number(self.private("root:0000", 0x181c, 2))
        data = self.values["snd_sample_release_list"]
        if count > len(data) // 4:
            raise ValueError("Inconsistent sample release queue")
        releases = [sample(data[4*i:4*i+4]) for i in range(count)]
        return channels, list(resident.values()), releases

    def regions(self):
        first = v1.far_address(self.values["input_hotbox_dispatch_table"][:4])
        if not first or number(decode.read(self.memory, first, 2, "Queue0")):
            raise ValueError("Unexpected leading dispatch queue")
        callbacks = {f["name"]: self.base + 16 * f["seg"] + f["off"]
                     for f in self.manifest["root:1B73"]["claims"]}
        regions = {}
        for role, capacity in (("object_hit", 47), ("proximity", 47), ("cursor", 9)):
            key = "input_" + role + "_regions"
            count = number(self.values[key])
            if count > capacity:
                raise ValueError("Invalid pointer region count")
            start = self.fields[key]["address"] + 2
            data = decode.read(self.memory, start, 18 * count, key)
            callback = "mouse_default_cursor_thunk" if role == "cursor" else "input_enqueue_event_args"
            if any(v1.far_address(data[i+8:i+12]) != callbacks[callback] for i in range(0, len(data), 18)):
                raise ValueError("Unexpected callback in " + role)
            regions[role] = [dict(rect=words(data, i, 4), code=number(data[i+12:i+14]),
                                  mask=number(data[i+16:i+18]))
                             for i in range(0, len(data), 18)]
        return regions


def scalar_views(document, classes, registry):
    """Emit each scalar/array once, with its binding for the DOS experiment.

    SaveRec provides typed ranges even for crossing owners. Never pick up
    an owner's unsaved suffix by accident. In particular save_last_filename
    aliases platform pointers at +80. Only its terminated string is state.
    """
    prefix = registry["scalar_prefix_bytes"]
    structured = dict(decoded_globals(registry))
    for f in document["fields"]:
        key = f["id"]
        kind = classes[key]
        if kind == "machine" or key in structured or key.startswith("live:") or key in {
                "simulation_lfsr_state", "main_cycle_phase", "main_iteration_count"}:
            continue
        if key.startswith("save:"):
            name = key[5:]
        elif key.startswith("unsaved:"):
            owner = key.split(":")[1]
            if "list" not in owner or f["bytes"] != 1:
                raise ValueError("Unreviewed unsaved field " + key)
            name = owner + ".extra"
        elif f["save_coverage"]:
            continue
        else:
            name = key.removeprefix("machine:").removeprefix("logical:")
        raw = bytes.fromhex(f["hex"])
        if name in prefix:
            raw = raw[:prefix[name]]
        if name == "save_last_filename":
            raw = raw[:len(string(raw[:80])) + 1]
        yield kind, name, raw, f


def project(document, memory):
    """Read through v1's verified binding. No machine metadata enters the output."""
    from jsonschema import Draft202012Validator, ValidationError

    registry = json.loads(REGISTRY.read_text())
    classes = classify(document["inventory"], document["fields"], registry)
    if not document["machine"].get("heap"):
        raise ValueError("Portable projection needs the full boundary register receipt")
    frame = Frame(document, memory)
    values = frame.values
    if number(values["clip_saved_state_depth"]):
        raise ValueError("Active nested clip stack at foreground boundary")
    clock, commands = phase(document["machine"].get("external_guard"))
    commands["stream_sha256"] = document["provenance"]["command_stream_sha256"]
    channels, resident, releases = frame.sound()
    keys, input_clock = frame.input_phase()
    result = dict(schema="simant-checkpoint-v2-draft", boundary=document["boundary"],
                  step=document["step"], status="draft", resumable=False,
                  gameplay=dict(values={}),
                  presentation=dict(values={}, windows=frame.windows(), menu=frame.menu(),
                                    animations=frame.animations(), samples=channels, loaded_samples=resident,
                                    edit=frame.message(values["editMessage"]),
                                    map=frame.message(values["mapMessage"])),
                  pending=dict(values={}, balloons=frame.messages(), sample_releases=releases),
                  input=dict(values={}, commands=commands, events=queue(values), key_state=keys,
                             keyboard=keyboard(values["machine:bios_keyboard"]),
                             current=event(values["window_current_event"]),
                             previous=event(values["window_previous_event"]),
                             regions=frame.regions(),
                             last_click=number(frame.private("root:218D", 0x6364, 4))),
                  rng={}, schedule=dict(values={}, ideal=clock, input_clock=input_clock,
                                        audio=frame.audio_phase()))
    for kind, name, raw, _ in scalar_views(document, classes, registry):
        if kind == "rng":
            result[kind][name.removeprefix("runtime:")] = number(raw)
        else:
            if name in result[kind]["values"]:
                raise ValueError("Duplicate value " + name)
            result[kind]["values"][name] = raw.hex()
    try:
        Draft202012Validator(json.loads(SCHEMA.read_text())).validate(result)
    except ValidationError as error:
        raise ValueError(f"Invalid portable field {error.json_path}: {error.message}") from error
    return result


def export(capture_dir, step):
    doc = v1.export(capture_dir, step)
    memory = Path(capture_dir) / "guest" / f"semantic-full.{step}.bin"
    return project(doc, memory.read_bytes())

