"""Managed unmodified external opponent, deterministic fixtures and honest statistics."""
import argparse
import fcntl
import asyncio
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from websockets.asyncio.client import connect
from cynthia.eval.statistics import wilson,paired_interval
from cynthia.data.collect import atomic
from cynthia.eval.compute import allocation_report

ROOT=Path(__file__).resolve().parents[1]
FP=Path.home()/'Desktop/foul-play-bridge'


def read_lines(path):
    if not path.exists():return []
    result=[]
    for line in path.read_text().splitlines():
        try:result.append(json.loads(line))
        except ValueError:pass
    return result


def completed_rows(out):
    rows={}
    for path in sorted(out.glob('client_attempt_*.jsonl')):
        for row in read_lines(path):rows[row['battle_id']]=row
    return rows


async def wait_user(uri,process,seconds=45,target="fp_opponent"):
    target_id="".join(c for c in target.lower() if c.isalnum())
    async with connect(uri,proxy=None,open_timeout=10) as ws:
        deadline=time.monotonic()+seconds;named=False
        while time.monotonic()<deadline:
            if process.poll() is not None:raise RuntimeError('External opponent exited during startup')
            try:message=await asyncio.wait_for(ws.recv(),.5)
            except asyncio.TimeoutError:
                if named:await ws.send('|/cmd userdetails '+target)
                continue
            for line in message.splitlines():
                if line.startswith('|challstr|'):await ws.send('|/trn cynthia_watch,0,')
                elif line.startswith('|updateuser|') and 'cynthia_watch' in line and '|1|' in line:
                    named=True;await ws.send('|/cmd userdetails '+target)
                elif line.startswith('|queryresponse|userdetails|'):
                    data=json.loads(line.split('|',3)[3])
                    if data.get('userid')==target_id and isinstance(data.get('rooms'),dict):return
        raise TimeoutError('External local opponent did not become ready')


def stop(process):
    if process and process.poll() is None:
        process.terminate()
        try:process.wait(timeout=10)
        except subprocess.TimeoutExpired:process.kill();process.wait()


