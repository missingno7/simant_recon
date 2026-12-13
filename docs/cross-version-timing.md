# Pacing, windows, random draws and sound across editions

**VERIFIED** means DOS exact source or disassembly, Win16 original NE disassembly or admitted
exact code, or Macintosh application disassembly. W addresses are decimal NE
segment and hex offset, M addresses decimal CODE resource and hex offset.
DOS paths are relative to `src/`. Mac function names describe correspondences.
**INFERRED** marks rate calculations, consequences and classifications.
**UNKNOWN** marks limits of the static comparison.

The evidence keys below refer to [W, Windows](../evidence/semantic/windows/differences.json),
[M, three editions](../evidence/semantic/mac/differences.json),
[P, presentation](../evidence/semantic/presentation/effects.json) and
[A, DOS audio](../evidence/semantic/audio/model.json). Their citations bind the
images, instructions and source. The earlier disassembly review used
Win16 checkout `588602f0`. The source comparison below uses `d2bf055d`.
Scope is local play, away from clock wrap unless stated.

The [clock registry](../evidence/semantic/scheduling/clocks.json) adds a
**VERIFIED, static** PC comparison under `cross_edition.records`. Its source
ranges cite DOS `c7c0c211` and Win16 `d2bf055d` by function or data symbol.
Each record links back to a DOS clock group. The [runtime comparisons](scheduling.md)
exercise selected DOS schedules. They provide no Win16 timings.

## Pacing

**VERIFIED** table entries in menu order, **INFERRED** ideal steps/s in parentheses.
Rates assume continuous running, timely service and negligible work. An open
rate means there is no positive step interval enforced by the speed gate.

