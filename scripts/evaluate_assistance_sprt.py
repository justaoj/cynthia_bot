"""Precommitted paired SPRT; no game starts after a stopping pair.

Two games of a pair run concurrently, below the hardware-derived ceiling of3.
Waiting for each pair uses exact stopping without speculative extra games.
"""
import argparse,fcntl,json,os,subprocess,time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.assistance_protocol import ROOT,CHECKPOINT,NATIVE_SHA,core_limit,digest,paired_sprt
from cynthia.eval.statistics import paired_interval,wilson
CONFIG={};CREATED=[];FIXTURES=[]
from cynthia.eval.simulator import Simulator
class RecordingSimulator(Simulator):
    def call(self,**query):
        result=super().call(**query)
        if query.get('op')=='init':
            import hashlib
            FIXTURES.append(dict(team_hashes=[hashlib.sha256(json.dumps(v['request']['side']['pokemon'],sort_keys=True).encode()).hexdigest() for v in result['views']],battle_seed=query['seed'],team_seeds=[query['p1']['seed'],query['p2']['seed']]))
        return result

def initialize(config):
    global CONFIG
    CONFIG=config

def factory(kind,seed):
    from cynthia.learn.assistance_remote import RemoteAssistant
    p=RemoteAssistant(kind,CONFIG['checkpoint'],CONFIG['budget_ms'],4,seed);CREATED.append((kind,p));return p

def play(task):
    from scripts import evaluate as base
    from cynthia.eval.simultaneous_v67 import game
    from cynthia.engine.ability_effects_v108 import AbilityMovesTracker
    base.make_policy=factory;base.Tracker=AbilityMovesTracker;base.Simulator=RecordingSimulator;CREATED.clear();FIXTURES.clear()
    try:
        try:r=game(task)
        except Exception as e:r=dict(seed=task[0],swap=task[1],winner=None,turns=0,crashes=1,timeouts=int(isinstance(e,TimeoutError)),score=None,error=repr(e))
        r.update(fixture={**FIXTURES[0],'candidate_side':'p2' if task[1] else 'p1'} if FIXTURES else None,code_version=CONFIG['code_version'],policy_native_identities={k:p.native_identity for k,p in CREATED},component_metrics={k:p.component_metrics for k,p in CREATED})
        return r
    finally:
        for k,p in CREATED:p.close()
        CREATED.clear()

def source_hashes():
    # Hash current files directly; no source-copy/frozen-worktree operation.
    paths=list((ROOT/'cynthia').rglob('*.py'))+[ROOT/'scripts/evaluate_assistance_sprt.py',ROOT/'scripts/assistance_worker.py',ROOT/'scripts/simulator.cjs',ROOT/'scripts/evaluate.py',ROOT/CHECKPOINT]
    return {str(p.relative_to(ROOT)):digest(p) for p in paths}

def summarize(rows,config,elapsed):
    valid=[r for r in rows if r['score'] is not None];wins=sum(r['score']==1 for r in valid);losses=sum(r['score']==0 for r in valid);ties=sum(r['score']==.5 for r in valid)
    pairs=[]
    for seed in sorted({r['seed'] for r in rows}):
        group=[r for r in valid if r['seed']==seed]
        if len(group)==2:pairs.append(sum(r['score'] for r in group)/2)
    sprt=paired_sprt(pairs);ops=dict(crashes=sum(r['crashes'] for r in rows),timeouts=sum(r['timeouts'] for r in rows),budget_overruns=sum(m['budget_overruns'] for r in rows for m in r['component_metrics'].values()))
    unchanged=all(digest(ROOT/p)==h for p,h in config['source_hashes'].items())
    return dict(finished=True,candidate=config['candidate'],opponent=config['opponent'],games=len(valid),attempts=len(rows),wins=wins,losses=losses,ties=ties,score=(wins+.5*ties)/len(valid) if valid else None,ci95_paired=paired_interval(pairs),ci95_wilson=wilson(wins,losses,ties),ci_interpretation='descriptive at sequential stopping, not fixed-sample coverage',sprt=sprt,operations=ops,source_unchanged=unchanged,internal_gate_pass=sprt['decision']=='accept_h1' and not any(ops.values()) and unchanged,settings=config,elapsed_seconds=elapsed,results=rows)

def run(candidate,opponent,budget_ms,offset,output,position_proof):
    out=ROOT/output;out.parent.mkdir(exist_ok=True,parents=True)
    if out.exists():return json.loads(out.read_text())
    lock=out.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    cores,cap=core_limit();config=dict(candidate=candidate,opponent=opponent,budget_ms=budget_ms,worlds=4,pair_offset=offset,max_games=800,checkpoint=CHECKPOINT,performance_cores=cores,parallel_game_limit=cap,parallel_games=min(2,cap),native_threads_each=1,decision_workers_each=1,wall_guard_ms=max(1000,2*budget_ms),position_proof=position_proof,source_hashes=source_hashes(),code_version=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip())
    gate=json.loads((ROOT/position_proof).read_text());assert gate['verified'] and gate['candidate']==candidate and gate['passes_position_gate'],'Position gate failed'
    settings=out.with_suffix('.settings.json')
    if settings.exists():
        prior=json.loads(settings.read_text());config['code_version']=prior['code_version'];assert prior==config,'Settings/source changed'
    else:atomic(settings,config)
    journal=out.with_suffix('.games.jsonl');rows=[json.loads(x) for x in journal.read_text().splitlines()] if journal.exists() else []
    assert len({(r['seed'],r['swap']) for r in rows})==len(rows)
    started=time.time()
    with ProcessPoolExecutor(max_workers=min(2,cap),initializer=initialize,initargs=(config,)) as pool,journal.open('a') as stream:
        for seed in range(offset,offset+400):
            group=[r for r in rows if r['seed']==seed]
            if len(group)<2:
                tasks=[(seed,swap,candidate,opponent) for swap in (False,True) if not any(r['swap']==swap for r in group)]
                futures=[pool.submit(play,t) for t in tasks]
                for future in futures:
                    row=future.result();stream.write(json.dumps(row,default=list)+'\n');stream.flush();rows.append(row)
            valid=[r for r in rows if r['score'] is not None]
            pairs=[sum(r['score'] for r in valid if r['seed']==s)/2 for s in range(offset,seed+1) if sum(r['seed']==s for r in valid)==2]
            stop=paired_sprt(pairs);failed=any(r['crashes'] or r['timeouts'] or any(m['budget_overruns'] for m in r['component_metrics'].values()) for r in rows)
            atomic(out.with_suffix('.progress.json'),dict(games=len(rows),max_games=800,sprt=stop,operational_failure=failed,finished=False))
            if failed or stop['decision']!='continue':break
    report=summarize(rows,config,time.time()-started);atomic(out,report);return report

def main():
    p=argparse.ArgumentParser();p.add_argument('--candidate',required=True);p.add_argument('--opponent',default='floor');p.add_argument('--budget-ms',type=int,choices=[100,500],required=True);p.add_argument('--pair-offset',type=int,required=True);p.add_argument('--output',required=True);p.add_argument('--position-proof',required=True);a=p.parse_args()
    r=run(a.candidate,a.opponent,a.budget_ms,a.pair_offset,a.output,a.position_proof);print(json.dumps({k:v for k,v in r.items() if k not in ('results','settings')}),flush=True)
if __name__=='__main__':main()
