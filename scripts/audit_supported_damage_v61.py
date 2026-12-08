"""Strict third-attempt damage calibration; hidden truth is audit labels only."""
import argparse,collections,copy,hashlib,json,math,subprocess,sys,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];TARGET=ROOT/'runs/engine/versions/struggle_pr29';sys.path.insert(0,str(TARGET))
import poke_engine
from cynthia.battle.tracker import Tracker,to_id
from cynthia.client.worker import restore,policy_snapshot
from cynthia.data.collect import atomic
from cynthia.engine.conditional_damage_v20 import ConditionalDamageMemory,damage_likelihood,conditional_damage_likelihood
from cynthia.engine.live_pressure_v17 import LivePressureMovesTracker,LivePressureMovesFloor
from cynthia.engine.conditional_moves_v16 import move_facts,move_entries
from cynthia.engine.conditional_origins_v15 import origin_facts
from cynthia.engine.identity_history_v7 import inference_view
from cynthia.engine.mechanics import prepare_tracker
from cynthia.engine.worlds import priors,canonical,effective_mon
from cynthia.beliefs.evidence import original_set_evidence
from cynthia.eval.simulator import Simulator,ROOT
from cynthia.eval.policies import Policy
from scripts.audit_live_pressure_v17 import SOURCES as PARENT_SOURCES
from scripts.audit_conditional_origins_v15b import key,label_for_fact
from cynthia.engine.supported_damage_v60 import SupportedDamageMemory as ConditionalDamageMemory
from cynthia.battle.no_target_v45 import NoTargetMovesTracker as LivePressureMovesTracker,NoTargetItemTracker
from cynthia.battle.tracker import Tracker as LegacyCore
from scripts.native_abstention_checks_v61 import check_abstentions
class CorrectedCoreReference(NoTargetItemTracker):
 def snapshot(self):return LegacyCore.snapshot(self)
Tracker=CorrectedCoreReference
PARENT_SOURCES=list(dict.fromkeys(PARENT_SOURCES+['cynthia/battle/borrowed_items_v32.py','cynthia/battle/no_target_v45.py','cynthia/engine/supported_damage_v60.py','scripts/audit_supported_damage_v61.py','scripts/native_abstention_checks_v61.py']))
ERRORS=('true_damage_contradictions','identity_errors','missing_role_labels','baseline_zero_support','new_zero_support','posterior_regressions','core_snapshot_mismatches','worker_pending_mismatches','illusion_passthrough_errors','invalid_native_abstentions','abstention_capture_overflow')


