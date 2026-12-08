"""Resumable paired-seed local evaluations, using player views only."""
import argparse
import fcntl
from concurrent.futures import ProcessPoolExecutor
import json
import subprocess
import time
from pathlib import Path
from cynthia.battle.tracker import Tracker
from cynthia.eval.policies import Policy
from cynthia.eval.simulator import Simulator,ROOT
from cynthia.eval.statistics import wilson,paired_interval,promote


def make_policy(spec,seed):
    if spec.startswith('learning:'):
        from cynthia.search.uct import LearningSearch
        _,budget,worlds,path=spec.split(':',3)
        return LearningSearch(ROOT/path,int(budget),int(worlds),seed)
    if spec.startswith('weighted:'):
        from cynthia.learn.action_beliefs import ActionWeightedFloor
        _,budget,worlds,path=spec.split(':',3)
        return ActionWeightedFloor(ROOT/path,int(budget),int(worlds),seed)
    if spec.startswith('floor:'):
        from cynthia.engine.floor import FloorPolicy
        _,budget,worlds,mode,choice=spec.split(':')
        return FloorPolicy(int(budget),int(worlds),mode=='adaptive',choice,seed)
    if spec.startswith('learned:'):
        from cynthia.learn.inference import NeuralPolicy
        return NeuralPolicy(ROOT/spec.partition(':')[2],seed)
    return Policy(spec,seed)


