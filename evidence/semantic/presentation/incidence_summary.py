"""Reduce authenticated ordinary-play traces; no game decisions are supplied to DOS."""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import random
import struct
import tempfile
from unittest.mock import patch

from oracle import capture, decode
from oracle.spans import SpanPlan
from evidence.semantic.presentation.incidence import GROUPS, HERE, ROOT, read


def check_observer_source(observer):
    # Recreate just this read-only extension over the current base observer.
    # Runner-only edits do not require pretending the older build receipt's
    # broad Python-file input digest is a digest of today's file.
    from evidence.semantic.presentation import incidence
    def base(out):
        (out / incidence.ideal.OBSERVER.name).write_bytes(incidence.ideal.OBSERVER.read_bytes())
        return {}
    with tempfile.TemporaryDirectory(dir=ROOT / "build/workers/incidence") as temp:
        directory = Path(temp)
        with patch.object(incidence.ideal, "extension", base):
            incidence.extension(directory)
        if (directory / incidence.ideal.OBSERVER.name).read_bytes() != (observer.parent / incidence.ideal.OBSERVER.name).read_bytes():
            raise ValueError("Compiled observer extension differs from current generated source")


def advance(s):
    return ((s >> 1) ^ (0x1bf5 if s & 1 else 0)) & 65535


def merged_length(intervals):
    end = -1
    total = 0
    for lo, hi in sorted(intervals):
        total += max(0, hi - max(lo, end))
        end = max(end, hi)
    return total


