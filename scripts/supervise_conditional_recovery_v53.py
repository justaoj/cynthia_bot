"""Supervise captured opponent exceptions without modifying either agent.

Interrupted attempts are retained, replayed from the completed prefix and
reported separately. No interrupted match is awarded as a synthetic win.
"""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shlex
import signal
import subprocess
import sys
import time
from datetime import datetime,timezone
from cynthia.data.collect import atomic
from cynthia.eval.statistics import paired_interval

ROOT=Path(__file__).resolve().parents[1]


def read(path):
    try:return json.loads(path.read_text())
    except (FileNotFoundError,ValueError):return {}


def lines(path):
    result=[]
    if path.exists():
        for line in path.read_text().splitlines():
            try:result.append(json.loads(line))
            except ValueError:pass
    return result


def controllers(script,output):
    matches=[]
    for line in subprocess.check_output(['ps','-axo','pid=,command='],text=True).splitlines():
        fields=line.strip().split(None,1)
        if len(fields)!=2 or not fields[0].isdigit():continue
        first=fields[1].split(None,1)[0]
        if Path(first).name not in {'Python','python3'}:continue
        try:args=shlex.split(fields[1])
        except ValueError:continue
        if not args or Path(args[0]).name not in {'Python','python3'} or script not in args[1:3] or '--output' not in args:continue
        if (ROOT/args[args.index('--output')+1]).resolve()==output.resolve():matches.append(int(fields[0]))
    return matches


