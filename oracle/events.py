"""Version 2 replay commands and boundary admission receipts."""
from dataclasses import dataclass
import json
from pathlib import Path

from .commands import Event, adapt, validate_document

SLOT_START = 100_000_000
SLOT_WIDTH = 1_000_000
V2 = "simant-commands-v2"
SCHEMA = Path(__file__).with_name("schema") / "admission-v2.json"
WINDOWS = {"edit": 0, "map": 0x100, "info": 0x500, "behavior": 0x1200,
           "caste": 0x1300, "history": 0x1500, "yard": 0x1900}
WINDOW_NAMES = {value: name for name, value in WINDOWS.items()}


@dataclass(frozen=True)
class Admission:
    kind: str
    value: int
    occurrence: int

    @classmethod
    def from_command(cls, when):
        kind = when["event"]
        return cls(kind, when.get("step", WINDOWS.get(when.get("window"), 0)), when.get("occurrence", 1))


def schedule(document):
    """Emit V3 gesture templates and independently checkable source command IDs."""
    try:
        from jsonschema import Draft202012Validator, ValidationError
    except ImportError as error:
        raise ValueError("semantic command compilation requires jsonschema") from error

    commands = document["commands"]
    if document["schema"] != V2:
        raise ValueError("The semantic observer requires simant-commands-v2")
    if len(commands) > 4000:
        raise ValueError("At most 4000 commands per replay")
    validator = Draft202012Validator(json.loads(SCHEMA.read_text()))
    normalized = []
    conditions = {}
    events = []
    for index, command in enumerate(commands):
        if "after_step" in command:
            raise ValueError("V2 uses when to select a step")
        event = command.get("when")
        if "when" in command:
            if "at_ms" in command:
                raise ValueError("Use one anchor per command")
            try:
                validator.validate(event)
            except ValidationError as error:
                raise ValueError(f"Invalid admission for command {index}: {error.message}") from error
            conditions[index] = Admission.from_command(event)
        elif type(command.get("at_ms")) is not int or not 0 <= command["at_ms"] < SLOT_START:
            raise ValueError(f"Command {index} requires when or a startup at_ms")
        normal = {k: v for k, v in command.items() if k != "when"}
        normal["at_ms"] = 0
        normalized.append(normal)
    validate_document({**document, "schema": "simant-commands-v1", "commands": normalized})
    if not commands or commands[-1]["command"] != "end_replay" or len(commands) - 1 not in conditions or any(
            command["command"] == "end_replay" for command in commands[:-1]):
        raise ValueError("Require one final event-anchored end_replay")
    for index, command in enumerate(normalized):
        base = SLOT_START + index * SLOT_WIDTH if index in conditions else commands[index]["at_ms"]
        try:
            gestures = adapt(command)
        except KeyError as error:
            raise ValueError(f"{command['command']} needs a DOS binding for {error.args[0]}") from error
        expanded = []
        for event in gestures:
            if event.operation == "key":
                expanded.append(Event(base + event.ms, "keydown", event.args))
                expanded.append(Event(base + event.ms + 50, "keyup", event.args))
            else:
                expanded.append(Event(base + event.ms, event.operation, event.args))
        limit = base + SLOT_WIDTH if index in conditions else SLOT_START
        if any(event.ms >= limit for event in expanded):
            raise ValueError(f"DOS gesture exceeds its schedule slot at command {index}")
        events.extend((index, event) for event in expanded)
    return sorted(events, key=lambda row: row[1].ms), conditions


def read_trace(path, commands, transitions, conditions, *, seeds=None):
    steps, boundaries, admitted, dispatched, draws = [], [], {}, [], []
    expected = dict(enumerate(transitions))
    exit_step = None
    last_boundary = None
    seeded = False
    for line in path.read_text().splitlines():
        kind, *fields = line.split()
        if exit_step is not None:
            raise ValueError("Unexpected event after replay exit")
        if kind == "Z":
            if seeded or steps or seeds is None or tuple(map(int, fields)) != tuple(seeds):
                raise ValueError("Unexpected RNG initialization record")
            seeded = True
        elif kind == "S":
            tick, ms, simulation, runtime = fields
            if int(tick) != len(steps) + 1:
                raise ValueError("Missing or repeated simulation frame")
            steps.append({"tick": int(tick), "emulated_ms": float(ms),
                          "simulation_draws": int(simulation), "runtime_draws": int(runtime)})
        elif kind == "B":
            event, value, occurrence, tick = fields
            at = Admission(event, int(value), int(occurrence))
            if int(tick) != len(steps):
                raise ValueError("Inconsistent boundary step")
            if event != "step":
                name = WINDOW_NAMES.get(at.value, at.value) if event.startswith("window_") else None
                boundaries.append({"event": event, "window": name, "occurrence": at.occurrence, "step": int(tick)})
            last_boundary = at
        elif kind == "A":
            index, tick = map(int, fields)
            if (index in admitted or conditions[index] != last_boundary or int(tick) != len(steps)):
                raise ValueError("Ambiguous command admission")
            admitted[index] = {"command_index": index, "command": commands[index]["command"],
                               "boundary": commands[index]["when"], "step": tick}
        elif kind == "I":
            index, tick, transition = map(int, fields)
            expected_index, event = expected.pop(transition)
            if (index != expected_index or tick != len(steps)
                    or index in conditions and index not in admitted):
                raise ValueError("Inconsistent command dispatch")
            admitted.setdefault(index, {"command_index": index, "command": commands[index]["command"],
                                        "boundary": {"at_ms": commands[index].get("at_ms")}, "step": tick})
            dispatched.append({"command_index": index, "step": tick, "operation": event.operation,
                               "args": event.args})
        elif kind == "R":
            tick, site, simulation, runtime = fields
            draws.append({"step": int(tick), "site": site,
                          "simulation_lfsr_before": int(simulation), "runtime_lcg_before": int(runtime)})
        elif kind == "X":
            exit_step, = map(int, fields)
        else:
            raise ValueError(f"Unknown observer record {kind}")
    if seeded != (seeds is not None):
        raise ValueError("Missing RNG initialization record")
    if expected or exit_step != len(steps) or not steps or len(admitted) != len(commands):
        raise ValueError("Incomplete semantic replay or missing command boundary")
    return steps, boundaries, list(admitted.values()), dispatched, draws
