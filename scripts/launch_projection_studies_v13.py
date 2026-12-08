"""Preregistered K16 tests; reuse freed slots after both Choice K4 gates finish."""
import fcntl,hashlib,json,os,subprocess,sys,time
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.gates import tracker_gate_passes
ROOT=Path(__file__).resolve().parents[1]


def read(path):
    try:return json.loads((ROOT/path).read_text())
    except (FileNotFoundError,ValueError):return {}


def unchanged(record):
    hashes={**record.get('source_hashes',{}),**record.get('adapter_source_hashes',{})}
    return bool(hashes) and record.get('source_unchanged') and all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items())


def main():
    status=ROOT/'runs/pipeline/projection_strength_studies_v13.json';lock=status.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    preregistered=read('runs/pipeline/projection_strength_trials_v13.json');state={'stage':'waiting_for_existing_internal_400_jobs','finished':False,'precommit':preregistered,'launcher_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()};atomic(status,state)
    prerequisites=['runs/eval/choice_bayes_k4_vs_floor_400.json','runs/eval/choice_bayes_k4_vs_k1_400.json']
    while not all(read(p).get('games')==400 and 'adapter_source_hashes' in read(p) for p in prerequisites):time.sleep(5)
    for audit in preregistered['correctness']:
        report=read(audit)
        if not report.get('gate_pass') or not unchanged(report):raise RuntimeError('Projection correctness prerequisite failed: '+audit)
    while True:
        smoke=read(preregistered['transport_smoke'])
        if smoke.get('attempted_games')==2 and 'adapter_source_hashes' in smoke:break
        time.sleep(5)
    if smoke['games']!=2 or smoke['crashes'] or smoke['timeouts'] or not unchanged(smoke) or not smoke['equal_compute']:raise RuntimeError('Projection transport smoke failed')
    prior=[read(p) for p in prerequisites]
    if not tracker_gate_passes() or any(not unchanged(r) or r['crashes'] or r['timeouts'] for r in prior):raise RuntimeError('Existing internal jobs did not finish with valid source/operations')
    external=read('runs/eval/choice_bayes_500_vs_foulplay_400.json')
    if external.get('external_better_than_foulplay_gate_pass') and all(r['promotion_gate_pass'] for r in prior):
        state.update(stage='existing_candidate_satisfied_target_review_before_more_trials',finished=True);atomic(status,state);return
    children=[];env={**os.environ,'PYTHONPATH':str(ROOT)}
    for trial in preregistered['trials']:
        if (ROOT/trial['screen']).exists():raise RuntimeError('Screen exists; review instead of launching duplicate')
        command=[sys.executable,'-u','scripts/evaluate_projection_v13.py','--one',trial['one'],'--two',trial['two'],'--games','100','--workers','2','--output',trial['screen']]
        with (ROOT/trial['screen']).with_suffix('.log').open('a') as log:screen=subprocess.Popen(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        with (ROOT/trial['full']).with_suffix('.coordinator.log').open('a') as log:extension=subprocess.Popen([sys.executable,'-u','scripts/extend_study.py','--screen',trial['screen'],'--output',trial['full'],'--script','scripts/evaluate_projection_v13.py'],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        children.append((screen,extension));state.setdefault('jobs',[]).append({'trial':trial,'screen_pid':screen.pid,'extension_pid':extension.pid})
    state['stage']='running_preregistered_screens_and_extensions';atomic(status,state)
    for screen,extension in children:
        if screen.wait() or extension.wait():raise RuntimeError('Projection study child failed')
    state.update(stage='finished_studies_review_required',finished=True);atomic(status,state)

if __name__=='__main__':main()