def completed(directory):
    result={};attempts={}
    for path in sorted(directory.glob('client_attempt_*.jsonl')):
        attempt=str(int(path.stem.split('_')[-1]))
        for row in lines(path):result[row['battle_id']]=row;attempts[row['battle_id']]=attempt
    return result,attempts


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--max-restarts',type=int,default=3);a=p.parse_args()
    output=ROOT/a.output;directory=output.with_suffix('');settings=read(directory/'settings.json')
    if not settings:raise RuntimeError('Start the benchmark before attaching supervision')
    lock=(directory/'supervisor.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    initial_directory_time=getattr(directory.stat(),'st_birthtime',None)
    source_digest=hashlib.sha256(Path(__file__).read_bytes()).hexdigest();state=read(directory/'supervision.json') or {'events':[],'handled_logs':[],'finished':False}
    processes=[];first_seen={};per_partition=settings['games']//settings['partitions']
    # Import the already documented first supervised restart, if present.
    for index in range(settings['partitions']):
        part=directory/f'partition_{index:02}';legacy=read(part/'runtime_observations.json');key=f'{index}:foulplay_attempt_001.log'
        if legacy.get('failed_attempt_count') and key not in state['handled_logs']:
            state['handled_logs'].append(key);state['events'].append({'partition':index,'log':'foulplay_attempt_001.log','room':legacy['affected_match'],'request':legacy.get('last_stalled_request'),'completed_prefix':legacy['completed_prefix'],'exception_log_occurrences':legacy['exception_log_occurrences'],'action':'supervised restart','legacy_observation':str(part/'runtime_observations.json')})
    def save():atomic(directory/'supervision.json',state)
    while True:
        save();all_complete=True
        for index in range(settings['partitions']):
            part=directory/f'partition_{index:02}';rows,_=completed(part);report=read(part/'report.json')
            if len(rows)<per_partition or report.get('games')!=per_partition:all_complete=False
            for log in sorted(part.glob('foulplay_attempt_*.log')):
                text=log.read_text();key=f'{index}:{log.name}'
                if key in state['handled_logs'] or not any(x in text for x in ('ZeroDivisionError:','PanicException:')):continue
                events=lines(part/'decision_events.jsonl');latest=events[-1] if events else {};identity=(latest.get('room'),latest.get('rqid'),latest.get('at'))
                if key not in first_seen:first_seen[key]=(time.monotonic(),identity)
                since,previous=first_seen[key]
                if time.monotonic()-since<5:continue
                if identity!=previous or len(rows)>=per_partition:
                    state['handled_logs'].append(key);state['events'].append({'partition':index,'log':log.name,'action':'exception observed; match continued','exception_log_occurrences':text.count('ZeroDivisionError:')+text.count('PanicException:')});continue
                count=sum(e['partition']==index and e['action']=='supervised restart' for e in state['events'])
                if count>=a.max_restarts:raise RuntimeError('Bounded unmodified-opponent restart limit reached')
                pids=controllers('scripts/benchmark_conditional_recovery_child_v53.py',part)
                if len(pids)!=1:raise RuntimeError('Cannot uniquely identify affected benchmark controller')
                event={'partition':index,'log':log.name,'room':latest.get('room'),'request':latest.get('rqid'),'completed_prefix':len(rows),'exception_log_occurrences':text.count('ZeroDivisionError:')+text.count('PanicException:'),'action':'supervised restart'}
                state['handled_logs'].append(key);state['events'].append(event);save();os.kill(pids[0],signal.SIGINT)
                for _ in range(450):
                    if not controllers('scripts/benchmark_conditional_recovery_child_v53.py',part):break
                    time.sleep(.1)
                else:raise RuntimeError('Affected controller did not clean up')
                config=read(part/'settings.json');port=config['uri'].split(':')[2].split('/')[0]
                command=[sys.executable,'-u','scripts/benchmark_conditional_recovery_child_v53.py','--policy',config['policy'],'--games',str(per_partition),'--pair-offset',str(config['pair_offset']),'--port',port,'--budget-ms',str(config['allocated_decision_budget_ms']),'--deadline-ms',str(config['cynthia_hard_wall_deadline_ms']),'--worlds',str(config['worlds']),'--choice',config['choice'],'--max-seconds',str(settings['max_seconds']),'--output',str(part)]
                command.extend(['--opponent-search-ms',str(config['foulplay_search_time_ms']),'--opponent-log-level',config['opponent_log_level']])
                if config.get('adaptive'):command.append('--adaptive')
                if config.get('native_target'):command.extend(['--native-target',str(config['native_target'])])
                if config.get('checkpoint'):command.extend(['--checkpoint',config['checkpoint']])
                with (directory/f'partition_{index:02}_supervised_{count+1:02}.log').open('a') as stream:
                    processes.append(subprocess.Popen(command,cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT)},stdout=stream,stderr=subprocess.STDOUT))
        processes=[process for process in processes if process.poll() is None]
        if all_complete and not processes and not controllers('scripts/benchmark_conditional_recovery_parallel_v53.py',output):break
        time.sleep(5)
    # Re-aggregate completed immutable partitions after any interrupted parent.
    command=[sys.executable,'-u','scripts/benchmark_conditional_recovery_parallel_v53.py']
    for name in ('purpose','games','partitions','pair_offset','base_port','policy','budget_ms','deadline_ms','worlds','choice','max_seconds','output'):
        if name in settings:command.extend(['--'+name.replace('_','-'),str(settings[name])])
    command.extend(['--opponent-log-level',settings.get('opponent_log_level','INFO')])
    if settings.get('opponent_search_ms') is not None:command.extend(['--opponent-search-ms',str(settings['opponent_search_ms'])])
    if settings.get('adaptive'):command.append('--adaptive')
    if settings.get('native_target'):command.extend(['--native-target',str(settings['native_target'])])
    if settings.get('checkpoint'):command.extend(['--checkpoint',settings['checkpoint']])
    with (directory/'supervised_aggregation.log').open('a') as stream:subprocess.run(command,cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT)},stdout=stream,stderr=subprocess.STDOUT,check=True)
    record=read(output);record['seconds_this_attempt_scope']='Final aggregation pass only'
    if initial_directory_time is not None:
        record['total_wall_seconds']=time.time()-initial_directory_time;record['benchmark_started_utc']=datetime.fromtimestamp(initial_directory_time,timezone.utc).isoformat();record['benchmark_finished_utc']=datetime.now(timezone.utc).isoformat()
    timing={};failure_identities=set()
    for event in state['events']:
        if event['action']!='supervised restart':continue
        schedule={r['room']:r for r in lines(directory/f"partition_{event['partition']:02}"/'schedule.jsonl')};fixture=schedule.get(event.get('room'))
        if fixture:failure_identities.add((fixture['pair'],fixture['swapped']))
    for index in range(settings['partitions']):
        part=directory/f'partition_{index:02}';_,attempts=completed(part);events=lines(part/'decision_events.jsonl');bad={(str(e.get('attempt')),e['choice_id']) for e in events if e['event']=='choice_error'}
        for event in events:
            if event['event']!='choice' or str(event.get('attempt'))!=attempts.get(event['room']) or (str(event.get('attempt')),event['choice_id']) in bad:continue
            timing.setdefault(event['player'],[]).append(event['seconds'])
    record['timing_including_interrupted_attempts']=record['server_decision_timing'];record['server_decision_timing']={player:{'count':len(values),'mean_seconds':sum(values)/len(values),'max_seconds':max(values)} for player,values in timing.items()}
    record['timing_scope']='Completed game attempts only; unanswered failed opponent decisions are reported separately'
    record['process_crashes']=record['crashes'];record['opponent_search_failure_attempts']=sum(e['action']=='supervised restart' for e in state['events']);record['crashes']+=record['opponent_search_failure_attempts'];record['cynthia_process_crashes']=sum(p['crashes'] for p in record['partitions'])
    record['attempted_games']=record['games']+record['opponent_search_failure_attempts'];record['raw_score_verdict']=record['verdict']
    conservative={}
    for row in record['results']:
        identity=(row['pair'],row['swap']);score=0. if identity in failure_identities else {'win':1.,'tie':.5,'loss':0.}[row['result']];conservative.setdefault(row['pair'],[]).append(score)
    record['score_treating_replayed_opponent_failure_matches_as_losses']=sum(sum(values) for values in conservative.values())/record['games'];record['conservative_ci95_paired']=paired_interval([sum(values)/2 for values in conservative.values()])
    state['finished']=True
    record['supervision']={**state,'source_sha256':source_digest,'source_unchanged':source_digest==hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'max_restarts_per_partition':a.max_restarts}
    record['external_better_than_foulplay_gate_pass'] &= record['opponent_search_failure_attempts']==0
    if record['opponent_search_failure_attempts'] and record['score_treating_replayed_opponent_failure_matches_as_losses']<.5:record['verdict']='NOT YET'
    atomic(output,record);state['finished']=True;save();print(json.dumps({k:record[k] for k in ('games','wins','losses','score','ci95_paired','crashes','opponent_search_failure_attempts','conservative_ci95_paired','verdict')},indent=2))

if __name__=='__main__':main()
