# Reproduce the presentation comparison

Run from the DOS reconstruction root with the pinned game files and tools in
the locations documented by the oracle. The experiments write only below
`build/`.

## DOS captures

Use a normal original-executable Full Game save at the calibrated VGA load
dialog row as the base. The input used in the recorded run was the original
lane's `new-game-save` acceptance output, SHA-256
`58656a5476d61b7cf92b268d79209e713c982d1c74824e3f14e7f3d14aa3409d`.
The historical scenario and acceptance tool can generate the same recipe's
base from the pinned original. Startup clocks affect the seed, so a newly
made base can produce different counts. A save specifies the edited fields
but neither live RNG state. Check both captured initial trajectories before
treating a view change as the first divergence.

```powershell
$work = 'build/workers/pres-effects'
$base = 'PATH/TO/ORIGINAL/A.ANT'
python -m oracle.build_observer --out "$work/observer"
$observer = "$work/observer/observer-build.json"
python -m oracle.fixtures $base --out "$work/fixture/A.ANT"
python -m oracle.fixtures $base --kind spider --out "$work/spider-fixture/A.ANT"

foreach ($lane in 'closed', 'open') {
    python -m oracle capture --commands "evidence/semantic/presentation/yard-$lane.json" --event-observer $observer --saved-game "$work/fixture/A.ANT" --out "$work/yard-$lane" --cycles 10000 --host-seconds 300 --max-steps 660
}
foreach ($lane in 'hidden', 'visible') {
    python -m oracle capture --commands "oracle/scenarios/event-palps-$lane.json" --event-observer $observer --saved-game "$work/spider-fixture/A.ANT" --out "$work/spider-$lane" --cycles 10000 --host-seconds 120 --max-steps 84 --full-every 64
}
python -m oracle.measure rng-delta "$work/yard-closed" "$work/yard-open" --inputs controlled_external_inputs
python -m oracle.measure rng-delta "$work/spider-hidden" "$work/spider-visible" --inputs controlled_external_inputs

python -m evidence.semantic.presentation.speech_fixture $base "$work/speech-fixture/A.ANT"
foreach ($lane in 'closed', 'open') {
    python -m oracle capture --commands "evidence/semantic/presentation/speech-$lane.json" --event-observer $observer --saved-game "$work/speech-fixture/A.ANT" --out "$work/speech-$lane" --cycles 10000 --host-seconds 120 --max-steps 58 --full-every 1
}
python -m oracle capture --commands evidence/semantic/presentation/score.json --event-observer $observer --out "$work/score-probe" --cycles 10000 --host-seconds 65 --max-steps 90 --full-every 64
python -m oracle capture --commands evidence/semantic/presentation/score-control.json --event-observer $observer --out "$work/score-control" --cycles 10000 --host-seconds 90 --max-steps 90 --full-every 64
python -m oracle capture --commands oracle/scenarios/event-planes-balloons.json --event-observer $observer --out "$work/balloons" --cycles 10000 --host-seconds 180 --max-steps 250 --full-every 64
python -m evidence.semantic.presentation.measure $work --out "$work/measurements.json"
```

The yard runs extend the existing phase 2 recipe from 90 to 650 steps. Both
load the same prepared save and admit unpause at the successful load return.
The treatment opens Yard after step 60. The observed gate is logical yard or
house mode, and the control stayed on the patch view. The authored fixture
sets rain, walking cat and one airborne ant per colony. The spider pair
uses the phase 2 74-step replay. The visible lane uses the spider view
command and the hidden lane selects the black nest. The fixture enables
palp eligibility and the Silly option.

The speech fixture arms message 0 with a zero deadline and places the
human in node 38. Both lanes retain the armed flag through step 38.
The treatment opens Yard after that step. This run keeps full checkpoints
because the V1 semantic snapshot omits the message fields. The summarizer
reads the serialized fields from bound original DOS memory. The score
recipe opens Window > Status through F3, S and Enter. It dismisses the
modal with the recorded keyboard sequence. The control runs the same
startup without opening Status. Both score runs observe the live word
range mapped to OverallScore by SaveRec. No disk save is required for
this observation.

