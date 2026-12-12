# SimAnt reconstruction

A matching reconstruction of the 1991 DOS game lives in `src/`; `src/program.json` is
its single inventory for both the DOS build and the SDL3 port.

The original `SIMANT.EXE` is the only oracle. The active mission is **semantic closure**
([campaign](docs/semantic-closure.md)): make this source a readable, fully understood
executable specification of the game, for a later modern reimplementation, while
keeping every historical byte-exact match. The current counts (exact functions,
behaviour-reviewed functions, opaque names, data and layout debt) are generated on the
[status page](docs/status.md) and in [progress](docs/progress.md); this README does not
repeat them. `dos/build.py` links a working DOS build from this source
whose recorded replays matched the original
([receipt](evidence/canonical/validation/canonical-dos-acceptance.json)); it is a test
vehicle, not an oracle. The SDL3 port lowers the same source mechanically
([port method](docs/port-repair.md)); it is kept in maintenance as a reference,
diagnostic environment and behavioural test vehicle. Its enhanced Windows mode
(`--windows`) is frozen. Working rules are in [AGENTS.md](AGENTS.md).

## Start here: reimplementation

Read these references in order:

1. [Execution model](docs/execution-model.md)
2. [Ant modes](docs/ant-modes.md)
3. [Presentation effects](docs/presentation-effects.md)
4. [DOS and Windows comparison](docs/dos-windows.md)
5. [File formats](docs/formats.md)
6. [Behavioural oracle and contracts](oracle/README.md)
7. Generate the current semantic export with [`python tools/export.py`](tools/export.py).
   It writes ignored JSON topics to `build/current/semantic/export/`; unresolved fields
   are listed in `index.json` instead of being inferred.
8. Review [semantic closure](docs/semantic-closure.md) for remaining unknowns and work.

### Build and pin the reimplementation handoff

Run these commands from the reconstruction root. The build uses the original assets,
the pinned compiler, Unicorn and an [original V1 capture](oracle/README.md#original-function-vectors).
It takes frame 1 from `build/workers/oracle-1/original` by default. Pass
`--capture DIR` to select another capture with its receipt, dump and registers.

```powershell
python tools/handoff.py build
python tools/handoff.py verify build/current/handoff
python tools/handoff.py pin
```

For the first build, add `--scenarios build/current/handoff/scenarios-v2` to import
the existing trusted [logical-v2 suite](docs/scheduling.md). Another suite directory
also works. The import checks the original executable, profile, recipes, lane results
and output digests against the receipts. Those receipts lack generator source hashes,
so the manifest identifies the source baseline as observed at import. Subsequent
builds compare source, input and output hashes. If the suite goes stale, the build
prints the private-desktop refresh command and stops. It never launches DOSBox.
Use fresh work and output directories for the suite and import its new results.

`build/current/handoff/manifest.json` links the export index (including the catalogues),
vector manifest, scenario results and their bundled schemas. The export includes
coverage from the packaged vectors. Vectors and scenarios contain recorded original
state. Keep the **entire package out of git** in both repositories.

The consumer can copy `tools/handoff.py` and run `verify PATH` offline with Python
3.10+ and `jsonschema>=4.18`. It checks every file, each component's own records,
and the export, every vector document and every snapshot against their schemas.
Each component prints a verdict. A nonzero exit rejects the package.

After verification, keep the JSON printed by `pin [PATH]` as `recon.lock.json` in
the consumer repository. Its fields are `git_revision` (full reconstruction commit),
`format_version` (integer, currently 1) and `manifest_sha256` (lowercase hex digest
of the exact bytes of `manifest.json`). Compare all three with the trusted lock
in the consumer gate. Check `tree_clean` in the manifest before publishing a pin.

## Build and validation

Local prerequisites: Python 3.10+, Capstone 5.x, the hash-pinned period tools
listed in `layout/toolchain.json`, MinGW GCC, and SDL3 under
`build/deps/sdl3-sdk/SDL3-3.4.16/x86_64-w64-mingw32`. Original game resources
remain ignored in `assets/`; identities are in `layout/oracle.lock.json`.
[Behavioral validation](docs/behavioral-proof.md) explains the pinned Unicorn wheel.

```powershell
python tools/validate.py
python tools/canonical_behavior.py --count 16
python dos/build.py --jobs 8 --link
python portable/build.py
build/current/portable/simant-canonical.exe
```

The DOS command links `build/current/dos/link/SOURCE.EXE` from canonical source alone:
no original executable bytes. Its data layout is ours, not the original's (73 storage
units and 30 unattributed bytes are open debt), so it is not a match of the image.
`dos/acceptance.py` replays a scenario on the original and on this build and compares
simulation state, saves and sound port traffic.
Both build paths use zero original executable fallback. [Portable validation commands](portable/README.md) cover
resources, RNG, simulation, VGA and Save/Load with their supported scopes.
Bounded DOS checks now save all 307 records in both executables and load the same
original save back into paused Full Game. [Evidence and limits](docs/dos-closure.md)
separate these observations from complete state equivalence and closure.

Default runners rotate replaced outputs into ignored `to_delete/` and recreate
one deterministic `build/current/` target. Explicit experiment outputs must be
fresh, under `build/workers/<worker>/<task>/` or `build/scratch/`.
Reusable dependencies live in `build/deps/`. `to_delete/` is a manual review
safety net and is excluded from Git, production discovery and validation.

## Reconstruction workflow

```powershell
python tools/context.py FUNCTION
# Draft a whole module in build/workers/NAME/TASK/.
python tools/search.py FUNCTION build/workers/NAME/TASK/module.c
python tools/promote.py build/workers/NAME/TASK/module.c --module UNIT:SEG --claim FUNCTION --verify-only
python tools/promote.py build/workers/NAME/TASK/module.c --module UNIT:SEG --claim FUNCTION
python tools/validate.py
python tools/repository.py --write-status
```

`promote.py` is the sole canonical writer. Exact acceptance checks complete
extents, symbolic fixups, relocations, private data and accepted peers. Strict
semantic claims also require full static receipts and differential mutation
controls. Similarity and bounded passing tests cannot replace those gates.

Durable technical references: [compiler rules](docs/codegen-rules.md),
[TU evidence](docs/tu-evidence.md), [toolchain](docs/toolchain-fingerprint.md),
[EXE format](docs/exe-format.md), and [naming policy](docs/cross-version.md).
