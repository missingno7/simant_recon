"""Whole-module controls for edit-view /Zi record grouping (existing ZI-1/ZI-2).

Run: python evidence/codegen/edit_view_record_controls.py --out PATH.json
The positive must pass the original-byte binder for all accepted claims. Each
negative changes source grouping, preserves both target instruction streams and
must fail the original relocation-order check for the specified function.
No expected bytes come from a candidate. Byte equality between controls is an
additional diagnostic, never the acceptance oracle. No historical spelling is
claimed: the surviving source grouping is inferred and not unique.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import modctx
import records

TARGETS = ('DrawEditGraphs', 'DrawCurBalloons')
SOURCE = ROOT / 'src/ui/edit_view.c'


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('control source changed: ' + old)
    return text.replace(old, new, 1)


def variants(text):
    edges = replace_once(text, 'r.bottom = r.top; r.top = top;',
                         'r.bottom = r.top;\n            r.top = top;')
    guards = replace_once(text,
        'if (EggBalloonCnt == 0)\n        if (LastEggPnt.x >= 0)\n            if (LastEggPnt.y >= 0) {',
        'if (EggBalloonCnt == 0 && LastEggPnt.x >= 0 && LastEggPnt.y >= 0) {')
    guards = replace_once(guards,
        'if (GamePaused == 0)\n            if (EggBalloonTicks < TickCount()) {',
        'if (GamePaused == 0 && EggBalloonTicks < TickCount()) {')
    return [('positive', text, None), ('separate_rectangle_lines', edges, TARGETS[0]),
            ('combined_egg_guards', guards, TARGETS[1])]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT / 'build/workers/historical/record-controls.json')
    args = parser.parse_args()
    report = {'scope': 'original function bytes, symbolic fixups and within-group relocation order; no complete TU or image claim',
              'rules': ['ZI-1', 'ZI-2', 'documented nested-if declaration/line-entry observation'],
              'variants': []}
    expected_code = {}
    for label, text, rejected in variants(SOURCE.read_text()):
        ctx = modctx.resolve(module='root:0250')
        ctx.text = text
        analysis = records.Analysis(ctx)
        accepted = {claim['name'] for claim in ctx.claims}
        failures = [name for name in sorted(accepted) if not analysis.results[name].exact]
        row = {'name': label, 'source_sha256_lf': hashlib.sha256(text.encode()).hexdigest(),
               'profile': ctx.profile, 'flags': ctx.flags, 'failed_accepted_claims': failures,
               'targets': {}}
        for name in TARGETS:
            result = analysis.results[name]
            if label == 'positive':
                expected_code[name] = result.candidate
            same = result.candidate == expected_code[name]
            assert same, (label, name, 'instruction stream changed')
            row['targets'][name] = {'exact': result.exact, 'reloc_order': result.reloc_order,
                                   'reasons': result.reasons, 'candidate_bytes_unchanged': same,
                                   'original_sha256': hashlib.sha256(result.original).hexdigest(),
                                   'bound_candidate_sha256': hashlib.sha256(result.candidate).hexdigest()}
        if rejected is None:
            assert not failures, failures
        else:
            result = analysis.results[rejected]
            assert not result.exact and result.reloc_order == 'WITHIN_GROUP_MISMATCH', (label, result.summary())
            assert all('relocation order' in reason for reason in result.reasons), result.reasons
        row['violations'] = [c.text() for c in analysis.constraints
                             if analysis.checkable(c) and analysis.violated(c, [r.frame for r in analysis.recs if r.frame is not None])]
        report['variants'].append(row)
        print(label + ': ' + ('PASS' if not failures else ', '.join(failures)), flush=True)
    report['passed'] = True
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