| Host and unit | Slow | Normal | Fast | Ultra | VERIFIED evidence |
|---|---:|---:|---:|---:|---|
| DOS, 3 × private tick | 21 (2.60) | 7 (6.07) | 0 (open) | −1 (open) | DGROUP 3D57:07CE, `startup/main.c:134–172`, [clock profile](scheduling.md#logical-clock-inputs) |
| Win16, message credits, active / inactive | 6 (9.80 / 0.98) | 2 (29.41 / 2.94) | 0 (open) | −1 (open) | W8:8616, W1:2648–2688, W `timer-callback`, `pause-and-speed` |
| Mac, Toolbox TickCount | 21 (2.86) | 7 (8.57) | 0 (open) | −1 (open) | M2:0014–0052,00D6–00FA, expanded A5−423E selector then A5−423C words, M `step-admission` |

**INFERRED.** Sound-off DOS uses (14318180 / 786432) / ceil(delay / 3),
so seven and three private ticks. Mac uses nominal 60 / delay (the app
also multiplies seconds by 60 at M2:0CB2–0CBC). Win16 figures are **credit
budgets**, 1000 / (interval in ms × positive threshold). Work, timer
delivery, lost credits, input and modal time affect achieved rates. Even
58.82 active callbacks/s would not imply 58.82 Fast steps/s.

**VERIFIED.** Win16 installs root timer 0 after intro, registration and
NewGame. USER dispatches the callback. Activation requests 17 ms and
deactivation 170 ms. The outer message loop handles accelerators, translation
and dispatch (W1:4298–43EF,2F78–2FF4, W `main-loop`, Win16
`evidence/port/sections/ANSWERS.md` §5). `TickCount` for ordinary deadlines
is GetTickCount milliseconds divided by 55, tripled for `MacTickCount`
(W2:18AC, W1:9694). It does not drive step credits.

**VERIFIED.** `MYTIMERFUNC` credits one at entry (W1:25A6). Each pass
increments gameCycles, even on a failed step gate. A step clears the whole
credit balance. At the tail, PeekMessage removes pending WM_TIMERs without
a window filter, incrementing both credits and the callback's cumulative
extra count E. After incrementing pass count N and servicing music, exit on
root loss, E ≥ 3, (E ≥ 2 and N ≥ 3), or the low bit of the left-button
async key test. Otherwise jump to 25B6, past the entry increment
(W1:244B–2455,25B6–25C6,265F–2688,27A4–2806). **INFERRED.** There is
no unconditional three-pass cap. With E below two the callback can keep
polling. Zero and −1 bypass the threshold on *every* pass. Positive
thresholds can lose surplus credit on reset or exit with credit pending.
DOS and Mac each take a fresh deadline per pass with no carried debt
(M `step-admission`).

## What happens between steps

**VERIFIED.** All three allow the full step when running or when walking
with `MeMoveMe != 0 && CurGameTool < 10`. `DoAntSim` advances Cycle and
GameTime, periodic food and scent, yard, water, antlions, spider, odd pillar,
strategy, clear, surface, black, red, player, tally, movement, feedback and
outcome in that order (`simulation/surface_ants.c:179–217`, W6:0000,
M9:0DD2–0E84, M `DoAntSim`, W1:261E–2648, M2:0028–003C).

| VERIFIED host | Ordinary pass order and omissions |
|---|---|
| DOS | In `main`, check locks, service sound, increment outer counter, sample clock, optionally step, then Map (`MakeDMap` and/or `DrawMap`) → Yard (`UpdateYard` or message refresh) → Edit (`UpdateEdit`) even on paused passes. Ultra admits phase mod 4 = 0. Background Map can alternate. Yard samples 72 private ticks but modes 0–2 update regardless. Pump events and edge scrolling at least once inside the admitted block until due, once outside even on skips. Advance phase mod 64. Held tools can also advance it (`startup/main.c:131–172`, [outer pass](scheduling.md#outer-pass)). |
| Win16 | Icon handling once per callback, then the pass loop. A reentry guard covers the step and song service. Only a completed step reaches the local window gate, after song service and optional network send. Skip `UpdateWindows` when iconic or root gone. Inactive admits only `(frame & 7) == 0`. Frame advances even on these skips. The separate client post path uses `& 3` (W1:244F–261A,2670–26D6). Active non-iconic ribbon expiry and Yard message work can still run without a step, then timer drain and service (26D6–2803). |
| Win16 windows | `UpdateWindows` advances its own mod-64 phase per call. Slow/Normal always qualify, Fast on even phases, Ultra every fourth. Open Map → Yard → Edit. Background windows can alternate full work. Yard modes ≥2 short of 72 ticks take data/message work. W1:2224–243E. Edit generation at W3:1465 or invalid-buffer repair at 14E3 reaches 16D4. Paint can just blit (14F0–1588). |
| Mac | In M2:0014, sample ticks, sound housekeeping and service, optional step, same Ultra phase mask as DOS. Test visibility and nonempty region (M2:0A70). Combined map/yard window runs M5:270E then 3F6E, or alternates them in eligible background passes. Visible Edit runs M5:460E then 2054. Front-window work M2:044E and events 039C repeat to deadline. Skipped Ultra passes go straight to phase increment mod 64, without the DOS extra pump (M2:0014–00FA). |

**VERIFIED.** Win16 deactivation additionally stops the song, saves and
zeros music/effects and their playback copies on transition from active,
then restores the flags on activation (W1:301B–3070,2E9B–2EBC). Mac
suspend/resume handling saves, clears and restores the options, switches the
event sleep word between 10 and zero, and changes sound channels
(M2:0BBA–0BFC,0C4A–0C8A, M4:0DC8–0DD6).

**INFERRED.** Focus can change the course of a Windows game. For example,
on a qualifying front graphical Yard update with rain, W1:233E → W3:AEF3
→ B7BE/B7CF advances S 28 times. Skipping the outer call omits those draws
and the edit draws below, with no compensating draws in the skip branch.
The next simulation roll uses the resulting shared state. This is a
possible divergence. An individual focus change might have no visible effect.
**VERIFIED.** When iconic, unpaused and game not over, W1:2458–246C,
24AA–24B6,2540–2565 instead uses S(7) to choose an icon *before* the loop.
Independent redraws, repairs and in-step calls remain possible. W `icon-rng`,
`redraw-cadence`, `edit-buffer`, M `SRand1`.

## Which clock admits the work?

**VERIFIED** on both PCs. In the registry, P counts passes, T is
`TickCount`, M is `MacTickCount` (three times T at 32 bits), and L(n)
denotes `myDelay(n)`. The Macintosh edition uses Toolbox ticks.
Advancing a clock and testing a deadline are separate operations.

* **Pass and step gates** (`samples`, `pacing`, `yard-refresh`, `bird`, `cat`,
  `dog`, `speech`). An inactive bird tests P > BirdDelay **inside** a step.
  It rearms at P + 20 before checking the patch and swarms. Departure sets
  P + 30. The inactive cat tests M > CatDelay, rearms at M + 200 before the
  roll and uses M + 600 on escape. Bark uses a strict M deadline and a
  view gate. Human speech lasts until an eligible unpaused draw past
  M + 300. Pausing can age these deadlines without executing those tests.
* **Local and yard phases** (`step`, `history`, `colonies`, `flights`,
  `brood`, `player`, `ant-fights`). Cycle reaches 4096 before wrapping
  to 0. Both values admit feeding, census and history. YardCycle starts
  at −1 and advances modulo 1024, so the first yard step admits colonies.
  RandWorld resets Cycle independently of RandYard's GameTime reset.
* **Eligible visits** (`human`, `rain`, `spider`, `antlion`). House terrain
  skips the rain countdown. The spider checks feeding multiples of ten
  after decrement, including zero, and finishes on a later visit. An
  antlion's 25 or 50 hold counts decrement only at frame 4 or above.
  An odd remainder can set frame 3 and delay the next decrement.
* **Tutorial and load** (`tutorial`, `load`, `seeding`). Feedback can run
  at a step's end and through FullCount, including during load. TutorCnt
  polls at both 1024 and 0. A reminder needs more than 15 polls and
  M > TimeTemp, even when the lesson stored a dug-tile count there.
  Both ordinary loaders read the bird, cat, bark and speech deadlines
  as stored. DOS pauses before rebuilding Life and recounting, Win16
  afterward. The separate Win16 tutorial basename path generates a
  tutorial and reseeds S before returning through the pause path.
* **Input and redraw** (`edit-input`, `held`, `theme`, `messages`,
  `balloons`). A single click in front Edit can wait six T. DOS can
  substitute a matching double click during this interval. Win16 waits
  using the classification it already received. The theme threshold is
  inclusive. Speech bubble and ribbon expiration tests are strict.

**INFERRED** for uninterrupted [logical-v2](scheduling.md) passes with
no intervening waits, commands or wrap. Normal's +7 M takes three T
(9 M). The first test strictly past +200 M is 23 passes later. Slow
takes 10 passes and Fast takes 67. A skipped Ultra pass can advance P
without advancing T. These are sample counts for that profile.

## Random draws at presentation boundaries

**VERIFIED.** DOS starts with music, effects and Events enabled and
Silly disabled (A `saved`). With those options, driver mode zero reports
immediate completion while the music-enabled fight exit still applies
(`sound/game_interface.c:121–125`, `simulation/yellow_ant.c:392`).

**VERIFIED** comparisons below. S(n) and R(n) denote one draw with bound n.
S is the shared 16-bit feedback stream. R is the Microsoft runtime stream
on the PCs and uses Toolbox Random on Mac (M `SRand1`, `RRand`).
Each effect key cites its DOS sites and guards in P and the
[execution RNG registry](../evidence/semantic/execution-model/rng.json).
“Same” refers to the admitted local draw, with the host gates above.

| DOS effect and timing | Win16 | Macintosh |
|---|---|---|
| `yard-rain` during redraw, 14 × S(400), S(150) before swarm | Same, inlined W3:B7BE/B7CF before B845 | 30 pairs in yard generation M5:3296–32EE. Swarm runs on the separate copy pass. |
| `yard-swarms` redraw, black outlier two S(16), red outlier zero reset, each walk two S(3), saved offsets | Same, including 16/stock caps W3:BB0E–BD46 | Same draws, count-only loops M5:3F9C → 32FC–340C. Background alternation can separate rain and swarm. |
| `ant-speech` candidates during step, selection in Edit **before** spider. Black/red fight, egg, queen, rest use jitter/choice pairs (32,2), (32,2), (32,4), (32,4), (64,2) after eligibility and expiry | Same W3:190C–1911,4CAC–559E,1960 | Same pairs **after** spider M5:464A–4658,547A–579C |
| `spider-palps` live visible spider S(4) for SMode > 1 or MeSMode ≥ 6, then `spider-speech` Silly, running and expired S(64), S(2), separate mode reset S(32) even paused | Same W3:1F41,259D–25B8,20DD–22AA | Same M5:0078–02DE,04EC–051A. Spider text drawn directly. |
| `balloon-composite` at most one visible entry then clear, no selection roll (DOS disassembly 0250:4CA9–4D42,502F–504B) | Same W3:5805–58B0,5B0A–5B22 | Process full queue then clear M5:57F8–5848 |
| `cat-view-branch` walking S(64) zero returns before sit/chase. `cat-clock` inactive spawn uses +600/+200 and S(16) | Same W7:2BF3–2C22,2D2A–2D77 | Same M12:1F3E yard dispatch, cat through 305A (M `SimCat`). Logical view, independent of scheduled painting. |
| `bird-and-dog-audio` after feeding S(2), idle dog S(6) then conditional S(4), shared bark gate renews at now + 60 + S(30) even muted | Same W7:2A13,30CC–314D,32EA–3364. Random term before fresh clock read | Same M12:2E76–2E9A,32B4–3424. Clock first as DOS. Four distinct bark IDs vs three. `bird-clock` +180 ticks vs DOS/Win +30/+20 passes (M `SimBird`, `SimDog`). |
| `human-text-and-audio` outdoor state rolls S(900), S(600), conditional S(200) → S(8), mowing S(100) → S(3), S(200). Indoor speech S(3) or S(2). Running mower request on redraw, no new roll | Same W7:1869–1A69,21D2–2224, W3:B2DF–B2ED | Same M12:20A8–21C8,26C0–26DE, M5:30D6–30F4. Doorway sound IDs split (M `SimKidInside`). |
| `in-step-sound-rng` water S(50) before flood, antlion prey S(8) before empty hook, spider every tenth feed S(2) then optional S(256), burp counter reset then Silly S(2) | Same W5:07CC–080F,5243–52A4, W7:468F–46A3 → W2:A264 returns | Same draws M9:033C–0374, M12:042A–0502,1764–17CE. RainOn alone suffices indoors. Antlion requests a real effect. Rain **start** separately uses S(32) vs PC R(32) (M `SimRain`). |
| Same P key, Experimental wall and scatter-kill commands, S(10000) and S(1000) arguments before audio gate | Same W3:751C–752A,7DC1–7DCF | Same M10:197A–1982,1F50–1F54 |
| `input-and-controls` view selection. No direct sound roll in DOS Map/Yard handlers (execution RNG census) | No such direct roll in W3:A51E,A6CE,C222,C3D4 | **Extra** Yard hit index 4 takes S(4), zero tries the theme instead of the effect. Off the yard plane, Map hit 0 takes S(8), zero adds S(2) for 10006/10007. Both before changing view, even muted (M6:0EB2–0F00,10AC–10B8,1162–11AC). |
| Attack start S(100)+30 writes aggression duration before requesting a fixed song (A `attack`, `simulation/strategy.c:264–265`) | Same W7:050E–0528 | Same M11:1C2E–1C44. This roll sets game state. |
| `yellow-fight-animation` synchronous S(2) sound or tile coin by kind, S(8) direction per retained frame. `yellow-insane-animation` two R(7) at origin before last frame, failed direction S(8), Life writes and redraw | Same W6:7F5E–8014,813D–81DF | Same M10:07FA–08B2,0904–0A66, R via M2:1718 |
| `birth-animation` egg, Life, health, nest and population writes with redraw descendants, no direct draw | Same W1:739E–773F | Same M10:51EE–54E8, waits below |
| `modal-rng` death causes 0,1,2,5–9 S(5)+20007 before song gate. Enabled spider panel takes S(2) text after wait, before song. Result first done S(2)+10003 even muted | Same W1:784E–7A58 (1/2 share 78C9),6855,66A7–66C0 | Same M10:5B0E dispatch to 55B4–57E2, M12:1E4A, M7:2466–2482 |
| `full-game-payoff-view` force Yard and redraw before timed payoff, indirect draws | Same W1:CDB0–CDD5 | Same M5:3634–367E, **extra S(8) per 16-pixel cell** after dismissal or timeout, before final wait (3826–3904, slot 01BA → M2:17A4) |
| `music-service-and-irq` nest transition updates timestamp and cycles theme index on elapsed ≥7200, before playback gate. No RNG | Same W5:1414–147A, software ticks | Same M9:0D94–0DD0, Toolbox ticks. Nominally 120 s vs about 396 s on PCs (INFERRED). |

**VERIFIED** remaining P effects, without a separate presentation roll.
The host-specific input and redraw gates are above.

| DOS effect | Win16 | Macintosh |
|---|---|---|
| Human expiry, ribbons and colony dirty state | Running painter clears expired speech W3:AFB6–AFDB. Ribbon painters share the map deadline W1:92C0,26F9–279F | Speech expiry has a frame exception M5:2E68–2EDE. Strategic redraw checks dirty state M5:31AE–321E. Ribbon posting limits replacement ([logical operations](../evidence/semantic/logical-ops/operations.json), ribbon contract). |
| View, controls, terrain and tutorial predicates | Plane and Yard selection, resource barriers and tutorial observations survive. Lesson 43 skipped W1:A5CA,9F94, W3:00F4, W7:7B4E–7F02 | Camera and front-window checks, lesson 43 marker, resource selection and barriers survive M6:0598–0656,109A–13F4, M11:0DFC–17AC, M3:1992–19C2. Full gesture equivalence UNKNOWN, needs callback-by-callback input traces. |
| Score cache and result choices | Score dialog stores score, result can enter NewGame W1:5CAA,6720 | Same distinction between stored score and result calculation. Scenario chooser or exit M7:2342–235A,24A6–24B2,323A–3252. Subsequent load or generation owns its own RNG. |

## Servicing, silence and waits

**VERIFIED.** Caller coins and argument evaluation above precede playback
admission. The following distinctions determine which waits or redraws
survive. An option being off, an uninitialized interface and an inaudible
device are distinct conditions.

* **DOS** — Mode 0 bypasses setup and PIT changes. Muting options on an
  installed driver leaves IRQ machinery installed. MIDI advances on the
  sound IRQ. Main, event translation, button polling and enabled song
  queries service pending work, including end state 2 → stopped 0.
  Missing initialization or music off returns done. Effects require
  initialization and effects enabled, ignore the extra arguments, and
  always report done. Text warnings use the music gate. Samples can
  rephase the chained game clock (A `driver`, `effects`, `completion`,
  `clock-feedback`, `lifecycle`, `sound/game_interface.c:34–125`,
  `sound/resource_loading.c:217`, `window/events.c:169`,
  `ui/view_dialog_helpers.c:217`).
* **Win16** — Starts check the initialization word and respective playback
  mirror (W2:8594–85AA,98B6–98CC). The effect query returns 1 (A188).
  Song done returns true if uninitialized, songs off, module absent,
  8D0C nonzero or 8D0A zero. Otherwise it tests 8D1C for zero (A1A0–A1E1).
  Installation can set 8D06 even after falling back (793A–7C53).
  Service conditionally peeks messages with songs, module, 8D0A and
  MIDI handle present and 8D0C clear (A216–A262). Calls include the timer,
  Edit generation, Yard drawing and fight/insanity frames (W1:2688,27DD,
  W3:1933,1963,196D,B59F–B943, W6:7F5E,813D). Registered sound and
  wave completion messages go to W2:802C and 8154 (W1:297D–2994,3BB6–3BBF).
  Menu refresh copies the options (W1:4CA3–4CBB). Birth temporarily clears
  the option at 85F6, restoring it before effect 28 (73B0–73BF,74AC–74B6).
  That store alone does not clear the playback mirror.
* **Mac** — Main, event polling, button wrappers, delays and animation
  frames service music (M2:0024,0B86,0ED6–0F00,0F28,0FC0, M10:07FA,099C).
  M4:0DFA issues command 9 when initialized, music enabled and bit 0
  active. Command 7 checks song completion, with true fallback if
  uninitialized or bit 0 clear. The menu's music-off path stops and clears
  that bit (M4:0E34–0E78,0D60–0D80, M6:1D38–1D70). The query itself
  does not test the option. M2:2ACC dispatches via M1:00BE and the relative
  words at 2:2AF0/2AF4 to 2:2E78/2DE8. Service calls driver functions
  3 and 4 for eligible songs. The query accepts suspended or absent song
  state, otherwise tests driver function 4.
* **Mac effects** — M4:0E8E–0FAE arbitrates priorities. A song can disable
  the effects channel. An effect needs effects enabled and a completed
  song. An admitted priority ≥126 can wait three ticks if the prior effect
  was busy. Effect done tests initialization, channel bit 1 and pending
  count > 0 (M4:0E1C, M2:2902). The effects menu toggles a byte
  (M6:1D74–1D98). This prevents new starts without forcing an existing
  effect done. M3:01BC → M4:0CC2–0D24 sets the initialization latch
  without branching on the setup result.

**UNKNOWN.** Physical failure does not identify a unique backend state.
For Win16 and Mac, exact completion latency and the result of a failed
driver installation require tracing the selected driver, its returns and
notifications on the target system. The fallback predicates above are
verified. Achieved steps/s likewise require timed runs.

### Modal boundaries

**VERIFIED.** DOS and Mac wait inside the caller with no regular step
(`startup/main.c:140`, M2:004E and the loops below). Win16 nested message
pumps can dispatch the timer outside a step. The 02F4 guard prevents a
nested step during `DoAntSim`, including its result dialog. The outermost
StopSimulation kills and drains the timer, the last RestartSimulation
reinstalls it. Picture-string, death and birth wrappers use this pair.
A bare dialog pump gives no such guarantee (W1:0000–0050,2670–268D,
6175–61F0,73A9–773F,774E–7EAF, W6:02E4, W `stop-restart`,
`ANSWERS.md` §5). Ordinary pause still has the walking exception.

**VERIFIED** PC wait units (`dialogs`, `intro`, `credits`, `payoff`, `result`,
`combat`, `birth`, `predators`, `yellow-panels`, `completion`). The table's
PC delays L(n) test floor(n/3) T and allow early exit. L(1) has a zero
threshold even inside a loop with a positive deadline. Dialog seconds
are 18 T. DOS uses shared dialog state and Win16 uses stacked slots.
In both scenario choosers empty polls restart the 5400 T timer before
testing abort. The payoff loop has both a 180 T dialog timer and a
600 M deadline. Win16 pops the slot before L(300). In YellowDialog, a
54 T follow-up wait requires no pending event, and on DOS also a pending
BIOS key. The egg and predator frame intervals below are M.

| VERIFIED wait | DOS and Win16 | Macintosh |
|---|---|---|
| Result | Optional loss/win song, then poll even on dismissal iteration. First done permits the one theme draw. DOS sets 100 seconds. Windows tests window/event 0401. Neither waits for the theme to finish (`ui/scenario_dialogs.c:545–594`, W1:660E–6720). | Same first-done latch inside event loop before exit test M7:2306–2342,23D0–2492. |
| Victory | Delay 150, next frame +30 then +8, dismissal or +600 limit, on done request 20003 then 20004, exit delay 300. Silence can advance requests without eliminating animation (`ui/intro_credits.c:72–121`, W1:CDDC–CF24). | Initial delay 300, same frame, timeout and song sequence, then tile sweep and interruptible 300 wait M5:3682–3904, M2:0FB0. |
| Fight / insanity | Fight waits past deadline then rearms +6. Combat six sound coins. Kind 10 flickers 32 times. For deaths 1/2, music on allows 64 front frames but done breaks **before** kind-2 terrain, S(8), Life and redraw. Music off permits 32 front frames. Background limit eight. Insanity +3, 32/8, no completion break (`simulation/yellow_ant.c:362–462`, W6:7E56–8208). | Same M10:0714–08DC,0904–0A66. On all three, music enabled with immediate done can eliminate every death motion frame. |
| Birth | Mode 1 queen-to-worker only requests 20000, waits for done, +300 software ticks or event, then after egg frames waits for done again without timeout. Mode 0 after death skips both. Both modes delay 45 after egg sound and redraw six egg states with +10/event waits. Final effect poll immediate (M `birth-waits`, A `birth`, W1:742A–7700). | Same mode split, +300 Toolbox ticks, no initial event escape or 45 delay, six +10 waits without event break, then second song wait for mode 1. Final effect poll can block M10:527A–54AA. |
| Pictures | Picture text 15 seconds or dismissal, intro 40, spider +8 frames with 8-second timer. Lion effect query immediate then +30 frames to +300/input. Dialog seconds are 18 software ticks each (A `panels`, `ui/scenario_dialogs.c:478–533,619–642`, W1:63EF–648D,D409–D4F8,6794–6855,8112–820D,9C42–9C56). | Picture text passes −1 or 6 to the event wait, negative disables timeout (M7:3A7E–3D9A, M2:0C96–0D90). Intro can exit on song done M3:18AA–1956. Spider +8 to +400/input, effect done allows replay. Lion spins on effect before +30/+300 animation (M12:1D6A–1E4A, M10:5CF6–5DB8). |
| Exchange and eating | Effect waits immediate, other delays remain (`simulation/life_tiles.c:647,1190`, W5:6801–6815,8D6A–8D7F, A `panels`). | Effect polls repeat with delay until done M10:3214–3224,4246–4256. |

## Shared rules and platform differences

**INFERRED** classifications describe preservation across the cited code.
They do not establish original intent.

| Mechanism | Classification | Evidence |
|---|---|---|
| Step order, pause-walk, conditional creature rolls and shared S | Shared | M `DoAntSim`, `SimCat`, `SimDog`, P `bird-and-dog-audio` |
| Pace, clock resolution, catch-up, focus, window regeneration and modal reentry | Platform-specific | M `step-admission`, W `timer-callback`, `redraw-cadence`, `stop-restart` |
| Speech, weather and swarm draws on generation, Life and terrain during animation | Shared coupling, platform-specific ordering, counts and extra icon/tile rolls | P `ant-speech`, `yard-rain`, `yard-swarms`, `yellow-fight-animation`, `full-game-payoff-view`, W `icon-rng` |
| Theme rotation, death selection, completion-sensitive fight and result, birth mode split | Shared | P `modal-rng`, `music-service-and-irq`, M `birth-waits` |
| IRQ chaining, message service, channel arbitration, effect waits, host help | Platform-specific | A `clock-feedback`, M `song-service`, `birth-waits`, W `DoWinHelp` |

### Recheck

`python -B evidence/semantic/scheduling/check_timing.py` checks the PC
registry against local source, scheduling profiles and this page offline.
Add `--win-root PATH` to check the Win16 target selection and source ranges.
These are static consistency checks. They do not execute either game.

Use a scratch extraction containing the CODE and global files and imported
MPW boundaries, as described in the Win16 project's `docs/mac-reference.md`.
The Mac project's plan here is `_work/audit_mac_static_lift_plan.json`.
Copy the ISO and plan into the worker directory. Copy the Win16 inputs
there preserving paths (`tools/mac_ref.py`, `tools/mapsym.py`,
`tools/common.py`, `src/recovery.json`, `assets/SIMANTW.EXE` and
`assets/SIMANTW.SYM`). The presentation check also needs
the program graph produced by the gate or `python tools/semantic.py`.

```powershell
$win = 'D:/Prog/simantw_recon'
$work = 'build/workers/xver-timing'
$mac = "$work/mac"
python -B "$work/tools/mac_ref.py" --extract-disc "$work/SimAnt_CD.iso" --mac-root $mac
python -B "$work/tools/mac_ref.py" --import-export-plan "$work/audit_mac_static_lift_plan.json" --mac-root $mac
python -B evidence/semantic/windows/verify.py --win16 $win
python -B evidence/semantic/mac/verify.py --win-root $win --mac-root $mac
python -B evidence/semantic/presentation/verify.py --win-root $win --mac-root $mac
python tools/validate.py
```
