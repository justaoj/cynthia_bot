"""Independently label exact known-cast clocks;unknown contexts stay in parent."""
import argparse,collections,copy,hashlib,json,os,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];TARGET=ROOT/'runs/engine/versions/struggle_pr29';sys.path.insert(0,str(TARGET))
import poke_engine
from cynthia.engine.known_clocks_v42 import KnownClockTracker,KnownClockFloor,correct_known_clocks
from cynthia.engine.damage_search_v28 import DamageSearchFloor
from cynthia.battle.borrowed_items_v32 import BorrowedMovesTracker
from cynthia.battle.tracker import to_id
from cynthia.client.worker import policy_snapshot,restore
from cynthia.data.collect import atomic
from cynthia.eval.simulator import Simulator
from cynthia.eval.policies import Policy
from scripts.audit_live_pressure_v17 import SOURCES
ERRORS=('core_errors','worker_errors','counter_truth_errors','introduced_failures','outside_counter_changes')

def game(seed,limit):
 counts=collections.Counter();examples=[];decisions=0
 with Simulator() as sim:
  state=sim.call(op='init',seed=[seed&65535,2026,1207,97],p1={'seed':[seed&65535,0,2026,1]},p2={'seed':[seed&65535,0,2026,2]});ts=[KnownClockTracker('p1'),KnownClockTracker('p2')];plain=[BorrowedMovesTracker('p1'),BorrowedMovesTracker('p2')];parents=[DamageSearchFloor(5,1,seed=seed*2+i) for i in range(2)];candidates=[KnownClockFloor(5,1,seed=seed*2+i) for i in range(2)];randoms=[Policy('random',seed*2),Policy('random',seed*2+1)];offsets=[0,0]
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
    decisions+=1;restored=restore(policy_snapshot(t));memo=t.public_mechanics['known_clocks'];counts['worker_checks']+=1
    if restored.public_mechanics['known_clocks']!=memo:counts['worker_errors']+=1
    for policy,tracker in ((p,plain[i]),(c,t)):
     policy.speed_memory.start(tracker,request);policy.item_memory.start(tracker,request);policy.damage_memory.start(tracker,request)
    c.rng.setstate(p.rng.getstate());draw=seed*100000+decisions
    try:old=p.build_world(plain[i],request,draw);p.convert_world(old)
    except ValueError as error:counts['baseline_unsupported']+=1;counts['baseline_unsupported:'+str(error)]+=1;old=None
    if old is not None:
     try:
      new=c.build_world(t,request,draw);c.convert_world(new);counts['supported_worlds']+=1
      left=copy.deepcopy(old.frame);right=copy.deepcopy(new.frame);changed=False
      def check(field,before,after,expected):
       nonlocal changed
       counts['known_counter_checks']+=1
       if before!=expected:counts['baseline_counter_mismatches']+=1
       if before!=after:counts['changed_counter_values']+=1;changed=True
       if after!=expected:
        counts['counter_truth_errors']+=1
        if len(examples)<5:examples.append({'seed':seed,'turn':t.turn,'side':i,'field':field,'before':before,'after':after,'expected':expected,'clock':memo,'public_log':view['log'],'request':request})
      for field,key in [('weather',None),('terrain',to_id(right.get('terrain',''))),('trickroom','trickroom')]:
       entry=memo.get('weather') if field=='weather' else memo['fields'].get(key)
       supported=bool(right.get(field) and entry and entry['base'] is not None and (field!='weather' or to_id(right[field])==entry['id']))
       if supported:
        check(field,left[field+'_turns'],right[field+'_turns'],truth[field+'_turns']);left[field+'_turns']=right[field+'_turns']
       elif right.get(field):counts['unknown_counter_passthroughs']+=1
      for index,sid in enumerate((t.own,'p2' if t.own=='p1' else 'p1')):
       for key,condition in right['sides'][index]['conditions'].items():
        entry=memo['sides'][sid].get(key)
        if not entry or entry['base'] is None:
         counts['unknown_counter_passthroughs']+=1;continue
        actual=truth['sides'][i if index==0 else 1-i]['conditions'].get(key,{})
        check(sid+':'+key,left['sides'][index]['conditions'][key]['duration'],condition['duration'],actual.get('duration'));left['sides'][index]['conditions'][key]['duration']=condition['duration']
      for a,b in zip(left['sides'][0]['pokemon'],right['sides'][0]['pokemon']):
       if a.get('transformed_stats_sampled') and b.get('transformed_stats_sampled'):counts['sampled_transform_stat_exclusions']+=1;a['stats']=b['stats']
      if left!=right or old.sampled_sets!=new.sampled_sets:
       counts['outside_counter_changes']+=1
       if len(examples)<5:examples.append({'seed':seed,'turn':t.turn,'side':i,'kind':'outside_counter_change','before':old.frame,'after':new.frame,'clock':memo,'public_log':view['log'],'request':request})
      direct=correct_known_clocks(copy.deepcopy(old),t);worker=correct_known_clocks(copy.deepcopy(old),restored)
      if direct.frame!=worker.frame:counts['worker_errors']+=1
      counts['changed_worlds']+=int(changed)
     except (ValueError,TypeError,IndexError,KeyError) as error:
      counts['introduced_failures']+=1
      if len(examples)<5:examples.append({'seed':seed,'turn':t.turn,'side':i,'error':str(error),'clock':memo,'public_log':view['log'],'request':request})
    if any(counts[k] for k in ERRORS):break
    pending.append((i,randoms[i].choose(t,request)))
   if any(counts[k] for k in ERRORS) or decisions>=limit:break
   if not pending:raise RuntimeError('No runnable requests')
   for i,action in pending:state=sim.call(op='choose',side=f'p{i+1}',choice=action.command)
 return {'seed':seed,'decisions':decisions,'counts':dict(counts),'examples':examples}

