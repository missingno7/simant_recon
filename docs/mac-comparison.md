# SimAnt rules on DOS, Win16 and Macintosh

This compares the DOS and Win16 executables with the 68K application on the
hybrid SimAnt CD. DOS remains the reconstruction oracle. Macintosh agreement
across a different CPU, compiler and scheduler strengthens the evidence for
a shared rule. It cannot establish why Maxis chose that rule or whether they
regarded a shared edge case as a bug.

The [comparison registry](../evidence/semantic/mac/differences.json) gives
DOS source extents, Win16 MAPSYM entries and disassembly, and Macintosh CODE
resource offsets for every row. The entry names in this document follow
DOS. Mac names are correspondence labels. The 166 records comprise 146
identical rules, 17 algorithm differences and three constant differences.
The [timing comparison](cross-version-timing.md) covers step admission,
song service and birth waits.
Each verdict covers its stated operation on equivalent inputs. The
comparison is static, apart from the separately identified heap snapshot.
No cross-edition session was replayed. Scheduled traces also depend on
inputs, clocks, resource contents and both random streams.

## Where the PC editions differ

The [DOS and Win16 comparison](dos-windows.md) gives the PC rules.
The following checks use Mac instructions to distinguish between them.
For the first two, the [DOS draw order](../evidence/semantic/execution-model/rng.json)
comes from the original instructions. The C expressions alone leave
operand order unspecified.

- **Founding position.** Before the black nest starts in Full Game, Mac `InitYelloAnt`
  saves the first result of each pair, adds it to 32 and subtracts the
  second result. CODE 8:3FE0–4006 does this for S(16) on X and S(8) on Y.
  That agrees with Win16. DOS subtracts the first result from the second.
  All three accept the first tile below 16 and fall back to (64,32)
  after 100 failed trials. Different candidates can change the retry count.
- **Antlion placement.** Mac `AddRandAntLion` sums S(64) then S(65)
  for X and S(32) then S(33) for Y, as in Win16. DOS reverses the
  bounds in each pair. The Mac initialization and both later placement
  sites call the same helper at CODE 12:01CE. See 12:01B8, 032E and
  0660 for the calls and 12:01DA–020C for the sums.
- **Dying spider.** The player laser branch in Mac `MoveSpider` excludes
  pursuit and feeding (CODE 12:0F44–0FA8). Given state 5, `SpiderScan`
  enters the radius loop as in DOS. CODE 12:1B6A–1BC0 reaches S(12)
  through the loop tests at 1CB4 and 1CA8. Win16 returns −1 before any
  draw. Whether ordinary play delivers the
  laser command in this state remains unverified.
- **Bark deadline.** After accepting a bark, Mac `MakeBark` saves a fresh
  TickCount before drawing S(30), then adds the draw and 60 to the saved
  tick (CODE 12:340E–3424, registry `SimDog`). DOS samples before the
  draw too. Win16 samples afterward. A tick crossing between the two
  operations could change the deadline.
- **Black queen dispersal.** The Mac word at `A5-$39AE` starts at one in
  expanded DATA/ZERO. DOS initializes it to zero. Win16 `NewGame` sets
  it to one before calling `RandYard`. Neither DOS nor Mac `NewGame`
  directly assigns it before that call (Mac CODE 6:1EF4–1F7A). Mac saves
  and restores the word at packed offset 2406 (8:0A72 and 184C).
  Its value on every later scenario entry is unproven. At one, all three
  increment the black delay and draw S(8) before testing queen storage,
  even when empty (Mac `SimColonies`, 12:3824–385C).

## Differences to carry into a behavioral comparison

