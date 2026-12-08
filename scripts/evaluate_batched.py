"""Evaluate multi-leaf batching without mutating frozen evaluator behavior."""
import hashlib
import json
from pathlib import Path
import sys
from scripts import evaluate
from cynthia.data.collect import atomic
from cynthia.search.uct_batched import BatchedLearningSearch

ROOT=Path(__file__).resolve().parents[1]
base_factory=evaluate.make_policy;base_game=evaluate.game
ACTIVE=[]


def make_policy(spec,seed):
    if spec.startswith('batched:'):
        _,budget,worlds,path=spec.split(':',3);policy=BatchedLearningSearch(ROOT/path,int(budget),int(worlds),seed);ACTIVE.append(policy);return policy
    return base_factory(spec,seed)


def game(task):
    ACTIVE.clear();result=base_game(task);result['batched_search_metrics']=[dict(policy.totals) for policy in ACTIVE];return result


evaluate.make_policy=make_policy;evaluate.game=game


def main():
    output=ROOT/sys.argv[sys.argv.index('--output')+1]
    sources=['scripts/evaluate_batched.py','cynthia/search/uct_batched.py','cynthia/search/uct.py','cynthia/search/view.py']
    sources.extend(spec.split(':',3)[3] for spec in sys.argv if spec.startswith('batched:'))
    hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in sources};lock=output.with_suffix('.extra.settings.json')
    if lock.exists() and json.loads(lock.read_text())!=hashes:raise RuntimeError('Batched evaluator sources changed')
    atomic(lock,hashes);evaluate.main();record=json.loads(output.read_text());record['batch_source_hashes']=hashes
    record['source_unchanged'] &= all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==digest for p,digest in hashes.items())
    record['settings']['native_search_budgets_ms']=[int(spec.split(':')[1]) if spec.startswith(('floor:','batched:')) else 0 for spec in record['settings']['policies']]
    record['promotion_gate_pass'] &= record['source_unchanged'];atomic(output,record)
    if record['crashes']:raise SystemExit(1)

if __name__=='__main__':main()