def game(task):
    seed,swap,one,two=task
    policies=[make_policy(two if swap else one,seed*2),make_policy(one if swap else two,seed*2+1)]
    trackers=[Tracker('p1'),Tracker('p2')];offsets=[0,0];times=[[],[]];diagnostics=[[],[]]
    # Fixed team seeds and battle seed; agents alone exchange sides in the second game.
    first={'seed':[seed&65535,(seed>>16)&65535,2026,1]}
    second={'seed':[seed&65535,(seed>>16)&65535,2026,2]}
    result={'seed':seed,'swap':swap,'winner':None,'turns':0,'crashes':0,'timeouts':0,'decision_seconds':[]}
    try:
        with Simulator() as sim:
            state=sim.call(op='init',seed=[seed&65535,(seed>>16)&65535,7,6],p1=first,p2=second)
            choices=0
            while not state['ended']:
                if choices>5000:raise TimeoutError('5000-choice limit')
                pending=[]
                for i,view in enumerate(state['views']):
                    request=view['request']
                    delta=view['log'][offsets[i]:]
                    if hasattr(policies[i],'observe_public'):policies[i].observe_public(delta,trackers[i].own)
                    trackers[i].feed(delta);offsets[i]=len(view['log'])
                    trackers[i].update_request(request)
                    if not request or request.get('wait'):continue
                    start=time.perf_counter();a=policies[i].choose(trackers[i],request);times[i].append(time.perf_counter()-start)
                    if hasattr(policies[i],'last_diagnostics'):diagnostics[i].append(dict(policies[i].last_diagnostics))
                    pending.append((i,a))
                if not pending:raise RuntimeError('No requests before battle end')
                for i,a in pending:
                    state=sim.call(op='choose',side='p'+str(i+1),choice=a.command);choices+=1
            result.update(winner=state['winner'],turns=state['turn'])
            result['score']=.5 if not state['winner'] else int(state['winner']==('Cynthia 2' if swap else 'Cynthia 1'))
    except Exception as e:
        result['crashes']=1;result['error_type']=type(e).__name__;result['error']=str(e)
        result['timeouts']=int(isinstance(e,TimeoutError));result['score']=None
    result['checkpoint_feature_compatibility']={spec:getattr(policy,'feature_compatibility',getattr(getattr(policy,'neural',None),'feature_compatibility',[])) for spec,policy in zip((two,one) if swap else (one,two),policies)}
    result['decision_seconds']=[x for group in times for x in group]
    result['policy_timings']={spec:{'count':len(times[i]),'sum':sum(times[i]),'max':max(times[i],default=0)} for i,spec in enumerate((two,one) if swap else (one,two))}
    result['search_diagnostics']={spec:{'decisions':len(diagnostics[i]),'native_visits':sum(d.get('native_visits',0) for d in diagnostics[i]),'native_ms_requested':sum(d.get('native_ms_requested',0) for d in diagnostics[i]),'world_errors':[e for d in diagnostics[i] for e in d.get('world_errors',[])][:20],'error_contexts':[e for d in diagnostics[i] for e in d.get('error_contexts',[])][:3],'fallbacks':sum(bool(d.get('fallback_reason')) for d in diagnostics[i])} for i,spec in enumerate((two,one) if swap else (one,two)) if diagnostics[i]}
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--one',default='maxdamage');p.add_argument('--two',default='random');p.add_argument('--games',type=int,default=400);p.add_argument('--workers',type=int,default=2);p.add_argument('--output',default='runs/eval/maxdamage_vs_random.json')
    a=p.parse_args()
    if a.games%2:p.error('Games must be even for paired seeds')
    out=ROOT/a.output;log=out.with_suffix('.games.jsonl');out.parent.mkdir(parents=True,exist_ok=True)
    instance_lock=out.with_suffix('.lock').open('a')
    try:fcntl.flock(instance_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:raise SystemExit('Evaluation output already has a running job')
    previous=[json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []
    identities=[(r['seed'],r['swap']) for r in previous]
    if len(set(identities))!=len(identities):raise RuntimeError('Duplicate paired-seed records: quarantine this journal')
    if any(seed<0 or seed>=a.games//2 or not isinstance(swap,bool) for seed,swap in identities):raise RuntimeError('Unexpected paired-seed records')
    done=set(identities);tasks=[(s,swap,a.one,a.two) for s in range(a.games//2) for swap in (False,True) if (s,swap) not in done]
    start=time.monotonic()
    code_version=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    import hashlib
    source_paths=['scripts/evaluate.py','scripts/simulator.cjs','cynthia/battle/tracker.py','cynthia/battle/actions.py','cynthia/eval/policies.py','cynthia/eval/simulator.py','cynthia/eval/statistics.py','cynthia/learn/inference.py','cynthia/learn/model.py','cynthia/learn/features.py','data/dex_gen9.json','cynthia/learn/features_v2.py','cynthia/learn/model_v2.py','cynthia/beliefs/evidence.py','cynthia/beliefs/model.py','data/dex_features_v2.json','data/sets_gen9.json','data/tracker_feature_compatibility.json']
    source_paths.extend(['cynthia/engine/floor.py','cynthia/engine/worlds.py','cynthia/engine/convert.py','cynthia/engine/time_manager.py','data/dex_engine.json'])
    source_paths.extend(spec.partition(':')[2] for spec in (a.one,a.two) if spec.startswith('learned:'))
    if any(s.startswith(('learning:','weighted:')) for s in (a.one,a.two)):
        source_paths.extend(['cynthia/search/view.py','cynthia/search/uct.py','cynthia/learn/action_beliefs.py'])
        source_paths.extend(spec.split(':',3)[3] for spec in (a.one,a.two) if spec.startswith(('learning:','weighted:')))
    source_hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in source_paths}
    config=out.with_suffix('.settings.json');settings={'one':a.one,'two':a.two,'games':a.games,'workers':a.workers,'source_hashes':source_hashes}
    if config.exists() and json.loads(config.read_text())!=settings:raise RuntimeError('Evaluation provenance changed: use a new output filename')
    config.write_text(json.dumps(settings,indent=2)+'\n')
    with ProcessPoolExecutor(max_workers=a.workers) as pool,log.open('a') as f:
        for r in pool.map(game,tasks):
            f.write(json.dumps(r)+'\n');f.flush();previous.append(r)
    results=previous;valid=[r for r in results if r['score'] is not None]
    wins=sum(r['score']==1 for r in valid);losses=sum(r['score']==0 for r in valid);ties=sum(r['score']==.5 for r in valid)
    pairs=[]
    for seed in range(a.games//2):
        rows=[r for r in valid if r['seed']==seed]
        if len(rows)==2:pairs.append(sum(r['score'] for r in rows)/2)
    timing=[v for r in results for v in r.pop('decision_seconds')]
    record={'opponent':a.two,'candidate':a.one,'games':len(valid),'attempted_games':len(results),'wins':wins,'losses':losses,'ties':ties,
            'score':(wins+.5*ties)/len(valid) if valid else None,'ci95_wilson':wilson(wins,losses,ties),'ci95_paired':paired_interval(pairs),
            'paired_seeds':True,'sides_swapped':True,'seeds':list(range(a.games//2)),'equal_compute':True,
            'settings':{'workers':a.workers,'processes_per_player':1,'native_search_budgets_ms':[int(s.split(':')[1]) if s.startswith(('floor:','learning:','weighted:')) else 0 for s in (a.one,a.two)],'baseline_unused_compute':'Random/maxdamage/learned return immediately; equal one CPU lane per player','policies':[a.one,a.two],'format':'gen9randombattle','artificial_delay':0},
            'crashes':sum(r['crashes'] for r in results),'timeouts':sum(r['timeouts'] for r in results),
            'average_turns':sum(r['turns'] for r in valid)/len(valid) if valid else None,
            'mean_decision_seconds':sum(timing)/len(timing) if timing else None,'max_decision_seconds':max(timing,default=None),
            'code_version':code_version,'source_hashes':source_hashes,'source_unchanged':all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in source_hashes.items()),'seconds_this_run':time.monotonic()-start,
            'results':results,'purpose':'Experimental search comparison; Phase 4 mechanics gate remains FAILED'}
    record['promotion_gate_pass']=promote(record) and record['source_unchanged']
    out.write_text(json.dumps(record,indent=2)+'\n');print(json.dumps({k:v for k,v in record.items() if k not in ('results','seeds')},indent=2))


if __name__=='__main__':main()
