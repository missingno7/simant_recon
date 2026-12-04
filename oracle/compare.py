"""Compare complete v1 snapshots in observation order."""
import json
from itertools import islice, zip_longest
from pathlib import Path

from .snapshot import LIVE
from .verification import REPLAYED, describe as verification

MISSING = object()
HEADER = {"schema", "phase", "tick"}
LIVE_PATHS = {("world", "life", plane) for plane in ("surface", "black_nest", "red_nest")}
LIVE_PATHS.update((group, field) for group, items in LIVE.items() for field in items)


def sequence(path):
    path = Path(path)
    with path.open(encoding="utf-8") as file:
        if path.suffix == ".jsonl":
            yield from (json.loads(line) for line in file if line.strip())
        else:
            data = json.load(file)
            yield from data if isinstance(data, list) else (data,)


def observations(rows):
    previous = None
    for ordinal, row in enumerate(rows, 1):
        if not isinstance(row, dict) or row.get("schema") != "simant-snapshot-v1":
            raise ValueError(f"expected a v1 snapshot at observation {ordinal}")
        phase, tick = row.get("phase"), row.get("tick")
        if phase == "after_step":
            if type(tick) is not int or tick != ordinal:
                raise ValueError(f"expected observation tick {ordinal}, found {tick}")
        elif phase not in ("save", "memory") or ordinal != 1 or tick is not None:
            raise ValueError(f"invalid snapshot phase/tick at observation {ordinal}")
        if previous is not None and previous != phase:
            raise ValueError("mixed observation phases in a snapshot sequence")
        previous = phase
        yield row


def field_name(path):
    return "".join(f"[{key}]" if isinstance(key, int) else ("." if index else "") + key
                   for index, key in enumerate(path))


def differences(left, right, path, shared, skipped):
    if shared and path in LIVE_PATHS and (left is None or right is None):
        skipped.add(field_name(path))
    elif isinstance(left, dict) and isinstance(right, dict):
        for key in sorted(left.keys() | right.keys()):
            yield from differences(left.get(key, MISSING), right.get(key, MISSING),
                                   (*path, key), shared, skipped)
    elif isinstance(left, list) and isinstance(right, list):
        for i, (a, b) in enumerate(zip_longest(left, right, fillvalue=MISSING)):
            yield from differences(a, b, (*path, i), shared, skipped)
    elif type(left) is not type(right) or left != right:
        yield (path, left, right)


def describe(diff, tick):
    path, left, right = diff
    out = {"tick": tick, "subsystem": path[0], "field": field_name(path),
           "reference": None if left is MISSING else left,
           "candidate": None if right is MISSING else right}
    if left is MISSING or right is MISSING:
        out["missing"] = "reference" if left is MISSING else "candidate"
    return out


def compare(reference, candidate, *, detail=1, shared=False, include_presentation=True, inputs=()):
    """Report differences on the first unequal observation, in stable field order."""
    if detail < 1:
        raise ValueError("detail must be at least one")
    inputs = tuple(inputs)
    skipped = set()
    seen = 0
    phase = None

    def result(rows):
        level = 3 if phase == "after_step" else 6
        status = "DIFFERS" if rows else "REPLAY_MATCH" if REPLAYED in inputs else "EQUAL"
        return {"status": status, "observations_compared": seen,
                "verification": verification(level, inputs, equal=not rows,
                                             exact_scope=not shared and include_presentation),
                "skipped_unavailable": sorted(skipped), "first_difference": rows[0] if rows else None,
                **({"differences_at_first_tick": rows} if detail > 1 else {})}

    for index, (left, right) in enumerate(zip_longest(observations(reference), observations(candidate),
                                                      fillvalue=MISSING), 1):
        if left is MISSING or right is MISSING:
            available = right if left is MISSING else left
            phase = available["phase"]
            value = {"phase": available["phase"], "tick": available["tick"]}
            diff = (("sequence", "observation"), MISSING, value) if left is MISSING else (
                ("sequence", "observation"), value, MISSING)
            return result([describe(diff, available["tick"])])
        seen = index
        phase = left["phase"]
        if left["phase"] != right["phase"] and not (
                shared and {left["phase"], right["phase"]} == {"save", "memory"}):
            return result([describe((("sequence", "phase"), left["phase"], right["phase"]),
                                    left["tick"])])
        groups = sorted((left.keys() | right.keys()) - HEADER)
        if not include_presentation and "presentation" in groups:
            groups.remove("presentation")

        def at_observation():
            for group in groups:
                yield from differences(left.get(group, MISSING), right.get(group, MISSING),
                                       (group,), shared, skipped)

        rows = [describe(diff, left["tick"]) for diff in islice(at_observation(), detail)]
        if rows:
            return result(rows)
    if not seen:
        raise ValueError("snapshot sequences are empty")
    return result([])
