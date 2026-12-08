"""Frozen parent differential and actual simulator labels; truth never enters policy."""
import argparse,collections,copy,hashlib,json,os,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];TARGET=ROOT/'runs/engine/versions/struggle_pr29';sys.path.insert(0,str(TARGET))
import poke_engine
from cynthia.engine.conditional_recovery_v48 import ConditionalRecoveryTracker,ConditionalRecoveryFloor,correct_conditional_recovery
from cynthia.engine.damage_search_v28 import DamageSearchFloor
from cynthia.battle.borrowed_items_v32 import BorrowedMovesTracker
from cynthia.engine.worlds import canonical
from cynthia.client.worker import policy_snapshot,restore
from cynthia.data.collect import atomic
from cynthia.eval.simulator import Simulator
from cynthia.eval.policies import Policy
from scripts.audit_live_pressure_v17 import SOURCES
ERRORS=('core_errors','worker_errors','hp_truth_errors','introduced_failures','outside_hp_changes')

def game(seed,limit):
 counts=collections.Counter();examples=[];decisions=0
 with Simulator() as sim:
  state=sim.call(op='init',seed=[seed&65535,2026,1207,98],p1={'seed':[seed&65535,0,2026,1]},p2={'seed':[seed&65535,0,2026,2]});ts=[ConditionalRecoveryTracker('p1'),ConditionalRecoveryTracker('p2')];plain=[BorrowedMovesTracker('p1'),BorrowedMovesTracker('p2')];parents=[DamageSearchFloor(5,1,seed=seed*2+i) for i in range(2)];candidates=[ConditionalRecoveryFloor(5,1,seed=seed*2+i) for i in range(2)];randoms=[Policy('random',seed*2),Policy('random',seed*2+1)];offsets=[0,0]
  while not state['ended'] and decisions<limit:
   truth=sim.call(op='frame');pending=[]
   for i,view in enumerate(state['views']):
    if decisions>=limit:break
    t=ts[i];p=parents[i];c=candidates[i];delta=view['log'][offsets[i]:];offsets[i]=len(view['log']);request=view['request']
    for tracker in (t,plain[i]):tracker.feed(delta);tracker.update_request(request)
    for policy in (p,c):policy.observe_public(delta,t.own)
    a=t.snapshot();b=plain[i].snapshot();a.pop('public_mechanics');b.pop('public_mechanics');counts['core_checks']+=1
    if a!=b:counts['core_errors']+=1
    if not request or request.get('wait'):continue
    decisions+=1;restored=restore(policy_snapshot(t));memo=t.public_mechanics['conditional_bench_recovery'];counts['worker_checks']+=1
    if restored.public_mechanics['conditional_bench_recovery']!=memo or restored.public_mechanics['recovery_gas_seen']!=t.public_mechanics['recovery_gas_seen']:counts['worker_errors']+=1
    for policy,tracker in ((p,plain[i]),(c,t)):
     for memory in (policy.speed_memory,policy.item_memory,policy.damage_memory):memory.start(tracker,request)
    c.rng.setstate(p.rng.getstate());draw=seed*100000+decisions
    try:old=p.build_world(plain[i],request,draw);p.convert_world(old)
    except ValueError as error:counts['baseline_unsupported']+=1;counts['baseline_unsupported:'+str(error)]+=1;old=None
    if old is not None:
     try:
      new=c.build_world(t,request,draw);c.convert_world(new);counts['supported_worlds']+=1;left=copy.deepcopy(old.frame);right=copy.deepcopy(new.frame)
      oracle_side=truth['sides'][1-i];true_no_illusion=all(m.get('ability')!='illusion' for m in oracle_side['pokemon']);oracle={m['name']:m for m in oracle_side['pokemon']};changed=False
      for j,(bm,am) in enumerate(zip(left['sides'][1]['pokemon'],right['sides'][1]['pokemon'])):
       if (bm.get('hp'),bm.get('hp_interval'))==(am.get('hp'),am.get('hp_interval')):continue
       changed=True;counts['changed_hp_values']+=1;real=oracle.get(am.get('name'))
       # Truth only labels the realized latent hypothesis. Counterfactual teams
       # remain constructed and counted, but cannot be checked against another ability/body.
       if true_no_illusion and real and canonical(real['id'])==canonical(am['id']) and real.get('ability')==am.get('ability')=='regenerator' and real['maxhp']==am['maxhp'] and not real.get('volatiles',{}).get('transform'):
        counts['hp_truth_checks']+=1;low,high=am['hp_interval']
        if not low<=real['hp']<=high:
         counts['hp_truth_errors']+=1
         if len(examples)<5:examples.append({'seed':seed,'turn':t.turn,'side':i,'before':bm,'after':am,'actual_label':real,'facts':memo,'public_log':view['log'],'request':request})
        before_low,before_high=bm.get('hp_interval',[bm['hp'],bm['hp']]);counts['parent_hp_errors_corrected']+=int(not before_low<=real['hp']<=before_high and low<=real['hp']<=high)
       else:counts['counterfactual_or_unmatched_label_exclusions']+=1
       bm['hp']=am['hp']
       if 'hp_interval' in am:bm['hp_interval']=am['hp_interval']
       else:bm.pop('hp_interval',None)
      for a,b in zip(left['sides'][0]['pokemon'],right['sides'][0]['pokemon']):
       if a.get('transformed_stats_sampled') and b.get('transformed_stats_sampled'):counts['sampled_transform_stat_exclusions']+=1;a['stats']=b['stats']
      if left!=right or old.sampled_sets!=new.sampled_sets:counts['outside_hp_changes']+=1
      direct=correct_conditional_recovery(copy.deepcopy(old),t);worker=correct_conditional_recovery(copy.deepcopy(old),restored)
      if direct.frame!=worker.frame:counts['worker_errors']+=1
      counts['changed_worlds']+=int(changed)
     except (ValueError,TypeError,IndexError,KeyError) as error:
      counts['introduced_failures']+=1
      if len(examples)<5:examples.append({'seed':seed,'turn':t.turn,'side':i,'error':str(error),'facts':memo,'public_log':view['log'],'request':request})
    if any(counts[k] for k in ERRORS):break
    pending.append((i,randoms[i].choose(t,request)))
   if any(counts[k] for k in ERRORS) or decisions>=limit:break
   if not pending:raise RuntimeError('No runnable requests')
   for i,action in pending:state=sim.call(op='choose',side=f'p{i+1}',choice=action.command)
 return {'seed':seed,'decisions':decisions,'counts':dict(counts),'examples':examples}

