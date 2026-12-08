"""Independent labels for finite-pool per-entry identity hypothesis support."""
import argparse,collections,hashlib,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];TARGET=ROOT/'runs/engine/versions/struggle_pr29';sys.path.insert(0,str(TARGET))
import poke_engine
from cynthia.battle.tracker import Tracker,to_id
from cynthia.client.worker import policy_snapshot,restore
from cynthia.data.collect import atomic
from cynthia.engine.appearance_episodes_v31 import AppearanceEpisodeTracker,AppearanceEpisodeFloor,episode_model,episode_inference_view
from cynthia.engine.live_pressure_v17 import LivePressureMovesFloor
from cynthia.engine.worlds import canonical
from cynthia.eval.simulator import Simulator
from cynthia.eval.policies import Policy
from scripts.audit_conditional_origins_v15b import key
from scripts.audit_live_pressure_v17 import SOURCES as PARENT_SOURCES
ERRORS=('core_mismatches','worker_model_mismatches','false_refutations','missing_true_form','missing_true_role','introduced_world_failures','unresolved_targeted_failures','own_state_changes','neutral_world_changes')

class EpisodeSimulator(Simulator):
 def __enter__(self):
  self.proc=subprocess.Popen(['node',str(ROOT/'scripts/simulator_episodes_v31b.cjs')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True);return self

def signature(model):
 if model is None:return None
 return {'serials':[e['serial'] for e in model['episodes']],'forms':{s:sorted(repr(key(c)) for c,w in entries) for s,entries in model['forms'].items()},'moves':sorted(model['evidence'].moves),'item':model['evidence'].item,'ability':model['evidence'].ability,'tera':model['evidence'].tera_type}

def game(seed,limit):
 counts=collections.Counter();examples=[];decisions=0;seen=[set(),set()]
 with EpisodeSimulator() as sim:
  state=sim.call(op='init',seed=[seed&65535,2026,1207,95],p1={'seed':[seed&65535,0,2026,1]},p2={'seed':[seed&65535,0,2026,2]});ts=[AppearanceEpisodeTracker('p1'),AppearanceEpisodeTracker('p2')];plain=[Tracker('p1'),Tracker('p2')];parents=[LivePressureMovesFloor(5,1,seed=seed*2+i) for i in range(2)];policies=[AppearanceEpisodeFloor(5,1,seed=seed*2+i) for i in range(2)];randoms=[Policy('random',seed*2),Policy('random',seed*2+1)];offsets=[0,0]
  while not state['ended'] and decisions<limit:
   pending=[];truth=sim.call(op='episode_truth')
   for i,view in enumerate(state['views']):
    t=ts[i];delta=view['log'][offsets[i]:];offsets[i]=len(view['log']);request=view['request'];parent=parents[i];policy=policies[i]
    for p in (parent,policy):p.observe_public(delta,t.own)
    for tracker in (t,plain[i]):tracker.feed(delta);tracker.update_request(request)
    snapshot=t.snapshot();snapshot.pop('public_mechanics');counts['core_checks']+=1
    if snapshot!=plain[i].snapshot():counts['core_mismatches']+=1
    if not request or request.get('wait'):continue
    decisions+=1;model=episode_model(t);counts['worker_model_checks']+=1
    if signature(model)!=signature(episode_model(restore(policy_snapshot(t)))):counts['worker_model_mismatches']+=1
    if model:
     counts['modeled_decisions']+=1;foe='p2' if t.own=='p1' else 'p1'
     for ep in model['episodes']:
      if ep['serial'] in seen[i]:continue
      seen[i].add(ep['serial']);counts['distinct_refutations']+=1;label=next((x for x in truth if x['side']==foe and x['serial']==ep['serial']),None)
      if label is None or label['shown_name']!=ep['name']:raise RuntimeError('Oracle entry serial/name mismatch')
      original=dict(label['set']);original.update(species=canonical(original['species']),item=to_id(original.get('item','')),ability=to_id(original['ability']),moves=[to_id(m) for m in original['moves']],tera_type=original['teraType'])
      if original['ability']!='illusion':counts['false_refutations']+=1
      if original['species'] not in model['forms']:counts['missing_true_form']+=1
      if not any(key(c)==key(original) for c,w in model['forms'].get(original['species'],[])):counts['missing_true_role']+=1
     if any(counts[k] for k in ERRORS):
      if len(examples)<5:examples.append({'kind':'support','seed':seed,'turn':t.turn,'side':i,'model':signature(model),'oracle_entries':truth,'public_log':view['log']})
      break
    for p in (parent,policy):p.speed_memory.start(t,request);p.item_memory.start(t,request)
    draw=seed*100000+decisions;policy.rng.setstate(parent.rng.getstate());old=None;old_error=None
    try:old=parent.build_world(t,request,draw);parent.convert_world(old)
    except ValueError as error:old_error=str(error);counts['parent_unsupported']+=1
    try:
     new=policy.build_world(t,request,draw);policy.convert_world(new);counts['native_world_checks']+=1
     if old_error:counts['resolved_parent_failures']+=1
     if old is not None:
      if old.frame['sides'][0]!=new.frame['sides'][0]:counts['own_state_changes']+=1
      if model is None and (old.frame!=new.frame or old.sampled_sets!=new.sampled_sets):counts['neutral_world_changes']+=1
    except ValueError as error:
     if old_error:
      counts['inherited_world_failures']+=1
      if model and any(ep['species'] in old_error for ep in model['episodes']):counts['unresolved_targeted_failures']+=1
     else:counts['introduced_world_failures']+=1
     if len(examples)<5:examples.append({'kind':'world','seed':seed,'turn':t.turn,'side':i,'old_error':old_error,'new_error':str(error),'model':signature(model),'public_log':view['log']})
    if any(counts[k] for k in ERRORS):break
    pending.append((i,randoms[i].choose(t,request)))
   if any(counts[k] for k in ERRORS):break
   if not pending:raise RuntimeError('No runnable request')
   for i,a in pending:state=sim.call(op='choose',side=f'p{i+1}',choice=a.command)
 return {'seed':seed,'decisions':decisions,'counts':dict(counts),'examples':examples}

def main():
 p=argparse.ArgumentParser();p.add_argument('--start-seed',type=int,required=True);p.add_argument('--output',required=True);p.add_argument('--decisions',type=int,default=20000);p.add_argument('--minimum-refutations',type=int,default=20);p.add_argument('--calibration');a=p.parse_args();out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True);package=Path(poke_engine.__file__).parent;assert package.resolve()==(TARGET/'poke_engine').resolve()
 paths=list(dict.fromkeys(PARENT_SOURCES+['cynthia/engine/appearance_episodes_v31.py','scripts/audit_appearance_episodes_v31b.py','scripts/episode_truth_v31b.cjs','scripts/simulator_episodes_v31b.cjs',str(package/'__init__.py'),str(next(package.glob('*.so')))]));hashes={s:hashlib.sha256((ROOT/s).read_bytes()).hexdigest() for s in paths};settings={**vars(a),'source_hashes':hashes,'maximum_decisions':100000};config=out/'settings.json'
 if config.exists() and json.loads(config.read_text())!=settings:raise RuntimeError('Audit source/settings changed')
 atomic(config,settings);rows=[json.loads(p.read_text()) for p in sorted(out.glob('game_*.json'))];n=sum(r['decisions'] for r in rows);counts=collections.Counter()
 for r in rows:counts.update(r['counts'])
 while (n<a.decisions or counts['distinct_refutations']<a.minimum_refutations) and n<100000 and not any(counts[k] for k in ERRORS):
  r=game(a.start_seed+len(rows),100000-n);atomic(out/f'game_{r["seed"]:06}.json',r);rows.append(r);n+=r['decisions'];counts.update(r['counts']);print(json.dumps({'games':len(rows),'decisions':n,'refutations':counts['distinct_refutations'],'resolved_parent_failures':counts['resolved_parent_failures'],'errors':{k:counts[k] for k in ERRORS if counts[k]}}),flush=True)
 unchanged=all(hashlib.sha256((ROOT/s).read_bytes()).hexdigest()==h for s,h in hashes.items());independent=True;calhash=None
 if a.calibration:
  cal=ROOT/a.calibration;prior=json.loads((cal/'report.json').read_text());calhash=hashlib.sha256((cal/'report.json').read_bytes()).hexdigest();old=[json.loads(p.read_text()) for p in cal.glob('game_*.json')];independent=prior['gate_pass'] and prior['source_hashes']==hashes and not ({r['seed']&65535 for r in old}&{r['seed']&65535 for r in rows})
 record={'gate_pass':n>=a.decisions and counts['distinct_refutations']>=a.minimum_refutations and not any(counts[k] for k in ERRORS) and unchanged and independent,'scope':'Conditional finite-pool per-entry identity support and native world construction. Empirical absence is not public identity proof. Existing parent native gaps remain separately documented; no complete belief/native99%/strength pass. Truth is audit labels only.','decisions':n,'games':len(rows),'counts':dict(counts),'source_hashes':hashes,'source_unchanged':unchanged,'seed_domains_disjoint':independent if a.calibration else None,'calibration_sha256':calhash,'code_version':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'examples':[e for r in rows for e in r['examples']][:20]};atomic(out/'report.json',record);print(json.dumps({k:v for k,v in record.items() if k not in ('source_hashes','examples')},indent=2))

if __name__=='__main__':main()