The measurement window covers complete intervals ending at steps 61–650
for yard and 47–74 for spider. A draw with step tag N occurred after N
completed steps and before the next recorded step. Rain draws divide by 28
to give invocations. Cat meow returns reconstruct the exact next low six
bits from the recorded pre-draw S state. An appearance is an inactive-to-
walking transition between snapshots. An inactive step with a changed
deadline counts a spawn poll. This includes a poll that starts a cat and
excludes chase completion. These are valid under the observed sequence
with one yard pass per sampled step.

In the 590-step window the open lane recorded 5 meow returns on 174 gated
draws (2.87%), compared with 0 draws under the gate in the closed lane.
The 100-step-or-shorter blocks saw 0–2 returns per block. Open saw one
appearance in 15 polls, and closed saw two in 13. Both lanes had zero
or one appearance per block. The observations share one save and form
a serially dependent pair, so this is descriptive variation, with
substantial uncertainty about an ordinary-play rate. The
`cat-control` result instead enumerates all 65,535 nonzero 16-bit
pre-gate S states under both view conditions while holding sit and chase
prerequisites true. This is a finite conditional comparison. It excludes
the LFSR's absorbing zero state and places equal weight on every other
state. It carries no sampling error under those assumptions.

The recorded runs each passed the oracle's independent compact/full
projection controls at the checkpoint ordinals in the results. The
reports retain summary counts and digests only. Other cut points and
the phase 2 queen-focus measurement use the observer and recipes described
in the oracle documentation. [Recorded results](measurements.json) · [Oracle](../../../oracle/README.md)

## Paired ideal-clock and directed probes

```powershell
$work = 'build/workers/pres-effects-2'
New-Item -ItemType Directory -Force $work | Out-Null
python -m evidence.semantic.presentation.ideal_probe --out "$work/ideal-final"
$observer = "$work/ideal-final/observer-build.json"
python -m evidence.semantic.presentation.yard_cohort --out "$work/sampled" --observer $observer --steps 384 --seeds 20 --jobs 24
python -m evidence.semantic.presentation.yard_cohort --out "$work/sampled-stock" --observer $observer --steps 384 --seeds 12 --jobs 10 --stocked --cadences 1 4
python -m evidence.semantic.presentation.yard_cohort --out "$work/clocks" --observer $observer --steps 448 --seeds 1 --jobs 4 --clock-fixture --cadences 1 4
python -m evidence.semantic.presentation.animation_probe --out "$work/animation.json"
python -m evidence.semantic.presentation.summarize_probes $work --out "$work/probe-results.json"
```

The paired runs use a fresh Full Game per seed/view/speed combination.
The observer sets S and R at the first DOS step. The open lane uses a named
Yard-view command at step 48. Immediately before step 65 the observer sets
the speed and turns off optional Events dialogs, except in the clock fixture.
The stocked fixture seeds 32 airborne ants and 50 stored black queens, leaving
the original stock consumption and replenishment rules active. The thin-redraw
lanes keep one of every four naturally admitted outer-loop drawing blocks.
They still execute the original wait and input pumps. The first interval
includes the unmodified redraw following step 64. Lower `--jobs` to fit the host.

The cohort runner verifies the named input dispatches, continuous step trace,
speed and logical yard gate in each completed window. It exits nonzero after
writing both successful outcomes and failures if any trial is incomplete.
The summary excludes the corresponding partners within each speed/cadence
group and separately reports animation events in incomplete prefixes. The
recorded idle and stocked runs had three and ten failures respectively,
including clock stalls in modal paths and guest faults. The 4,000 paired
bootstrap resamples use the seed as the unit and retain each lane's emulated
time exposure. The finite cat partition replays pre-gate S values through the
same feedback and masks with both downstream prerequisites held true.

The clock fixture uses the truthy value 2 for the Silly option so the
simulation's equality-to-one reset leaves the injected speech candidates
armed. It starts with expired ribbons and speech. Several expiry sites can
clear the same ribbon, and it counts human flag transitions separately from
stores of zero to an already clear flag. Theme timing is checked at the DOS
routine entry both around the threshold and against the actual recorded clock
samples. The latter starts 60 software ticks short of the deadline and supplies
a hypothetical attempt at each step. The animation runner
uses the same isolated original-code engine as the conditional oracle. It
models waits and UI/audio callbacks, supplies the specified insanity R offsets
and traces original Life, terrain and dig functions. Save the raw host logs and
trace files in the work directory. [Published probe summary](probe-results.json)

