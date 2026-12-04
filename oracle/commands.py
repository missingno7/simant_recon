"""Translate semantic commands to the pinned DOS script's input protocol."""
import json
from dataclasses import dataclass
from pathlib import Path

from dos.run import KEYS

SCHEMA = Path(__file__).with_name("schema") / "commands-v1.json"
CHOOSER = {"quick": (370, 165), "full": (298, 234), "experimental": (202, 302)}
SPEED_Y = {"slow": 58, "normal": 72, "fast": 86, "ultra": 100}
WINDOW_KEYS = {"edit": "e", "map": "m", "info": "i", "history": "h", "yard": "y",
               "surface": "8", "behavior": "b", "caste": "c"}
YELLOW_KEYS = {"recruit_five": "1", "recruit_ten": "2", "release_half": "3",
               "release_all": "4", "toggle_alarm": "0", "life_transfer": "x",
               "center": "home", "context_one": "1", "context_two": "2"}
BUTTONS = {"left": 0, "right": 1, "middle": 2}
OPTION_KEYS = {"auto_center": "g", "music": "j", "sound_effects": "k"}


@dataclass(frozen=True)
class Event:
    ms: int
    operation: str
    args: tuple

    def line(self):
        return " ".join(map(str, (self.ms, self.operation, *self.args)))


class Script:
    def __init__(self, base):
        self.base = base
        self.events = []

    def emit(self, delay, operation, *args):
        self.events.append(Event(self.base + delay, operation, args))

    def key(self, delay, key, operation="key"):
        if key not in KEYS - {","}:
            raise ValueError(f"unrecognized DOS key {key!r}")
        self.emit(delay, operation, key)

    def chord(self, delay, key):
        self.key(delay, "lctrl", "keydown")
        self.key(delay + 100, key)
        self.key(delay + 300, "lctrl", "keyup")

    def click(self, delay, point, *, hold=150, double=False, end=None):
        x, y = point
        if not (0 <= x < 640 and 0 <= y < 480):
            raise ValueError(f"DOS click {(x, y)} lies outside VGA")
        self.emit(delay, "mouse_move", -1280, -960)
        self.emit(delay + 100, "mouse_move", 2 * x, 2 * y)
        self.emit(delay + 300, "mouse_button", 0, "down")
        if end is not None:
            end_x, end_y = end
            if hold <= 300 or not (0 <= end_x < 640 and 0 <= end_y < 480):
                raise ValueError("DOS drag needs a visible endpoint and hold_ms > 300")
            self.emit(delay + 600, "mouse_move", 2 * (end_x - x), 2 * (end_y - y))
        self.emit(delay + 300 + hold, "mouse_button", 0, "up")
        if double:
            self.emit(delay + 370 + hold, "mouse_button", 0, "down")
            self.emit(delay + 450 + hold, "mouse_button", 0, "up")