def run_summary(directory):
    directory = directory.resolve()
    receipt = read(directory / "receipt.json")
    bound = read(directory / "incidence-binding.json")
    raw = read(directory / "rng.json")
    rows = raw["attributed_draws"]
    fields = bound["fields"]
    bindings = bound["sites"]
    data = (directory / "guest/incidence-events.bin").read_bytes()
    width = 12 + sum(n for _, n in fields.values())
    if len(data) != len(rows) * width:
        raise ValueError(f"Sidecar/traced marker count differs: {directory}")
    end = receipt["steps"]
    totals = {"S": raw["steps"][-1]["simulation_draws"] - raw["steps"][0]["simulation_draws"],
              "R": raw["steps"][-1]["runtime_draws"] - raw["steps"][0]["runtime_draws"]}
    effects = {r["id"]: {"events": 0, "direct_rng": {"S": 0, "R": 0}, "changed_calls": 0,
                         "entries": 0, "details": Counter()} for r in read(HERE / "effects.json")["effects"]}
    scopes = defaultdict(list)
    stack = defaultdict(list)
    active_family = Counter()
    function_counts = Counter()
    source_counts = Counter()
    event_counts = Counter()
    exposure = defaultdict(Counter)
    render_exposure = Counter()
    last_counter = (0, 0)
    animations = []
    anim_serial = 0
    input_endpoints = []
    outer_samples = {}
    mutations = []
    for index, row in enumerate(rows):
        pos = index * width
        step, scount, rcount = struct.unpack_from("<III", data, pos)
        if step != row["step"] or (scount < last_counter[0] or rcount < last_counter[1]):
            raise ValueError("Event counter or step ordering differs")
        last_counter = scount, rcount
        values = {}
        pos += 12
        for name, (_, size) in fields.items():
            values[name] = int.from_bytes(data[pos:pos + size], "little")
            pos += size
        eligible = 1 <= step < end
        meta = bindings[row["site"]]
        family = meta["family"]
        target = effects[family]
        if row["site"].startswith("anim."):
            anim_serial += 1
        if row["site"].startswith("rng."):
            if eligible:
                target["direct_rng"][meta["stream"]] += 1
                source_counts[f"{meta['caller']}:{meta['source_line']}:{meta['callee']}"] += 1
                svalue = advance(row["simulation_lfsr_before"])
                if meta["caller"] == "DrawSpider" and meta["callee"] == "SRand2":
                    target["details"]["enabled_speech_choices"] += int(svalue & 1 == 0)
                if meta["caller"] == "DrawCurBalloons" and meta["callee"] in ("SRand2", "SRand4"):
                    mask = 1 if meta["callee"] == "SRand2" else 3
                    target["details"]["enabled_speech_choices"] += int(svalue & mask == 0)
                if meta["caller"] == "SimBird" and meta["source_line"] == 831:
                    target["details"]["bird_sound_choices"] += int(svalue & 1 == 0)
                if meta["caller"] == "SimKidOutside" and meta["source_line"] in (307, 311, 344):
                    limit = {307: 900, 311: 600, 344: 200}[meta["source_line"]]
                    target["details"]["outdoor_state_roll_successes"] += int(svalue % limit == 0)
                if meta["caller"] == "SimCat" and meta["callee"] == "SRand64":
                    s = advance(row["simulation_lfsr_before"])
                    if s & 63 == 0:
                        target["details"]["meow_early_returns"] += 1
                        # One local conditional comparison: retain the consumed
                        # meow draw, omit only its early return. This is not a
                        # replay or equivalence claim for a different game.
                        sit = (advance(s) & 15 == 0 and values["CatCycle"] > 100
                               and values["DogDir"] == 2 and values["BoyHere"] == 0)
                        chase = values["CatCycle"] > 50 and ((values["CatX"] - values["DogX"])**2 + (values["CatY"] - values["DogY"])**2 <= 0x960)
                        if sit or chase:
                            target["details"]["post_meow_same_stream_transition_suppressed"] += 1
                        target["details"]["post_meow_sit_suppressed"] += int(sit)
                        target["details"]["post_meow_chase_suppressed"] += int(not sit and chase)
            continue
        if row["site"].startswith("loop."):
            if eligible:
                event_counts[row["site"]] += 1
                if row["site"] == "loop.outer":
                    outer_samples.setdefault(step, values)
                if row["site"] == "loop.redraw":
                    for field in ("MapPlane", "MapMode", "YardMode", "GameSpeed", "CurGameType", "OptionStates"):
                        exposure[field][str(values[field])] += 1
            continue
        function = meta["function"]
        if meta["phase"] == "enter":
            if eligible:
                target["entries"] += 1
                function_counts[function] += 1
                if function in ("Draw_SimYard", "edit_render_viewport", "map_render_immediate"):
                    render_exposure[f"{function}:plane{values['MapPlane']}:map{values['MapMode']}:yard{values['YardMode']}"] += 1
                if family == "outcome-commands" and function in ("NewGame", "MenuQuit") and stack["EndGameDialog"]:
                    target["details"]["session_commands_inside_result"] += 1
            frame = dict(step=step, S=scount, R=rcount, values=values,
                         top=active_family[family] == 0, eligible=eligible,
                         animation_serial=anim_serial)
            stack[function].append(frame)
            active_family[family] += 1
        else:
            if not stack[function]:
                raise ValueError(f"Unmatched {function} return at step {step}: {directory}")
            frame = stack[function].pop()
            active_family[family] -= 1
            if frame["eligible"] and eligible:
                if frame["top"]:
                    scopes[family].append(((frame["S"], scount), (frame["R"], rcount)))
                    changed = [name for name in GROUPS.get(family, "").split()
                               if values[name] != frame["values"][name]]
                    if changed:
                        target["changed_calls"] += 1
                        target["details"].update("changed." + name for name in changed)
                        mutations.append((family, step, {name: values[name] for name in changed}))
                before = frame["values"]
                if function == "SimCat":
                    target["details"]["appearances"] += int(before["CatOn"] == 0 and values["CatOn"] == 1)
                    target["details"]["deadline_changes"] += int(before["CatDelay"] != values["CatDelay"])
                if function == "SimBird":
                    target["details"]["flights"] += int(before["BirdOn"] == 0 and values["BirdOn"] != 0)
                    target["details"]["inactive_polls"] += int(before["BirdOn"] == 0 and before["BirdDelay"] != values["BirdDelay"])
                if function == "DrawMower":
                    target["details"]["running_mower_draws"] += int(before["BoyHere"] in (3, 4) and before["GamePaused"] == 0)
                if row["site"].startswith("anim."):
                    event = dict(family=family, function=function, entry_step=frame["step"], return_step=step,
                                 entry_serial=frame["animation_serial"], return_serial=anim_serial)
                    if family == "input-and-controls":
                        if frame["top"]:
                            input_endpoints.append(event)
                    else:
                        animations.append(event)
    if any(n for n in active_family.values()):
        # A step-boundary exit can interrupt a UI handler which itself stepped.
        # This is right censoring of its return metric, never an assumed no-op.
        censored = {name: len(frames) for name, frames in stack.items() if frames}
    else:
        censored = {}
    for family, target in effects.items():
        target["retention"] = {"observed_1": 0, "observed_5": 0, "retained_1": 0,
                               "retained_5": 0, "retained_same_field_at_1_and_5": 0}
    for family, step, changed in mutations:
        retained = []
        target = effects[family]["retention"]
        for ahead in (1, 5):
            state = outer_samples.get(step + ahead)
            if state is not None:
                target[f"observed_{ahead}"] += 1
                kept = {name for name, value in changed.items() if state[name] == value}
                target[f"retained_{ahead}"] += bool(kept)
                retained.append(kept)
            else:
                retained.append(set())
        target["retained_same_field_at_1_and_5"] += bool(retained[0] & retained[1])
    for family, target in effects.items():
        target["containing_call_rng"] = {key: merged_length([s[i] for s in scopes[family]]) for i, key in enumerate(("S", "R"))}
        direct = sum(target["direct_rng"].values())
        if family == "yard-rain":
            if direct % 28:
                raise ValueError("Incomplete rain draw")
            target["events"] = direct // 28
        elif family == "spider-speech":
            target["events"] = sum(n for key, n in source_counts.items() if key.startswith("DrawSpider:") and key.endswith((":SRand64", ":SRand32")))
        elif family == "ant-speech":
            if direct % 2:
                raise ValueError("Incomplete ant speech draw pair")
            target["events"] = direct // 2
        elif family == "cat-view-branch":
            target["events"] = source_counts["SimCat:892:SRand64"]
            target["details"]["walking_movement_and_sit_draws"] = direct - target["events"]
        elif family in ("spider-palps", "bird-and-dog-audio", "human-text-and-audio", "in-step-sound-rng", "modal-rng"):
            target["events"] = direct
        elif family == "cat-clock":
            target["events"] = source_counts["SimCat:929:SRand16"]
        elif family == "bird-clock":
            target["events"] = target["details"]["inactive_polls"]
        elif family == "redraw-clock":
            target["events"] = event_counts["loop.redraw"]
        elif family == "outcome-commands":
            target["events"] = target["details"]["session_commands_inside_result"]
        elif family in ("yellow-fight-animation", "yellow-insane-animation", "birth-animation", "full-game-payoff-view", "balloon-composite", "score-dialog"):
            target["events"] = target["entries"]
        else:
            target["events"] = target["changed_calls"]
        target["details"] = dict(target["details"])
    # Read full snapshots only when an animation needs its first/fifth follow-up.
    if animations or input_endpoints:
        memory = (directory / "binding/dump-binding.bin").read_bytes()
        image = decode.bind_image()
        plan = SpanPlan.from_binding(image.binding, image.load_base(memory))
        needed = {a["return_step"] + ahead for a in animations for ahead in (1, 5)}
        snaps = {}
        with (directory / "snapshots.jsonl").open(encoding="utf-8") as source:
            for line in source:
                snap = json.loads(line)
                if snap["tick"] in needed:
                    snaps[snap["tick"]] = snap
        dumps = {int(p.name.split(".")[1]): p for p in (directory / "guest").glob("animation.*.bin")}
        if input_endpoints:
            target = effects["input-and-controls"]
            target["watched_scalar_changed_calls"] = target["changed_calls"]
            target["changed_calls"] = 0
            endpoint_details = Counter()

            def core(state):
                result = {key: state[key] for key in ("ants", "world", "colonies", "player", "creatures", "history", "score", "options")}
                result["game"] = {key: value for key, value in state["game"].items()
                                  if key not in ("edit_mode", "map_mode", "viewed_plane", "yard_mode")}
                result["yard"] = {key: value for key, value in state["yard"].items()
                                  if key not in ("viewed_patch", "colony_update", "swarm")}
                return result

            def changed_paths(left, right, path=""):
                if left == right:
                    return []
                if isinstance(left, dict) and isinstance(right, dict) and left.keys() == right.keys():
                    return [change for key in left for change in changed_paths(left[key], right[key], path + "/" + key)]
                if isinstance(left, list) and isinstance(right, list) and len(left) == len(right):
                    return [change for index, (a, b) in enumerate(zip(left, right, strict=True))
                            for change in changed_paths(a, b, path + "/" + str(index))]
                return [path]

            def at_path(state, path):
                value = state
                for part in path.split("/")[1:]:
                    try:
                        value = value[int(part)] if isinstance(value, list) else value[part]
                    except (KeyError, IndexError, TypeError):
                        return object()
                return value

            followups = {}
            target["endpoint_retention"] = {"observed_1": 0, "observed_5": 0, "retained_1": 0, "retained_5": 0, "retained_same_field_at_1_and_5": 0}
            for event in input_endpoints:
                before = core(plan.decode(dumps[event["entry_serial"]].read_bytes(), event["entry_step"]))
                after = core(plan.decode(dumps[event["return_serial"]].read_bytes(), event["return_step"]))
                changed = changed_paths(before, after)
                target["changed_calls"] += bool(changed)
                # The registry counts returned changes by semantic field, with
                # full per-cell values reproducible from the ignored snapshots.
                endpoint_details.update(set("/".join(path.split("/")[:4]) for path in changed))
                if not changed:
                    continue
                retained = []
                for ahead in (1, 5):
                    tick = event["return_step"] + ahead
                    kept = set()
                    if tick <= end:
                        if tick not in followups:
                            with (directory / "guest/semantic-spans.bin").open("rb") as stream:
                                stream.seek((tick - 1) * plan.width)
                                followups[tick] = core(plan.decode(stream.read(plan.width), tick))
                        target["endpoint_retention"][f"observed_{ahead}"] += 1
                        kept = {path for path in changed if at_path(followups[tick], path) == at_path(after, path)}
                        target["endpoint_retention"][f"retained_{ahead}"] += bool(kept)
                    retained.append(kept)
                target["endpoint_retention"]["retained_same_field_at_1_and_5"] += bool(retained[0] & retained[1])
            target["events"] = target["changed_calls"]
            target["details"]["full_endpoint_pairs"] = len(input_endpoints)
            target["details"].update({"core" + key: value for key, value in endpoint_details.items()})
        for event in animations:
            before = plan.decode(dumps[event["entry_serial"]].read_bytes(), event["entry_step"])
            after = plan.decode(dumps[event["return_serial"]].read_bytes(), event["return_step"])
            changes = {}
            for layer in ("life", "terrain"):
                changes[layer] = [[p, x, y, old, new]
                                  for p in before["world"][layer]
                                  for x, (left, right) in enumerate(zip(before["world"][layer][p], after["world"][layer][p], strict=True))
                                  for y, (old, new) in enumerate(zip(left, right, strict=True)) if old != new]
            event["changes"] = changes
            event["retained"] = {str(ahead): {layer: sum(snaps[event["return_step"] + ahead]["world"][layer][p][x][y] == new
                                                          for p, x, y, _, new in cells)
                                                 for layer, cells in changes.items()}
                                  if event["return_step"] + ahead in snaps else None for ahead in (1, 5)}
            target = effects[event["family"]]
            target["changed_calls"] += int(any(changes.values()))
            for layer in ("life", "terrain"):
                target["details"]["animation_return_changed_" + layer] = target["details"].get("animation_return_changed_" + layer, 0) + int(bool(changes[layer]))
                kept = all(event["retained"][str(ahead)] is not None and event["retained"][str(ahead)][layer] > 0 for ahead in (1, 5))
                target["details"]["animation_retained_1_and_5_" + layer] = target["details"].get("animation_retained_1_and_5_" + layer, 0) + int(kept)
    return {"directory": str(directory.relative_to(ROOT)), "steps": end - 1,
            "first_step": 1, "last_step": end, "rng": totals,
            "seed": receipt["initial_draw_states"], "sound_off": receipt["sound_off"],
            "profile": directory.name.rsplit("-", 2)[0], "effects": effects,
            "function_entries": dict(function_counts), "rng_site_counts": dict(source_counts),
            "redraw_exposure": {k: dict(v) for k, v in exposure.items()},
            "render_exposure": dict(render_exposure),
            "loop_counts": dict(event_counts), "censored_returns": censored,
            "animations": animations,
            "input_endpoint_pairs": len(input_endpoints),
            "sha256": {name: capture.sha(directory / name) for name in ("receipt.json", "incidence-binding.json", "guest/incidence-events.bin", "guest/semantic-events.log", "guest/semantic-spans.bin")},
            "projection_checks": len(receipt["full_projection_controls"])}