## Active animation replays

Use the retained original Sound Mode 0 Full Game save from
`build/reference/sound-off-identity/new-game-save/original/capture/A.ANT`.
Its SHA-256 is `58656a5476d61b7cf92b268d79209e713c982d1c74824e3f14e7f3d14aa3409d`.

```powershell
$work = 'build/workers/pres-3'
$save = 'build/reference/sound-off-identity/new-game-save/original/capture/A.ANT'
python -m evidence.semantic.presentation.active_animations --build-observer "$work/animation-observer"
python -m evidence.semantic.presentation.active_animations --observer "$work/animation-observer/observer-build.json" --base-save $save --out "$work/animation-replay" --samples 8 --jobs 8
```

The runner stages variant ANT saves, generates the same named-admission
recipes used by `python -m oracle capture`, and calls the capture engine
for each seed. The extra observer writes semantic spans at authenticated
animation entries and returns. It uses no guest-memory writes beyond the
oracle's initial S and R seed control. Combat double-clicks an adjacent red
ant while paused and resumes following the first completed step. The nest
walk starts with a starved worker and a replacement egg. Founding starts
with a queen underground and invokes its normal shortcut. Timed Enter
presses handle modal dismissal. The measure includes all 25 combat or 93
nest/founding steps after the successful load, and the next and fifth
completed-step observations following each animation. The result uses one
seeded run as the sample unit for every confidence interval.
[Published cohort](active-animation-results.json)

## Ordinary-play incidence

The runner uses the same original-DOS capture engine as `python -m oracle capture`.
It adds authenticated instruction markers, selected scalar reads, and full semantic
span reads at animation/control entries and returns to the existing ideal-v1 observer.
It changes no guest state except the oracle's explicit initial S/R seeds; audio
selection changes only the disposable guest CFG. Overlay markers check a relocated
96-byte function prefix as well as the instruction at the observed PC.

```powershell
$work = 'build/workers/incidence'
python -m evidence.semantic.presentation.incidence --build-observer "$work/observer"
$observer = "$work/observer/observer-build.json"
python -m evidence.semantic.presentation.incidence --observer $observer --out "$work/cohort" --samples 3 --jobs 4 --scalar-controls
python -m evidence.semantic.presentation.incidence --observer $observer --out "$work/control-endpoints" --profiles full-play experiment interactive --samples 3 --jobs 6
python -m evidence.semantic.presentation.incidence_summary --cohort "$work/cohort" --control-endpoints "$work/control-endpoints" --observer $observer --out "$work/report.json"
python evidence/semantic/presentation/verify.py --incidence-root .
```

Use fresh output directories. The published captures use `observer-v2`; its compiled
`semantic_observer.inc` is regenerated and compared byte-for-byte before reduction.
The build receipt retains its original broad Python input digest, with that input
archived beside it. Subsequent runner-only changes leave the compiled extension
unchanged. The final per-run receipts retain executable, input, binding, trace,
projection and observation-sidecar hashes.

For a new sample without the optional observation-repeat control, omit
`--scalar-controls` and the second capture command, and reduce without
`--control-endpoints`. The reducer otherwise requires all 18 repeated semantic
streams and raw span files to equal their earlier captures before replacing those
scalar-only observations. Repeats never increase the sample denominator. The raw
verification command checks the published receipt tree; use the reducer to produce
a separate report for a newly collected tree.

The six policies derive from `oracle/scenarios/event-long.json`,
`evidence/semantic/scheduling/full-views.json`, and the Full Game, Experimental and
interactive physical-input scripts in `dos/scenarios/`. Full-yard selects Full Game
and opens Yard at step 48; Quick and yard select Ultra and disable Events through
ordinary menu input. The three physical-input scripts retain their actions through
90/90/190 seconds and replace the long dismissal tail/safety exit with a named
1,000/1,000/2,000-step exit. Full-views ends at 512, yard at 1,536 and Quick at 3,200.
The recorded commands and admissions establish actual delivery; render-entry counts
report logical planes/modes, not a census of unclipped pixels.

