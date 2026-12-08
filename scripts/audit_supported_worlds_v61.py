"""Exact-native differential world audit; truth never enters either policy.

A baseline construction failure is preserved separately and never represented
as a native mechanics pass. Any new failure after a successful baseline fails
this conditional change audit. V27 broad-state holdout stays FAILED.
"""
import argparse,collections,copy,hashlib,json,subprocess,sys,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];TARGET=ROOT/'runs/engine/versions/struggle_pr29';sys.path.insert(0,str(TARGET))
import poke_engine
from cynthia.engine.damage_search_v28 import DamageSearchFloor
from cynthia.engine.live_pressure_v17 import LivePressureMovesTracker,LivePressureMovesFloor
from cynthia.engine.conditional_moves_v16 import move_facts
from cynthia.engine.conditional_items_v14 import family
from cynthia.engine.conditional_origins_v15 import origin_facts
from cynthia.client.worker import policy_snapshot,restore
from cynthia.data.collect import atomic
from cynthia.eval.simulator import Simulator
from cynthia.eval.policies import Policy
from scripts.audit_live_pressure_v17 import SOURCES as PARENT_SOURCES
from cynthia.engine.supported_damage_v60 import SupportedDamageFloor as DamageSearchFloor
from cynthia.battle.no_target_v45 import NoTargetMovesTracker as LivePressureMovesTracker
from scripts.native_abstention_checks_v61 import check_abstentions
PARENT_SOURCES=list(dict.fromkeys(PARENT_SOURCES+['cynthia/battle/borrowed_items_v32.py','cynthia/battle/no_target_v45.py','cynthia/engine/supported_damage_v60.py','scripts/audit_supported_worlds_v61.py','scripts/native_abstention_checks_v61.py']))
ERRORS=('introduced_failures','neutral_world_changes','illusion_world_changes','own_projection_changes','species_changes','move_support_errors','public_pp_errors','origin_item_errors','worker_memory_mismatches','invalid_native_abstentions','abstention_capture_overflow')


def game(seed,limit):
 counts=collections.Counter();examples=[];decisions=0
 with Simulator() as sim:
  state=sim.call(op='init',seed=[seed&65535,2026,1207,94],p1={'seed':[seed&65535,0,2026,1]},p2={'seed':[seed&65535,0,2026,2]});trackers=[LivePressureMovesTracker('p1'),LivePressureMovesTracker('p2')];parents=[LivePressureMovesFloor(5,1,seed=seed*2+i) for i in range(2)];candidates=[DamageSearchFloor(5,1,seed=seed*2+i) for i in range(2)];offsets=[0,0];policies=[Policy('random',seed*2),Policy('random',seed*2+1)]
  while not state['ended'] and decisions<limit:
   pending=[]
   for i,view in enumerate(state['views']):
    t=trackers[i];delta=view['log'][offsets[i]:];offsets[i]=len(view['log']);request=view['request'];parent=parents[i];candidate=candidates[i]
    for policy in (parent,candidate):policy.observe_public(delta,t.own)
    t.feed(delta);t.update_request(request)
    if not request or request.get('wait'):continue
    decisions+=1;context={'seed':seed,'turn':t.turn,'side':i}
    for p in (parent,candidate):p.speed_memory.start(t,request);p.item_memory.start(t,request)
    candidate.damage_memory.start(t,request)
    if candidate.damage_memory.pending:
     from cynthia.engine.supported_damage_v60 import SupportedDamageMemory
     other=SupportedDamageMemory();other.start(restore(policy_snapshot(t)),request);counts['worker_pending_checks']+=1
     if other.pending!=candidate.damage_memory.pending:counts['worker_memory_mismatches']+=1
    draw=seed*100000+decisions
    candidate.rng.setstate(parent.rng.getstate())
    try:old=parent.build_world(t,request,draw);old_native=parent.convert_world(old)
    except ValueError as error:
     counts['baseline_unsupported']+=1;message=str(error);counts['baseline_unsupported:'+message]+=1
     if len(examples)<5:examples.append({**context,'kind':'baseline_unsupported','error':message})
     pending.append((i,policies[i].choose(t,request)));continue
    try:
     new=candidate.build_world(t,request,draw);new_native=candidate.convert_world(new);counts['supported_world_comparisons']+=1
     changed=bool(getattr(new,'conditional_damage_resampled',False));counts['damage_resampled_worlds']+=int(changed)
     old_own=old.frame['sides'][0];new_own=copy.deepcopy(new.frame['sides'][0])
     for left,right in zip(old_own['pokemon'],new_own['pokemon']):
      if left.get('transformed_stats_sampled') and right.get('transformed_stats_sampled'):
       counts['sampled_transform_stat_exclusions']+=1;right['stats']=left['stats']
     if new_own!=old_own:counts['own_projection_changes']+=1
     if sorted(c['species'] for c in new.sampled_sets)!=sorted(c['species'] for c in old.sampled_sets):counts['species_changes']+=1
     if not changed and (new.frame!=old.frame or new.sampled_sets!=old.sampled_sets or new_native.to_string()!=old_native.to_string()):counts['neutral_world_changes']+=1
     if any(c['ability']=='illusion' for c in old.sampled_sets):
      counts['illusion_passthrough_checks']+=1
      if new.frame!=old.frame or new.sampled_sets!=old.sampled_sets:counts['illusion_world_changes']+=1
     facts=move_facts(t,new.sampled_sets);origins=origin_facts(t,new.sampled_sets)
     for mon in new.frame['sides'][1]['pokemon']:
      fact=facts.get(mon.get('name'))
      if not fact or fact['unsupported_body'] or family(mon['id'])!=family(fact['species']):continue
      moves={m['id']:m for m in mon['moves']}
      if not set(fact['moves']).issubset(moves):counts['move_support_errors']+=1
      for move,entry in fact['moves'].items():
       if entry['pp'] is not None:
        counts['known_pp_projection_checks']+=1
        if moves.get(move,{}).get('pp')!=entry['pp']:counts['public_pp_errors']+=1
     for name,fact in origins.items():
      matches=[c for c in new.sampled_sets if family(c['species'])==family(fact['species'])]
      if matches:
       counts['origin_item_checks']+=1
       if matches[0]['item']!=fact['item']:counts['origin_item_errors']+=1
    except (ValueError,TypeError,IndexError) as error:
     counts['introduced_failures']+=1
     if len(examples)<10:examples.append({**context,'kind':'introduced_failure','error':str(error),'public_log':view['log'],'request':request})
    if any(counts[k] for k in ERRORS):
     if len(examples)<10:examples.append({**context,'kind':'strict_error','counts':dict(counts),'public_log':view['log'],'request':request})
     break
    pending.append((i,policies[i].choose(t,request)))
   if any(counts[k] for k in ERRORS):break
   if not pending:raise RuntimeError('No runnable request')
   for i,action in pending:state=sim.call(op='choose',side=f'p{i+1}',choice=action.command)
 extra,abstained=check_abstentions([p.damage_memory for p in candidates]);counts.update(extra)
 return {'native_abstention_examples':abstained,'seed':seed,'decisions':decisions,'counts':dict(counts),'examples':examples}