def main():
 p=argparse.ArgumentParser();p.add_argument('--start-seed',type=int,required=True);p.add_argument('--output',required=True);p.add_argument('--calibration');a=p.parse_args();os.nice(15);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True);package=Path(poke_engine.__file__).parent;assert package.resolve()==TARGET/'poke_engine'
 paths=list(dict.fromkeys(SOURCES+['cynthia/battle/borrowed_items_v32.py','cynthia/engine/conditional_recovery_v48.py','cynthia/engine/damage_search_v28.py','cynthia/engine/conditional_damage_v20.py','cynthia/engine/damage_evidence_v10.py','cynthia/engine/damage_evidence_v11.py','scripts/audit_conditional_recovery_v48.py','scripts/audit_frame.cjs',str(package/'__init__.py'),str(next(package.glob('*.so')))]));hashes={s:hashlib.sha256((ROOT/s).read_bytes()).hexdigest() for s in paths};assert hashlib.sha256(next(package.glob('*.so')).read_bytes()).hexdigest()=='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c';settings={**vars(a),'minimum_decisions':20000,'minimum_parent_hp_errors_corrected':100,'maximum_decisions':100000,'maximum_games':2500,'source_hashes':hashes};config=out/'settings.json'
 if config.exists():assert json.loads(config.read_text())==settings
 else:atomic(config,settings)
 rows=[json.loads(p.read_text()) for p in sorted(out.glob('game_*.json'))];counts=collections.Counter();n=sum(r['decisions'] for r in rows)
 for row in rows:counts.update(row['counts'])
 while (n<20000 or counts['parent_hp_errors_corrected']<100) and n<100000 and len(rows)<2500 and not any(counts[k] for k in ERRORS):
  row=game(a.start_seed+len(rows),100000-n);atomic(out/f'game_{row["seed"]:06}.json',row);rows.append(row);n+=row['decisions'];counts.update(row['counts']);print(json.dumps({'games':len(rows),'decisions':n,'parent_hp_errors_corrected':counts['parent_hp_errors_corrected'],'errors':{k:counts[k] for k in ERRORS if counts[k]}}),flush=True)
 unchanged=all(hashlib.sha256((ROOT/s).read_bytes()).hexdigest()==h for s,h in hashes.items());independent=True;calhash=None
 if a.calibration:
  cal=ROOT/a.calibration;cr=json.loads((cal/'report.json').read_text());old=[json.loads(p.read_text()) for p in cal.glob('game_*.json')];calhash=hashlib.sha256((cal/'report.json').read_bytes()).hexdigest();independent=cr['gate_pass'] and cr['source_hashes']==hashes and not ({r['seed']&65535 for r in old}&{r['seed']&65535 for r in rows})
 record={'gate_pass':n>=20000 and counts['parent_hp_errors_corrected']>=100 and not any(counts[k] for k in ERRORS) and unchanged and independent,'scope':'Conditional no-Illusion sampled Regenerator bench HP only;actual labels only for matching true hypotheses. No native99/strength claim;unselected;all existing trials unchanged.','decisions':n,'games':len(rows),'counts':dict(counts),'source_hashes':hashes,'source_unchanged':unchanged,'seed_domains_disjoint':independent if a.calibration else None,'calibration_sha256':calhash,'code_version':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'examples':[e for r in rows for e in r['examples']][:10]};atomic(out/'report.json',record);print(json.dumps({k:v for k,v in record.items() if k not in ('source_hashes','examples')},indent=2))
if __name__=='__main__':main()