def tile_pixel(tile, view):
    """Project a tile through an explicit replay viewport, in logical VGA pixels."""
    if tile["plane"] != view["plane"]:
        raise ValueError("target plane must already be displayed in the edit window")
    if tile["x"] >= (128 if tile["plane"] == "surface" else 64):
        raise ValueError("target x is outside the tile plane")
    dx, dy = tile["x"] - view["tile_x"], tile["y"] - view["tile_y"]
    if not (0 <= dx < view["columns"] and 0 <= dy < view["rows"]):
        raise ValueError("target tile is outside the supplied DOS viewport")
    size = view["tile_size"]
    return (view["left"] + dx * size + size // 2, view["top"] + dy * size + size // 2)


def new_game(script, command):
    game = command["game"]
    route = command.get("dos_route", "chooser")
    if route == "keyboard_center":
        if game != "full":
            raise ValueError("the centered chooser shortcut is calibrated only for Full Game")
        script.key(0, "kp_5")
        script.key(command.get("confirm_ms", 2000), "space")
    else:
        point = command.get("dos_icon") or CHOOSER.get(game)
        if point is None:
            raise ValueError("provide a calibrated tutorial chooser icon")
        delay = 0
        if route == "in_game":
            script.chord(0, "n")
            delay = command.get("chooser_ms", 1000)
            if delay <= 300:
                raise ValueError("the chooser delay must follow release of Ctrl+N")
        script.click(delay, point, hold=command.get("hold_ms", 150))


def save(script, command):
    stem = command["name"].split(".")[0].lower()
    pace = command.get("pace_ms", 2000)
    if command.get("dos_route", "file_keyboard") == "file_keyboard":
        script.key(0, "f2")
        for i in range(1, 5):
            script.key(i * pace, "down")
        script.key(5 * pace, "enter")
        start = 6 * pace
    else:
        script.click(0, (24, 8), hold=50)
        # Second pointer move is intentionally relative to the open menu.
        script.emit(800, "mouse_move", 36, 184)
        script.emit(1000, "mouse_button", 0, "down")
        script.emit(1050, "mouse_button", 0, "up")
        start = 3000
    for i, char in enumerate(stem):
        at = start + i * pace
        if char == "_":
            if pace <= 52:
                raise ValueError("save names with underscores need pace_ms > 52")
            script.key(at, "lshift", "keydown")
            script.key(at + 1, "minus")
            script.key(at + 52, "lshift", "keyup")
        else:
            script.key(at, char)
    script.key(start + len(stem) * pace, "enter")


def load(script, command):
    script.chord(0, "l")
    if "discard_pixel" in command:
        script.click(command["discard_ms"], command["discard_pixel"])
    script.click(command["select_ms"], command["file_row_pixel"], double=True)


def allocation(script, command):
    if command["setting"] == "weights":
        frac, mid, weight = command["weights"]
        if frac + mid + weight != 65535:
            raise ValueError("allocation weights must sum to 65535")
        left, top, width, height = command["triangle"]
        # The DOS control's SetTriLatPoint projection. A click quantizes to
        # representable coordinates through GetTriLatDist.
        inset = (width // 2) * frac // 65535
        row = width - 2 * inset
        x = left + (width // 2) + 2 if frac == 65535 or row < 3 else (
            left + inset + 2 + (row - 3) * weight // (65535 - frac))
        y = top + (height - 2) * (65535 - frac) // 65535
        pixel = (x, y)
    else:
        pixel = command["control_pixel"]
    script.click(0, pixel, hold=command.get("hold_ms", 150))


def new_tool(script, command):
    script.click(0, command["toolbar_pixel"])
    script.click(command["item_ms"], command["item_pixel"])


def adapt(command):
    if "at_ms" not in command:
        raise ValueError("DOS emulated-ms adapter requires at_ms for each command")
    command = {**command, **command.get("dos", {})}
    script = Script(command["at_ms"])
    op = command["command"]
    if op == "new_game":
        new_game(script, command)
    elif op == "dismiss_dialog":
        script.key(0, "esc" if command.get("cancel") else "enter")
    elif op in ("speed", "pause_toggle"):
        if op == "speed":
            script.key(0, "f6")
            script.click(command.get("menu_ms", 1000), (320, SPEED_Y[command["speed"]]))
        else:
            script.click(0, command.get("dos_pixel", (40, 175)))
    elif op == "toggle_option":
        option = command["option"]
        if option in OPTION_KEYS and "item_pixel" not in command:
            script.chord(0, OPTION_KEYS[option])
        else:
            script.key(0, "f5")
            script.click(command.get("menu_ms", 1000), command["item_pixel"])
    elif op in ("move_yellow", "dig", "use_tool"):
        pixel = tile_pixel(command["tile"], command["dos_viewport"])
        end = tile_pixel(command["drag_to"], command["dos_viewport"]) if "drag_to" in command else None
        script.click(0, pixel, double=op == "dig" or command.get("double", False),
                     hold=command.get("hold_ms", 700 if end else 150), end=end)
    elif op == "select_tool":
        new_tool(script, command)
    elif op == "allocation":
        allocation(script, command)
    elif op == "yellow_command":
        script.key(0, YELLOW_KEYS[command["action"]])
    elif op == "open_view":
        if "pixel" in command:
            script.click(0, command["pixel"])
        else:
            script.chord(0, WINDOW_KEYS[command["view"]])
    elif op == "save":
        save(script, command)
    elif op == "load":
        load(script, command)
    elif op == "dos_key":
        script.key(0, command["key"], command.get("transition", "key"))
    elif op == "dos_pointer":
        if "delta" in command:
            script.emit(0, "mouse_move", *command["delta"])
        else:
            script.emit(0, "mouse_button", BUTTONS[command["button"]], command["transition"])
    elif op == "end_replay":
        script.emit(0, "exit")
    else:
        raise ValueError(f"no DOS adapter for {op!r}")
    return script.events


def validate_document(document):
    try:
        from jsonschema import Draft202012Validator, ValidationError
    except ImportError as error:
        raise ValueError("semantic command compilation requires jsonschema") from error

    try:
        Draft202012Validator(json.loads(SCHEMA.read_text())).validate(document)
    except ValidationError as error:
        location = ".".join(map(str, error.absolute_path)) or "document"
        raise ValueError(f"invalid command stream at {location}: {error.message}") from error


def compile_commands(document):
    validate_document(document)
    commands = document["commands"]
    events = []
    for index, command in enumerate(commands):
        try:
            expanded = adapt(command)
        except KeyError as error:
            raise ValueError(f"{command['command']} needs a DOS binding for {error.args[0]}") from error
        if (index and command["at_ms"] < commands[index - 1]["at_ms"]
                or any(a.ms > b.ms for a, b in zip(expanded, expanded[1:]))):
            raise ValueError(f"out-of-order DOS timing at command {index + 1}")
        events.extend((event.ms, index, event) for event in expanded)
    events.sort(key=lambda row: row[0])
    if not events or events[-1][2].operation != "exit" or sum(
            event.operation == "exit" for _, _, event in events) != 1 or any(
                event.operation == "key" and event.ms + 50 >= events[-1][0] for _, _, event in events):
        raise ValueError("require one end_replay after all translated events")
    return [(index, event) for _, index, event in events]


def raw_script(path):
    events = []
    for number, line in enumerate(path.read_text().splitlines(), 1):
        parts = line.split("#", 1)[0].split()
        if parts:
            ms, op, *args = parts
            if op not in ("exit", "key", "keydown", "keyup", "mouse_move", "mouse_button"):
                raise ValueError(f"{path}:{number}: expected a raw emulated-ms input event")
            events.append(Event(int(ms), op, tuple(args)))
    if (not events or events[-1].operation != "exit"
            or sum(event.operation == "exit" for event in events) != 1
            or any(a.ms > b.ms for a, b in zip(events, events[1:]))):
        raise ValueError("raw replay must have a chronological script ending with exit")
    return events