Exclude startup and the first completed step. Count trace tags `1 <= N < final`,
with denominator `final-1`. Initial seeds are deterministic samples from Python's
`Random(20261205)`; each S/R pair is shared across all policies and both sound modes.
All 36 captures and 18 observation repeats completed. The separate 512-step pilot
is a marker/projection control and is excluded from estimates.

Each family's event unit is explicit in the result registry. RNG counts bind only
its registered original call sites; a direct RRand call counts one underlying R
draw. Source/call-site assignments retain instruction signatures and containing
function guards. Complete containing-call RNG counts union nested intervals within
a family; they include other work and overlap other families. They are never added
to the direct counts. Rain uses exactly 28 draws and ant speech two per event.

Rule outcomes compare entry/return fields, then returned values after one and five
more steps. Ordinary watched-field retention uses the next outer-pass observations;
animation and active control transactions use the exact completed-step projection.
Endpoint agreement does not prove that no intervening write occurred. Input outcomes
cover the V1 model/control projection specified in `input_endpoint_scope`; omitted
scratch and renderer-only state are outside that claim. The cat's local comparison
retains the meow draw and evaluates only the immediately skipped original sit/chase
predicates. It supplies no original decision to another implementation.

Intervals use 4,000 whole-seed-cluster percentile resamples, pairing all sound/view
policies. Three clusters limit precision, and fixed scripts can give degenerate
intervals. Zero-event entries also give a one-sided 95% bound on any event in a
comparable policy mix. Their Poisson intensity bounds are explicitly conditional on
that stronger model, not an independence claim about steps. Tutorial, Status,
victory/result choices, house transfers and alternate starting maps are unexercised.
Further seeds of these same scripts would refine conditional rates; they would not
remove those coverage limits. This is the stopping boundary of the bounded sample.

## Macintosh and Windows static checks

The documented Mac lift-plan location was absent from the reference project.
Its archived audit plan has 359 MPW boundaries and is independently pinned
in the effect registry along with the resource fork and relevant CODE
resources. The extractor reads the supplied hybrid CD.

```powershell
$win = 'D:/Prog/simantw_recon'
$macProject = 'D:/Games/DOS/dos_recosystem/simantmac_forged'
$env:PYTHONDONTWRITEBYTECODE = '1'
python "$win/tools/mac_ref.py" --extract-disc "$macProject/assets/SimAnt_CD.iso" --mac-root build/mac
python "$win/tools/mac_ref.py" --import-export-plan "$macProject/_work/audit_mac_static_lift_plan.json" --mac-root build/mac
python "$win/tools/mac_ref.py" --rebuild-correspondence --mac-root build/mac
python "$win/tools/mac_ref.py" --export-shapes --mac-root build/mac
python "$win/tools/mac_ref.py" --mac-code 12:0x1F3E --mac-root build/mac
python tools/semantic.py
python evidence/semantic/execution-model/verify.py --oracle
python evidence/semantic/windows/verify.py --win16 $win
python evidence/semantic/presentation/verify.py --mac-root build/mac --win-root $win --coverage-out "$work/coverage.json"
```

Use the CODE export and the instruction offsets from the registry to
revisit a particular comparison. CODE 0 binds the A5 call slots to
CODE 2. The generator there has DOS's feedback mask and the expected
modulus or output mask. The automatic structural matcher found only two
medium-confidence pairs in this extraction. The yard correspondences
recorded here are local instruction comparisons established by combinations
of gates, state updates, RNG targets, caller or hardware operation, and
distinctive coordinates or thresholds. They do not assert a global A5
data layout or a full Mac-to-DOS function map.

Once the static checks are complete, move the extraction under
`build/workers/pres-effects/mac` if keeping it. The DOS repository guard
treats `build/mac` as a temporary extra build root. The verifier accepts
either location through `--mac-root`. A Mac emulator run is not part of
these receipts. [Existing DOS/Windows comparison](../../../docs/dos-windows.md)