def game(seed):
 counts=collections.Counter();examples=[];base_ll=after_ll=0.;decisions=0
 with Simulator() as sim:
  state=sim.call(op='init',seed=[seed&65535,2026,1207,92],p1={'seed':[seed&65535,0,2026,1]},p2={'seed':[seed&65535,0,2026,2]},truth=True)
  teams=[]
  for side in state['fullState']['sides']:
   team=[]
   for mon in side['pokemon']:
    c=dict(mon['set']);c.update(species=canonical(c['species']),moves=[to_id(m) for m in c['moves']],item=to_id(c.get('item','')),ability=to_id(c['ability']),tera_type=c['teraType'])
    if c['species']=='greninja' and c['ability']=='battlebond':c['species']='greninjabond'
    team.append(c)
   teams.append(team)
  trackers=[LivePressureMovesTracker('p1'),LivePressureMovesTracker('p2')];plain=[Tracker('p1'),Tracker('p2')];parents=[LivePressureMovesFloor(5,1,seed=seed*2+i) for i in range(2)];memories=[ConditionalDamageMemory(),ConditionalDamageMemory()];offsets=[0,0];seen=[{},{}];policies=[Policy('random',seed*2),Policy('random',seed*2+1)];choices=0
  while not state['ended']:
   pending=[]
   for i,view in enumerate(state['views']):
    t=trackers[i];delta=view['log'][offsets[i]:];offsets[i]=len(view['log']);request=view['request'];memory=memories[i];parent=parents[i];memory.feed(delta);parent.observe_public(delta)
    for tracker in (t,plain[i]):tracker.feed(delta);tracker.update_request(request)
    snapshot=t.snapshot();snapshot.pop('public_mechanics');counts['core_snapshot_checks']+=1
    if snapshot!=plain[i].snapshot():counts['core_snapshot_mismatches']+=1
    facts=move_facts(t,teams[1-i]);origins=origin_facts(t,teams[1-i]);prepared=None
    for species,observations in memory.history.items():
     previous=seen[i].get(species,0);new=observations[previous:];seen[i][species]=len(observations)
     for obs in new:
      counts['observations']+=1;fact=facts.get(obs['name'])
      if not facts:
       counts['out_of_scope_team_or_history']+=1
       label=next((c for c in teams[1-i] if c['species']==species),None)
       if label and conditional_damage_likelihood(label,[obs],teams[1-i],t)!=1.:counts['illusion_passthrough_errors']+=1
       continue
      label=label_for_fact(fact,teams[1-i]) if fact else None
      if not label or label['species']!=species:counts['identity_errors']+=1;continue
      true=next((c for c in priors().data['species'].get(species,{}).get('sets',[]) if key(c)==key(label)),None)
      if not true:counts['missing_role_labels']+=1;continue
      counts['supported']+=1;counts['native_candidate_predictions']+=len(obs['predicted_normal_maxima_ranges'])
      if damage_likelihood(true,[obs])<1:
       counts['true_damage_contradictions']+=1
       if len(examples)<5:examples.append({'kind':'damage','species':species,'true_set':true,'observation':obs,'public_log':view['log']})
      if prepared is None:prepared,_=prepare_tracker(inference_view(t),seed)
      foe='p2' if t.own=='p1' else 'p1';side=prepared.sides[foe];name=obs['name']
      if name not in side.pokemon:counts['identity_errors']+=1;continue
      mon=effective_mon(side,name);conditional=copy.copy(prepared);conditional.sides=dict(prepared.sides);branch=copy.copy(side);branch.pokemon={**side.pokemon,name:mon};conditional.sides[foe]=branch
      if name==side.active:conditional.appearance_confirmed={**prepared.appearance_confirmed,foe:True}
      _,entries=move_entries(species,original_set_evidence(conditional,foe,name),fact,parent.speed_memory.history.get(species,[]),parent.item_memory.history.get(species,[]),origins.get(name))
      before=sum(w for c,w in entries if key(c)==key(true));z=sum(w*damage_likelihood(c,observations) for c,w in entries);after=sum(w*damage_likelihood(c,observations) for c,w in entries if key(c)==key(true))/max(1e-300,z)
      if before<=0:counts['baseline_zero_support']+=1
      if after<=0:counts['new_zero_support']+=1
      if after+1e-12<before:counts['posterior_regressions']+=1
      if after>before+1e-12:counts['informative']+=1
      base_ll+=math.log(max(1e-300,before));after_ll+=math.log(max(1e-300,after))
    if any(counts[k] for k in ERRORS):break
    if not request or request.get('wait'):continue
    decisions+=1;parent.speed_memory.start(t,request);parent.item_memory.start(t,request);memory.start(t,request)
    if memory.pending:
     counts['eligible_starts']+=1;other=ConditionalDamageMemory();other.start(restore(policy_snapshot(t)),request);counts['worker_pending_checks']+=1
     if other.pending!=memory.pending:counts['worker_pending_mismatches']+=1
    pending.append((i,policies[i].choose(t,request)))
   if any(counts[k] for k in ERRORS):break
   if not pending:raise RuntimeError('No runnable request')
   for i,action in pending:state=sim.call(op='choose',side=f'p{i+1}',choice=action.command);choices+=1
   if choices>5000:raise RuntimeError('Choice cap')
 extra,abstained=check_abstentions(memories);counts.update(extra)
 return {'native_abstention_examples':abstained,'seed':seed,'decisions':decisions,'counts':dict(counts),'baseline_ll':base_ll,'damage_ll':after_ll,'examples':examples,'ended':state['ended']}


