"""Launch the preregistered external experiment only after verified prerequisites.

No promotion happens here. Both full internal 400-game gates must pass before any external game.
A deferred, wholly unstarted predecessor is a scheduling decision only.
"""
import fcntl,hashlib,json,os,socket,subprocess,sys,time
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.gates import tracker_gate_passes
from scripts.internal_review_v21 import wait_full_gates
ROOT=Path(__file__).resolve().parents[1]


def read(path):
    try:return json.loads((ROOT/path).read_text())
    except (FileNotFoundError,ValueError):return {}


def unchanged(record):
    hashes={**record.get('source_hashes',{}),**record.get('adapter_source_hashes',{})}
    return bool(hashes) and record.get('source_unchanged',False) and all(hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest for path,digest in hashes.items())


def main():
    status=ROOT/'runs/pipeline/live_pressure500_external_launch.json';lock=status.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    output='runs/eval/live_pressure_500_vs_foulplay_400.json';screen_path='runs/eval/live_pressure_vs_floor_screen_100.json';allocation_path='runs/eval/live_pressure_vs_parent_screen_100.json'
    audits=['runs/sets/speed_evidence_calibration_v2/report.json','runs/sets/speed_evidence_holdout_v2/report.json','runs/sets/original_item_calibration_v2/report.json','runs/sets/original_item_holdout_v2/report.json','runs/sets/identity_history_calibration_v7c/report.json','runs/sets/identity_history_holdout_v7/report.json','runs/engine/bench_recovery_calibration_v9/report.json','runs/engine/bench_recovery_holdout_v9/report.json','runs/engine/tera_return_calibration_v11c/report.json','runs/engine/tera_return_holdout_v11/report.json','runs/engine/conditional_items_calibration_v14/report.json','runs/engine/conditional_items_holdout_v14/report.json','runs/sets/conditional_origins_calibration_v15b/report.json','runs/sets/conditional_origins_holdout_v15b/report.json','runs/engine/live_pressure_calibration_v17/report.json','runs/engine/live_pressure_holdout_v17/report.json']
    state={'stage':'waiting_for_completed_screen','finished':False,'candidate_status':'EXPERIMENTAL; NOT PROMOTED','output':output,'screen':screen_path,'launcher_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()};atomic(status,state)
    state['stage']='waiting_for_both_full_internal_gates';atomic(status,state)
    if not wait_full_gates('runs/eval/live_pressure',status,state):return
    while True:
        screen=read(screen_path)
        allocation=read(allocation_path)
        if screen.get('games')==100 and allocation.get('games')==100 and 'adapter_source_hashes' in screen and 'adapter_source_hashes' in allocation:break
        internal=read('runs/pipeline/live_pressure_studies_v17.json')
        if internal.get('stage') in {'failed_correctness_prerequisite','existing_candidate_satisfied_target_review_before_more_trials'}:
            state.update(stage=internal['stage'],finished=True);atomic(status,state);return
        time.sleep(5)
    if screen['ci95_paired'][1]<.5 or allocation['ci95_paired'][1]<.5:
        state.update(stage='dropped_clear_loser',finished=True);atomic(status,state);return
    if not tracker_gate_passes() or not unchanged(screen) or screen['crashes'] or screen['timeouts']:raise RuntimeError('Internal screening prerequisites failed')
    if not unchanged(allocation) or allocation['crashes'] or allocation['timeouts']:raise RuntimeError('Allocation screen prerequisite failed')
    state.update(stage='waiting_for_completed_origins_external',allocation_screen=allocation_path);atomic(status,state)
    while not read('runs/pipeline/origins500b_external_launch.json').get('finished'):time.sleep(5)
    previous=read('runs/eval/conditional_origins_500_vs_foulplay_400.json');incumbent_trial=read('runs/eval/conditional_origins_vs_floor_400.json')
    previous_state=read('runs/pipeline/origins500b_external_launch.json')
    if previous_state.get('stage') not in {'dropped_clear_loser','rejected_internal_full_gate','deferred_by_mechanics_priority'} and (not previous.get('complete') or previous.get('games')!=400 or not previous.get('supervision',{}).get('finished')):raise RuntimeError('Prior external trial has not completed cleanly')
    allocation_gate=read('runs/eval/conditional_origins_vs_parent_400.json')
    if allocation_gate.get('promotion_gate_pass') and previous.get('external_better_than_foulplay_gate_pass') and incumbent_trial.get('promotion_gate_pass') and incumbent_trial.get('source_unchanged') and not incumbent_trial.get('timeouts',1):
        state.update(stage='existing_candidate_satisfied_target_review_before_more_trials',finished=True);atomic(status,state);return
    if not unchanged(screen) or not unchanged(allocation):raise RuntimeError('Screen sources changed while waiting')
    for path in audits:
        report=read(path)
        if not report.get('gate_pass') or not unchanged(report):raise RuntimeError('Evidence audit prerequisite failed: '+path)
    if not read('runs/engine/conditional_items_holdout_v14/report.json').get('seed_domains_disjoint'):raise RuntimeError('Conditional item holdout seed independence missing')
    if not read('runs/sets/conditional_origins_holdout_v15b/report.json').get('seed_domains_disjoint'):raise RuntimeError('Conditional original-item holdout independence missing')
    if not read('runs/engine/live_pressure_holdout_v17/report.json').get('seed_domains_disjoint'):raise RuntimeError('Conditional moves holdout independence missing')
    conversion=read('runs/engine/context_v4_conversion_10000/report.json')
    if not conversion.get('conversion_gate_pass') or not unchanged(conversion):raise RuntimeError('Observable conversion audit failed')
    choice=read('runs/engine/choice_context_v5_conversion_10000/report.json')
    if not choice.get('conversion_gate_pass') or not unchanged(choice):raise RuntimeError('Choice conversion prerequisite failed')
    smoke=read('runs/eval/live_pressure_external_smoke_2.json')
    if not smoke.get('complete') or not smoke.get('equal_compute_verified') or not smoke.get('source_unchanged') or any(smoke.get(k,1) for k in ('crashes','game_timeouts','candidate_decision_timeouts','candidate_budget_overruns','choice_errors')):raise RuntimeError('Final external smoke failed')
    settings=smoke['settings']
    if (settings['budget_ms'],settings['opponent_search_ms'],settings['worlds'],settings['policy'])!=(500,250,4,'livepressure'):raise RuntimeError('Smoke does not match the precommitted candidate')
    if any(hashlib.sha256((ROOT/path).read_bytes()).hexdigest()!=digest for path,digest in smoke['settings']['source_hashes'].items()):raise RuntimeError('Smoke harness source changed')
    for p in smoke['partitions']:
        hashes=p['settings']['source_hashes']
        if any(hashlib.sha256((ROOT/path).read_bytes()).hexdigest()!=digest for path,digest in hashes.items()):raise RuntimeError('Smoke runtime source changed')
    for port in range(8100,8104):
        with socket.socket() as check:check.bind(('127.0.0.1',port))
    if (ROOT/output).exists():raise RuntimeError('External result already exists; review it instead of restarting')
    command=[sys.executable,'-u','scripts/benchmark_live_pressure_parallel.py','--games','400','--partitions','4','--pair-offset','3400','--purpose','final-demo','--base-port','8100','--policy','livepressure','--native-target','runs/engine/versions/struggle_pr29','--budget-ms','500','--opponent-search-ms','250','--opponent-log-level','INFO','--deadline-ms','1000','--worlds','4','--choice','argmax','--max-seconds','14400','--output',output]
    state.update(stage='running_external_400',screen_score=screen['score'],screen_ci95_paired=screen['ci95_paired'],command=command,prerequisite_audits=audits,started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()));atomic(status,state)
    env={**os.environ,'PYTHONPATH':str(ROOT)}
    with (ROOT/'runs/eval/live_pressure_500_vs_foulplay_400.log').open('a') as log:
        benchmark=subprocess.Popen(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        while not (ROOT/output).with_suffix('').joinpath('settings.json').exists():
            if benchmark.poll() is not None:raise RuntimeError('External benchmark did not start')
            time.sleep(.2)
        with (ROOT/'runs/eval/live_pressure_500_vs_foulplay_400.supervisor.log').open('a') as supervision_log:
            supervisor=subprocess.Popen([sys.executable,'-u','scripts/supervise_live_pressure_benchmark.py','--output',output],cwd=ROOT,env=env,stdout=supervision_log,stderr=subprocess.STDOUT)
            state.update(benchmark_pid=benchmark.pid,supervisor_pid=supervisor.pid);atomic(status,state)
            state['benchmark_exit_code']=benchmark.wait();state['supervisor_exit_code']=supervisor.wait()
    result=read(output);state.update(stage='finished_external_400',finished=True,games=result.get('games'),score=result.get('score'),ci95_paired=result.get('ci95_paired'),external_score_gate=result.get('external_better_than_foulplay_gate_pass',False),release_promotion_gate=False);atomic(status,state)

if __name__=='__main__':main()