def interval_summary(runs):
    keys = [e["id"] for e in read(HERE / "effects.json")["effects"]]
    seeds = sorted({tuple(r["seed"]) for r in runs})
    clusters = [[r for r in runs if tuple(r["seed"]) == seed] for seed in seeds]
    generator = random.Random(20261205)
    # The seed is the independent unit. Views and sound variants remain paired.
    samples = [generator.choices(clusters, k=len(clusters)) for _ in range(4000)]
    def metric(rows, key):
        rows = list(rows)
        n = sum(r["steps"] for r in rows)
        hits = sum(r["effects"][key]["events"] for r in rows)
        draws = {s: sum(r["effects"][key]["direct_rng"][s] for r in rows) for s in ("S", "R")}
        all_draws = {s: sum(r["rng"][s] for r in rows) for s in ("S", "R")}
        return ([1000 * hits / n] + [draws[s] / all_draws[s] if all_draws[s] else 0 for s in ("S", "R")]
                + [sum(draws.values()) / sum(all_draws.values()) if sum(all_draws.values()) else 0]
                + [1000 * sum(r["effects"][key]["changed_calls"] for r in rows) / n])
    output = {}
    for key in keys:
        distributions = [[], [], [], [], []]
        for sample in samples:
            values = metric((r for cluster in sample for r in cluster), key)
            for d, v in zip(distributions, values, strict=True):
                d.append(v)
        cis = []
        for distribution in distributions:
            distribution.sort()
            cis.append([round(distribution[100], 6), round(distribution[3899], 6)])
        n = sum(r["steps"] for r in runs)
        hits = sum(r["effects"][key]["events"] for r in runs)
        output[key] = {"events": hits, "steps": n,
                       "per_1000_steps": round(1000 * hits / n, 6), "seed_cluster_bootstrap_95": cis[0],
                       "direct_rng": {s: sum(r["effects"][key]["direct_rng"][s] for r in runs) for s in ("S", "R")},
                       "draw_fraction": dict(zip(("S", "R"), metric(runs, key)[1:3], strict=True)),
                       "draw_fraction_bootstrap_95": dict(zip(("S", "R"), cis[1:3], strict=True)),
                       "fraction_of_all_draws": metric(runs, key)[3],
                       "fraction_of_all_draws_bootstrap_95": cis[3],
                       "changed_calls": sum(r["effects"][key]["changed_calls"] for r in runs),
                       "changed_calls_per_1000_steps": metric(runs, key)[4],
                       "changed_call_rate_bootstrap_95": cis[4],
                       "complete_watched_call_rng": {s: sum(r["effects"][key]["containing_call_rng"][s] for r in runs) for s in ("S", "R")},
                       "runs_with_event": sum(r["effects"][key]["events"] > 0 for r in runs),
                       "seed_clusters_with_event": sum(any(r["effects"][key]["events"] for r in cluster) for cluster in clusters)}
        if not hits:
            output[key]["zero_event_bounds"] = {
                "independent_seed_clusters": len(seeds),
                "any_event_in_this_policy_mix_one_sided_95_upper": 1 - .05 ** (1 / len(seeds)),
                "homogeneous_poisson_only_per_1000_steps_one_sided_95_upper": -1000 * math.log(.05) / n,
            }
    return output


