"""Audit-only labels for reproducible inherited empirical-role failures."""
import copy,hashlib,json
from pathlib import Path
from scripts import audit_damage_worlds_v28c as audit
from cynthia.client.worker import policy_snapshot
from cynthia.engine.identity_history_v7 import inference_view
from cynthia.engine.mechanics import prepare_tracker
from cynthia.engine.worlds import canonical,effective_mon,priors
from cynthia.beliefs.evidence import original_set_evidence
ROOT=Path(__file__).resolve().parents[1];active=None;captured=[]
class Found(BaseException):pass
BaseSimulator=audit.Simulator
class LabelSimulator(BaseSimulator):
 def __enter__(self):
  global active
  super().__enter__();active=self;self.initial_labels=None;self.last_views=None;return self
 def call(self,**query):
  if query.get('op')=='init':query={**query,'truth':True}
  result=super().call(**query)
  if query.get('op')=='init':self.initial_labels=[[m['set'] for m in s['pokemon']] for s in result['fullState']['sides']]
  if 'views' in result:self.last_views=result['views']
  return result
original=audit.LivePressureMovesFloor.build_world

def traced(self,t,request,seed):
 try:return original(self,t,request,seed)
 except ValueError as error:
  if type(self) is not audit.LivePressureMovesFloor:raise
  prepared,_=prepare_tracker(inference_view(t),seed);foe='p2' if t.own=='p1' else 'p1';side=prepared.sides[foe];evidence=[]
  for name in side.pokemon:
   mon=effective_mon(side,name);species=canonical(mon.original_species if mon.transformed and mon.original_species else mon.species);view=copy.copy(prepared);view.sides=dict(prepared.sides);branch=copy.copy(side);branch.pokemon={**side.pokemon,name:mon};view.sides[foe]=branch
   if name==side.active:view.appearance_confirmed={**prepared.appearance_confirmed,foe:True}
   e=original_set_evidence(view,foe,name);evidence.append({'name':name,'species':species,'evidence':repr(e),'empirical_support':len(priors().posterior(species,e))})
  captured.append({'world_seed':seed,'turn':t.turn,'own':t.own,'error':str(error),'public_snapshot':policy_snapshot(t),'request':request,'public_log':active.last_views[int(t.own[-1])-1]['log'],'audit_only_current_truth':active.call(op='frame'),'audit_only_original_sets':active.initial_labels,'empirical_evidence':evidence});raise Found()

def main():
 audit.Simulator=LabelSimulator;audit.LivePressureMovesFloor.build_world=traced
 seeds=[300024,300119]
 for seed in seeds:
  try:audit.game(seed,50000)
  except Found:pass
  else:raise RuntimeError('Expected inherited failure not reproduced: '+str(seed))
 out=ROOT/'runs/engine/role_support_failure_probes_v30.json';out.write_text(json.dumps({'diagnostic_only':True,'runtime_changed':False,'truth_is_audit_only':True,'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'rows':captured},default=list,indent=2)+'\n');print(json.dumps([{k:v for k,v in r.items() if k in ('world_seed','turn','own','error','empirical_evidence','audit_only_original_sets')} for r in captured],indent=2))

if __name__=='__main__':main()
