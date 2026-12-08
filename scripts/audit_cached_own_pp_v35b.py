"""Own-PP-only conversion delta; simulator truth is audit labels only."""
import argparse,collections,copy,hashlib,json,os,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];TARGET=ROOT/'runs/engine/versions/struggle_pr29';sys.path.insert(0,str(TARGET))
import poke_engine
from cynthia.engine.cached_own_pp_v35 import CachedOwnPPTracker,CachedOwnPPFloor,correct_cached_own_pp
from cynthia.engine.damage_search_v28 import DamageSearchFloor
from cynthia.battle.borrowed_items_v32 import BorrowedMovesTracker
from cynthia.client.worker import policy_snapshot,restore
from cynthia.data.collect import atomic
from cynthia.eval.simulator import Simulator
from cynthia.eval.policies import Policy
from scripts.audit_live_pressure_v17 import SOURCES
ERRORS=('core_errors','worker_cache_errors','cache_truth_errors','introduced_failures','outside_pp_changes','corrected_pp_errors')

def game(seed,limit):
 counts=collections.Counter();examples=[];decisions=0
 with Simulator() as sim:
  state=sim.call(op='init',seed=[seed&65535,2026,1207,96],p1={'seed':[seed&65535,0,2026,1]},p2={'seed':[seed&65535,0,2026,2]});ts=[CachedOwnPPTracker('p1'),CachedOwnPPTracker('p2')];plain=[BorrowedMovesTracker('p1'),BorrowedMovesTracker('p2')];parents=[DamageSearchFloor(5,1,seed=seed*2+i) for i in range(2)];candidates=[CachedOwnPPFloor(5,1,seed=seed*2+i) for i in range(2)];randoms=[Policy('random',seed*2),Policy('random',seed*2+1)];offsets=[0,0]
  while not state['ended'] and decisions<limit:
   truth=sim.call(op='frame');pending=[]
   for i,view in enumerate(state['views']):
    if decisions>=limit:break
    t=ts[i];p=parents[i];c=candidates[i];delta=view['log'][offsets[i]:];offsets[i]=len(view['log']);request=view['request']
    for tracker in (t,plain[i]):tracker.feed(delta);tracker.update_request(request)
    for policy in (p,c):policy.observe_public(delta,t.own)
    snap=t.snapshot();old=plain[i].snapshot();snap.pop('public_mechanics');old.pop('public_mechanics');counts['core_checks']+=1
    if snap!=old:counts['core_errors']+=1
    if not request or request.get('wait'):continue
    decisions+=1;counts['worker_cache_checks']+=1;cache=t.public_mechanics['private_pp_cache'];restored=restore(policy_snapshot(t))
    if restored.public_mechanics['private_pp_cache']!=cache:counts['worker_cache_errors']+=1
    oracle={mon['name']:mon for mon in truth['sides'][i]['pokemon']}
    for name,moves in cache.items():
     source=t.sides[t.own].pokemon.get(name);real=oracle.get(name)
     if not source or source.transformed or not real:continue
     pp={m['id']:m['pp'] for m in real['moves']}
     for move,value in moves.items():
      if move not in pp:counts['replacement_move_exclusions']+=1;continue
      counts['cache_truth_checks']+=1
      if value!=pp[move]:counts['cache_truth_errors']+=1
    for policy,tracker in ((p,plain[i]),(c,t)):
     policy.speed_memory.start(tracker,request);policy.item_memory.start(tracker,request);policy.damage_memory.start(tracker,request)
    c.rng.setstate(p.rng.getstate());draw=seed*100000+decisions
    try:old=p.build_world(plain[i],request,draw);p.convert_world(old)
    except ValueError as error:counts['baseline_unsupported']+=1;counts['baseline_unsupported:'+str(error)]+=1;old=None
    if old is not None:
     try:
      new=c.build_world(t,request,draw);c.convert_world(new);counts['supported_worlds']+=1
      # Compare the entire candidate frame to exactly the independently
      # projected parent,including unchanged clocks,eligibility and opponents.
      expected=correct_cached_own_pp(copy.deepcopy(old),t)
      for left,right in zip(expected.frame['sides'][0]['pokemon'],new.frame['sides'][0]['pokemon']):
       if left.get('transformed_stats_sampled') and right.get('transformed_stats_sampled'):
        counts['sampled_transform_stat_exclusions']+=1;left['stats']=right['stats']
      if new.frame!=expected.frame or new.sampled_sets!=expected.sampled_sets:counts['outside_pp_changes']+=1
      worker=correct_cached_own_pp(copy.deepcopy(old),restored)
      direct=correct_cached_own_pp(copy.deepcopy(old),t)
      if worker.frame!=direct.frame:counts['worker_cache_errors']+=1
      changed=False
      for before,after in zip(old.frame['sides'][0]['pokemon'],new.frame['sides'][0]['pokemon']):
       for bm,am in zip(before['moves'],after['moves']):
        if max(0,int(bm.get('pp',16)))==max(0,int(am.get('pp',16))):continue
        changed=True;counts['corrected_pp_checks']+=1;real=oracle.get(after.get('name'),{});pp={m['id']:m['pp'] for m in real.get('moves',[])}
        if am['id'] not in pp or am['pp']!=pp[am['id']]:counts['corrected_pp_errors']+=1
      counts['changed_worlds']+=int(changed)
     except (ValueError,TypeError,IndexError) as error:
      counts['introduced_failures']+=1;examples.append({'seed':seed,'turn':t.turn,'side':i,'error':str(error)})
    if any(counts[k] for k in ERRORS):
     examples.append({'seed':seed,'turn':t.turn,'side':i,'counts':dict(counts),'public_log':view['log'],'request':request,'cache':cache});break
    pending.append((i,randoms[i].choose(t,request)))
   if any(counts[k] for k in ERRORS):break
   if decisions>=limit:break
   if not pending:raise RuntimeError('No runnable requests')
   for i,action in pending:state=sim.call(op='choose',side=f'p{i+1}',choice=action.command)
 return {'seed':seed,'decisions':decisions,'counts':dict(counts),'examples':examples}

