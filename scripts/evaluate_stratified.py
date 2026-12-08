"""Paired comparison for systematic active-set sampling."""
import hashlib,json,sys
from pathlib import Path
from scripts import evaluate,evaluate_mechanics
from cynthia.data.collect import atomic
from cynthia.engine.stratified import StratifiedFloor
ROOT=Path(__file__).resolve().parents[1]
base_factory=evaluate_mechanics.make_policy

def make_policy(spec,seed):
    if spec.startswith('stratified:'):
        _,budget,worlds,mode,choice=spec.split(':')
        return StratifiedFloor(int(budget),int(worlds),mode=='adaptive',choice,seed)
    return base_factory(spec,seed)

evaluate.make_policy=make_policy

def main():
    paths=['scripts/evaluate_stratified.py','scripts/evaluate_mechanics.py','cynthia/engine/mechanics.py','cynthia/engine/stratified.py']
    hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in paths};output=ROOT/sys.argv[sys.argv.index('--output')+1];lock=output.with_suffix('.extra.settings.json')
    if lock.exists() and json.loads(lock.read_text())!=hashes:raise RuntimeError('Sampling sources changed; use a new output')
    atomic(lock,hashes);evaluate.main();record=json.loads(output.read_text());record['adapter_source_hashes']=hashes
    record['source_unchanged'] &= all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items())
    record['settings']['native_search_budgets_ms']=[int(s.split(':')[1]) if s.startswith(('stratified:','mechanics:','floor:')) else 0 for s in record['settings']['policies']]
    record['promotion_gate_pass'] &= record['source_unchanged'];atomic(output,record)

if __name__=='__main__':main()