| DOS and Win16 | Macintosh | Effect |
|---|---|---|
| R uses the Microsoft CRT generator. | R calls Toolbox Random. | Even with identical S state, combat, seed selection and rain-drop placement can diverge. |
| Rain start tries R(32) and then R(128). | The first attempt is S(32), followed conditionally by R(128). | Changes when S advances, including attempts that fail before the second draw. |
| Both wet and dry water phases require yard terrain. | DoWater checks rain state and enters wet or dry work without the terrain guard. An admitted Full Game patch transfer can bring active rain into the house. | The house rain phase skips the duration update and the following water phase can take the rain-sound coin. |
| The bird sets deadlines of +30 on exit and +20 when idle, in DOS outer iterations or Win16 callback passes. | Both branches schedule Toolbox TickCount + 180. | The retry condition uses a different clock and delay. Per-flight movement and the colony loss rule are shared. |
| Migration converts vertical pixels with an offset of -66. | Mac uses +190, keeping the divisors and the other axis' combined offset. | Likely window-coordinate adaptation. Compare known patch indices before comparing transfers. |
| Yard feature scatter draws S(125)+1 and S(61)+1. | The four scatter passes draw S(127)+1 and S(63)+1. | The first 2×2 stamp can write across a row or into the black nest. A corner candidate can read past the surface allocation. |
| SaveRec serializes 48,386 bytes and omits the live RNGs. | SAGM writes 49,152 bytes and saves both live RNGs. Eight saved locations are overwritten in the staging buffer on load. | Historical reload can diverge even from matching state and RNGs at save time. |
| Bark kinds 0 and 2 share a sound request. Four indoor doorway events share one sound request. | Mac has four distinct bark sound IDs and two doorway sound IDs. | Movement and hazards agree. The bark deadline sample order differs as described above. |
| Win16 bypasses the lesson-43 help interaction. | Mac and DOS require the lesson marker. | Win16 advances one tutorial interaction without waiting for its DOS/Mac predicate. |

## Step and random streams

- DoAntSim has the same internal phase order. Wrap Cycle only after 4096,
  increment GameTime, feed on mask 63, dispatch scent on mask 31, then run
  yard, water, antlions, spider, odd-cycle pillar/sow, strategy, mode clear,
  surface, black nest, red nest, player, mode tally, player movement,
  feedback, outcome and dirty marking. Mac CODE 9:0DD2–0E84, Win16 6:0000.
- The four scent phases are surface compaction/count/history/alarm,
  black nest compaction/hole refresh/two decays, surface
  count/history/alarm, and the red mirror. Mac CODE 9:0E86, with calls
  at 0EA0–0EDE. FeedAnts and the mode counters match their local rules.
- S is the same word-width LFSR. Shift left and XOR 0x1BF5 if the old
  high bit is set. SRand1 uses unsigned remainder, while the power-of-two
  entries mask the updated state. SeedSRand uses the low tick word XOR
  0x3751. Macintosh obtains ticks from the Toolbox. Mac CODE 2:1746–1832.
- DOS and Win16 R use the Microsoft 32-bit LCG with multiplier 214013,
  increment 2531011, and its 15-bit result before range reduction.
  Their seeder obtains a warm-up count from S(128) and seeds the CRT
  from the clock. Mac CODE 2:1718 uses A861, word magnitude and unsigned
  remainder. The Mac seeder at 2:16DA writes
  `Time ^ ~ror32(TickCount, 15)` to low-memory 0x156, then consumes
  5 + S(128) calls to A861. Startup calls the S and R seeders separately
  at 3:02AC and 3:02B0. The comparison identifies the Toolbox entry
  and seed word. It leaves the host implementation of A861 to the system.

## Ant dispatch and handlers

Mac CODE 9 has the surface table at 119A and the resident nest tables at
337C and 4DB4. The registry includes every slot in all three tables,
the default branches, and separate citations for each ambiguous or shared
handler. DOS modes and names are in [Ant modes](ant-modes.md).

| Mode | Surface Mac entry | Black nest Mac entry | Red nest Mac entry |
|---:|---|---|---|
| 0 | 15DA random | 362C random | 5150 random |
| 1 | 1CD4 toward nest | 3FEA nesting | 5950 nesting |
| 2 | 2320 forage | 46C6 dig out | 5F9A dig out |
| 3 | 21CC return food | 4366 food in | 5C2E food in |
| 4 | 1CD4 toward nest | 44D4 dig in | 5D6C dig in |
| 5 | 1ABE dig out | 46C6 dig out | 5F9A dig out |
| 6 | 26CA recruit | 3698 recruit in nest | 5F9A dig out |
| 7 | 2DBA attack | 46C6 dig out | 5F9A dig out |
| 8 | 11C2 egg | 38F6 egg | 53B0 egg |
| 9 | 1224 queen | 39CC queen | 5470 queen |
| 10 | 2B74 fight | 36FE fight | 51BC fight |
| 11 | 1F94 toward alarm | 46C6 dig out | 5F9A dig out |
| 12 | 154E defend | 46C6 dig out | 5F9A dig out |
| 13 | 12FE rest | 34F2 rest | 5016 rest |
| 14 | 136A reproductive loiter | 362C plus fly-away test | 5150 plus fly-away test |
| 15 | 13C6 reproductive exit | 46C6 dig out | 5F9A dig out |
| 16 | 14AE swarm | 46C6 dig out | 5F9A dig out |
| 17 | skip | 3580 drown | 50A4 drown |
| 18 | skip | 362C default | 5150 default |
| 19 | 62E4 red initiator | 362C default | 5150 default |