def main():
 p=argparse.ArgumentParser();p.add_argument('--start-seed',type=int,required=True);p.add_argument('--output',required=True);p.add_argument('--calibration');a=p.parse_args();os.nice(15);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True);package=Path(poke_engine.__file__).parent;assert package.resolve()==TARGET/'poke_engine'
 paths=list(dict.fromkeys(SOURCES+['cynthia/battle/borrowed_items_v32.py','cynthia/engine/known_clocks_v42.py','cynthia/engine/damage_search_v28.py','cynthia/engine/conditional_damage_v20.py','cynthia/engine/damage_evidence_v10.py','cynthia/engine/damage_evidence_v11.py','scripts/audit_known_clocks_v42.py','scripts/audit_frame.cjs',str(package/'__init__.py'),str(next(package.glob('*.so')))]));hashes={s:hashlib.sha256((ROOT/s).read_bytes()).hexdigest() for s in paths};assert hashlib.sha256(next(package.glob('*.so')).read_bytes()).hexdigest()=='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c';settings={**vars(a),'minimum_decisions':20000,'minimum_changed_counter_values':100,'maximum_decisions':100000,'maximum_games':2500,'source_hashes':hashes};config=out/'settings.json'
 if config.exists():assert json.loads(config.read_text())==settings
 else:atomic(config,settings)
 rows=[json.loads(p.read_text()) for p in sorted(out.glob('game_*.json'))];counts=collections.Counter();n=sum(r['decisions'] for r in rows)
 for row in rows:counts.update(row['counts'])
 while (n<20000 or counts['changed_counter_values']<100) and n<100000 and len(rows)<2500 and not any(counts[k] for k in ERRORS):
  row=game(a.start_seed+len(rows),100000-n);atomic(out/f'game_{row["seed"]:06}.json',row);rows.append(row);n+=row['decisions'];counts.update(row['counts']);print(json.dumps({'games':len(rows),'decisions':n,'changed_counter_values':counts['changed_counter_values'],'errors':{k:counts[k] for k in ERRORS if counts[k]}}),flush=True)
 unchanged=all(hashlib.sha256((ROOT/s).read_bytes()).hexdigest()==h for s,h in hashes.items());independent=True;calhash=None
 if a.calibration:
  cal=ROOT/a.calibration;cr=json.loads((cal/'report.json').read_text());old=[json.loads(p.read_text()) for p in cal.glob('game_*.json')];calhash=hashlib.sha256((cal/'report.json').read_bytes()).hexdigest();independent=cr['gate_pass'] and cr['source_hashes']==hashes and not ({r['seed']&65535 for r in old}&{r['seed']&65535 for r in rows})
 record={'gate_pass':n>=20000 and counts['changed_counter_values']>=100 and not any(counts[k] for k in ERRORS) and unchanged and independent,'scope':'Only exactly knowable cast lengths and public residual ticks. Unknown extension-item contexts preserve parent. Inherited unsupported worlds separate;no native99%/strength or original V27 gate pass. Runtime unselected;all running trials unchanged.','decisions':n,'games':len(rows),'counts':dict(counts),'source_hashes':hashes,'source_unchanged':unchanged,'seed_domains_disjoint':independent if a.calibration else None,'calibration_sha256':calhash,'code_version':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'examples':[e for r in rows for e in r['examples']][:10]};atomic(out/'report.json',record);print(json.dumps({k:v for k,v in record.items() if k not in ('source_hashes','examples')},indent=2))
if __name__=='__main__':main()