def main():
    p=argparse.ArgumentParser();p.add_argument('--games',type=int,default=400);p.add_argument('--port',type=int,default=8002);p.add_argument('--budget-ms',type=int,default=10);p.add_argument('--policy',choices=['supported'],default='supported');p.add_argument('--checkpoint');p.add_argument('--native-target');p.add_argument('--output',required=True);p.add_argument('--opponent-first-leads',action='store_true');p.add_argument('--opponent-search-ms',type=int);p.add_argument('--opponent-log-level',choices=['ERROR','INFO','DEBUG'],default='INFO');p.add_argument('--isolate-games',action='store_true');p.add_argument('--challenge-cooldown',type=float,default=2.0);p.add_argument('--max-seconds',type=int,default=7200);p.add_argument('--deadline-ms',type=int);p.add_argument('--worlds',type=int,default=1);p.add_argument('--adaptive',action='store_true');p.add_argument('--choice',choices=['argmax','weighted'],default='argmax');p.add_argument('--pair-offset',type=int,default=0);a=p.parse_args()
    from cynthia.eval.snow_gate_v133 import tracker_gate_passes
    if not tracker_gate_passes():raise RuntimeError('Corrected tracker gate required before any benchmark')
    if a.policy=='learned' and not a.checkpoint:p.error('Learned policy requires --checkpoint')
    checkpoint=(ROOT/a.checkpoint).resolve() if a.checkpoint else None
    if a.pair_offset<0:p.error('Pair offset must be nonnegative')
    if a.games%2:p.error('Use an even number of games')
    fp_search_ms=a.opponent_search_ms if a.opponent_search_ms is not None else a.budget_ms
    if fp_search_ms<1 or a.budget_ms<1:p.error('Search budgets must be positive')
    version=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
    instance_lock=(out/'run.lock').open('a')
    try:fcntl.flock(instance_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:raise SystemExit('Benchmark output already has a running job')
    sources=['cynthia/eval/compute.py','scripts/benchmark_snow_child_v134.py','scripts/paired_server_hook_offset.cjs','scripts/register_offset_hook.cjs','cynthia/eval/statistics.py','scripts/paired_server_hook.cjs','scripts/initial_protocol.cjs','cynthia/client/snow_main_v134.py','cynthia/client/worker.py','cynthia/engine/ability_effects_v108.py','cynthia/engine/snow_state_v130.py','cynthia/eval/ability_gate_v106.py','runs/tracker/ability_effects_gate_v106.json','cynthia/eval/snow_gate_v133.py','runs/tracker/snow_input_gate_v133.json','cynthia/eval/policies.py','cynthia/battle/tracker.py','cynthia/battle/actions.py','data/dex_gen9.json','data/tracker_feature_compatibility.json']
    if a.policy in {'floor','mechanics','stratified','speed','bayes','contextbayes','choicebayes','expectedvalue','identity','supported'}:sources.extend(['cynthia/engine/floor.py','cynthia/engine/worlds.py','cynthia/engine/convert.py','cynthia/engine/time_manager.py','cynthia/beliefs/model.py','cynthia/beliefs/evidence.py','data/sets_gen9.json','data/dex_engine.json'])
    if checkpoint:
        sources.extend(['cynthia/learn/inference.py','cynthia/learn/model.py','cynthia/learn/model_v2.py','cynthia/learn/features.py','cynthia/learn/features_v2.py','cynthia/beliefs/model.py','cynthia/beliefs/evidence.py','data/dex_features_v2.json','data/sets_gen9.json',str(checkpoint)])
    if a.policy=='mechanics':sources.append('cynthia/engine/mechanics.py')
    if a.policy in {'floor','mechanics','stratified','speed','bayes','contextbayes','choicebayes','expectedvalue','identity','supported'}:
        import poke_engine
        package=(ROOT/a.native_target/'poke_engine').resolve() if a.native_target else Path(poke_engine.__file__).parent
        sources.extend([str(package/'__init__.py'),*[str(p) for p in package.glob('*.so')],'cynthia/client/snow_initializer_v134.py'])
    if a.policy in {'stratified','speed'}:sources.extend(['cynthia/engine/mechanics.py','cynthia/engine/stratified.py' if a.policy=='stratified' else 'cynthia/engine/speed_evidence.py'])
    if a.policy in {'bayes','contextbayes','choicebayes','expectedvalue','identity','supported'}:sources.extend(['cynthia/engine/mechanics.py','cynthia/engine/bayes_evidence.py','cynthia/engine/speed_evidence.py','cynthia/engine/original_item_evidence.py'])
    if a.policy in {'choicebayes','expectedvalue','identity','supported'}:sources.extend(['cynthia/engine/context_v4.py','cynthia/engine/choice_context_v5.py'])
    if a.policy=='expectedvalue':sources.append('cynthia/engine/expected_value_v6.py')
    if a.policy=='contextbayes':sources.append('cynthia/engine/context_v4.py')
    if a.policy in {'identity','supported'}:sources.extend(['cynthia/engine/identity_history_v7.py','data/illusion_legal_moves_gen9.json','scripts/export_illusion_moves.cjs'])
    if a.policy=='supported':sources.extend(['cynthia/engine/damage_search_v28.py', 'cynthia/engine/conditional_damage_v20.py', 'cynthia/engine/damage_evidence_v10.py', 'cynthia/engine/damage_evidence_v11.py'])
    if a.policy=='supported':sources.extend(['cynthia/engine/live_pressure_v17.py','cynthia/engine/conditional_moves_v16.py','cynthia/engine/conditional_origins_v15.py','cynthia/engine/conditional_items_v14.py','cynthia/engine/tera_return_v11.py','cynthia/engine/bench_recovery_v9.py'])
    sources.extend(['cynthia/engine/supported_damage_v60.py','cynthia/engine/ability_effects_v108.py','cynthia/engine/snow_state_v130.py','cynthia/eval/ability_gate_v106.py','runs/tracker/ability_effects_gate_v106.json'])
    sources.extend(['cynthia/battle/no_target_v45.py','cynthia/battle/borrowed_items_v32.py','cynthia/eval/snow_gate_v133.py','runs/tracker/snow_input_gate_v133.json'])
    from cynthia.eval.snow_gate_v133 import tracker_gate_passes
    if not tracker_gate_passes():raise RuntimeError('Corrected tracker gate required before any benchmark')
    hashes={s:hashlib.sha256((ROOT/s).read_bytes()).hexdigest() for s in sources}
    settings={'pair_offset':a.pair_offset,'games':a.games,'format':'gen9randombattle','policy':a.policy,'checkpoint':str(checkpoint) if checkpoint else None,'native_target':a.native_target,'allocated_decision_budget_ms':a.budget_ms,'cpu_decision_workers_per_bot':1,
        'foulplay_search_time_ms':fp_search_ms,'expected_aggregate_native_ms_per_bot':a.budget_ms,'foulplay_search_parallelism':1,'foulplay_search_threads':1,'cynthia_native_search_budget_ms':a.budget_ms if a.policy in {'floor','mechanics','stratified','speed','bayes','contextbayes','choicebayes','expectedvalue','identity','supported'} else 0,'cynthia_hard_wall_deadline_ms':a.deadline_ms or a.budget_ms,'worlds':a.worlds,'adaptive':a.adaptive,'choice':a.choice,
        'opponent_first_initial_leads':a.opponent_first_leads,'opponent_log_level':a.opponent_log_level,'challenge_role_matches_side':True,'isolate_games':a.isolate_games,'challenge_cooldown_seconds':a.challenge_cooldown,'uri':f'ws://127.0.0.1:{a.port}/showdown/websocket','source_hashes':hashes,
        'compute_note':'One CPU decision worker each. Cynthia enforces the aggregate decision search budget including its conversion. Foul Play CLI is per state; equal aggregate search is a separate gate verified from every emitted runtime allocation, not inferred from CLI equality. The separate hard wall deadline covers IPC. Server timings report all overhead. Baselines return early.'}
    config=out/'settings.json'
    if config.exists() and json.loads(config.read_text())!=settings:raise RuntimeError('Existing benchmark has different settings/source: use a new output directory')
    atomic(config,settings)
    rows=completed_rows(out);schedule_path=out/'schedule.jsonl';schedule=read_lines(schedule_path);prefix=[]
    for entry in schedule:
        if entry['index']!=len(prefix) or entry['room'] not in rows:break
        prefix.append(entry)
    if len(prefix)!=len(schedule):
        archive=out/f'schedule_before_resume_{time.time_ns()}.jsonl';schedule_path.replace(archive)
        schedule_path.write_text(''.join(json.dumps(entry)+'\n' for entry in prefix))
    remaining=a.games-len(prefix);attempt=1+len(list(out.glob('client_attempt_*.log')))
    if remaining<=0:raise RuntimeError('Benchmark already complete; read its report instead')
    with socket.socket() as check:
        check.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);check.bind(('127.0.0.1',a.port))
    env=dict(os.environ);env['PYTHONPATH']=str(ROOT)
    env.update(CYNTHIA_EVAL_PAIR_OFFSET=str(a.pair_offset),CYNTHIA_EVAL_DIR=str(out),CYNTHIA_EVAL_GAME_LIMIT=str(a.games),CYNTHIA_EVAL_ATTEMPT=str(attempt),
        CYNTHIA_SIMULATOR_COMMIT=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT/'vendor/pokemon-showdown',text=True).strip())
    if a.opponent_first_leads:env['CYNTHIA_OPPONENT_FIRST_LEADS']='1'
    fp_env={k:v for k,v in env.items() if 'PASSWORD' not in k.upper() and k not in {'PS_USERNAME','SHOWDOWN_USERNAME','CYNTHIA_PS_USERNAME'}}
    server=opponent=candidate=None;started=time.monotonic();failure=None
    files=[(out/'server.log').open('a'),(out/f'foulplay_attempt_{attempt:03}.log').open('w'),(out/f'client_attempt_{attempt:03}.log').open('w')]
    fp_args=[str(FP/'.venv/bin/python3'),'run.py','--websocket-uri',settings['uri'],'--ps-username','fp_opponent','--bot-mode','accept_challenge',
        '--pokemon-format','gen9randombattle','--search-time-ms',str(fp_search_ms),'--search-parallelism','1','--search-threads','1',
        '--team-preview-search-time-ms',str(fp_search_ms),'--team-preview-search-parallelism','1','--run-count',str(remaining),'--save-replay','never','--log-level',a.opponent_log_level]
    candidate_args=[sys.executable,'-u','-m','cynthia.client.snow_main_v134','--uri',settings['uri'],'--username','cynthia_demo','--mode','challenge','--opponent','fp_opponent',
        '--games',str(remaining),'--policy',a.policy,'--decision-budget-ms',str(a.deadline_ms or a.budget_ms),'--processes','1','--challenge-cooldown',str(a.challenge_cooldown),'--results',str(out/f'client_attempt_{attempt:03}.csv')]
    if a.policy in {'floor','mechanics','stratified','speed','bayes','contextbayes','choicebayes','expectedvalue','identity','supported'}:
        candidate_args.extend(['--search-ms',str(a.budget_ms),'--worlds',str(a.worlds),'--choice',a.choice])
        if a.adaptive:candidate_args.append('--adaptive')
    if a.native_target:candidate_args.extend(['--native-target',a.native_target])
    if checkpoint:candidate_args.extend(['--checkpoint',str(checkpoint)])
    try:
        server=subprocess.Popen(['node','pokemon-showdown','start','--skip-build','--no-security',str(a.port)],cwd=ROOT/'vendor/pokemon-showdown',env={**env,'NODE_OPTIONS':'--require '+str(ROOT/'scripts/register_offset_hook.cjs')},stdout=files[0],stderr=subprocess.STDOUT)
        deadline=time.monotonic()+30
        while time.monotonic()<deadline:
            if server.poll() is not None:raise RuntimeError('Local evaluation server exited')
            if 'Cynthia paired evaluation fixture enabled' in (out/'server.log').read_text():
                try:
                    with socket.create_connection(('127.0.0.1',a.port),timeout=.5):break
                except OSError:pass
            time.sleep(.2)
        else:raise TimeoutError('Local evaluation server did not start')
        for game in range(remaining if a.isolate_games else 1):
            per_game_fp=list(fp_args);per_game_candidate=list(candidate_args)
            per_game_files=[]
            if a.isolate_games:
                per_game_fp[per_game_fp.index('--run-count')+1]='1'
                per_game_candidate[per_game_candidate.index('--games')+1]='1'
                per_game_candidate[per_game_candidate.index('--results')+1]=str(out/f'client_attempt_{attempt:03}_{game:04}.csv')
                per_game_files=[(out/f'foulplay_attempt_{attempt:03}_{game:04}.log').open('w'),(out/f'client_attempt_{attempt:03}_{game:04}.log').open('w')]
                files.extend(per_game_files)
            swapped=a.isolate_games and (len(prefix)+game)%2==1
            if swapped:
                per_game_candidate[per_game_candidate.index('--mode')+1]='accept'
                candidate=subprocess.Popen(per_game_candidate,cwd=ROOT,env=env,stdout=per_game_files[1],stderr=subprocess.STDOUT)
                asyncio.run(wait_user(settings['uri'],candidate,target='cynthia_demo'))
                per_game_fp[per_game_fp.index('--bot-mode')+1]='challenge_user'
                per_game_fp.extend(['--user-to-challenge','cynthia_demo'])
                opponent=subprocess.Popen(per_game_fp,cwd=FP,env=fp_env,stdout=per_game_files[0],stderr=subprocess.STDOUT)
            else:
                opponent=subprocess.Popen(per_game_fp,cwd=FP,env=fp_env,stdout=per_game_files[0] if per_game_files else files[1],stderr=subprocess.STDOUT)
                asyncio.run(wait_user(settings['uri'],opponent))
                candidate=subprocess.Popen(per_game_candidate,cwd=ROOT,env=env,stdout=per_game_files[1] if per_game_files else files[2],stderr=subprocess.STDOUT)
            with (out/'commands.jsonl').open('a') as commands:commands.write(json.dumps({'attempt':attempt,'game':game,'opponent':per_game_fp,'candidate':per_game_candidate})+'\n')
            before=len(completed_rows(out));last_count=-1;opponent_exit=None
            while candidate.poll() is None:
                current=len(completed_rows(out))
                if current!=last_count and current%10==0:print(json.dumps({'completed_games':current,'target':a.games}),flush=True);last_count=current
                if opponent.poll() is not None:
                    opponent_exit=opponent_exit or time.monotonic()
                    if time.monotonic()-opponent_exit>5 and current<=before:raise RuntimeError('External opponent exited before completion')
                if time.monotonic()-started>a.max_seconds:raise TimeoutError('Benchmark wall-clock limit')
                time.sleep(.5)
            if candidate.returncode:raise RuntimeError('Cynthia client exited with a failure')
            if a.isolate_games:
                stop(candidate)
                try:opponent.wait(timeout=5)
                except subprocess.TimeoutExpired:stop(opponent)
                for file in per_game_files:file.close()
                time.sleep(a.challenge_cooldown)
    except Exception as error:failure={'type':type(error).__name__,'message':str(error)}
    finally:
        exit_codes={name:proc.poll() if proc else None for name,proc in [('candidate',candidate),('opponent',opponent),('server',server)]}
        stop(candidate);stop(opponent);stop(server)
        for file in files:file.close()
    rows=completed_rows(out);schedule=read_lines(schedule_path);by_room={r['room']:r for r in schedule};valid=[r for room,r in rows.items() if room in by_room]
    wins=sum(r['result']=='win' for r in valid);losses=sum(r['result']=='loss' for r in valid);ties=sum(r['result']=='tie' for r in valid)
    pair_scores=[]
    for pair in range(a.pair_offset,a.pair_offset+a.games//2):
        games=[r for r in valid if by_room[r['battle_id']]['pair']==pair]
        if len(games)==2:pair_scores.append(sum(1 if r['result']=='win' else .5 if r['result']=='tie' else 0 for r in games)/2)
    events=read_lines(out/'decision_events.jsonl');bad={(e.get('attempt'),e['choice_id']) for e in events if e['event']=='choice_error'}
    timings={who:[e['seconds'] for e in events if e['event']=='choice' and e['player']==who and (e.get('attempt'),e['choice_id']) not in bad] for who in ('cynthiademo','fpopponent')}
    unchanged=all(hashlib.sha256((ROOT/s).read_bytes()).hexdigest()==digest for s,digest in hashes.items())
    compute=allocation_report(sorted(out.glob('foulplay_attempt_*.log')),a.budget_ms)
    compute['passed'] &= a.policy in {'floor','mechanics','stratified','speed','bayes','contextbayes','choicebayes','expectedvalue','identity','supported'}
    record={'equal_compute_verified':compute['passed'],'aggregate_compute_audit':compute,'code_version':version,'settings':settings,'source_unchanged':unchanged,'opponent':'Foul Play, unmodified external executable','opponent_version':'Not read: source/files access prohibited; exact CLI and checkout path recorded',
        'foulplay_command':fp_args,'candidate_command':candidate_args,'games':len(valid),'wins':wins,'losses':losses,'ties':ties,'score':(wins+.5*ties)/len(valid) if valid else None,
        'ci95_wilson':wilson(wins,losses,ties),'ci95_paired':paired_interval(pair_scores),'paired_seeds':True,'sides_swapped':True,'completed_pairs':len(pair_scores),
        'seeds':sorted({entry['pair'] for entry in schedule}),'average_turns':sum(int(r['turns']) for r in valid)/len(valid) if valid else None,
        'server_decision_timing':{who:{'count':len(values),'mean_seconds':sum(values)/len(values) if values else None,'max_seconds':max(values,default=None)} for who,values in timings.items()},
        'candidate_search_diagnostics':{k:sum(r.get('search_diagnostics',{}).get(k,0) for r in valid) for k in ('decisions','native_visits','native_ms_requested','worlds_completed','world_errors','fallbacks')},
        'candidate_decision_timeouts':sum(int(r.get('decision_timeouts',0)) for r in valid),'candidate_budget_overruns':sum(int(r.get('budget_overruns',0)) for r in valid),
        'game_timeouts':sum(e.get('timed_out',False) for e in events if e['event']=='forfeit'),'choice_errors':len(bad),'failure':failure,'exit_codes_before_cleanup':exit_codes,
        'crashes':int(bool(failure) and failure['type']!='TimeoutError'),'seconds_this_attempt':time.monotonic()-started,
        'full_400_game_gate':len(valid)>=400 and len(pair_scores)>=200 and not failure and unchanged and compute['passed'],'baseline_only':a.policy in {'random','maxdamage'},'results':valid}
    atomic(out/'report.json',record);print(json.dumps({k:v for k,v in record.items() if k not in ('results','settings','foulplay_command','candidate_command','seeds')},indent=2))
    if failure:raise SystemExit(1)


if __name__=='__main__':main()
