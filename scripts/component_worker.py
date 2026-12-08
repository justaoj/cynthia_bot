"""Original isolated component player; public/private-own snapshot input only."""
import hashlib,json,sys,time
from pathlib import Path
import poke_engine
from cynthia.client.worker import restore
from cynthia.eval.snow_gate_v133 import tracker_gate_passes
ROOT=Path(__file__).resolve().parents[1]
def main():
 policy=None;identity=None
 for line in sys.stdin:
  q=json.loads(line)
  if q['op']=='stop':break
  if q['op']=='init':
   assert tracker_gate_passes();package=Path(poke_engine.__file__).parent;sha=hashlib.sha256(next(package.glob('*.so')).read_bytes()).hexdigest();assert sha=='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c'
   config={'budget_ms':q['budget_ms'],'worlds':q['worlds'],'seed':q['seed'],'adaptive':False,'choice':'argmax'}
   if q['kind']=='floor':
    from cynthia.engine.snow_state_v130 import SnowAbilityDamageFloor
    policy=SnowAbilityDamageFloor(**config)
   else:
    from cynthia.learn.floor_components import ActionLikelihoodFloor,LearningFloor
    factory={'actionlikelihood':ActionLikelihoodFloor,'learningsearch':LearningFloor}[q['kind']];policy=factory(ROOT/q['checkpoint'],**config)
   identity={'module':str(package),'binary_sha256':sha,'component':q['kind'],'budget_ms':q['budget_ms'],'worlds':q['worlds'],'native_threads':1,'decision_workers':1,'checkpoint_sha256':hashlib.sha256((ROOT/q['checkpoint']).read_bytes()).hexdigest() if q['kind']!='floor' else None,'factory':type(policy).__module__+'.'+type(policy).__name__};response={'ready':True,'native_identity':identity}
  else:
   started=time.perf_counter();tracker=restore(q['snapshot']);delta=getattr(tracker,'policy_public_delta','')
   if delta:policy.observe_public(delta,tracker.own)
   action=policy.choose(tracker,q['request']);seconds=time.perf_counter()-started;response={'command':action.command,'diagnostics':{**policy.last_diagnostics,'native_identity':identity,'max_worker_seconds':seconds}}
  print(json.dumps(response,default=list),flush=True)
if __name__=='__main__':main()
