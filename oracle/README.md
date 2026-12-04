# Semantic DOS oracle

The [snapshot schema](schema/snapshot-v1.json) describes state that a separate
implementation can emit from its own model. The [command schema](schema/commands-v1.json)
describes the inputs it can replay. Run both implementations independently and compare
their outputs offline. The reference stream supplies no state, RNG choices or timings to
the implementation under test.

## Verification ladder

| Level | Comparison |
|---|---|
| 1 | Exact algorithm from identical state using the original RNGs |
| 2 | Exact subsystem mutations, operation order and RNG consumption |
| 3 | Exact scenario snapshots under equivalent scheduling and commands |
| 4 | Conditional differential decisions from controlled state and random inputs |
| 5 | Comparison of independently generated distributions when trajectories cannot genuinely match |
| 6 | Gameplay invariants and integration, including save/load projections |

Each comparison reports its level and declared input provenance in
`verification`. Use `--inputs independent_scheduling` when each run executes the
schedule itself and `--inputs controlled_external_inputs` for gestures, fixtures, initial
states or controlled draws supplied by the experiment. Repeat the flag when both apply.
Use `--inputs replayed_original_decisions` whenever the candidate consumes original
decisions, timings or outputs. A matching snapshot replay reports `REPLAY_MATCH`
and `independent_equivalence: false`.
The comparator checks values, so the caller is responsible for the input declaration.
Programmatic snapshot comparisons with no declaration leave the input list empty and
make no equivalence claim. Shared or filtered comparisons are scoped diagnostics.
Level 5 remains a fallback. Its pass is bounded by the sample and declared margins.
See the [scheduling profile and measured adapter scope](../docs/scheduling.md).

## Observe and compare

Run these commands from the repository root. Captures use pinned DOSBox-X on the private
Windows test desktop. Command compilation needs Python's `jsonschema` package. DOS image
bindings use Capstone, as the reconstruction tools do.

