"""Source-frozen original variants with symmetric isolated native workers."""
import hashlib,json,sys
from pathlib import Path
from scripts import evaluate,evaluate_mechanics
from cynthia.data.collect import atomic
from cynthia.eval.gates import tracker_gate_passes
from cynthia.engine.remote_experiment import ExperimentPolicy
ROOT=Path(__file__).resolve().parents[1]
KINDS={s.split(':',2)[1] for s in sys.argv if s.startswith('remotex:')}
if KINDS&{'identity','identityvalue'}:
    from cynthia.engine.identity_history_v7 import IdentityTracker as ProjectionTracker
else:
    from cynthia.engine.choice_context_v5 import ChoiceTracker as ProjectionTracker
base_factory=evaluate_mechanics.make_policy;base_game=evaluate.game;created=[];recorders=[]
BaseSimulator=evaluate.Simulator


class RecordingSimulator(BaseSimulator):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.last_public_logs=[];recorders.append(self)

    def call(self,**query):
        result=super().call(**query)
        if 'views' in result:self.last_public_logs=[view['log'] for view in result['views']]
        return result



def make_policy(spec,seed):
    if spec.startswith('remotex:'):
        _,kind,budget,worlds,mode,choice,target=spec.split(':',6)
        policy=ExperimentPolicy(target,int(budget),int(worlds),mode=='adaptive',choice,seed,kind);policy.experiment_spec=spec;created.append(policy);return policy
    return base_factory(spec,seed)


def game(task):
    created.clear();recorders.clear()
    try:
        row=base_game(task);row['policy_native_identities']={p.experiment_spec:p.native_identity for p in created};row['player_view_protocols']=[sim.last_public_logs for sim in recorders];return row
    finally:
        for policy in created:policy.close()
        created.clear()


evaluate.make_policy=make_policy;evaluate.game=game;evaluate.Tracker=ProjectionTracker;evaluate.Simulator=RecordingSimulator


def main():
    import poke_engine
    if not tracker_gate_passes():raise RuntimeError('Current-source tracker gate must pass before experiments')
    paths=['cynthia/eval/gates.py','scripts/evaluate_experiments.py','scripts/native_experiment_worker.py','cynthia/engine/remote_experiment.py','cynthia/engine/remote_native.py','cynthia/client/worker.py','scripts/evaluate_mechanics.py','cynthia/engine/mechanics.py','cynthia/engine/context_v4.py','cynthia/engine/choice_context_v5.py','cynthia/engine/bayes_evidence.py','cynthia/engine/speed_evidence.py','cynthia/engine/original_item_evidence.py']
    if KINDS&{'expectedvalue','identityvalue'}:paths.append('cynthia/engine/expected_value_v6.py')
    if KINDS&{'identity','identityvalue'}:paths.extend(['cynthia/engine/identity_history_v7.py','data/illusion_legal_moves_gen9.json','scripts/export_illusion_moves.cjs'])
    if 'identityvalue' in KINDS:paths.append('cynthia/engine/identity_value_v8.py')
    for flag in ('--one','--two'):
        spec=sys.argv[sys.argv.index(flag)+1]
        if not spec.startswith('remotex:'):raise ValueError('Both experiment players must use symmetric isolated IPC')
        target=spec.split(':',6)[6];package=Path(poke_engine.__file__).parent if target in {'current','current-original'} else ROOT/target/'poke_engine'
        paths.extend(str(p) for p in package.glob('*.so'));paths.append(str(package/'__init__.py'))
    hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in paths};output=ROOT/sys.argv[sys.argv.index('--output')+1];lock=output.with_suffix('.extra.settings.json')
    if lock.exists() and json.loads(lock.read_text())!=hashes:raise RuntimeError('Experiment runtime changed; use a new output')
    atomic(lock,hashes);evaluate.main();record=json.loads(output.read_text());record['adapter_source_hashes']=hashes
    record['source_unchanged'] &= all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items())
    record['settings'].update(native_search_budgets_ms=[int(s.split(':')[2]) for s in record['settings']['policies']],native_isolation='Both players have one persistent CPU worker and one native thread; symmetric IPC, independently hashed binaries; parent performs no concurrent search',projection_tracker=ProjectionTracker.__name__)
    record['equal_compute']=len(set(record['settings']['native_search_budgets_ms']))==1
    record['promotion_gate_pass'] &= record['equal_compute'] and record['source_unchanged'] and not record['timeouts'];atomic(output,record)

if __name__=='__main__':main()