The tables match DOS and Win16 routing. All list walks descend and skip
zero packed types. The resident nest dispatch keeps the mode-9 exemption
in the S(256)/S(32) starvation path. In the surface path, Mac has two
expiry counter branches but tests the slot after clearing it. The red
branch is unreachable there, so all three credit black on red starvation.
Compare Mac 9:1056–1064 with the independent black and red nest counters
at 9:3136 and 9:4B3C. Win16 6:0571–0581 has only the black increment.

Invading ants follow the same raid selectors. In black, mode 7 raids in
at 9:33A0, otherwise they head out at 9:347E. In red, mode 7 raids in at
9:4DD8, mode 6 with the player in red uses 9:4EB6, and the fallback heads
out at 9:4FA2. The movement records cover turns at obstructions, free moves
and Life/list updates, food pickup, trail writes, transfers, feeding and
collision dispatch. Red inward digging transfers to the black list at
tile 0x14. The player movement phase shares the packed target-class check,
pickup/drop, plane changes, command completion and house hazard tests.
The host redraw and centering calls retain their platform interfaces.

## Combat, foraging, excavation and reproduction

- GetWinner uses the same sixteen caste levels and sixteen odds bytes
  in all three builds. For a fixed R(10) input, it returns the same
  winner and charges the corresponding loss. The enabled invincibility
  branch skips R. Mac CODE 9:2AD2 and expanded A5-$2CE/-$2BE, Win16
  6:26F4 and data 10:22C6/22D6. The difference is the source of the draw.
- Surface StartFightA writes mode 10 and winner scratch, and raises local
  alarm to at least 40. Foraging scans wrapped half-resolution neighbours
  in order and keeps the first strictly greatest positive scent. It still
  takes the first S(8) when that heading is discarded, and draws a second
  S(8) for an empty neighbourhood. The turn table and edge rules agree.
  Mac 9:2A30 and 11:211E. Food pickup, mode-3 return and scratch 200 are
  visible at 9:24B6–24CC.
- Nest and food trail deposits take the maximum of old and proposed
  values. Home scent drops by one. Trail scent values below eight clear,
  otherwise subtract their half. Alarm addition caps at 200. Alarm
  diffusion snapshots all 64 by 32 cells and adds only in-bounds cardinal
  neighbours, divides their sum by four, then averages with self and
  keeps values above eight. Mac CODE 11:2EAA–32F4.
- The matching excavation bodies check adjacent dirt, open y=0 as a hole,
  draw S(8) for other floor tiles, update accumulated dig position and
  centroid and smooth edges. Mac CODE 11:0668/079A. NPC entry compacts
  at 500 and transfers mode/scratch. Player entry splits at X > 64
  and puts the queen at depth 2, others at 1. Mac 9:292C, 10:0BE8.
- Black eggs age on mask 31 at population at most two and otherwise
  mask 127. Red uses mask 31 only at population one, and selects caste
  using strategy modulo seven and S(8). Queen tail laying shares the
  cycle mask 15, with S(128) bounded by colony health. Reproductive ants
  leave on the shared timed admission, swarm cap 50 and S(16) storage
  roll in Full Game. Mac CODE 9:38F6, 39CC, 53B0, 5470 and 14AE.
