"""Launch the preregistered external experiment only after verified prerequisites.

No promotion happens here. The independent internal 400-game gate must still
finish, and every release gate must be reviewed against the final reports.
"""
import fcntl,hashlib,json,os,socket,subprocess,sys,time
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.gates import tracker_gate_passes
ROOT=Path(__file__).resolve().parents[1]


def read(path):
    try:return json.loads((ROOT/path).read_text())
    except (FileNotFoundError,ValueError):return {}


def unchanged(record):
    hashes={**record.get('source_hashes',{}),**record.get('adapter_source_hashes',{})}
    return bool(hashes) and record.get('source_unchanged',False) and all(hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest for path,digest in hashes.items())


def main():
    status=ROOT/'runs/pipeline/bayes500_external_launch.json';lock=status.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    output='runs/eval/bayes_500ms_vs_foulplay_400.json';screen_path='runs/eval/context_bayes_500_vs_floor_screen_100.json'
    audits=['runs/sets/speed_evidence_calibration_v2/report.json','runs/sets/speed_evidence_holdout_v2/report.json','runs/sets/original_item_calibration_v2/report.json','runs/sets/original_item_holdout_v2/report.json']
    state={'stage':'waiting_for_completed_screen','finished':False,'candidate_status':'EXPERIMENTAL; NOT PROMOTED','output':output,'screen':screen_path,'launcher_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()};atomic(status,state)
    while True:
        screen=read(screen_path)
        if screen.get('games')==100 and 'adapter_source_hashes' in screen:break
        time.sleep(5)
    if screen['ci95_paired'][1]<.5:
        state.update(stage='dropped_clear_loser',finished=True);atomic(status,state);return
    if not tracker_gate_passes() or not unchanged(screen) or screen['crashes'] or screen['timeouts']:raise RuntimeError('Internal screening prerequisites failed')
    for path in audits:
        report=read(path)
        if not report.get('gate_pass') or not unchanged(report):raise RuntimeError('Evidence audit prerequisite failed: '+path)
    conversion=read('runs/engine/context_v4_conversion_10000/report.json')
    if not conversion.get('conversion_gate_pass') or not unchanged(conversion):raise RuntimeError('Observable conversion audit failed')
    smoke=read('runs/eval/aggregate_compute_final_smoke_2.json')
    if not smoke.get('complete') or not smoke.get('equal_compute_verified') or not smoke.get('source_unchanged') or any(smoke.get(k,1) for k in ('crashes','game_timeouts','candidate_decision_timeouts','candidate_budget_overruns','choice_errors')):raise RuntimeError('Final external smoke failed')
    settings=smoke['settings']
    if (settings['budget_ms'],settings['opponent_search_ms'],settings['worlds'],settings['policy'])!=(500,250,1,'contextbayes'):raise RuntimeError('Smoke does not match the precommitted candidate')
    for p in smoke['partitions']:
        hashes=p['settings']['source_hashes']
        if any(hashlib.sha256((ROOT/path).read_bytes()).hexdigest()!=digest for path,digest in hashes.items()):raise RuntimeError('Smoke runtime source changed')
    for port in range(8010,8014):
        with socket.socket() as check:check.bind(('127.0.0.1',port))
    if (ROOT/output).exists():raise RuntimeError('External result already exists; review it instead of restarting')
    command=[sys.executable,'-u','scripts/benchmark_parallel.py','--games','400','--partitions','4','--pair-offset','600','--purpose','final-demo','--base-port','8010','--policy','contextbayes','--native-target','runs/engine/versions/struggle_pr29','--budget-ms','500','--opponent-search-ms','250','--opponent-log-level','INFO','--deadline-ms','800','--worlds','1','--choice','argmax','--max-seconds','14400','--output',output]
    state.update(stage='running_external_400',screen_score=screen['score'],screen_ci95_paired=screen['ci95_paired'],command=command,prerequisite_audits=audits,started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()));atomic(status,state)
    env={**os.environ,'PYTHONPATH':str(ROOT)}
    with (ROOT/'runs/eval/bayes_500ms_vs_foulplay_400.log').open('a') as log:
        benchmark=subprocess.Popen(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        while not (ROOT/output).with_suffix('').joinpath('settings.json').exists():
            if benchmark.poll() is not None:raise RuntimeError('External benchmark did not start')
            time.sleep(.2)
        with (ROOT/'runs/eval/bayes_500ms_vs_foulplay_400.supervisor.log').open('a') as supervision_log:
            supervisor=subprocess.Popen([sys.executable,'-u','scripts/supervise_external_benchmark.py','--output',output],cwd=ROOT,env=env,stdout=supervision_log,stderr=subprocess.STDOUT)
            state.update(benchmark_pid=benchmark.pid,supervisor_pid=supervisor.pid);atomic(status,state)
            state['benchmark_exit_code']=benchmark.wait();state['supervisor_exit_code']=supervisor.wait()
    result=read(output);state.update(stage='finished_external_400',finished=True,games=result.get('games'),score=result.get('score'),ci95_paired=result.get('ci95_paired'),external_score_gate=result.get('external_better_than_foulplay_gate_pass',False),release_promotion_gate=False);atomic(status,state)

if __name__=='__main__':main()