def outcome_rates(runs):
    definitions = {
        "cat_meow_early_return": ("cat-view-branch", "meow_early_returns"),
        "cat_immediate_transition_suppressed": ("cat-view-branch", "post_meow_same_stream_transition_suppressed"),
        "cat_appearance": ("cat-clock", "appearances"),
        "bird_flight": ("bird-clock", "flights"),
        "running_mower_sound_request": ("human-text-and-audio", "running_mower_draws"),
    }
    seeds = sorted({tuple(r["seed"]) for r in runs})
    generator = random.Random(20261205)
    picks = [generator.choices(seeds, k=len(seeds)) for _ in range(4000)]
    result = {}
    for name, (family, detail) in definitions.items():
        clusters = {seed: (sum(r["effects"][family]["details"].get(detail, 0) for r in runs if tuple(r["seed"]) == seed),
                           sum(r["steps"] for r in runs if tuple(r["seed"]) == seed)) for seed in seeds}
        count = sum(c for c, _ in clusters.values())
        steps = sum(n for _, n in clusters.values())
        samples = sorted(1000 * sum(clusters[s][0] for s in sample) / sum(clusters[s][1] for s in sample) for sample in picks)
        result[name] = {"family": family, "detail": detail, "count": count, "steps": steps,
                        "per_1000_steps": 1000 * count / steps,
                        "seed_cluster_bootstrap_95": [samples[100], samples[3899]]}
        if not count:
            result[name]["zero_event_bounds"] = {
                "independent_seed_clusters": len(seeds),
                "any_event_in_this_policy_mix_one_sided_95_upper": 1 - .05 ** (1 / len(seeds)),
                "homogeneous_poisson_only_per_1000_steps_one_sided_95_upper": -1000 * math.log(.05) / steps,
            }
    return result