def main():
 os.nice(15)
 p=argparse.ArgumentParser();p.add_argument('--observations',type=int,default=300);p.add_argument('--start-seed',type=int,required=True);p.add_argument('--output',required=True);p.add_argument('--calibration');a=p.parse_args();out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True);package=Path(poke_engine.__file__).parent;assert package.resolve()==TARGET/'poke_engine' and hashlib.sha256(next(package.glob('*.so')).read_bytes()).hexdigest()=='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c'
 paths=list(dict.fromkeys(PARENT_SOURCES+['scripts/audit_conditional_damage_v22.py','cynthia/engine/conditional_damage_v20.py','tests/test_conditional_damage_v20.py','cynthia/engine/damage_evidence_v11.py','cynthia/engine/damage_evidence_v10.py',str(package/'__init__.py'),str(next(package.glob('*.so')))]));hashes={s:hashlib.sha256((ROOT/s).read_bytes()).hexdigest() for s in paths};settings={**vars(a),'source_hashes':hashes,'maximum_games':3000,'minimum_informative':10,'strict_errors':ERRORS};settings=json.loads(json.dumps(settings));config=out/'settings.json'
 if config.exists() and json.loads(config.read_text())!=settings:raise RuntimeError('Source/settings changed; new output required')
 atomic(config,settings);rows=[json.loads(p.read_text()) for p in sorted(out.glob('game_*.json'))];counts=collections.Counter()
 for r in rows:counts.update(r['counts'])
 while (counts['supported']<a.observations or counts['informative']<10) and len(rows)<3000 and not any(counts[k] for k in ERRORS):
  r=game(a.start_seed+len(rows));atomic(out/f'game_{r["seed"]:06}.json',r);rows.append(r);counts.update(r['counts']);print(json.dumps({'games':len(rows),'supported':counts['supported'],'informative':counts['informative'],'errors':{k:counts[k] for k in ERRORS if counts[k]}}),flush=True)
 unchanged=all(hashlib.sha256((ROOT/s).read_bytes()).hexdigest()==h for s,h in hashes.items());before=sum(r['baseline_ll'] for r in rows);after=sum(r['damage_ll'] for r in rows);n=max(1,counts['supported']);independent=True;calibration_hash=None
 if a.calibration:
  cal=ROOT/a.calibration;report=json.loads((cal/'report.json').read_text());calibration_hash=hashlib.sha256((cal/'report.json').read_bytes()).hexdigest();prior=[json.loads(p.read_text()) for p in cal.glob('game_*.json')];independent=report['gate_pass'] and not ({r['seed']&65535 for r in rows}&{r['seed']&65535 for r in prior}) and report['source_hashes']==hashes
 record={'gate_pass':counts['supported']>=a.observations and counts['informative']>=10 and not any(counts[k] for k in ERRORS) and after>before and unchanged and independent,'runtime_tracker':'cynthia.battle.no_target_v45.NoTargetMovesTracker','runtime_memory':'cynthia.engine.supported_damage_v60.SupportedDamageMemory','scope':'Separate native-model abstention prototype on standalone parser. Accepted likelihood keeps unchanged85percent/twoHP/.02 factors;all-role native rejections are explicit unsupported diagnostics. Prior failedholdout/native99 remainFAILED. No strengthclaim.','games':len(rows),'decisions':sum(r['decisions'] for r in rows),'counts':dict(counts),'baseline_mean_ll':before/n,'damage_mean_ll':after/n,'source_hashes':hashes,'source_unchanged':unchanged,'seed_domains_disjoint':independent if a.calibration else None,'calibration_sha256':calibration_hash,'code_version':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'examples':[e for r in rows for e in r['examples']][:5]};atomic(out/'report.json',record);print(json.dumps({k:v for k,v in record.items() if k not in {'source_hashes','examples'}},indent=2))

if __name__=='__main__':main()
