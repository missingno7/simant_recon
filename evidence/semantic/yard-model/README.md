Yard model evidence records DOS behaviour, including unusual behaviour that must
remain visible to a later reimplementation. Names introduced by this work are
descriptive. No new Windows name or biological identification is claimed.

`fields.json` contains 475 records: 256 globals/static tables, 201 constant or
enumeration values, and 18 array/struct/packed fields. Each global/table has its
consumer shape, units/ranges/sentinels, initialization/lifetime, canonical C
access inventory and SaveRec membership. Physical byte declarations and logical
consumer views are separate. The red yard population view includes the 160-byte
tail at `3D57:0184`; the six option words span five declarations. History graph
pointer reads and generic save/load accesses are listed explicitly.

`state-machines.json` records 19 ordered mechanisms, 99 transitions and all 56
tutorial issue/completion cases. It includes external spider command writers,
queen-death outcomes, yard growth/reproduction/migration, animal animation,
hazards, history and scoring. Source C excerpts preserve exact predicates where
a prose summary would hide evaluation order or side effects.

Run the evidence checks without writing tracked output:

```powershell
python evidence/semantic/yard-model/verify.py --original --negative-controls
```

The original check needs the pinned game copy in `assets/` and the existing
Capstone installation used by `tools/context.py`. It checks 16 original
instruction anchors and 134 zero-load views. The default check verifies source
citations, owned-definition coverage, direct access inventories, the complete
307-record SaveRec traversal and the recorded overlapping save ranges. Negative
controls reject an omitted owned field, an invented citation and a mutated save
record. This is an anchor/inventory checker, not a general C alias or reachability
proof and not a substitute for `tools/validate.py`.

Prepared canonical improvements and their proof logs are under the ignored
`build/workers/yard-model/` directory, which the supervisor must collect separately:

- `include/yard_ids.h`: 103 proposed numeric macros, with evidence comments.
- `drafts/`: the five owned simulation TUs and seven owned storage providers.
- `drafts.json`, `publication-plan.json`: source keys and pinned proposal inputs.
- `renames.json`: proposed `AdviceFeedbackEnabled`, descriptive, verify-only passed.
- `RESULT.md`: proof commands, integration notes and remaining uncertainties.

The drafts embed the exact proposed header as a macro prelude because a new
include cannot enter the pinned compiler include policy during a draft-only task.
`verify.py --drafts` checks literal-expanded token identity. The five individual
promotion checks preserve 76 exact functions; the combined canonical-plan check
also verifies every unchanged TU and the storage contracts. Nothing was published.

Citations describe the current pre-publication canonical spelling. Publishing
the proposed comments/macros or rename changes source locations/spellings; rebase
the citations/access inventory during integration and rerun this checker and the
canonical gate. Remaining uncertainties are explicit in `fields.json`; their
presence is not a claim that the observed DOS behaviour is unknown.
