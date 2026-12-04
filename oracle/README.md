# Semantic DOS oracle v1

The [snapshot schema](schema/snapshot-v1.json) describes state that a separate
implementation can emit from its own model. The [command schema](schema/commands-v1.json)
describes the inputs it can replay. Run both implementations independently and compare
their outputs offline. The reference stream supplies no state, RNG choices or timings to
the implementation under test.

## Observe and compare

Run these commands from the repository root. Captures use pinned DOSBox-X on the private
Windows test desktop. Command compilation needs Python's `jsonschema` package. DOS image
bindings use Capstone, as the reconstruction tools do.

```powershell
python -m oracle capture --commands oracle/scenarios/new-game-save.json --out build/workers/oracle-1/original
python -m oracle capture --scenario dos/scenarios/new-game-save.json --build-report build/current/dos/build-report.json --out build/workers/oracle-1/canonical-run
python -m oracle compare build/workers/oracle-1/original/snapshots.jsonl build/workers/oracle-1/canonical-run/snapshots.jsonl --detail 5

python -m oracle decode-save build/workers/oracle-1/original/guest/A.ANT --out build/workers/oracle-1/save.json
python -m oracle decode-memory build/workers/oracle-1/original/guest/exec-post.1.bin --out build/workers/oracle-1/memory.json
python -m oracle compile oracle/scenarios/quick-game.json --out build/workers/oracle-1/quick.scr
```

Obtain the canonical receipt with `python dos/build.py --link`. Pass the same receipt to
`decode-memory` for a canonical DOS dump. The decoder accepts dumps beginning at physical
address zero with the resident image and data in range. The SaveRec decoder accepts the
48,386-byte DOS stream, including saves from canonical implementations that write that
format. Its record layout comes from [DOS acceptance](../dos/acceptance.py) and the
[canonical save table](../src/ui/save_load.c). A save represents the serialized fields at
write time. Loading forces pause, rebuilds Life, and changes other state. The decoder
reads the file without simulating a load. [Execution model](../docs/execution-model.md)

The capture starts with a short binding replay of the selected executable. The observer
then dumps conventional memory immediately before `DoAntSim`'s terminal far return,
after step effects and before the outer-loop redraw. Each file retains its register
receipt. `tick` is the one-based observation ordinal, independent of the game's
`clocks.game_time`, so loads and clock resets do not realign the comparison. A capture
fails if it reaches its hit cap or misses the scheduled script exit. Keep the guest
dumps, input log, `input-timing.json` and `receipt.json` for diagnosis.

The comparator accepts JSON Lines, a JSON array, or a single snapshot. It reports the
first differing observation, with the subsystem, field path and both values. Missing
observations and fields differ from explicit nulls. `--detail` adds differences at the
same tick. `--shared` allows a saved snapshot to be compared with a memory snapshot from
the same boundary and lists skipped live-only fields. `--ignore-presentation` excludes
the saved display preference group.

## State model and coverage

- Ant lists retain simulation slot order through each list's iteration bound. A null
  entry is a tombstone. Live entries carry plane, position, colony, caste, direction or
  egg age or fight frame, mode and mode-dependent scratch. Scratch retains its byte with a confirmed or
  qualified interpretation. Mode and caste codes point to the evidence records.
  [Ant fields](../evidence/semantic/ant-model/fields.json)
- World grids use tile IDs or Life values in `[x][y]` order, surface 128 by 64 and
  nests 64 by 64. Surface alarm, homing and trail grids use
  `[surface_x >> 1][surface_y >> 1]` with dimensions 64 by 32. The registries
  explain tile and Life codes. Yard population grids use `[x][y]`, and the yard seed
  grid uses `[y][x]`. [World fields](../evidence/semantic/world-model/fields.json),
  [yard fields](../evidence/semantic/yard-model/fields.json)
- The schema carries `x-role` and `x-evidence` on projected fields. The
  `presentation` group carries the saved player sprite offset and percentage display settings. Map mode,
  camera-related options, animation phases and sound or dialog switches remain in the
  strict comparison where DOS scheduling can affect gameplay or the effect is open.
  [Presentation effects](../evidence/semantic/execution-model/presentation-effects.json)
- Save-only observations have null Life grids, both live RNG states, the software and
  BIOS clocks and the outer-loop counters. A runtime dump supplies these values. R is
  read from the MSC CRT's state words, and S from the private seed word.
  [RNG evidence](../evidence/canonical/diagnostic-link/rng-domain.json)
- V1 projects the documented gameplay fields. Unresolved scratch, inactive list tails,
  additional timers, queued events, resource handles, and window, audio and VGA
  state remain available in the raw diagnostics where captured. Modal and redraw
  side effects between steps are observable only when they leave state at the next
  boundary. A live SDL snapshot adapter is outside this phase.

## DOS command timing

`at_ms` is the scheduled guest time. Ties follow document and expansion order.
Optional `after_step` specifies how many steps must have completed before the first
DOS transition. The capture checks it using the actual DOSBox-X dispatch log. It
reports a range if timestamps tie. The millisecond adapter needs `at_ms` and observes
dispatch, which can precede game event handling. Other implementations can use step
targets and ignore the optional DOS UI bindings.

The chooser, speed menu, pause button, view shortcuts, yellow-ant actions and save
routes use the pinned US keyboard and VGA scenario geometry. Tile commands require
the current edit viewport in their DOS binding. A dig uses a double-click and can
have another effect on an occupied tile. Tools and allocation need calibrated control
positions or triangle geometry. Allocation weights are quantized by the DOS control.
Load needs an independently staged ANT file and the matching file row. Supply it
explicitly with `--saved-game`. Save targets
a fresh filename. Modal state, viewport motion, pause exceptions and repeatable input
across different clocks remain replay constraints. `dos_key` and `dos_pointer` retain
physical gestures whose gameplay interpretation depends on context.

`new-game-save` and `quick-game` compile to their historical input schedules.
The keyboard binding for Full Game centers the cursor with keypad 5 and activates
the button with Space. The former scenario was exercised on the pinned original
with one snapshot per completed step. [Historical DOS input recipe](../dos/README.md)
Run the offline checks with `python -m unittest discover -s tests -p test_semantic_oracle.py`.
Set `SIMANT_ORACLE_E2E=1` to also run the original raw and semantic replays when the
pinned Windows runners and original resources are installed.