def compact_run(run):
    """Keep counts, endpoint outcomes and hashes; full projections stay ignored."""
    return {key: run[key] for key in ("directory", "profile", "seed", "sound_off", "steps", "rng", "sha256", "projection_checks", "censored_returns")} | {
        "events": {key: row["events"] for key, row in run["effects"].items()},
        "direct_rng": {key: [row["direct_rng"]["S"], row["direct_rng"]["R"]] for key, row in run["effects"].items() if any(row["direct_rng"].values())},
        "containing_call_rng": {key: [row["containing_call_rng"]["S"], row["containing_call_rng"]["R"]] for key, row in run["effects"].items() if any(row["containing_call_rng"].values())},
        "changed_calls": {key: row["changed_calls"] for key, row in run["effects"].items() if row["changed_calls"]},
        "details": {key: row["details"] for key, row in run["effects"].items() if row["details"]},
        "retention": {key: row["retention"] for key, row in run["effects"].items() if row["retention"]["observed_1"] or row["retention"]["observed_5"]},
        "input_endpoint_retention": run["effects"]["input-and-controls"].get("endpoint_retention"),
        "render_exposure": run["render_exposure"], "animations": run["animations"],
        "input_endpoint_pairs": run["input_endpoint_pairs"],
    }


EVENT_UNITS = {
    "spider-palps": "eligible jitter draw",
    "spider-speech": "deadline roll (expiry or mode reset)",
    "ant-speech": "channel deadline-and-enable draw pair",
    "balloon-composite": "compositor entry (including empty queue)",
    "yard-rain": "14-drop redraw (28 S draws)",
    "yard-swarms": "top-level DrawSwarm return with changed saved centers/offsets",
    "yard-human-message": "DrawSimKid return clearing an armed speech flag",
    "ribbons-and-colony-redraw": "top-level watched render return changing a ribbon pointer or colony flag",
    "view-commands": "top-level watched view/bounds/scroll return changing saved view state",
    "tutorial-observations": "watched lesson return changing lesson/marker/health (tutorial not selected)",
    "terrain-resource-setup": "top-level watched setup return changing terrain selector/barrier (startup excluded)",
    "cat-view-branch": "view-gated meow roll; direct S also includes registered movement/sit rolls",
    "cat-clock": "inactive spawn roll (cooldown completions separately counted)",
    "bird-and-dog-audio": "registered audio RNG draw; accepted bark deadlines separately counted",
    "bird-clock": "inactive bird deadline recheck (including no-stock polls)",
    "human-text-and-audio": "registered text/state RNG draw; running mower redraw requests separately counted",
    "in-step-sound-rng": "registered in-step/tool audio RNG draw",
    "yellow-fight-animation": "AnimYellowFight entry",
    "yellow-insane-animation": "AnimYellowInsane entry",
    "birth-animation": "YellowBirth entry",
    "modal-rng": "registered modal selection RNG draw",
    "full-game-payoff-view": "DrawSimPayoff entry",
    "music-service-and-irq": "TryAntTheme return changing theme deadline/index; IRQ completion is not an event count",
    "input-and-controls": "top-level watched handler return changing model/control state; full projected endpoints in the three active policies",
    "redraw-clock": "natural outer-loop redraw-block admission",
    "score-dialog": "ScoreDialog entry",
    "outcome-commands": "NewGame/MenuQuit entry nested inside EndGameDialog",
}


