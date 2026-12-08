"""Reuse completed-study slots for preregistered conditional-item comparisons."""
import fcntl,hashlib,json,os,subprocess,sys,time
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.gates import tracker_gate_passes
ROOT=Path(__file__).resolve().parents[1]


def read(path):
    try:return json.loads((ROOT/path).read_text())
    except (FileNotFoundError,ValueError):return {}


def unchanged(r):
    h={**r.get('source_hashes',{}),**r.get('adapter_source_hashes',{})}
    return bool(h) and r.get('source_unchanged') and all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==v for p,v in h.items())


def main():
    status=ROOT/'runs/pipeline/conditional_item_studies_v14.json';lock=status.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    pre=read('runs/pipeline/conditional_item_strength_trials_v14.json');state={'stage':'waiting_for_correctness_and_completed_study_slots','finished':False,'no_promotion':True,'precommit':pre,'launcher_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()};atomic(status,state)
    resources=['runs/eval/identity_vs_choice_400.json','runs/eval/expected_value_vs_choice_400.json']
    while not (read('runs/engine/conditional_items_holdout_v14/report.json').get('seed_domains_disjoint') and all(read(p).get('attempted_games')==400 and 'adapter_source_hashes' in read(p) for p in resources)):time.sleep(5)
    if not tracker_gate_passes():raise RuntimeError('Current tracker gate failed')
    for p in resources:
        r=read(p)
        if r['games']!=400 or r['crashes'] or r['timeouts'] or not unchanged(r):raise RuntimeError('Prior study needs primary review: '+p)
    for p in pre['correctness']:
        r=read(p)
        if not r.get('gate_pass') or not unchanged(r):raise RuntimeError('Correctness prerequisite failed: '+p)
    smoke=read(pre['transport_smoke'])
    if smoke.get('games')!=2 or smoke['crashes'] or smoke['timeouts'] or not unchanged(smoke) or not smoke['equal_compute']:raise RuntimeError('Transport prerequisite failed')
    env={**os.environ,'PYTHONPATH':str(ROOT)};children=[]
    for trial in pre['trials']:
        if (ROOT/trial['screen']).exists():raise RuntimeError('Screen already exists; review rather than duplicate')
        command=[sys.executable,'-u','scripts/evaluate_conditional_v14.py','--one',trial['one'],'--two',trial['two'],'--games','100','--workers','2','--output',trial['screen']]
        with (ROOT/trial['screen']).with_suffix('.log').open('a') as log:screen=subprocess.Popen(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        with (ROOT/trial['full']).with_suffix('.coordinator.log').open('a') as log:extension=subprocess.Popen([sys.executable,'-u','scripts/extend_study.py','--screen',trial['screen'],'--output',trial['full'],'--script','scripts/evaluate_conditional_v14.py'],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        children.append((screen,extension));state.setdefault('jobs',[]).append({'trial':trial,'screen_pid':screen.pid,'extension_pid':extension.pid})
    state['stage']='running_preregistered_screens_and_extensions';atomic(status,state)
    for screen,extension in children:
        if screen.wait() or extension.wait():raise RuntimeError('Conditional item study child failed')
    state.update(stage='finished_studies_review_required',finished=True);atomic(status,state)

if __name__=='__main__':main()
