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
    status=ROOT/'runs/pipeline/conditional_origins_studies_v15b.json';lock=status.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    pre=read('runs/pipeline/conditional_origins_strength_trials_v15b.json');state={'stage':'waiting_for_correctness_and_completed_study_slots','finished':False,'no_promotion':True,'precommit':pre,'launcher_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()};atomic(status,state)
    resources=['runs/eval/conditional_item_vs_parent_400.extension_state.json','runs/eval/conditional_item_vs_floor_400.extension_state.json']
    while not (read('runs/sets/conditional_origins_holdout_v15b/report.json').get('seed_domains_disjoint') and all(read(p).get('finished') for p in resources)):
        validation=read('runs/pipeline/conditional_origins_validation_v15b.json')
        if validation.get('finished') and validation.get('stage')!='correctness_passed_strength_untested':
            state.update(stage='failed_correctness_prerequisite',finished=True);atomic(status,state);return
        time.sleep(5)
    if not tracker_gate_passes():raise RuntimeError('Current tracker gate failed')
    for p in resources:
        state_record=read(p);r=read(state_record['result'])
        if r.get('games') not in (100,400) or r['crashes'] or r['timeouts'] or not unchanged(r):raise RuntimeError('Prior study needs primary review: '+p)
        if r['games']==100 and not r['ci95_paired'][1]<.5:raise RuntimeError('Invalid prior screening stop')
    for p in pre['correctness']:
        r=read(p)
        if not r.get('gate_pass') or not unchanged(r):raise RuntimeError('Correctness prerequisite failed: '+p)
    smoke=read(pre['transport_smoke'])
    if smoke.get('games')!=2 or smoke['crashes'] or smoke['timeouts'] or not unchanged(smoke) or not smoke['equal_compute']:raise RuntimeError('Transport prerequisite failed')
    prior_external=read('runs/eval/conditional_bayes_500_vs_foulplay_400.json')
    prior_internals=[read('runs/eval/conditional_item_vs_'+name+'_400.json') for name in ('parent','floor')]
    if prior_external.get('external_better_than_foulplay_gate_pass') and all(r.get('promotion_gate_pass') for r in prior_internals):
        state.update(stage='existing_candidate_satisfied_target_review_before_more_trials',finished=True);atomic(status,state);return
    os.nice(10)
    env={**os.environ,'PYTHONPATH':str(ROOT)};children=[]
    for trial in pre['trials']:
        if (ROOT/trial['screen']).exists():raise RuntimeError('Screen already exists; review rather than duplicate')
        command=[sys.executable,'-u','scripts/evaluate_origins_v15.py','--one',trial['one'],'--two',trial['two'],'--games','100','--workers','2','--output',trial['screen']]
        with (ROOT/trial['screen']).with_suffix('.log').open('a') as log:screen=subprocess.Popen(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        with (ROOT/trial['full']).with_suffix('.coordinator.log').open('a') as log:extension=subprocess.Popen([sys.executable,'-u','scripts/extend_origins_study_v15.py','--screen',trial['screen'],'--output',trial['full'],'--script','scripts/evaluate_origins_v15.py'],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        children.append((screen,extension));state.setdefault('jobs',[]).append({'trial':trial,'screen_pid':screen.pid,'extension_pid':extension.pid})
    state['stage']='running_preregistered_screens_and_extensions';atomic(status,state)
    for screen,extension in children:
        if screen.wait() or extension.wait():raise RuntimeError('Conditional item study child failed')
    state.update(stage='finished_studies_review_required',finished=True);atomic(status,state)

if __name__=='__main__':main()