def registry(runs, failures, observer, repeat_checks=()):
    check_observer_source(observer)
    def group(rows):
        full = interval_summary(rows)
        return {"runs": len(rows), "steps": sum(r["steps"] for r in rows),
                "rng": {s: sum(r["rng"][s] for r in rows) for s in ("S", "R")},
                "rates": {k: {field: value for field, value in row.items() if field in ("events", "per_1000_steps", "seed_cluster_bootstrap_95", "direct_rng")}
                          for k, row in full.items()}}
    receipt = read(observer)
    return {
        "schema": "simant-ordinary-presentation-incidence-v1",
        "oracle_sha256": "aa0596c6766322a8229ee3c36e57048c92adc82d50fbe2ef37afb8b85fcf4f11",
        "clock": "ideal-v1", "observer_executable_sha256": receipt["sha256"],
        "observer_generated_source_sha256": capture.sha(observer.parent / "semantic_observer.inc"),
        "observer_extension_regenerated_equal": True,
        "measurement_sources": {str(path.relative_to(ROOT)).replace("\\", "/"): capture.sha(path) for path in (
            HERE / "incidence.py", HERE / "incidence_summary.py", HERE.parent / "execution-model/rng.json",
            ROOT / "evidence/semantic/declarations/inventory.json")},
        "initialization": "Fresh games; S/R seeded at first DoAntSim entry. No ANT fixture, redraw thinning, state/clock write or replayed decision. Generation precedes the seed intervention.",
        "window": "After completed step 1 through the requested final step; trace tags 1 <= N < final, denominator final-1. Startup and first step are excluded.",
        "rng_scope": "Direct_rng counts exactly the effects.json registered RNG call sites, once per executed call. RRand sites count the underlying R draw once. Containing_call_rng unions complete watched call intervals within a family; it includes unrelated containing-routine work and overlaps other families. It is not added to direct_rng.",
        "intervals": "4000 percentile resamples of whole S/R seed clusters, retaining all policy and sound variants. Conditional on these scripts and fixed-clock starting worlds. Three clusters give coarse, sometimes degenerate intervals, not a population survey of players or maps. Zero-event Poisson intensity bounds require a homogeneous Poisson assumption; the seed-cluster any-event bound does not assume independent steps.",
        "retention": "Changed watched field equals its returned value at the first outer-pass observation after 1 and 5 more completed steps; same-field endpoint agreement, not proof of no intervening write. Missing final follow-ups are censored. Animation grids instead use exact entry/return and completed-step projections.",
        "cat_conditional_outcomes": "For a recorded zero meow roll, evaluate the immediately skipped sit/chase predicates from that marker's state and the next S value, retaining the already consumed meow draw. This local conditional comparison isolates the early return; it does not predict a different trajectory or claim independent equivalence.",
        "input_endpoint_scope": "Active Full Game play, Experimental and interactive control calls additionally dump the full V1 semantic projection at entry/return. Outcomes compare ants, world, colonies, player, creatures, history, score, options, game except edit/map/plane/yard modes, and yard except viewed patch/colony dirty flag/swarm presentation state. First/fifth-step retention compares the same changed semantic fields or cells. The other three policies exercise view/speed/options commands only; their input-handler scalar observations are retained. Fields omitted by V1 remain outside this claim.",
        "control_endpoint_repeat_checks": list(repeat_checks),
        "unexercised": ["Tutorial mode/lesson progression", "house-patch transfer and alternate terrain", "successful victory/result-dialog session choices", "Status/score invocation", "freely sampled human policies", "alternative starting maps", "sound hardware modes other than 0 and 6"],
        "event_units": EVENT_UNITS,
        "runs": [compact_run(r) for r in runs], "failures": failures,
        "rates": interval_summary(runs),
        "rule_outcome_rates": outcome_rates(runs),
        "profiles": {p: group([r for r in runs if r["profile"] == p]) for p in sorted({r["profile"] for r in runs})},
        "sound": {str(mode): group([r for r in runs if r["sound_off"] == (mode == 0)]) for mode in (0, 6)},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cohort", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--observer", type=Path, required=True)
    parser.add_argument("--control-endpoints", type=Path, help="Use full handler endpoint repeats after checking unchanged projection bytes")
    args = parser.parse_args()
    cohort = read(args.cohort / "cohort.json")
    repeat_checks = []
    if args.control_endpoints:
        def identity(job):
            return job["profile"], tuple(job["seed"]), job["sound"]
        replacements = {identity(job): job for job in read(args.control_endpoints / "cohort.json")}
        updated = []
        for job in cohort:
            replacement = replacements.get(identity(job))
            if replacement is not None:
                original_dir, repeated_dir = Path(job["directory"]), Path(replacement["directory"])
                if job["status"] or replacement["status"]:
                    raise ValueError("An endpoint audit requires two completed captures")
                first, second = read(original_dir / "receipt.json"), read(repeated_dir / "receipt.json")
                binary = "guest/semantic-spans.bin"
                digest = capture.sha(original_dir / binary)
                if first["snapshots_sha256"] != second["snapshots_sha256"] or digest != capture.sha(repeated_dir / binary):
                    raise ValueError(f"Observation-only repeat changed state: {original_dir}")
                repeat_checks.append({"original_directory": job["directory"], "repeat_directory": replacement["directory"],
                                      "steps": first["steps"], "span_sha256": digest,
                                      "snapshots_sha256": first["snapshots_sha256"]})
                updated.append(replacement)
            else:
                updated.append(job)
        cohort = updated
    runs, failures = [], []
    for job in cohort:
        if job["status"]:
            failures.append(job)
            continue
        directory = Path(job["directory"])
        summary = run_summary(directory)
        capture.write_json(directory / "summary.json", summary)
        runs.append(summary)
    doc = registry(runs, failures, args.observer, repeat_checks)
    capture.write_json(args.out, doc)
    print(f"Summarized {len(runs)} complete runs, {sum(r['steps'] for r in runs)} step intervals; {len(failures)} failures")


if __name__ == "__main__":
    main()
