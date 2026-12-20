"""Isolated corrected-floor2s expert; only own-private/public inputs enter it."""
import json,sys,time
from pathlib import Path
import poke_engine
from cynthia.client.worker import restore
from cynthia.engine.snow_state_v130 import SnowAbilityDamageFloor
from cynthia.eval.assistance_protocol import ROOT,NATIVE_SHA,digest
from cynthia.eval.position_corpus import save_memories
from cynthia.eval.policies import DEX_PATH
from cynthia.battle.actions import legal_actions
from cynthia.learn.features_v3 import features as features_v3

def tuples(x):return tuple(tuples(v) for v in x) if isinstance(x,list) else x

def main():
 policy=None;dex=json.loads(DEX_PATH.read_text())
 assert digest(next(Path(poke_engine.__file__).parent.glob('*.so')))==NATIVE_SHA
 for line in sys.stdin:
  q=json.loads(line)
  if q['op']=='stop':break
  if q['op']=='init':
   policy=SnowAbilityDamageFloor(budget_ms=2000,worlds=4,seed=q['seed']);response={'ready':True,'native_sha256':NATIVE_SHA}
  elif q['op']=='restore':
   for name,memory in q['state']['memories'].items():getattr(policy,name).__dict__.clear();getattr(policy,name).__dict__.update(memory)
   policy.rng.setstate(tuples(q['state']['rng']));policy.turn_moves=q['state']['turn_moves'];policy.damage_preprocess_ms=0.;response={'restored':True}
  else:
   t=restore(q['snapshot']);request=q['request'];delta=getattr(t,'policy_public_delta','')
   if delta:policy.observe_public(delta,t.own)
   aa=legal_actions(request);encoded=features_v3(t,request,aa,dex);state,actions,mask=encoded['state'],encoded['actions'],encoded['mask']
   if (request.get('active') or [{}])[0].get('maybeTrapped') and not any(request.get('forceSwitch',[])):
    for i,a in enumerate(aa):
     if a.command.startswith('switch '):mask[i]=False
    if not mask.any():mask[:len(aa)]=True
   start=time.perf_counter();action=policy.choose(t,request);d=policy.last_diagnostics;elapsed=time.perf_counter()-start
   shares=d.get('shares',{});target=[shares.get(a.command,0.) if mask[i] else 0. for i,a in enumerate(aa)]+[0.]*(len(mask)-len(aa));mass=sum(target)
   eligible=bool(mass and mask.sum()>1 and d.get('worlds_completed')==4 and not d.get('world_errors') and not d.get('fallback_reason'))
   row={'state':state.tolist(),'actions':actions.tolist(),'mask':mask.tolist(),'target':[x/mass for x in target]} if eligible else None
   # Per-Pokemon slot features (v3) are stored beside the unchanged v2 vectors.
   if row is not None:row.update({k:v.tolist() for k,v in encoded.items() if k not in ('state','actions','mask')})
   response={'command':action.command,'row':row,'diagnostics':{k:d.get(k) for k in ('native_ms_requested','native_visits','worlds_completed','world_errors','fallback_reason')},'seconds':elapsed,'policy_state':{'memories':save_memories(policy),'rng':policy.rng.getstate(),'turn_moves':policy.turn_moves}}
  print(json.dumps(response,default=list),flush=True)
if __name__=='__main__':main()
