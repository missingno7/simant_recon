"""Command line entry point for the semantic DOS oracle."""
import argparse
import json
from pathlib import Path

from dos import run

from . import commands, compare, decode
from .verification import INPUTS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    from . import vectors
    vectors.options(subs.add_parser("vectors", help="Run original function vectors"))
    for name in ("decode-save", "decode-memory"):
        sub = subs.add_parser(name)
        sub.add_argument("input", type=Path)
        sub.add_argument("--out", type=Path, required=True)
        if name == "decode-memory":
            sub.add_argument("--build-report", type=Path,
                             help="Canonical DOS receipt. Default is the pinned original.")
    sub = subs.add_parser("compile")
    sub.add_argument("input", type=Path)
    sub.add_argument("--out", type=Path, required=True)
    sub = subs.add_parser("capture")
    source = sub.add_mutually_exclusive_group(required=True)
    source.add_argument("--scenario", type=Path, help="Historical DOS scenario JSON")
    source.add_argument("--commands", type=Path, help="Semantic command JSON")
    sub.add_argument("--build-report", type=Path, help="Canonical DOS receipt. Default is the pinned original.")
    sub.add_argument("--saved-game", type=Path)
    sub.add_argument("--out", type=Path, required=True)
    sub.add_argument("--cycles", type=int)
    sub.add_argument("--host-seconds", type=int)
    sub.add_argument("--max-steps", type=int, default=10000,
                     help="Fail if this capture limit is reached before the scheduled exit")
    sub.add_argument("--unobserved", action="store_true", help="Run the same input without hooks for a save/cost control")
    sub.add_argument("--event-observer", type=Path, help="Build receipt for simant-commands-v2")
    sub.add_argument("--seed", type=lambda word: int(word, 0), nargs=2, metavar=("S", "R"),
                     help="Set S and R at the first DOS step, for ideal-clock statistical samples")
    sub.add_argument("--full-every", type=int, default=256, help="Keep one full V2 memory control every N steps")
    sub.add_argument("--checkpoint-machine-step", type=int,
                     help="Retain existing PIC/PIT/input/VGA components at this full-frame step")
    sub.add_argument("--sound-off", action="store_true", help="Stage shipped Sound Mode: 0 in a V2 capture")
    sub.add_argument("--experimental-restore", type=Path,
                     help="Transfer an original-address checkpoint at its step, with optional machine components; ideal only")
    sub.add_argument("--omit-checkpoint-field", action="append", default=[],
                     help="Leave this non-SaveRec field's physical bytes in the recipient, including aliases")
    sub = subs.add_parser("checkpoint", help="Export an explicitly incomplete live checkpoint candidate")
    sub.add_argument("--portable", action="store_true", help="Project the logical checkpoint v2 draft")
    sub.add_argument("input", type=Path, help="Semantic V2 ideal capture directory")
    sub.add_argument("--step", type=int, required=True)
    sub.add_argument("--out", type=Path, required=True)
    sub = subs.add_parser("compare")
    sub.add_argument("reference", type=Path)
    sub.add_argument("candidate", type=Path)
    sub.add_argument("--detail", type=int, default=1, help="Maximum differences to show at the first differing tick")
    sub.add_argument("--shared", action="store_true", help="Compare available values across save and memory")
    sub.add_argument("--ignore-presentation", action="store_true")
    sub.add_argument("--inputs", choices=INPUTS, action="append", required=True,
                     help="Declare input provenance. Repeat when both independent rules and external inputs are used.")
    args = parser.parse_args()
    try:
        if args.action == "vectors":
            return vectors.run(args)
        if args.action == "checkpoint":
            if args.portable:
                from .portable_state import export
            else:
                from .checkpoint import export
            data = export(args.input, args.step)
            out = run.observation_path(args.out)
            out.parent.mkdir(parents=True, exist_ok=True)
            with out.open("x", encoding="utf-8") as file:
                json.dump(data, file, indent=2)
                file.write("\n")
            summary = ({"status": data["status"], "resumable": data["resumable"]} if args.portable else
                       {"status": data["completeness"]["status"], "fields": len(data["fields"])})
            print(json.dumps({"out": str(out), **summary}))
            return 0
        if args.action == "compare":
            result = compare.compare(compare.sequence(args.reference), compare.sequence(args.candidate),
                                     detail=args.detail, shared=args.shared,
                                     include_presentation=not args.ignore_presentation, inputs=args.inputs)
            print(json.dumps(result, indent=2))
            return result["status"] not in ("EQUAL", "REPLAY_MATCH")
        if args.action == "capture":
            settings = dict(build_report=args.build_report, saved_game=args.saved_game,
                            cycles=args.cycles, host_seconds=args.host_seconds, max_steps=args.max_steps)
            if args.event_observer:
                from .semantic import record

                if args.scenario or args.unobserved:
                    raise ValueError("The event observer requires --commands and a live capture")
                result = record(args.out, semantic=args.commands, observer=args.event_observer,
                                full_every=args.full_every, seeds=args.seed, sound_off=args.sound_off,
                                restore_checkpoint=args.experimental_restore,
                                omit_checkpoint_fields=args.omit_checkpoint_field,
                                checkpoint_machine_step=args.checkpoint_machine_step, **settings)
            else:
                if (args.seed is not None or args.sound_off or args.experimental_restore
                        or args.omit_checkpoint_field or args.checkpoint_machine_step is not None):
                    raise ValueError("--seed, --sound-off and --experimental-restore require a semantic event observer")
                from .capture import record

                result = record(args.out, scenario=args.scenario, semantic=args.commands,
                                observe=not args.unobserved, **settings)
            print(json.dumps({key: value for key, value in result.items() if key != "frames"}, indent=2))
            return 0
        out = run.observation_path(args.out)
        if args.action == "compile":
            data = commands.compile_commands(json.loads(args.input.read_text(encoding="utf-8")))
            text = "\n".join(event.line() for _, event in data) + "\n"
        else:
            raw = args.input.read_bytes()
            data = (decode.decode_save(raw) if args.action == "decode-save"
                    else decode.decode_memory(raw, args.build_report))
            text = json.dumps(data, indent=2) + "\n"
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x", encoding="utf-8", newline="\n") as file:
            file.write(text)
    except (ValueError, KeyError, OSError) as error:
        parser.exit(2, f"{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
