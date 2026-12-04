"""Export evidence-bearing live state; never confuse it with a DOS save or VM image.

The v1 candidate deliberately reports its open completeness obligations. Registry
categories and declarations do not establish boundary liveness or pointee closure.
"""
import hashlib
import json
import struct
from pathlib import Path

from . import capture, decode, snapshot

ROOT = capture.ROOT
SCHEMA = "simant-checkpoint-v1"
BLOCKERS = [
    "Static graph edges are not a read-before-write/alias proof at this boundary.",
    "Heap pointees (windows, animations, speech, resources) are not serialized as logical objects.",
    "Observer admission queues and ideal-clock/PIC phase are external continuation state, not guest globals.",
    "Unbound extents, private statics and machine/device state remain explicit gaps.",
]
SIMULATION = {"core_simulation", "world_generation", "ant_ai", "colony_management",
              "strategic_yard", "player_control", "game_orchestration", "tutorial_help",
              "statistics_scoring"}
PRESENTATION = {"pure_presentation", "presentation_with_sim_effects", "historical_ui_window",
                "audio_logic"}
SCHEDULING = {"main_cycle_phase", "main_iteration_count", "map_background_redraw_phase",
              "map_background_redraw_blocked", "GameSpeed", "GamePaused", "EditMsgDelay",
              "LastThemeTime", "TimeTemp", "experiment_repeat_phase", "timer_wait_countdown_units",
              "input_queue", "input_event_ring_modulus", "input_event_ring_state",
              "input_event_write_index", "input_event_read_index", "input_event_buffer_offset"}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def group(row):
    name = row["name"]
    if name in SCHEDULING:
        return "scheduling"
    if row["category"] in SIMULATION:
        return "simulation"
    if row["category"] in PRESENTATION:
        return "logical_presentation"
    if row["category"] in {"dos_platform", "hardware_specific", "compiler_runtime_linker"}:
        return "historical_machine"
    return "unresolved"


