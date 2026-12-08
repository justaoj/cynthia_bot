"""Compare the versioned adapter without mutating frozen benchmark code."""
import hashlib
import json
from pathlib import Path
import sys
from scripts import evaluate
from cynthia.data.collect import atomic
from cynthia.engine.corrected import CorrectedFloor

ROOT=Path(__file__).resolve().parents[1]
base_factory=evaluate.make_policy


def make_policy(spec,seed):
    if spec.startswith('corrected:'):
        _,budget,worlds,mode,choice=spec.split(':')
        return CorrectedFloor(int(budget),int(worlds),mode=='adaptive',choice,seed)
    return base_factory(spec,seed)


evaluate.make_policy=make_policy


def main():
    extra=['scripts/evaluate_corrected.py','cynthia/engine/corrected.py']
    hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in extra}
    output=ROOT/sys.argv[sys.argv.index('--output')+1];lock=output.with_suffix('.extra.settings.json')
    if lock.exists() and json.loads(lock.read_text())!=hashes:raise RuntimeError('Corrected evaluation sources changed')
    atomic(lock,hashes);evaluate.make_policy=make_policy;evaluate.main()
    record=json.loads(output.read_text());record['adapter_source_hashes']=hashes
    record['source_unchanged'] &= all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items())
    record['settings']['native_search_budgets_ms']=[int(s.split(':')[1]) if s.startswith(('corrected:','floor:')) else 0 for s in record['settings']['policies']]
    record['promotion_gate_pass'] &= record['source_unchanged'];atomic(output,record)

if __name__=='__main__':main()
