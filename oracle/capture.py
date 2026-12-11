"""Read-only DoAntSim return observations using the pinned DOSBox-X runner."""
import bisect
import hashlib
import json
import re
import time
from pathlib import Path

from dos import acceptance, run
from portable.tests import hidden_desktop

from . import decode
from .commands import compile_commands, raw_script

ROOT = acceptance.ROOT
DUMP_SIZE = acceptance.DUMP_BYTES


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def runner_args(out, script, cycles, host_seconds, build_report=None,
                arguments=(), saved_game=None):
    args = ["--out", str(out), "--seconds", str(host_seconds), "--fixed-clock",
            "--input-script", str(script), "--cycles", str(cycles)]
    args += ["--build-report", str(build_report)] if build_report else ["--original"]
    for argument in arguments:
        args.append(f"--argument={argument}")
    if saved_game is not None:
        args += ["--saved-game", str(saved_game)]
    return args


def run_guest(out, args, *, logical=False):
    started = time.monotonic()
    status = run.main(args)
    elapsed = time.monotonic() - started
    report = json.loads((out / "execution-report.json").read_text())
    if logical and (out / "logical.log").exists():
        last = (out / "logical.log").read_text().splitlines()[-1:]
        if last and last[0].startswith("STOP "):
            raise ValueError(f"logical-v2 {last[0]} (see {out / 'logical.log'})")
    if (status or report["status"] != "EMULATOR_EXITED" or report["host_exit_code"] != 0
            or not report["guest_started"] or report["runtime_faults"]["count"]):
        raise ValueError(f"DOS observation failed; see {out / 'execution-report.json'}")
    events = (out / "INPUT.LOG").read_text(encoding="latin1").splitlines()
    if not events or events[-1].split()[1:] != ["exit"]:
        raise ValueError(f"scheduled exit did not complete; see {out / 'INPUT.LOG'}")
    return elapsed, events


def keyboard_pin(out):
    original = run.KEYBOARD_ENVIRONMENT
    raw = original.read_bytes()
    if hashlib.sha256(raw).hexdigest() == run.KEYBOARD_ENVIRONMENT_SHA256:
        return original
    normalized = raw.replace(b"\r\n", b"\n")
    if hashlib.sha256(normalized).hexdigest() != run.KEYBOARD_ENVIRONMENT_SHA256:
        raise ValueError("checked-out keyboard environment differs from the runner's identity")
    copy = out / "keyboard-environment.conf"
    copy.write_bytes(normalized)
    return copy


def expected_transitions(indexed_events):
    dispatch = []
    for index, event in indexed_events:
        args = tuple(map(str, event.args))
        if event.operation == "key":
            key = args[0]
            dispatch += [(event.ms, index, f"key_down {key} (50 ms tap)"),
                         (event.ms + 50, index, f"key_up {key} (50 ms tap)")]
        else:
            dispatch.append((event.ms, index, " ".join((event.operation, *args))))
    return sorted(dispatch, key=lambda row: row[0])


def input_timing(log, indexed_events, step_times):
    rows = []
    for line in log:
        clock, event = line.split(maxsplit=1)
        if not event.startswith("on_exec "):
            rows.append((float(clock), event))
    expected = expected_transitions(indexed_events)
    if len(rows) != len(expected):
        raise ValueError("DOS input log did not deliver the scheduled number of transitions")
    result = []
    for (ms, actual), (scheduled, index, expected_text) in zip(rows, expected):
        if actual != expected_text or abs(ms - scheduled) > 1:
            raise ValueError(f"DOS input log differs at {scheduled} ms: {actual!r} vs {expected_text!r}")
        result.append({"command_index": index, "event": actual, "scheduled_ms": scheduled,
                       "dispatch_ms": ms, "prior_steps_min": bisect.bisect_left(step_times, ms),
                       "prior_steps_max": bisect.bisect_right(step_times, ms)})
    return result


def require_timing(commands, transitions):
    first = {}
    for entry in transitions:
        first.setdefault(entry["command_index"], entry)
    for index, command in enumerate(commands):
        if "after_step" in command:
            event = first[index]
            expected = command["after_step"]
            if event["prior_steps_min"] != expected or event["prior_steps_max"] != expected:
                raise ValueError(f"command {index + 1} expected {expected} prior steps: {event}")


def observe_steps(dos_image, base, out, max_steps):
    guest = out / "guest"
    paths = sorted(guest.glob("exec-post.*.bin"), key=lambda p: int(p.stem.split(".")[-1]))
    if not paths or len(paths) >= max_steps:
        raise ValueError(f"expected a complete, nonempty step capture below limit {max_steps}; got {len(paths)}")
    if len(list(guest.glob("exec-post.*.json"))) != len(paths):
        raise ValueError("execution-hook dump and register receipt counts differ")
    step_times = []
    total_bytes = 0
    frames = []
    started = time.monotonic()
    with (out / "snapshots.jsonl").open("w", encoding="utf-8", newline="\n") as sequence:
        for tick, path in enumerate(paths, 1):
            meta_path = path.with_suffix(".json")
            meta = json.loads(meta_path.read_text())
            registers = meta["registers"]
            pc = int(registers["cs"], 16) * 16 + int(registers["eip"], 16)
            memory = path.read_bytes()
            ms = meta["emulated_ms"]
            if (path.name != f"exec-post.{tick}.bin" or meta["hit"] != tick or len(memory) != DUMP_SIZE
                    or int(meta["dump_address"], 16) != 0 or dos_image.load_base(memory) != base
                    or pc != base + dos_image.step_return
                    or int(registers["ds"], 16) * 16 != base + dos_image.dgroup
                    or step_times and ms < step_times[-1]):
                raise ValueError(f"execution hook boundary or dump binding differs at {path}")
            snapshot = dos_image.binding.decode(memory, tick=tick)
            sequence.write(json.dumps(snapshot, separators=(",", ":")) + "\n")
            step_times.append(ms)
            total_bytes += len(memory)
            frames.append({"tick": tick, "emulated_ms": ms, "dump": path.name,
                           "dump_sha256": hashlib.sha256(memory).hexdigest(),
                           "registers_sha256": sha(meta_path)})
    return step_times, frames, total_bytes, time.monotonic() - started