def main():
 p=argparse.ArgumentParser();p.add_argument('--start-seed',type=int,required=True);p.add_argument('--output',required=True);p.add_argument('--calibration');a=p.parse_args();os.nice(15);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True);package=Path(poke_engine.__file__).parent;assert package.resolve()==TARGET/'poke_engine'
 paths=list(dict.fromkeys(SOURCES+['cynthia/battle/borrowed_items_v32.py','cynthia/engine/cached_own_pp_v35.py','cynthia/engine/damage_search_v28.py','cynthia/engine/conditional_damage_v20.py','cynthia/engine/damage_evidence_v10.py','cynthia/engine/damage_evidence_v11.py','scripts/audit_cached_own_pp_v35b.py','scripts/audit_frame.cjs',str(package/'__init__.py'),str(next(package.glob('*.so')))]));hashes={s:hashlib.sha256((ROOT/s).read_bytes()).hexdigest() for s in paths};assert hashlib.sha256(next(package.glob('*.so')).read_bytes()).hexdigest()=='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c';settings={**vars(a),'minimum_decisions':20000,'minimum_changed_worlds':100,'maximum_decisions':100000,'source_hashes':hashes};config=out/'settings.json'
 if config.exists():assert json.loads(config.read_text())==settings
 else:atomic(config,settings)
 rows=[json.loads(p.read_text()) for p in sorted(out.glob('game_*.json'))];counts=collections.Counter();n=sum(r['decisions'] for r in rows)
 for row in rows:counts.update(row['counts'])
 while (n<20000 or counts['changed_worlds']<100) and n<100000 and not any(counts[k] for k in ERRORS):
  row=game(a.start_seed+len(rows),100000-n);atomic(out/f'game_{row["seed"]:06}.json',row);rows.append(row);n+=row['decisions'];counts.update(row['counts']);print(json.dumps({'games':len(rows),'decisions':n,'changed_worlds':counts['changed_worlds'],'errors':{k:counts[k] for k in ERRORS if counts[k]}}),flush=True)
 unchanged=all(hashlib.sha256((ROOT/s).read_bytes()).hexdigest()==h for s,h in hashes.items());independent=True;calhash=None
 if a.calibration:
  cal=ROOT/a.calibration;cr=json.loads((cal/'report.json').read_text());old=[json.loads(p.read_text()) for p in cal.glob('game_*.json')];calhash=hashlib.sha256((cal/'report.json').read_bytes()).hexdigest();independent=cr['gate_pass'] and cr['source_hashes']==hashes and not ({r['seed']&65535 for r in old}&{r['seed']&65535 for r in rows})
 record={'gate_pass':n>=20000 and counts['changed_worlds']>=100 and not any(counts[k] for k in ERRORS) and unchanged and independent,'scope':'Own-PP-only delta. Inherited unsupported worlds retained separately. No residual-clock/Tera/full-native99/strength claim. Runtime unselected;running V33 unchanged.','decisions':n,'games':len(rows),'counts':dict(counts),'source_hashes':hashes,'source_unchanged':unchanged,'seed_domains_disjoint':independent if a.calibration else None,'calibration_sha256':calhash,'code_version':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'examples':[e for r in rows for e in r['examples']][:10]};atomic(out/'report.json',record);print(json.dumps({k:v for k,v in record.items() if k not in ('source_hashes','examples')},indent=2))
if __name__=='__main__':main()