```powershell
python -m oracle capture --commands oracle/scenarios/new-game-save.json --out build/workers/oracle-1/original
python -m oracle capture --scenario dos/scenarios/new-game-save.json --build-report build/current/dos/build-report.json --out build/workers/oracle-1/canonical-run
python -m oracle compare build/workers/oracle-1/original/snapshots.jsonl build/workers/oracle-1/canonical-run/snapshots.jsonl --detail 5 --inputs independent_scheduling --inputs controlled_external_inputs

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

## V1 DOS command timing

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

## Event-anchored DOS replays

Use `simant-commands-v2` with the [admission contract](schema/admission-v2.json).
Command arguments and calibrated DOS gestures use the V1 vocabulary. `at_ms`
remains available for startup and modal gestures. The replay ends at a named
event. A `step` counts completed `DoAntSim` calls since launch, including steps
while the player is moving under pause. It continues across loads.

- `step` admits the command as the named step reaches its terminal far return.
- `paused` and `resumed` observe the committed pause flag at the next outer
  event pump. `window_opened` and `window_closed` use the open window list at
  the same boundary. Windows opened and closed entirely inside a modal loop
  can fall between samples.
- `load_completed` observes a successful return through the bound DOS load
  vector. The ordinal and per-event occurrence count are one-based. A load can
  use a save made earlier in the replay or an explicitly staged save.

The V2 observer is built from the pinned DOSBox-X V3 source using Visual
Studio 2022 and the installed runner's link inputs. It keeps V3's CPU clock
and device delivery. The host admits each command at the named event, queues
the physical gesture and writes the actual dispatch step for each transition.
The game can handle an interrupt, buffered key or queued window event later.
Read `admission.json` in order for the source command, boundary and admission
step. Use `dispatch` to diagnose DOS gesture timing. Failed or missing
admissions and incomplete gestures fail the capture.

```powershell
python -m oracle.build_observer --out build/oracle-event-observer
python dos/build.py --link --jobs 8
$observer = 'build/oracle-event-observer/observer-build.json'
$recipe = 'oracle/scenarios/event-save-load.json'
python -m oracle capture --commands $recipe --event-observer $observer --out build/event-original
python -m oracle capture --commands $recipe --event-observer $observer --build-report build/current/dos/build-report.json --out build/event-canonical
python -m oracle compare build/event-original/snapshots.jsonl build/event-canonical/snapshots.jsonl --detail 5 --inputs independent_scheduling --inputs controlled_external_inputs
```

`event-window-admission` demonstrates a command following `window_opened`.
`event-paused-walk` observes movement through the pause exception.
`event-planes-spider` and `event-planes-balloons` change the edit viewport
and exercise different sources of draw-time S consumption. Run
`event-yard-open` and `event-yard-closed` with a common controlled ANT file
prepared from the original save above.

```powershell
python -m oracle.fixtures build/event-original/guest/A.ANT --out build/event-yard-input/A.ANT
python -m oracle capture --commands oracle/scenarios/event-yard-open.json --event-observer $observer --saved-game build/event-yard-input/A.ANT --out build/event-yard-open
python -m oracle capture --commands oracle/scenarios/event-yard-closed.json --event-observer $observer --saved-game build/event-yard-input/A.ANT --out build/event-yard-closed
python -m oracle.measure rng-delta build/event-yard-closed build/event-yard-open --inputs controlled_external_inputs
```

The prepared save deliberately sets rain active, two airborne ants across
the colonies, and a walking cat. The fixture establishes the branches the
renderer can affect. Prepare a separate save with `oracle.fixtures --kind spider`
for `event-palps-visible` and `event-palps-hidden`. The paired views expose
palp jitter and spider speech with the same initial saved state.
Use `event-caste-scout` with the ordinary new-game
commands and `python -m oracle.measure caste-path SNAPSHOTS` to look for the
separate carried-egg path without a prepared save. The scout reports
carrier slot observations, eligible surface targets and observed castes.

`rng.json` carries the live S and R states after each step, cumulative
generator entries, and the pre-draw states at the bound call sites for spider,
palps, ant balloons, rain, swarms and the cat. Calls between steps carry the
number of steps completed so far. The trace qualifies counts by actual
executed call sites. Once view variants diverge, subtracting total RNG calls
would also count downstream simulation changes. The per-site attribution
counts those observed calls directly.

`event-long` runs 3,200 steps. All V2 replays write only coalesced physical
spans for the bound snapshot fields, plus full conventional RAM at step 1
and every `--full-every` steps (256 by default). For each full checkpoint the
capture independently runs the V1 full-memory decoder and requires exact
snapshot equality. The JSON Lines snapshot format and strict comparator are
shared with V1. V2 uses the DOS cycle clock, so a view change or a long Ultra
run can expose differences in clock words or timer-driven gameplay between
the original and the canonical DOS executable.

Set `SIMANT_ORACLE_EVENT_OBSERVER` to the V2 build receipt path to run the
opt-in original/canonical save-and-load test. The offline checks use
synthetic capture and save fixtures.

## Ideal clock and named admissions

Build the combined observer and pass its receipt to the existing V2 capture command.

```powershell
python -m oracle.ideal --out build/scratch/oracle-ideal
python dos/build.py --link --jobs 8
$observer = 'build/scratch/oracle-ideal/observer-build.json'
$recipe = 'oracle/scenarios/event-planes-spider.json'
python -m oracle capture --commands $recipe --event-observer $observer --out build/scratch/ideal-original
python -m oracle capture --commands $recipe --event-observer $observer --build-report build/current/dos/build-report.json --out build/scratch/ideal-canonical
python -m oracle compare build/scratch/ideal-original/snapshots.jsonl build/scratch/ideal-canonical/snapshots.jsonl --inputs independent_scheduling --inputs controlled_external_inputs
```

The V2 observer still admits the command at its named game event. The ideal-v1
service clock subsequently delivers the gesture via the pinned input path.
The observer converts absolute startup milliseconds and relative gesture offsets
to BIOS ticks using the ceiling rule in [the ideal-v1 scripts](../dos/scenarios/ideal-v1/).
The two independently bound clocks charge the same named DOS services. The same
V2 comparison and admission receipts apply to both clocks. Clock and deadline
fields remain in the full comparison.

Run the same pair with `event-planes-balloons.json` and `event-long.json`.
For `event-yard-open.json` pass the same `--saved-game` to both runs. Build the
yard fixture as above. The original and canonical ideal-clock captures agreed at
196 spider steps, 196 balloon steps, 90 yard-open steps and 3,200 long-run steps.
The yard pair reused the reproduced phase 2 save fixture. That fixture still
diverged at step 61 on the cycle-clock observer.

## Conditional decisions

```powershell
python -m oracle.conditional --out build/scratch/conditional.json
python -m oracle.conditional --cases
python -m oracle.conditional --actual build/scratch/adapter-results.json --inputs controlled_external_inputs
```

The first command requires the original, pinned MSC toolchain and Unicorn. It
runs 27 directed inputs on the original code and freshly compiled whole canonical
modules. It checks the strict match of each compiled entry before use. Selected
same-module peers also execute compiled code. Other helpers use the original
in both lanes. Cat clock samples and sound requests are modeled explicitly.
The adapter supplies reduced generator results at the generator entry and
checks the primitive, range, role and order at the actual DOS call sites.
The generator's internal seed words are outside the conditional output.
Fixture defaults are an empty keypress, disabled egg balloons, zeroed temporary
surface census counters and disabled black queen placement mode. Each case
uses only the defaults its decision reads.

The second command prints [decision inputs](schema/conditional-cases-v1.json).
Implement an adapter that receives each `decision`, the supplied partial
snapshot `state` and any call arguments such as `combatants` or `hatch_caste`.
Return the requested state fields, winner or direction as applicable. Supply
random draws by their roles and in the listed order, consuming each once.
The third command accepts an object mapping case IDs to those outputs and
compares it with the [original decision results](../evidence/semantic/verification/conditional-v1.json).
`--decision NAME` selects one decision in any of the three commands.

| Decision | DOS draw roles covered |
| --- | --- |
| `DoAntSimA` | One surface egg slot. S expiration gate, conditional S health check, then S surface egg loss. |
| `GetWinner` | R combat outcome on the ordinary branch. Invincibility skips the draw. |
| `GetForageDir` | S inward heading at a noncorner edge. The interior draws S initial heading, then S fallback turn only when there is no adjacent scent. Corners draw zero. |
| `SimCat` | Inactive and due draws S appearance. Walking draws S walk or turn, then S yard vocalization when eligible, then S sit if the vocalization did not return early. |
| `SimEggB` | Hatching under manual allocation takes two S threshold draws in order and uses their minimum. The tested hatch makes a worker. |
| `SimColonies` | The off-cycle case draws zero. The active sweep covers one eligible black spread check and the S red swarm wait. Actual spread, red reseeding and the black swarm branch have additional draws. |

The [RNG registry](../evidence/semantic/execution-model/rng.json) lists the
other call sites and guards. Only the described branches are represented by
the published conditional cases.

## Statistical comparison

Use `--seed S R` with the ideal observer to set the 16-bit simulation and
32-bit runtime generator states immediately before the first `DoAntSim`.
The observer records when it applies those values. This varies simulation
draws after a common startup world. Use unseeded captures for ordinary DOS
replay evidence. The two Quick Game recipes sample 384 and 1,536 steps.
The directed yard sample uses `event-yard-open.json` and the yard fixture
prepared from the original `new-game-save` output. Its capture receipt pins
the fixture digest and the sample starts measuring after the load.

```powershell
$reference = 'evidence/semantic/verification/statistics-quick.json'
$ref = Get-Content $reference -Raw | ConvertFrom-Json
$captures = @()
for ($i = 0; $i -lt $ref.runs.Count; $i++) {
    $s, $r = $ref.runs[$i].seed
    $dir = "build/scratch/stat-control-$i"
    python -m oracle capture --commands oracle/scenarios/statistics-quick.json --event-observer $observer --build-report build/current/dos/build-report.json --seed $s $r --out $dir
    $captures += $dir
}
python -m oracle.statistics summarize @captures | Set-Content -Encoding ascii build/scratch/stat-control.json
python -m oracle.statistics compare $reference build/scratch/stat-control.json --inputs controlled_external_inputs
```

Use [the statistical sample schema](schema/statistical-sample-v1.json) for a
future adapter. Run the same recipe independently with the same horizon and
measurement start. Report one observation per completed simulation step or
compute the run metrics directly. The comparator accepts the same seed IDs
for paired swaps or disjoint seed IDs for an unpaired test. Each run supplies
one value per statistic. Snapshots within a run are serial observations.

The metrics are end-minus-start population by colony, mode-2 occupancy
weighted by occupied ant slots across frames, sum of positive per-step
changes in nest food stocks, fight casualties by colony, and inactive-to-active
cat and bird transitions. Food collected and eaten in the same interval
can cancel in the stock measure. Appearances entirely between steps are outside
the sample. The directed yard window starts at step 36 and excludes the load
transition. Pass `--start-step 36` when summarizing those captures. The reference samples and
compact measured results are in [the verification evidence directory](../evidence/semantic/verification/).

The test statistic is the 1-Wasserstein distance between empirical marginal
distributions. The comparison enumerates up to 4,096 paired label assignments.
Larger paired or disjoint samples use 1,999 reproducible permutations.
Holm controls the family-wise difference tests at 0.05. Passing requires at
least eight runs per lane, all distances within the stated practical margins,
and no Holm-detected difference. The margins are two ants for population
growth, 0.10 for occupancy, two food units for net gain, one ant for each
fight-loss count and half an appearance for each animal. This is a bounded
sample criterion. A metric with no observed events has no demonstrated
sensitivity to its particular event rate. The negative control adds eight
units of black nest food from the second measured snapshot onward and
recomputes the metrics from the altered stream.

## Gameplay invariants

```powershell
python -m oracle.invariants build/scratch/ideal-original/snapshots.jsonl --inputs controlled_external_inputs
python -m oracle.invariants --capture-roundtrip build/scratch/original-new-game-save --out build/scratch/load-check
python -m oracle.invariants build/scratch/load-check/loaded.json --roundtrip-from build/scratch/load-check/saved.json --inputs controlled_external_inputs
```

For the live load check, obtain `build/scratch/original-new-game-save` with
`python -m oracle capture --scenario dos/scenarios/new-game-save.json --out build/scratch/original-new-game-save`.
The checker records the original's successful `LoadGame` return before a
simulation step. The round-trip assertions cover persisted ant slots, terrain,
scent, patch seeds, game type and game time, plus the required pause after load.
An independent implementation can provide the two equivalent snapshot
projections. Runtime fields such as Life and RNG have their own load behavior.

Each check reports the source anchor, its applicability, count and first
violation. The DOS step-boundary snapshots can retain a cached caste census
after eggs appear or ants die. Live-list agreement, the sum of cached
caste populations, the queen tally relationship and nonnegative food are
reported as hypotheses with separate counts. Egg locations accept the
`[-1, -1]` sentinel established by `RandWorld`.

Live checkpoint candidates are separate from save files and semantic snapshots.
See [the checkpoint contract and limits](../docs/formats.md#live-checkpoint-candidate-v1-revision-2-separate-from-saverec).
`python -m oracle checkpoint CAPTURE --step N --out build/.../state.json` exports
a retained ideal-clock full frame, including bound unsaved globals and scheduling
locals, the conventional allocator arena/master slots/private state, and private
yard animation IDs. Its schema deliberately records incomplete/nonresumable status.
`capture --checkpoint-machine-step N` additionally retains the existing emulator's
PIC/PIT/input/VGA components at that full-frame boundary. Optional
`capture --experimental-restore` performs an original-only state intervention:
guest writes with a phase guard, or guest/clock/admission/component transfer when
those device bytes are present. Device bytes require the identical observer binary.
Its receipt must not be presented as complete VM or portable restoration.

Run the offline controls with
`python -m unittest discover -s tests -p test_semantic_verification.py`.
Set `SIMANT_ORACLE_IDEAL_OBSERVER` to opt into the paired DOS test.
Set `SIMANT_ORACLE_ROUNDTRIP_CAPTURE` to opt into the original load check.
