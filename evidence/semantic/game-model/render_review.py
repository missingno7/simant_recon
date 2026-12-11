"""Check the path review and run its original/current-source differential cases."""
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'tools'))
import canonical_behavior as cb


def registry():
    doc=json.loads((ROOT/'evidence/semantic/game-model/fields.json').read_text())['render_review']
    assert set(doc)=={'DoCalcTile','DrawBalloons'}
    for name,row in doc.items():
        assert row['proof_level']=='bounded differential; source/instruction path review'
        assert row['paths'] and row['uncovered_classes']
        for ref in row['sources']:
            lines=(ROOT/ref['path']).read_text().splitlines();a,z=ref['lines']
            assert 0<a<=z<=len(lines)
            assert hashlib.sha256('\n'.join(lines[a-1:z]).encode()).hexdigest()==ref['sha256']
        for item in row['uncovered_classes']:
            assert item['category'] in {'historical_artifact','original_bug','irrelevant','unresolved'}
            if item['category']=='unresolved':assert item['missing_evidence']
    return doc


def run(target,out):
    doc=registry()[target]
    result=cb.run_target(target,cb.domains(0,0xC0DE29,False)[target],out,True)
    assert result['pass'],result['failures']
    branches=result['original_conditional_branches']
    assert len(branches)==doc['conditional_branch_count']
    assert all(r['taken'] and r['fallthrough'] for r in branches),branches
    if target=='DrawBalloons':
        observed=result['stale_queue_boundary']['observations']
        assert [r['acquisition_attempts'] for r in observed]==[2,2]
        assert all(r['stopped_before_second_service'] for r in observed)
    return result


if __name__=='__main__':
    for target in registry():
        result=run(target,ROOT/'build/current/semantic/render-review'/target)
        print('PASS:',target,result['cases'],'paired cases;',len(result['original_conditional_branches']),'conditional jumps, both outcomes; mutation detected')
