"""Paired external benchmark partitions with disjoint seeds and equal per-bot compute.

Every child runs unmodified Foul Play and Cynthia on its own loopback server.
The aggregate retains per-partition provenance and independent server timings.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from cynthia.data.collect import atomic
from cynthia.eval.snow_gate_v133 import tracker_gate_passes
from cynthia.eval.statistics import wilson,paired_interval

ROOT=Path(__file__).resolve().parents[1]
SOURCES=['cynthia/eval/compute.py','scripts/benchmark_snow_parallel_v134.py','scripts/benchmark_snow_child_v134.py','scripts/paired_server_hook_offset.cjs','scripts/register_offset_hook.cjs','cynthia/eval/statistics.py','cynthia/eval/gates.py','cynthia/eval/snow_gate_v133.py','runs/tracker/snow_input_gate_v133.json','cynthia/battle/borrowed_items_v32.py','cynthia/engine/ability_effects_v108.py','cynthia/engine/snow_state_v130.py','cynthia/eval/ability_gate_v106.py','runs/tracker/ability_effects_gate_v106.json','cynthia/eval/supported_input_gate_v63.py','runs/tracker/supported_input_gate_v63.json']


def read(path):
    try:return json.loads(path.read_text())
    except (FileNotFoundError,ValueError):return {}


def main():
    p=argparse.ArgumentParser();p.add_argument('--games',type=int,default=400);p.add_argument('--pair-offset',type=int,default=0);p.add_argument('--purpose',choices=['floor-parity','final-demo','smoke'],default='final-demo');p.add_argument('--partitions',type=int,default=4);p.add_argument('--base-port',type=int,default=8010);p.add_argument('--policy',choices=['supported'],default='supported');p.add_argument('--checkpoint');p.add_argument('--native-target');p.add_argument('--opponent-search-ms',type=int);p.add_argument('--opponent-log-level',choices=['ERROR','INFO','DEBUG'],default='INFO');p.add_argument('--budget-ms',type=int,default=10);p.add_argument('--deadline-ms',type=int,default=100);p.add_argument('--worlds',type=int,default=1);p.add_argument('--adaptive',action='store_true');p.add_argument('--choice',choices=['argmax','weighted'],default='argmax');p.add_argument('--max-seconds',type=int,default=10800);p.add_argument('--output',default='runs/eval/supported_k1_500_vs_foulplay_400.json');a=p.parse_args()
    from cynthia.eval.snow_gate_v133 import tracker_gate_passes
    if not tracker_gate_passes():raise RuntimeError('Corrected tracker gate required before any benchmark')
    if a.pair_offset<0:p.error('Pair offset must be nonnegative')
    if a.partitions<1 or a.games%(2*a.partitions):p.error('Games must be divisible by twice the positive partition count')
    if not tracker_gate_passes():raise RuntimeError('Current-source tracker validation must pass before this benchmark')
    output=ROOT/a.output;directory=output.with_suffix('');directory.mkdir(parents=True,exist_ok=True)
    instance_lock=(directory/'run.lock').open('a')
    try:fcntl.flock(instance_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:raise SystemExit('Aggregate benchmark already running')
    hashes={x:hashlib.sha256((ROOT/x).read_bytes()).hexdigest() for x in SOURCES}
    settings={**vars(a),'source_hashes':hashes,'cpu_decision_workers_per_bot':1,'native_search_threads_per_bot':1,'format':'gen9randombattle'}
    config=directory/'settings.json'
    if config.exists() and read(config)!=settings:raise RuntimeError('Aggregate settings/source changed; use another output')
    atomic(config,settings);started=time.monotonic();per_partition=a.games//a.partitions
    def run(index):
        part=directory/f'partition_{index:02}';report=read(part/'report.json')
        if report.get('games')==per_partition and not report.get('failure') and report.get('source_unchanged'):return index,0
        command=[sys.executable,'-u','scripts/benchmark_snow_child_v134.py','--policy',a.policy,'--games',str(per_partition),'--pair-offset',str(a.pair_offset+index*per_partition//2),'--port',str(a.base_port+index),'--budget-ms',str(a.budget_ms),'--deadline-ms',str(a.deadline_ms),'--worlds',str(a.worlds),'--choice',a.choice,'--max-seconds',str(a.max_seconds),'--output',str(part)]
        command.extend(['--opponent-log-level',a.opponent_log_level])
        if a.opponent_search_ms is not None:command.extend(['--opponent-search-ms',str(a.opponent_search_ms)])
        if a.adaptive:command.append('--adaptive')
        if a.native_target:command.extend(['--native-target',a.native_target])
        if a.checkpoint:command.extend(['--checkpoint',a.checkpoint])
        with (directory/f'partition_{index:02}.log').open('a') as log:
            code=subprocess.run(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT).returncode
        return index,code
    with ThreadPoolExecutor(max_workers=a.partitions) as pool:exits=dict(pool.map(run,range(a.partitions)))
    results=[];partitions=[];pairs={};seen=set();timing={};failures=[];source_unchanged=True
    for index in range(a.partitions):
        part=directory/f'partition_{index:02}';report=read(part/'report.json');schedule=[]
        if (part/'schedule.jsonl').exists():schedule=[json.loads(l) for l in (part/'schedule.jsonl').read_text().splitlines()]
        by_room={s['room']:s for s in schedule};scores=[]
        for row in report.get('results',[]):
            fixture=by_room.get(row['battle_id'])
            if fixture is None:raise RuntimeError('Completed battle lacks a fixture')
            identity=(fixture['pair'],fixture['swapped'])
            if identity in seen:raise RuntimeError('Duplicate paired fixture across benchmark partitions')
            seen.add(identity);score={'win':1.,'tie':.5,'loss':0.}[row['result']]
            pairs.setdefault(fixture['pair'],[]).append((fixture,score));scores.append(score)
            results.append({**row,'partition':index,'pair':fixture['pair'],'swap':fixture['swapped'],'fixture':fixture})
        source_unchanged &= report.get('source_unchanged',False)
        if exits[index] or report.get('failure'):failures.append({'partition':index,'exit_code':exits[index],'failure':report.get('failure')})
        partitions.append({'index':index,'report':str(part/'report.json'),'games':report.get('games',0),'code_version':report.get('code_version'),'settings':report.get('settings'),
                           'equal_compute_verified':report.get('equal_compute_verified',False),'aggregate_compute_audit':report.get('aggregate_compute_audit',{}),'crashes':report.get('crashes',0),'game_timeouts':report.get('game_timeouts',0),'candidate_budget_overruns':report.get('candidate_budget_overruns',0),'choice_errors':report.get('choice_errors',0),'candidate_decision_timeouts':report.get('candidate_decision_timeouts',0)})
        for player,item in report.get('server_decision_timing',{}).items():
            merged=timing.setdefault(player,{'count':0,'seconds_sum':0.,'max_seconds':0.})
            merged['count']+=item['count'];merged['seconds_sum']+=(item['mean_seconds'] or 0)*item['count'];merged['max_seconds']=max(merged['max_seconds'],item['max_seconds'] or 0)
    pair_scores=[]
    for pair,entries in pairs.items():
        if len(entries)!=2:continue
        if {x[0]['swapped'] for x in entries}!={False,True}:raise RuntimeError('Pair lacks a side swap')
        if entries[0][0]['team_hashes']!=entries[1][0]['team_hashes'] or entries[0][0]['battle_seed']!=entries[1][0]['battle_seed']:raise RuntimeError('Paired teams or battle seed changed')
        pair_scores.append(sum(score for _,score in entries)/2)
    for item in timing.values():item['mean_seconds']=item['seconds_sum']/item['count'] if item['count'] else None
    wins=sum(r['result']=='win' for r in results);losses=sum(r['result']=='loss' for r in results);ties=sum(r['result']=='tie' for r in results);n=len(results)
    source_unchanged &= all(hashlib.sha256((ROOT/x).read_bytes()).hexdigest()==h for x,h in hashes.items())
    complete=set(pairs)==set(range(a.pair_offset,a.pair_offset+a.games//2)) and n==a.games and len(pair_scores)==a.games//2 and len(seen)==a.games and not failures and source_unchanged
    score=(wins+.5*ties)/n if n else None
    compute_verified=all(p['equal_compute_verified'] for p in partitions)
    record={'equal_compute_verified':compute_verified,'purpose':a.purpose,'opponent':'Foul Play, unmodified external executables','candidate':a.policy,'code_version':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
            'settings':settings,'games':n,'wins':wins,'losses':losses,'ties':ties,'score':score,'ci95_wilson':wilson(wins,losses,ties),'ci95_paired':paired_interval(pair_scores),
            'paired_seeds':True,'sides_swapped':True,'seeds':sorted(pairs),'completed_pairs':len(pair_scores),'unique_fixture_count':len(seen),
            'average_turns':sum(int(r['turns']) for r in results)/n if n else None,'server_decision_timing':timing,'crashes':sum(x['crashes'] for x in partitions),
            'candidate_budget_overruns':sum(x['candidate_budget_overruns'] for x in partitions),'choice_errors':sum(x['choice_errors'] for x in partitions),
            'game_timeouts':sum(x['game_timeouts'] for x in partitions),'candidate_decision_timeouts':sum(x['candidate_decision_timeouts'] for x in partitions),
            'source_unchanged':source_unchanged,'complete':complete,'full_400_game_gate':complete and n>=400 and compute_verified,'verdict':('SUCCESS' if score>=.5 else 'NOT YET') if complete and n>=400 else 'INCOMPLETE / SMOKE ONLY',
            'seconds_this_attempt':time.monotonic()-started,'failures':failures,'partitions':partitions,'results':results}
    record['full_400_game_gate'] &= not any(record[key] for key in ('crashes','game_timeouts','candidate_decision_timeouts','candidate_budget_overruns','choice_errors'))
    record['diagnostic_benchmark_explicitly_requested']=True
    record['internal_promotion_gates_cleared_by_this_benchmark']=False
    record['external_better_than_foulplay_gate_pass']=bool(record['full_400_game_gate'] and score>=.55 and record['ci95_paired'][0]>.5 and not record['crashes'] and not record['game_timeouts'] and not record['candidate_decision_timeouts'])
    if not compute_verified:record['verdict']='INELIGIBLE / AGGREGATE COMPUTE UNVERIFIED'
    record['release_promotion_gate_pass']=False
    record['release_note']='Diagnostic benchmark requested after mechanics audit; all existing internal/strength/native correctness promotion gates remain independently required.'
    atomic(output,record);print(json.dumps({k:v for k,v in record.items() if k not in ('settings','partitions','results','seeds')},indent=2))
    if not complete:raise SystemExit(1)

if __name__=='__main__':main()