- Black caste production compares actual and target percentages across
  four classes and selects the most deficient. Mode production scales
  three targets by total population and divides by 65535 before
  choosing the largest deficit. Strategy preserves the two range-5
  draws even though fuzzed X is overwritten. The three mode lookup tables
  and red hatch caste values also match. Mac CODE 11:18A2–1C2C and
  11:2020–211C, with data bound by the lookup instructions.

## Yard, creatures and world generation

Yard phase order agrees. The human path precedes bird, cat, dog while the
house is occupied, rain and then colony growth. Every 32 yard steps,
colonies cap the home population after mask 1023, traverse x-major with
in-place writes, and retain the red-loss relocation at x=11 with y set
to eight. The offset tables treat 255 as unsigned, contributing east,
south and self twice for interior cells. Reproduction draws two signed
S-based offsets and updates the destination immediately. House eviction
uses x=3 at the narrow boundary and more than 24 occupied house patches.
Mac CODE 12:1F3E, 35C8–3ABC. DOS/Win16 use the same local rules.

| Creature | Checked rule in addition to the phase order | Mac CODE |
|---|---|---|
| Spider | Command dispatch, four-phase crowd defence, prey validation, pursuit, feeding and dying progression agree. The laser scan has a separate entry check in Win16. | 12:0F22 |
| Antlions | Shared regeneration, obstruction search, victim admission, active hold, seven-neighbour kill and retract-to-wait rules. Placement draw order differs in DOS. | 12:030C |
| Pillar/sow | Odd-cycle yard work, two-draw edge spawn, six-slot terrain underlay, stalled-head and crowd-death rules, and tail and head writes agree. | 12:07CE |
| Bird | Flight movement and ceil(n/8) losses agree. Retry timing differs as above. | 12:2D4C |
| Cat | Walking, sit and chase transitions, logical-view meow early return, and 600/200 tick deadlines agree in the ordinary tick range. | 12:2F1E |
| Dog | Follow rules, movement and frame tables, patch clamps and bark admission agree. Mac uses a different sound-ID mapping. | 12:3144, 3394 |
| Human and mower | Indoor routes and their data, outdoor transitions, grass-bit consumption and quarter-population loss on off-patch mowing agree. Doorway sound routing differs. | 12:2014, 262A, 3430, 353A |
| Rain | Shared terrain/debug entry tests and duration 150 + S(150), first draw from a different stream. | 12:1FA6 |

RandYard starts at (11,8) and generates 192 patch seeds with the same
range and transform and a different Mac R source. RandWorld installs the
patch's S seed, initializes the spider, builds terrain, clears nest/exit/Life
maps, then places ants and queen pairs. The house selector uses the same
room programs and fixture placements. MakeMap branches at
`(x << 4) + y > 37`. Mac house and yard builders are at CODE 8:25DC/3112.

The static yard witnesses start at the first patch with cleared Life
and nest maps. The verifier advances past base fill, rock attempts,
lion placement and sow placement. The two-cell witness also advances past
all 20 earlier 2×2 attempts. The in-map cells in each witness lie outside
earlier write footprints, so their dirt tests pass from their base
terrain or zero-initialized nest bytes.

| Patch seed | First Mac stamp in pass | Effect |
|---:|---|---|
| 31 | Two-cell at (127,32) | The right tile 0x25 lands at MapB(0,32). |
| 36 | 2×2 at (56,63) | The two y+1 stores land in surface cells (57,0) and (58,0). |
| 301 | 2×2 at (127,50) | The x+1 pointer is MapB row zero. The stamp writes tiles 0x21 and 0x23 there. |
| 6724 | 2×2 at (127,63) | The third test reads one byte past the 8,192-byte surface allocation. Stores require that byte to pass the dirt test. |

RandWorld clears the nest after the cross-map stamps. The two single-cell
passes stay in bounds even with the wider ranges. The PC coordinate
limits avoid all four edge cases. The corner's third test admits the write
only when the unsigned byte one past MapA is below 0x18. In the retained
PortForge Mac II reference startup snapshot, that address is MapB(0,0)
and contains zero. With this allocation and the first-patch clear, the
corner test would pass and the 0x22 store would hit MapB(0,0). The snapshot
precedes this witness. Allocator contents on physical Macintosh systems
remain unobserved. See Mac CODE 3:0F74–0FC6, 8:3174–3298, 8:3694–3738 and
Win16 5:420B–4276.