def main():
 os.nice(15)
 p=argparse.ArgumentParser();p.add_argument('--decisions',type=int,default=20000);p.add_argument('--start-seed',type=int,required=True);p.add_argument('--output',required=True);p.add_argument('--calibration');a=p.parse_args();out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True);package=Path(poke_engine.__file__).parent;assert package.resolve()==(TARGET/'poke_engine').resolve();binary=next(package.glob('*.so'));assert hashlib.sha256(binary.read_bytes()).hexdigest()=='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c'
 paths=list(dict.fromkeys(PARENT_SOURCES+['scripts/audit_damage_worlds_v28c.py','cynthia/engine/damage_search_v28.py','cynthia/engine/conditional_damage_v20.py','cynthia/engine/damage_evidence_v10.py','cynthia/engine/damage_evidence_v11.py',str(package/'__init__.py'),str(binary)]));hashes={path:hashlib.sha256((ROOT/path).read_bytes()).hexdigest() for path in paths};settings={**vars(a),'source_hashes':hashes,'minimum_changed_worlds':100,'maximum_decisions':50000};config=out/'settings.json'
 if config.exists() and json.loads(config.read_text())!=settings:raise RuntimeError('Source/settings changed')
 atomic(config,settings);rows=[json.loads(p.read_text()) for p in out.glob('game_*.json')];rows.sort(key=lambda r:r['seed']);n=sum(r['decisions'] for r in rows);counts=collections.Counter()
 for r in rows:counts.update(r['counts'])
 while (n<a.decisions or counts['damage_resampled_worlds']<100) and n<50000 and not any(counts[k] for k in ERRORS):
  r=game(a.start_seed+len(rows),50000-n);atomic(out/f'game_{r["seed"]:06}.json',r);rows.append(r);n+=r['decisions'];counts.update(r['counts']);print(json.dumps({'games':len(rows),'decisions':n,'resampled':counts['damage_resampled_worlds'],'errors':{k:counts[k] for k in ERRORS if counts[k]}}),flush=True)
 unchanged=all(hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==h for path,h in hashes.items());independent=True;calhash=None
 if a.calibration:
  cal=ROOT/a.calibration;prior=json.loads((cal/'report.json').read_text());calhash=hashlib.sha256((cal/'report.json').read_bytes()).hexdigest();calrows=[json.loads(p.read_text()) for p in cal.glob('game_*.json')];independent=prior['gate_pass'] and prior['source_hashes']==hashes and not ({r['seed']&65535 for r in rows}&{r['seed']&65535 for r in calrows})
 record={'gate_pass':n>=a.decisions and counts['damage_resampled_worlds']>=100 and not any(counts[k] for k in ERRORS) and unchanged and independent,'runtime_tracker':'cynthia.battle.no_target_v45.NoTargetMovesTracker','runtime_policy':'cynthia.engine.supported_damage_v60.SupportedDamageFloor','scope':'Separate native-model abstention damage-only delta. Inherited unsupported worlds andall-role native rejections remain explicit. No native99%,oldholdout orstrengthpass;truthlabels neverenter eitherpolicy.','decisions':n,'games':len(rows),'counts':dict(counts),'source_hashes':hashes,'source_unchanged':unchanged,'seed_domains_disjoint':independent if a.calibration else None,'calibration_sha256':calhash,'code_version':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'examples':[e for r in rows for e in r['examples']][:20]};atomic(out/'report.json',record);print(json.dumps({k:v for k,v in record.items() if k not in ('source_hashes','examples')},indent=2))

if __name__=='__main__':main()
