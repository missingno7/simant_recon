"""Run named DOS admissions, decode compact frames, and retain coupling receipts."""
from collections import Counter
import json
import re
import struct
import time
from pathlib import Path

from tools import exe
from tools.omf import OmfReader

from . import capture, decode, events
from .spans import SpanPlan

ROOT = capture.ROOT
DRAWS = {"DrawRain", "DrawSwarm", "DrawSpider", "DrawPalps", "DrawCurBalloons",
         "Draw_SimYard", "DrawSimKid", "SimCat"}
S_GENERATORS = ("SRand1", "SRand2", "SRand4", "SRand8", "SRand16",
                "SRand32", "SRand64", "SRand128", "SRand256")


def draw_sites(base, build_report):
    symbols = json.loads((ROOT / "layout/symbols.json").read_text())
    census = json.loads((ROOT / "evidence/semantic/execution-model/rng.json").read_text())
    if not build_report:
        image = exe.load()
        load, = (v for v in image.vectors if (v.section, v.target_off) == (9, 0))
        loader = exe.MANAGER_SEG * 16 + load.offset
        rng = {name: symbols["code"][name] for name in S_GENERATORS}
        rng["rand"] = symbols["runtime"]["_rand"]
        draw = []
        for row in census["original_edges"]:
            caller, callee = row["caller"], row["callee"]
            if caller not in DRAWS or callee not in S_GENERATORS:
                continue
            for site in row["sites"]:
                unit, relative = site.split(":")
                address = int(relative, 16)
                binary = image.read(unit, address, 5)
                target = rng[callee]
                if binary != b"\x9a" + struct.pack("<HH", target["off"], target["seg"]):
                    raise ValueError(f"Original RNG call binding differs at {site}")
                draw.append((address, caller, callee))
    else:
        report = json.loads(build_report.read_text())
        path = ROOT / report["link"]["candidate_executable"]["path"]
        mapped = {}
        for seg, off, name in re.findall(
                r"^\s*([0-9A-F]{4}):([0-9A-F]{4})\s+(?:Res|Ovl)\s+_(\w+(?:@@@_RTLOVL_VECTOR)?)\b",
                path.with_name("SOURCE.MAP").read_text(encoding="latin1"), re.M):
            mapped.setdefault(name, {"seg": int(seg, 16), "off": int(off, 16)})
        loader = mapped["LoadGame_@@@_RTLOVL_VECTOR"]
        loader = 16 * loader["seg"] + loader["off"]
        rng = {name: mapped[name] for name in (*S_GENERATORS, "rand")}
        draw = []
        modules = json.loads((ROOT / "layout/manifest.json").read_text())["modules"]
        receipts = {obj["key"]: obj["object"] for obj in report["translation_units"]}
        for key, module in modules.items():
            callers = DRAWS.intersection(claim["name"] for claim in module.get("claims", ()))
            if not callers:
                continue
            receipt = receipts[key]
            binary = ROOT / receipt["path"]
            if capture.sha(binary) != receipt["sha256"]:
                raise ValueError(f"Canonical draw object changed: {binary}")
            obj = OmfReader(communals=True).read(binary.read_bytes())
            bounds = obj.publics + obj.local_publics
            for caller in sorted(callers):
                start, = (pub for pub in bounds if pub["name"] == "_" + caller)
                segment, offset = start["segment"], start["offset"]
                body = obj.segments[segment]
                end = min((pub["offset"] for pub in bounds if pub["segment"] == segment
                           and pub["offset"] > offset), default=len(body))
                site_base = mapped[caller]["seg"] * 16 + mapped[caller]["off"] - offset
                for fixup in obj.fixups_in(segment):
                    site = fixup["offset"] - 1
                    callee = fixup["target"].removeprefix("_")
                    if offset <= site < end and callee in S_GENERATORS:
                        if body[site] != 0x9a or fixup["loc"] != "pointer32":
                            raise ValueError(f"Canonical RNG call binding differs in {caller}")
                        draw.append((site_base + site, caller, callee))
    generators = {name: base + info["seg"] * 16 + info["off"] for name, info in rng.items()}
    lines = [f"RNG {address:X} {'R' if name == 'rand' else 'S'}"
             for name, address in generators.items()]
    for address, caller, callee in sorted(draw):
        target = rng[callee]
        signature = (b"\x9a" + struct.pack("<HH", target["off"], target["seg"] + base // 16)).hex()
        label = f"{caller}.{callee}" if caller == "SimCat" else caller
        lines.append(f"DRAW {base + address:X} {label} {signature}")
    return base + loader, lines


def config_text(image, base, plan, frames, limit, transitions, conditions, build_report):
    addresses = image.binding.addresses
    loader, rng_lines = draw_sites(base, build_report)
    header = (base + image.step_return, base + image.dgroup,
              base + addresses["ui_pump_events_edge_scroll"], base + addresses["GamePaused"],
              base + addresses["clip_window_z_order"], loader,
              base + image.binding.runtime["simulation_lfsr"][0],
              base + image.binding.runtime["runtime_lcg"][0])
    rows = ["SIMANT_SEMANTIC_ORACLE_2", " ".join(f"{address:X}" for address in header),
            f"{frames} {limit}"]
    rows += [f"SPAN {address:X} {length:X}" for address, length in plan.spans]
    rows += [f"COMMAND {i} {when.kind} {when.value} {when.occurrence}"
             for i, when in conditions.items()]
    rows += [f"TIMED {i} {index}" for i, (index, _) in enumerate(transitions) if index not in conditions]
    return "\n".join(rows + rng_lines) + "\n"


def decode_frames(image, base, plan, out, guest, steps, full_every):
    total = 0
    checks = []
    rng = []
    with ((guest / "semantic-spans.bin").open("rb") as source,
          (out / "snapshots.jsonl").open("w", encoding="utf-8", newline="\n") as sequence):
        for row in steps:
            tick = row["tick"]
            snapshot = plan.decode(source.read(plan.width), tick)
            if tick == 1 or tick % full_every == 0:
                path = guest / f"semantic-full.{tick}.bin"
                full = path.read_bytes()
                if (len(full) != capture.DUMP_SIZE or image.load_base(full) != base
                        or snapshot != image.binding.decode(full, tick=tick)):
                    raise ValueError(f"Compact projection differs from full memory at step {tick}")
                total += len(full)
                check = {"step": tick, "sha256": capture.sha(path)}
                meta = path.with_suffix(".json")
                if meta.exists():
                    registers = json.loads(meta.read_text())
                    if (registers["step"] != tick or registers["pc"] != base + image.step_return
                            or registers["ds"] * 16 != base + image.dgroup):
                        raise ValueError("Checkpoint boundary register binding differs")
                    check["registers_sha256"] = capture.sha(meta)
                    devices = meta.with_name(meta.name + ".devices")
                    if devices.exists():
                        check["devices_sha256"] = capture.sha(devices)
                checks.append(check)
            rng.append(snapshot["rng"])
            sequence.write(json.dumps(snapshot, separators=(",", ":")) + "\n")
        if source.read(1):
            raise ValueError("Unexpected trailing span data")
    return total, checks, rng


def record(out, *, semantic, observer, build_report=None, saved_game=None, cycles=None,
           host_seconds=None, max_steps=10000, full_every=256, seeds=None, sound_off=False,
           restore_checkpoint=None, omit_checkpoint_fields=(), checkpoint_machine_step=None,
           clock_case=None, logical=False, cited_sites=()):
    capture.hidden_desktop.install()
    out = capture.run.observation_path(out)
    observer_receipt = json.loads(observer.read_text())
    ideal = (observer_receipt.get("schema") == "simant-ideal-observer-build-v1"
             and observer_receipt.get("semantic_events") == 2)
    if logical != (observer_receipt.get("contract") == "logical-v2"):
        raise ValueError("Use the matching observer build for the requested logical-v2 mode")
    if logical and (not ideal or seeds is not None or saved_game or restore_checkpoint or
                    checkpoint_machine_step or clock_case or not sound_off):
        raise ValueError("logical-v2 requires a fresh sound-off session and scenario seeds")
    if not ideal and observer_receipt.get("schema") != "simant-semantic-observer-build-v2":
        raise ValueError("An event replay requires a semantic V2 observer build receipt")
    if checkpoint_machine_step is not None and (not ideal or build_report is not None
            or checkpoint_machine_step < 1):
        raise ValueError("Machine component capture requires an original ideal-clock step")
    if seeds is not None and (not ideal or not 1 <= seeds[0] <= 65535 or not 0 <= seeds[1] < 2**32):
        raise ValueError("Seeded capture requires the ideal observer, a nonzero S word and a 32-bit R state")
    if clock_case is not None:
        step, bios, software = clock_case
        if (not ideal or build_report is not None or not 1 <= step < max_steps
                or not (0 <= bios < 0x1800b0 or bios == 0xffffffff)
                or not 0 <= software <= 0xffffffff):
            raise ValueError("Clock boundary capture requires a valid original ideal-clock intervention")
    checkpoint_document = None
    if restore_checkpoint is not None:
        from . import checkpoint
        if not ideal or build_report is not None:
            raise ValueError("Experimental checkpoint writes require the original and ideal observer")
        checkpoint_document = json.loads(restore_checkpoint.read_text())
        devices = checkpoint_document["machine"].get("devices")
        if devices and devices["observer_sha256"] != observer_receipt["sha256"]:
            raise ValueError("Checkpoint machine components require the identical observer executable")
        if checkpoint_document["provenance"]["command_stream_sha256"] != capture.sha(semantic):
            raise ValueError("Checkpoint command stream differs; admission indices cannot be reused")
        payload = checkpoint.restore_payload(checkpoint_document, omit=omit_checkpoint_fields)
        locked = json.loads((ROOT / "layout/oracle.lock.json").read_text())
        if checkpoint_document["identity"]["oracle_sha256"] != locked["inputs"]["SIMANT.EXE"]["sha256"]:
            raise ValueError("Checkpoint oracle identity differs from the original")
        if (checkpoint_document["provenance"]["program_sha256"] != capture.sha(ROOT / "src/program.json")
                or checkpoint_document["provenance"]["declarations_sha256"] != capture.sha(
                    ROOT / "evidence/semantic/declarations/inventory.json")):
            raise ValueError("Checkpoint source-view contracts differ; export again from the capture")
        manifest_sha = checkpoint_document["provenance"].get("layout_manifest_sha256")
        if manifest_sha is not None and manifest_sha != capture.sha(ROOT / "layout/manifest.json"):
            raise ValueError("Checkpoint original storage placements differ; export again from the capture")
    elif omit_checkpoint_fields:
        raise ValueError("Checkpoint omissions require an experimental restore")
    document = json.loads(semantic.read_text())
    if logical:
        from . import logical_v2
        scenario = document
        seeds, document = logical_v2.prepare(scenario)
        max_steps = scenario["steps"] + 1
        full_every = min(full_every, scenario["steps"])
    transitions, conditions = events.schedule(document)
    if not 2 <= max_steps <= 1000000 or not 1 <= full_every <= max_steps:
        raise ValueError("Require 2..1000000 max steps and a positive full frame interval within that bound")
    if checkpoint_machine_step is not None and (checkpoint_machine_step >= max_steps or
            checkpoint_machine_step != 1 and checkpoint_machine_step % full_every):
        raise ValueError("Machine component step must be a retained full frame before the capture limit")
    commands = document["commands"]
    staged_save_sha256 = capture.sha(saved_game) if saved_game else None
    saves = set()
    for command in commands:
        if command["command"] == "save":
            saves.add(command["name"].upper())
        if command["command"] == "load" and command["name"].upper() not in saves:
            if saved_game is None or saved_game.name.upper() != command["name"].upper():
                raise ValueError("Load needs the named staged save or an earlier save in this replay")
    cycles = 10000 if cycles is None else cycles
    host_seconds = 300 if host_seconds is None else host_seconds
    out.mkdir(parents=True)
    keyboard = capture.run.KEYBOARD_ENVIRONMENT
    image = decode.bind_image(build_report)
    try:
        capture.run.KEYBOARD_ENVIRONMENT = capture.keyboard_pin(out)
        binding = out / "binding"
        boot = out / "binding.scr"
        boot_size = 0x100000 if ideal else capture.DUMP_SIZE
        boot.write_text(f"2500 dump 0 {boot_size:X} binding.bin\n2501 exit\n", encoding="ascii")
        bootstrap, _ = capture.run_guest(binding, capture.runner_args(binding, boot, cycles, 60,
                                                                      build_report, saved_game=saved_game))
        memory = (binding / "dump-binding.bin").read_bytes()
        base = image.load_base(memory)
        plan = SpanPlan.from_binding(image.binding, base)
        config = out / "observer.cfg"
        specification = config_text(image, base, plan, full_every, max_steps, transitions,
                                    conditions, build_report)
        if ideal:
            if logical:
                prefix = "semantic-clock.log\n"
                clock = f'1000000\nA {base + image.binding.addresses["main"]:X} attach\n'
            else:
                from .ideal import bind
                prefix, clock = bind(memory, base, image.binding.addresses, build_report)
            specification = prefix + specification
            clock_path = out / "replay.clock"
            clock_path.write_text(clock, encoding="ascii")
        if seeds is not None:
            specification += f"SEED {base + image.step_entry:X} {seeds[0]:X} {seeds[1]:X}\n"
        if logical:
            specification += logical_v2.bind(scenario, memory, base, image, build_report, cited_sites)
        if clock_case is not None:
            software_address, width = image.binding.runtime["software_tick"]
            if width != 4:
                raise ValueError("Expected the original private timer dword")
            specification += (f"CLOCK {step} {base + image.step_entry:X} "
                              f"{base + software_address:X} {bios:X} {software:X}\n")
        if checkpoint_machine_step is not None:
            specification += f"MACHINE {checkpoint_machine_step}\n"
        if checkpoint_document is not None:
            if checkpoint_document["identity"]["load_base"] != base:
                raise ValueError("Checkpoint and recipient image bases differ; raw pointers cannot be rebased")
            payload_path = out / "restore.scp"
            payload_path.write_bytes(payload)
            specification += f'RESTORE {checkpoint_document["step"]} "{payload_path.as_posix()}"\n'
        config.write_text(specification, encoding="ascii", newline="\n")
        script = out / "replay.scr"
        header = "# clock: bios-ticks\n" if ideal else ""
        script.write_text(header + "\n".join(event.line() for _, event in transitions) + "\n", encoding="ascii")
        guest = out / "guest"
        args = capture.runner_args(guest, script, cycles, host_seconds, build_report, saved_game=saved_game)
        if sound_off:
            args += ["--sound-off"]
        args += ["--capture-observer", str(observer), "--observer-config", str(config)]
        if ideal:
            args += ["--ideal-clock", str(clock_path)]
        guest_elapsed, log = capture.run_guest(guest, args, logical=logical)
    finally:
        capture.run.KEYBOARD_ENVIRONMENT = keyboard
    started = time.monotonic()
    trace_path = guest / "semantic-events.log"
    steps, boundaries, admissions, dispatch, draws = events.read_trace(
        trace_path, commands, transitions, conditions, seeds=seeds)
    if len(log) != len(dispatch):
        raise ValueError("Observer dispatch and actual DOS input log lengths differ")
    for line, row in zip(log, dispatch):
        ms, action = line.split(maxsplit=1)
        if tuple(action.split()) != (row["operation"], *map(str, row["args"])):
            raise ValueError("Observer dispatch differs from actual DOS input log")
        row["emulated_ms"] = float(ms)
    if saved_game and capture.sha(saved_game) != staged_save_sha256:
        raise ValueError("Staged save changed during the capture")
    full_size, checks, rng = decode_frames(image, base, plan, out, guest, steps, full_every)
    for row, state in zip(steps, rng):
        row.update(state)
    capture.write_json(out / "admission.json", {"schema": "simant-admission-receipt-v2",
                                               "boundaries": boundaries, "commands": admissions,
                                               "dispatch": dispatch})
    capture.write_json(out / "rng.json", {"steps": steps, "attributed_draws": draws})
    receipt = {"schema": "simant-semantic-observation-v2", "steps": len(steps),
               "target": "original" if build_report is None else "canonical",
               "boundary": "DoAntSim:before-retf",
               "clock_contract": "ideal-v1" if ideal else "cycle-clock",
               "sound_off": sound_off,
               "initial_draw_states": seeds,
               "staged_save_sha256": staged_save_sha256,
               "command_stream_sha256": capture.sha(semantic),
               "observer_config_sha256": capture.sha(config),
               "observer_executable_sha256": observer_receipt["sha256"],
               "execution_report_sha256": capture.sha(guest / "execution-report.json"),
               "input_log_sha256": capture.sha(guest / "INPUT.LOG"),
               "event_trace_sha256": capture.sha(trace_path),
               "script_sha256": capture.sha(script), "cycles": cycles,
               "bootstrap_wall_seconds": bootstrap, "guest_wall_seconds": guest_elapsed,
               "decode_wall_seconds": time.monotonic() - started,
               "span_count": len(plan.spans), "span_frame_bytes": plan.width,
               "raw_dump_bytes": full_size + len(steps) * plan.width,
               "full_projection_controls": checks,
               "snapshot_bytes": (out / "snapshots.jsonl").stat().st_size,
               "snapshots_sha256": capture.sha(out / "snapshots.jsonl"),
               "attributed_rng_draws": dict(Counter(row["site"] for row in draws)),
               "saves": {name: capture.sha(guest / name) for name in sorted(saves)}}
    if clock_case is not None:
        line = f"CLOCK {step} {bios:X} {software:X}"
        if line not in (guest / "semantic-interventions.log").read_text().splitlines():
            raise ValueError("Clock intervention did not run at the requested step")
        receipt["clock_intervention"] = {"before_step": step, "bios": bios, "software": software}
    if checkpoint_document is not None:
        intervention = json.loads((guest / "checkpoint-intervention.json").read_text())
        if intervention["step"] != checkpoint_document["step"]:
            raise ValueError("Requested checkpoint intervention did not run")
        receipt["checkpoint_intervention"] = dict(
            intervention, source_sha256=capture.sha(restore_checkpoint),
            payload_sha256=capture.sha(payload_path), omitted_fields=list(omit_checkpoint_fields),
            scope="Guest span writes only; no CPU, heap relocation, ideal-clock or device restoration")
        receipt["checkpoint_intervention"]["external_phase_guard"] = bool(
            checkpoint_document["machine"].get("external_guard"))
        receipt["checkpoint_intervention"]["machine_components_restored"] = bool(
            checkpoint_document["machine"].get("devices"))
        if checkpoint_document["machine"].get("devices"):
            receipt["checkpoint_intervention"]["scope"] = (
                "Guest spans, ideal phase/admission state and existing PIC/PIT/input components "
                "(plus VGA in component v2); same executable/load base/foreground boundary; no CPU restoration")
    if logical:
        receipt.update(logical_v2.verify(scenario, out))
    capture.write_json(out / "receipt.json", receipt)
    return receipt