## Food, history, tutorial and saves

- Water fills and drains both nests in the same per-cell order once
  admitted. Flooding uses tile 0x4e for formerly open ground and +0x2f
  otherwise. Drain uses S(8) for 0x4e or subtracts 0x2f. Surface drop
  placement draws R(128)/R(64) and wipes four scent channels or
  subtracts 20 from the two home scents. Mac CODE 9:047E, 0580 and 060E.
- Food pickup and drop use the same local yard and house tile arithmetic.
  Nest drops still increment the food tally on a saturated tile, and
  eating uses the same counter threshold and 100-health cap.
  AddFood shares the placement loop, the 200-attempt initial drop and
  every tile conversion. The three loaded sine-quadrant payloads contain
  the same 64 words. Mac CODE 9:06A2/071A, 9:3892/534C, 9:420E/5ADC
  and 8:42F2–44F0.
- History keeps ten word series in a 64-slot ring with count saturation
  at 63. Score uses the same eight weights and scale 51, the 155/37
  denominators and the 4100/8100 thresholds. Its house edge uses x=2
  while colony growth uses x=3. Combat score truncates the signed-word
  product before division in all three builds. Mac CODE 7:41C2/2EEA.
- Tutorial generation starts from a Quick yard, adds 32 ants per colour
  and fills 30 colony entries after changing to Full. The cadence and
  all 56 completion slots align at the predicate level, including
  movement, food, alarm and final nest tests. Mac uses Toolbox window
  identity for the corresponding window lessons. Lesson 49 adds 80
  black ants and clears alarm scent. Win16 skips the wait for lesson 43
  in GiveLesson even though its completion switch has that marker test.
  Mac CODE 8:3D98, 11:0DF6, 11:0F3C and 11:14C4.
- SAGM writes a 270-byte header, terrain and exit maps, ant list planes,
  five scents, hole maps, yard populations, patch seeds and a 3170-byte
  packed state block. The ordinary write sequence totals 49,152 bytes.
  It patches the length at file offset four. State offsets 0–7 hold the
  RNGs and offset 40 holds score. The remaining explicit copies include
  scalar and coordinate state, swarm/corpse/lion buffers, strategy,
  history, creature underlays and flags. The Mac also saves the display
  toggle at state offset 2639, which bypasses Life compositing and
  selects a Toolbox cursor. The 521-byte suffix starts at offset 2649
  and is initially zero. The packer writes no explicit field there.
- Load restores both RNGs. Six array copies at offsets 132–531, the
  spider phase word at 2556 and the display byte at 2639 go from live
  state to the buffer. This leaves their live values in place during
  unpack. Each copy-map row in the registry gives the block offset,
  byte count and live A5 displacement. See Mac CODE 8:0590–0D83
  and 8:136A–1B5D. [DOS format](formats.md).

## Reproduce the static checks

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$win = 'D:/Prog/simantw_recon'
$disc = 'D:/Games/DOS/dos_recosystem/simantmac_forged/assets/SimAnt_CD.iso'
python "$win/tools/mac_ref.py" --extract-disc $disc --mac-root build/mac
python evidence/semantic/mac/verify.py --mac-root build/mac --win-root $win
```

For the heap observation, copy `direct_v3_final.pfsession.machine.pfmacsnapshot`
from the Mac reference project's `_work` directory into `build/mac`, then add
`--yard-heap-snapshot build/mac/direct_v3_final.pfsession.machine.pfmacsnapshot`.
The verifier checks both snapshot hashes, the loaded CODE 3 and 8 bytes and
all 128 surface row pointers before reading the one-past byte.

With no options the verifier checks the DOS source citations and registry
identities. The optional Win16 lane checks card instructions against the
NE image and the bilateral SaveRec descriptors. For citations marked
`admission`, it checks the selected source in `src/recovery.json` independently
of the historical source named on the disassembly card. The Mac lane checks fork
and resource hashes, decoded instruction anchors, CODE 0 call bindings,
switch targets, save sizes, packed-field copy directions, sine payload
and data tables after the CODE 1 ZERO expansion. The yard witnesses run
without an emulator. Move the extraction into an ignored worker directory
if running the repository architecture gate.
