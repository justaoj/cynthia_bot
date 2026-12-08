"""Compare pinned native binaries in symmetric one-worker policy processes."""
import hashlib,json,sys
from pathlib import Path
from scripts import evaluate,evaluate_mechanics
from cynthia.data.collect import atomic
from cynthia.engine.remote_native import RemoteNativePolicy
from cynthia.engine.context_v4 import ContextTracker
ROOT=Path(__file__).resolve().parents[1]
base_factory=evaluate_mechanics.make_policy
base_game=evaluate.game
created=[]


def make_policy(spec,seed):
    if spec.startswith('remotev:'):
        _,kind,budget,worlds,mode,choice,target=spec.split(':',6)
        policy=RemoteNativePolicy(target,int(budget),int(worlds),mode=='adaptive',choice,seed,kind,'scripts/native_variant_worker.py');created.append(policy);return policy
    return base_factory(spec,seed)


def game(task):
    created.clear()
    try:return base_game(task)
    finally:
        for policy in created:policy.close()
        created.clear()


evaluate.make_policy=make_policy
evaluate.game=game
evaluate.Tracker=ContextTracker


def main():
    import poke_engine
    paths=['cynthia/engine/context_v4.py','scripts/evaluate_native_variants.py','scripts/native_variant_worker.py','cynthia/engine/bayes_evidence.py','cynthia/engine/speed_evidence.py','cynthia/engine/original_item_evidence.py','cynthia/engine/stratified.py','scripts/evaluate_mechanics.py','cynthia/engine/mechanics.py','cynthia/engine/remote_native.py','cynthia/client/worker.py']
    for name in ('--one','--two'):
        spec=sys.argv[sys.argv.index(name)+1]
        if not spec.startswith('remotev:'):continue
        target=spec.split(':',6)[6];package=Path(poke_engine.__file__).parent if target in {'current','current-original'} else ROOT/target/'poke_engine'
        paths.extend(str(p) for p in package.glob('*.so'));paths.append(str(package/'__init__.py'))
    hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in paths};output=ROOT/sys.argv[sys.argv.index('--output')+1];lock=output.with_suffix('.extra.settings.json')
    if lock.exists() and json.loads(lock.read_text())!=hashes:raise RuntimeError('Native binary/source changed; new output required')
    atomic(lock,hashes);evaluate.main();record=json.loads(output.read_text());record['adapter_source_hashes']=hashes
    record['source_unchanged'] &= all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items())
    record['settings']['native_search_budgets_ms']=[int(s.split(':')[2]) if s.startswith('remotev:') else int(s.split(':')[1]) if s.startswith(('mechanics:','floor:')) else 0 for s in record['settings']['policies']]
    record['settings']['native_isolation']='Both remote policies use one persistent CPU worker, symmetric IPC and independently hashed native binaries; parent performs no concurrent search.'
    record['promotion_gate_pass'] &= record['source_unchanged'];atomic(output,record)

if __name__=='__main__':main()