def record(out, *, scenario=None, semantic=None, build_report=None, saved_game=None,
           cycles=None, host_seconds=None, max_steps=10000, observe=True):
    hidden_desktop.install()
    out = run.observation_path(out)
    if out.exists():
        raise ValueError(f"choose a fresh observation directory under build/: {out}")
    document = json.loads((scenario or semantic).read_text(encoding="utf-8"))
    commands = document["commands"] if semantic else []
    if semantic:
        indexed_events = compile_commands(document)
        save_names = list(dict.fromkeys(cmd["name"].upper() for cmd in commands if cmd["command"] == "save"))
        load_names = {cmd["name"].upper() for cmd in commands if cmd["command"] == "load"}
        if load_names and (saved_game is None or load_names != {saved_game.name.upper()}):
            raise ValueError("stage the named ANT file explicitly with --saved-game")
        arguments = []
    else:
        indexed_events = list(enumerate(raw_script(ROOT / document["script"])))
        save_names = document.get("saves", [])
        arguments = document.get("arguments", [])
        if document.get("saved_game"):
            if saved_game is None:
                raise ValueError("a load scenario needs an explicit --saved-game input fixture")
            if document.get("saved_game_sha256") and sha(saved_game) != document["saved_game_sha256"]:
                raise ValueError("staged save differs from the historical scenario pin")
    if any(not re.fullmatch(r"[A-Za-z0-9_]{1,8}\.[Aa][Nn][Tt]", name) for name in save_names):
        raise ValueError("save observations must use DOS 8.3 ANT names")
    if cycles is None:
        cycles = document.get("cycles", 10000)
    if host_seconds is None:
        host_seconds = min(300, document.get("host_seconds", 300))
    if not 2 <= max_steps <= 1000000:
        raise ValueError("max_steps must be 2..1000000")
    out.mkdir(parents=True)
    keyboard = run.KEYBOARD_ENVIRONMENT
    boot_elapsed = None
    dos_image = decode.bind_image(build_report) if observe else None
    try:
        run.KEYBOARD_ENVIRONMENT = keyboard_pin(out)
        extra = []
        if observe:
            # Bootstrap this very executable with the same DOS drive name,
            # launch parameters and emulated cycles. It supplies addresses only.
            binding_script = out / "binding.scr"
            binding_script.write_text(f"2500 dump 0 {DUMP_SIZE:X} binding.bin\n2501 exit\n", encoding="ascii")
            binding = out / "binding"
            args = runner_args(binding, binding_script, cycles, min(host_seconds, 60),
                               build_report, arguments, saved_game)
            boot_elapsed, _ = run_guest(binding, args)
            base = dos_image.load_base((binding / "dump-binding.bin").read_bytes())
            extra = [f"0 on_exec lin {base + dos_image.step_return:X} {max_steps} dump 0 {DUMP_SIZE:X} post"]
        script = out / "replay.scr"
        script.write_text("\n".join(extra + [event.line() for _, event in indexed_events]) + "\n",
                          encoding="ascii")
        guest = out / "guest"
        args = runner_args(guest, script, cycles, host_seconds, build_report, arguments, saved_game)
        elapsed, log = run_guest(guest, args)
    finally:
        run.KEYBOARD_ENVIRONMENT = keyboard

    execution = json.loads((guest / "execution-report.json").read_text())
    target = "original" if not build_report else execution["target"].lower()
    receipt = {"schema": "simant-semantic-observation-v1",
               "target": target,
               "replay_source_sha256": sha(scenario or semantic), "script_sha256": sha(script),
               "execution_report_sha256": sha(guest / "execution-report.json"),
               "input_log_sha256": sha(guest / "INPUT.LOG"), "cycles": cycles,
               "bootstrap_wall_seconds": boot_elapsed, "guest_wall_seconds": elapsed,
               "saves": {}}
    for name in save_names:
        save_path = guest / name
        if not save_path.is_file():
            raise ValueError(f"expected DOS save is absent: {name}")
        snapshot = decode.decode_save(save_path.read_bytes())
        write_json(out / (name + ".json"), snapshot)
        receipt["saves"][name] = sha(save_path)
    if observe:
        step_times, frames, total_bytes, decode_seconds = observe_steps(dos_image, base, out, max_steps)
        transitions = input_timing(log, indexed_events, step_times)
        write_json(out / "input-timing.json", transitions)
        require_timing(commands, transitions)
        receipt.update(boundary="DoAntSim:before-retf", steps=len(step_times), frames=frames,
                       load_base=base, return_instruction=base + dos_image.step_return,
                       decode_wall_seconds=decode_seconds, raw_dump_bytes=total_bytes,
                       snapshot_bytes=(out / "snapshots.jsonl").stat().st_size,
                       snapshots_sha256=sha(out / "snapshots.jsonl"))
    write_json(out / "receipt.json", receipt)
    return receipt
