"""Reduce sparse DOS traces to paired seed-cluster intervals and clock counts."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import struct

from oracle.capture import sha, write_json

from .animation_probe import theme_probe
from .measure import next_s
from .yard_cohort import OUTCOMES, START, WORDS


CLOCKS = ("redraw_pass", "yard_draw", "edit_draw", "cat_spawn_roll", "bird_poll", "bark_clock",
          "spider_speech", "spider_reset", "ant_black_fight", "ant_red_fight", "ant_egg",
          "ant_queen", "ant_rest", "human_clear_transition", "edit_ribbon_clear",
          "yard_ribbon_clear", "map_ribbon_clear", "theme_try", "theme_update")
DRAW_COUNTS = ("cat_walk", "cat_inactive", "cat_meow_roll", "cat_meow", "cat_sit_roll",
               "cat_spawn_roll", "bird_poll", "bird_spawn_roll", "bird_sound_roll",
               "bird_feeding", "bark_clock", "bark_wait_roll", "DrawRain", "DrawSwarm",
               "DrawSpider", "DrawPalps", "DrawCurBalloons")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def cat_partition():
    counts = defaultdict(Counter)
    for seed in range(1, 1 << 16):
        first, second = next_s(seed), next_s(next_s(seed))
        first_result = "chase" if first & 15 else "sit"
        second_result = "chase" if second & 15 else "sit"
        counts["closed"][first_result] += 1
        counts["shift_only"][second_result] += 1
        counts["open"]["meow" if first & 63 == 0 else second_result] += 1
        counts["shift_only_changes"]["different_downstream_choice"] += first_result != second_result
        if first & 63 == 0:
            counts["return_instead_of"][second_result] += 1
    return {"pre_gate_states": 65535, **counts}


def percentile(interval):
    ordered = sorted(interval)
    return [round(ordered[int((len(ordered) - 1) * p)], 5) for p in (0.025, 0.975)]


def rate(samples, key, denominator):
    total = sum(row[denominator] for row in samples)
    scale = 1000 if denominator == "steps" else 1
    return scale * sum(row["counts"].get(key, 0) for row in samples) / total


def pairs_by_seed(rows):
    paired = defaultdict(dict)
    for row in rows:
        seed = tuple(row["seed"])
        if row["open"] in paired[seed]:
            raise ValueError(f"Duplicate observation for seed {seed}")
        paired[seed][row["open"]] = row
    return [tuple(pair[k] for k in (False, True))
            for _, pair in sorted(paired.items()) if len(pair) == 2]


def paired_report(rows):
    pairs = pairs_by_seed(rows)
    if len(pairs) < 2:
        raise ValueError("A paired rate interval requires more than one completed seed")
    closed, opened = zip(*pairs, strict=True)
    rng = random.Random(20261204)
    selections = [rng.choices(range(len(pairs)), k=len(pairs)) for _ in range(4000)]
    results = {"paired_seeds": len(pairs), "discarded_unpaired_runs": len(rows) - 2 * len(pairs)}
    for label, horizon in (("per_1000_steps", "steps"), ("per_second", "elapsed_seconds")):
        results[label] = {}
        for event in OUTCOMES:
            # Resample whole matched trajectories, retaining the elapsed
            # exposure of each lane. Pixel redraw can change that exposure.
            a, b = rate(closed, event, horizon), rate(opened, event, horizon)
            samples = [(rate([closed[i] for i in take], event, horizon),
                        rate([opened[i] for i in take], event, horizon)) for take in selections]
            results[label][event] = {
                "closed": [round(a, 5), *percentile([x for x, _ in samples])],
                "open": [round(b, 5), *percentile([y for _, y in samples])],
                "open_minus_closed": [round(b - a, 5), *percentile([y - x for x, y in samples])],
            }
    results["paired_runs"] = len(pairs)
    results["excluded_unpaired_runs"] = len(rows) - len(pairs) * 2
    results["zero_event_incidence_upper_95"] = round(1 - 0.05 ** (1 / len(pairs)), 5)
    for name, lane in (("closed", closed), ("open", opened)):
        sums = Counter()
        digs = Counter()
        for row in lane:
            sums.update(row["counts"])
            digs.update(row["animation_digs"])
        results[name] = {
            "steps": sum(x["steps"] for x in lane), "seconds": sum(x["elapsed_seconds"] for x in lane),
            "software_ticks": sum(x["ticks"] for x in lane),
            "stocked_steps": sum(x["stocked_steps"] for x in lane),
            "counts": {key: sums[key] for key in (*OUTCOMES, *DRAW_COUNTS, *CLOCKS,
                                                   "fight_enter", "insanity_enter", "birth_enter")},
            "animation_digs": digs,
            "traces": [[row["seed"], row["trace_sha256"]] for row in lane],
        }
    return results


def paired_cohort(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["speed"], row["cadence"]].append(row)
    return {f"{speed}-{cadence}": paired_report(runs)
            for (speed, cadence), runs in sorted(groups.items())}


def replay_theme_times(path, row):
    seed, speed, opened, cadence = row["seed"], row["speed"], row["open"], row["cadence"]
    guest = path / f"{speed}-{int(opened)}-{cadence}-0-{seed[0]}" / "guest"
    raw = (guest / "semantic-spans.bin").read_bytes()
    if len(raw) != (2 * len(WORDS) + 6) * (START + row["steps"]):
        raise ValueError(f"{guest}: clock replay frame count differs")
    ticks = [values[-2] for values in struct.iter_unpack("<" + "H" * len(WORDS) + "IH", raw)]
    origin = ticks[START - 1]
    elapsed = [t - origin for t in ticks[START:]]
    if elapsed != sorted(elapsed) or elapsed[-1] != row["ticks"]:
        raise ValueError(f"{guest}: discontinuous clock replay")
    # Make the old theme first due 60 software ticks after the window begins.
    # Call the original gate at successive recorded after-step time samples,
    # holding the hypothetical nest-transition opportunity true.
    for step, tick in enumerate(elapsed, 1):
        result = theme_probe(7200 + tick, 2, last_tick=60)
        if result["song_requests"]:
            return {"first_admitted_step": step, "elapsed_software_ticks": tick}
    return {"first_admitted_step": None, "elapsed_software_ticks": elapsed[-1]}


def clock_cohort(path):
    result = {}
    for row in read(path / "results.json"):
        key = f"{row['speed']}-{row['cadence']}-{'open' if row['open'] else 'closed'}"
        if key in result:
            raise ValueError("Clock fixture expects one run per cell")
        result[key] = {field: row[field] for field in ("seed", "steps", "ticks", "elapsed_seconds",
                                                       "trace_sha256")}
        result[key]["counts"] = {name: row["counts"].get(name, 0) for name in CLOCKS}
        result[key]["first_hits"] = {name: row["first_hits"][name] for name in CLOCKS
                                     if name in row["first_hits"]}
        result[key]["directed_theme_at_sampled_times"] = replay_theme_times(path, row)
    return result


def animation_summary(path):
    results = read(path)
    for row in results["cases"].values():
        calls = row.pop("calls")
        row["counts"] = dict(Counter(call["name"] for call in calls))
        row["dig_coordinates"] = [call["args"] for call in calls if call["name"] == "DigMyTile"]
        row["set_map_values"] = [call["args"][-1] for call in calls if call["name"] == "SetMap"]
    results["directed_trace_sha256"] = sha(path)
    return results


def incomplete_runs(path):
    results = []
    failures = path / "failures.json"
    if not failures.exists():
        return results
    for row in read(failures):
        seed, speed, opened, cadence, stocked, _ = row["job"]
        guest = path / f"{speed}-{int(opened)}-{cadence}-{int(stocked)}-{seed[0]}" / "guest"
        trace = guest / "semantic-events.log"
        counts = Counter()
        completed = 0
        inside = None
        for line in trace.read_text().splitlines():
            fields = line.split()
            if fields[0] == "S":
                completed = int(fields[1])
            if fields[0] != "R" or int(fields[1]) < START:
                continue
            name = fields[2]
            if name in ("fight_enter", "insanity_enter", "birth_enter"):
                inside = name.removesuffix("_enter")
                counts[name] += 1
            elif name == f"{inside}_return":
                counts[name] += 1
                inside = None
            elif name == "dig" and inside:
                counts[inside + "_dig"] += 1
        report = read(guest / "execution-report.json")
        results.append({"seed": seed, "speed": speed, "open": opened, "cadence": cadence,
                        "completed_measurement_steps": max(0, completed - START), "animation_counts": counts,
                        "status": report["status"], "host_exit_code": report["host_exit_code"],
                        "trace_sha256": sha(trace)})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = {
        "schema": "simant-presentation-measurements-v2",
        "rate_units": "point, 2.5% and 97.5% seed-cluster bootstrap quantiles",
        "cat_conditional_partition": cat_partition(),
        "ordinary": paired_cohort(read(args.work / "sampled/results.json")),
        "stocked": paired_cohort(read(args.work / "sampled-stock/results.json")),
        "incomplete": {name: incomplete_runs(args.work / name) for name in ("sampled", "sampled-stock")},
        "clock_fixture": clock_cohort(args.work / "clocks"),
        "animations": animation_summary(args.work / "animation.json"),
    }
    write_json(args.out, result)


if __name__ == "__main__":
    main()