def declaration_views():
    """Use the existing source-pinned declaration registry's MSC /AL model."""
    path = ROOT / "evidence/semantic/declarations/inventory.json"
    registry = json.loads(path.read_text())
    for source, expected in registry["files"].items():
        if capture.sha(ROOT / source) != expected:
            raise ValueError("Declaration registry source is stale: " + source)
    records = {row["id"]: row for row in registry["records"]}
    scalar = {"char": 1, "signed char": 1, "unsigned char": 1,
              "signed short": 2, "unsigned short": 2, "signed int": 2, "unsigned int": 2,
              "signed long": 4, "unsigned long": 4, "float": 4, "double": 8}

    def layout(kind, seen=(), allow_records=True):
        tag = kind["kind"]
        if tag == "scalar" and kind["name"] in scalar:
            width = scalar[kind["name"]]
            return width, min(width, 2)
        if tag == "pointer":
            qualifiers = kind.get("qualifiers", []) + kind.get("to", {}).get("qualifiers", [])
            return (2, 2) if "near" in qualifiers or "function_near" in qualifiers else (4, 2)
        if tag == "array":
            dimension = kind.get("dimension")
            if not isinstance(dimension, str) or not dimension.isdecimal():
                return None
            child = layout(kind["of"], seen, allow_records)
            return (int(dimension) * child[0], child[1]) if child else None
        if tag in {"struct", "union"}:
            if not allow_records:
                return None  # The declaration census does not retain pragma pack context.
            record = kind.get("record")
            if record in seen or record not in records:
                return None
            position, alignment = 0, 1
            for member in records[record]["fields"]:
                if member["bits"] is not None:
                    return None
                child = layout(member["type"], (*seen, record), allow_records)
                if not child:
                    return None
                size, align = child
                alignment = max(alignment, align)
                position = (max(position, size) if tag == "union" else
                            (position + align - 1) // align * align + size)
            return (position + alignment - 1) // alignment * alignment, alignment
        return None

    definitions, declarations = {}, {}
    for row in registry["declarations"]:
        if row["scope"] != "file" or row["kind"] != "object" or "static" in row["storage"]:
            continue
        contexts = row.get("translation_units", [row["path"]])
        allow_records = all("#pragma pack" not in (ROOT / source).read_text(encoding="latin1")
                            for source in contexts)
        result = layout(row["type"], allow_records=allow_records)
        if result and result[0]:
            target = definitions if row["role"] == "definition" else declarations
            target.setdefault(row["name"], []).append((result[0], f'{row["path"]}:{row["line"]}'))
    return definitions, declarations


def inventory(graph_path=ROOT / "build/current/semantic/program.json"):
    """Derived inventory, including every graph global; no nearest-symbol sizes.

    A canonical declaration gives an access view, not proof of an original owner
    or of a full allocation. Conflicting declarations stay unbound.
    """
    from portable.canonical_native_abi import asm_data

    graph = json.loads(graph_path.read_text())
    program = json.loads((ROOT / "src/program.json").read_text())
    definitions, sizes = declaration_views()
    for module in program["modules"]:
        if module["lang"] != "asm":
            continue
        facts = asm_data.data_facts(ROOT / module["source"])
        for segment in facts["segments"].values():
            for name, label in segment["labels"].items():
                direct = [d for d in segment["directives"]
                          if d["offset"] == label["offset"] and d["line"] == label["line"]]
                if len(direct) == 1:
                    item = direct[0]
                    definitions.setdefault(name.lstrip("_@"), []).append(
                        (item["width"] * len(item["values"]), module["source"]))
    communals = {}
    for module in program["modules"]:
        for item in module.get("storage_contract", {}).get("communals", []):
            name = item["name"].lstrip("_@")
            communals.setdefault(name, []).append((item["length"], module["source"]))
    users = {}
    for edge in graph["edges"]:
        if edge["kind"] in {"read", "write", "address"}:
            users.setdefault(edge["target"], []).append(edge)
    rows = []
    for data in graph["data"]:
        name = data["name"]
        candidates = communals.get(name, definitions.get(name, sizes.get(name, [])))
        lengths = sorted({length for length, _ in candidates})
        rows.append(dict(id=name, image_relative=data["seg"] * 16 + data["off"],
                         group=group(data), category=data["category"],
                         classification_status=data["category_status"],
                         length=lengths[0] if len(lengths) == 1 else None,
                         extent_basis=("canonical_COMDEF" if name in communals else
                                       "canonical_definition_view" if name in definitions else
                                       "canonical_declaration_view"),
                         extent_candidates=lengths,
                         extent_sources=sorted({source for _, source in candidates}),
                         address_basis=data["grounding"],
                         users=users.get(data["id"], [])))
    return graph, rows


def saved_spans(binding, base):
    """Every SaveRec row, including crossing-owner spans and unprojected values."""
    for name, (_, size, _) in snapshot.records().items():
        symbol, extra = name, 0
        if name.startswith("("):
            symbol, extra = name[1:-1].split(" + ")
        yield name, base + binding.addresses[symbol] + int(extra), size


def save_coverage(address, length, saved):
    return [{"record": name, "offset": max(address, start) - address,
             "bytes": min(address + length, start + size) - max(address, start)}
            for name, start, size in saved
            if max(address, start) < min(address + length, start + size)]


def field(memory, name, address, length, kind, basis, saved):
    raw = decode.read(memory, address, length, name)
    return dict(id=name, address=address, bytes=length, hex=raw.hex(), group=kind,
                basis=basis, save_coverage=save_coverage(address, length, saved))


def unsaved_fragments(fields):
    """Expose unsaved suffixes/holes of views which also overlap SaveRec.

    In particular, ListIndex's inclusive load pass can read the extra ant slot.
    Omitting a whole 1001-byte owner must never omit its 1000 saved bytes.
    """
    for row in fields:
        covered = sorted((part["offset"], part["offset"] + part["bytes"])
                         for part in row["save_coverage"])
        if not covered:
            continue
        cursor = 0
        holes = []
        for start, end in covered:
            if cursor < start:
                holes.append((cursor, start))
            cursor = max(cursor, end)
        if cursor < row["bytes"]:
            holes.append((cursor, row["bytes"]))
        for start, end in holes:
            yield dict(id=f'unsaved:{row["id"]}:{start}+{end-start}',
                       address=row["address"] + start, bytes=end-start,
                       hex=row["hex"][start*2:end*2], group=row["group"],
                       basis="physical non-SaveRec portion of " + row["id"], save_coverage=[])


def export(capture_dir, step, *, graph_path=ROOT / "build/current/semantic/program.json"):
    capture_dir = Path(capture_dir)
    receipt_raw = (capture_dir / "receipt.json").read_bytes()
    receipt = json.loads(receipt_raw)
    if receipt.get("target", "original") != "original" or receipt.get("boundary") != "DoAntSim:before-retf":
        raise ValueError("Checkpoint v1 currently binds original DoAntSim return captures only")
    execution_path = capture_dir / "guest/execution-report.json"
    execution = json.loads(execution_path.read_bytes())
    if (capture.sha(execution_path) != receipt["execution_report_sha256"]
            or execution.get("target") != "ORIGINAL_ORACLE"):
        raise ValueError("Capture execution identity is not the pinned original")
    if receipt.get("schema") == "simant-semantic-observation-v2":
        if receipt.get("clock_contract") != "ideal-v1":
            raise ValueError("Checkpoint candidate requires ideal-v1")
        controls = {row["step"]: row for row in receipt["full_projection_controls"]}
        if step not in controls:
            raise ValueError("Requested step has no retained full memory control")
        path = capture_dir / "guest" / f"semantic-full.{step}.bin"
        expected = controls[step]["sha256"]
        meta_path = path.with_suffix(".json")
    else:
        raise ValueError("Use a semantic V2 ideal-clock capture with full frames")
    memory = path.read_bytes()
    if len(memory) != capture.DUMP_SIZE or sha(memory) != expected:
        raise ValueError("Full memory control digest or extent differs")
    image = decode.bind_image()
    base = image.load_base(memory)
    graph, rows = inventory(graph_path)
    lock = json.loads((ROOT / "layout/oracle.lock.json").read_text())
    if graph["oracle_sha256"] != lock["inputs"]["SIMANT.EXE"]["sha256"]:
        raise ValueError("Semantic graph oracle identity differs")
    saved = tuple(saved_spans(image.binding, base))
    fields = [field(memory, "save:" + name, start, length, "historical_save",
                    "src/ui/save_load.c:save_record_table", saved)
              for name, start, length in saved]
    for row in rows:
        if row["length"]:
            fields.append(field(memory, row["id"], base + row["image_relative"], row["length"],
                                row["group"], row["extent_basis"], saved))
    for item in decode.LIFE:
        fields.append(field(memory, "live:" + item.symbol, base + image.binding.addresses[item.symbol],
                            item.length, "simulation", "oracle.snapshot:memory_fields", saved))
    for name, (offset, length) in image.binding.runtime.items():
        fields.append(field(memory, "runtime:" + name, base + offset, length,
                            "simulation" if name in {"simulation_lfsr", "runtime_lcg"} else "scheduling",
                            "oracle.decode:bind_image:original_operands", saved))
    fields.append(field(memory, "machine:bios_tick", 0x46c, 4, "historical_machine",
                        "IBM BIOS clock at 0040:006C; not the external ideal-clock/PIC phase", saved))
    machine = {"boundary_registers": None, "main_stack": None}
    blockers = list(BLOCKERS)
    if meta_path.exists():
        if controls[step].get("registers_sha256") != capture.sha(meta_path):
            raise ValueError("Boundary register receipt digest differs or is unpinned")
        meta = json.loads(meta_path.read_text())
        if meta["step"] != step or meta["pc"] != base + image.step_return:
            raise ValueError("Boundary register receipt binding differs")
        return_slot = meta["ss"] * 16 + meta["sp"]
        ret = decode.read(memory, return_slot, 4, "DoAntSim return address")
        return_pc = int.from_bytes(ret[:2], "little") + 16 * int.from_bytes(ret[2:], "little")
        # main starts at root:15F8:0004; its call returns at frame offset 0216.
        if return_pc != base + image.binding.addresses["main"] + 0x212:
            raise ValueError("Checkpoint is not returning to main's proven scheduling frame")
        machine["boundary_registers"] = meta
        # main's BP survives DoAntSim's epilogue. These two offsets are proved
        # by main root:15F8:01CF/020B/02F1 and 029D (WaitedEnough argument).
        stack = meta["ss"] * 16 + meta["bp"]
        machine["main_stack"] = {"basis": "root:15F8:01CF,020B,029D,02F1",
                                 "frame_address": stack}
        for name, offset in (("main:deadline", -4), ("main:yard_redraw_stamp", -10)):
            fields.append(field(memory, name, stack + offset, 4, "scheduling",
                                "root:15F8 DOS BP-relative operand", saved))
    else:
        blockers.append("Capture has no CPU boundary receipt; main deadline and yard redraw stamp unavailable.")
    fields.extend(list(unsaved_fragments(fields)))
    return dict(schema=SCHEMA, boundary="DoAntSim:before-retf", step=step,
                completeness={"status": "incomplete", "resumable": False, "blockers": blockers},
                identity={"oracle_sha256": graph["oracle_sha256"], "load_base": base,
                          "clock_contract": "ideal-v1"},
                provenance={"capture_receipt_sha256": sha(receipt_raw), "memory_sha256": expected,
                            "graph_sha256": capture.sha(graph_path),
                            "declarations_sha256": capture.sha(ROOT / "evidence/semantic/declarations/inventory.json"),
                            "verified_object_fixups": graph["verified_object_fixups"],
                            "program_sha256": capture.sha(ROOT / "src/program.json"),
                            "command_stream_sha256": receipt["command_stream_sha256"]},
                fields=fields, inventory=rows, machine=machine)


def restore_payload(document, *, omit=()):
    """Experimental same-address guest writes, NOT a complete resumption API.

    Omission removes physical bytes, including every overlapping representation.
    It retains the recipient run's bytes; it never replaces an omitted value by 0.
    """
    from jsonschema import Draft202012Validator, ValidationError
    try:
        Draft202012Validator(json.loads((ROOT / "oracle/schema/checkpoint-v1.json").read_text())).validate(document)
    except ValidationError as error:
        raise ValueError("Invalid checkpoint: " + error.message) from error
    fields = document["fields"]
    by_id = {row["id"]: row for row in fields}
    if len(by_id) != len(fields) or set(omit) - set(by_id):
        raise ValueError("Repeated field id or unknown omission")
    excluded = set()
    for name in omit:
        row = by_id[name]
        if row["save_coverage"]:
            raise ValueError("Omission must be a non-SaveRec field")
        excluded.update(range(row["address"], row["address"] + row["bytes"]))
    values = {}
    for row in fields:
        raw = bytes.fromhex(row["hex"])
        if len(raw) != row["bytes"] or row["address"] + len(raw) > capture.DUMP_SIZE:
            raise ValueError("Invalid checkpoint field extent")
        for offset, value in enumerate(raw, row["address"]):
            if offset in excluded:
                continue
            if offset in values and values[offset] != value:
                raise ValueError("Overlapping checkpoint fields disagree")
            values[offset] = value
    spans = []
    for address in sorted(values):
        if spans and address == spans[-1][0] + len(spans[-1][1]):
            spans[-1][1].append(values[address])
        else:
            spans.append((address, bytearray([values[address]])))
    return b"SCP1" + struct.pack("<I", len(spans)) + b"".join(
        struct.pack("<II", address, len(raw)) + raw for address, raw in spans)


