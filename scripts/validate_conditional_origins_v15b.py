"""Disjoint conditional-original-item correctness holdout; never promotes a policy."""
import fcntl,hashlib,json,os,subprocess,sys,time
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.gates import tracker_gate_passes
ROOT=Path(__file__).resolve().parents[1]


def read(path):
    try:return json.loads((ROOT/path).read_text())
    except (FileNotFoundError,ValueError):return {}


def valid(r):
    h=r.get('source_hashes',{})
    return r.get('gate_pass') and r.get('source_unchanged') and h and all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==v for p,v in h.items())


def domain(folder):return {json.loads(p.read_text())['seed']&65535 for p in (ROOT/folder).glob('game_*.json')}


def main():
    status=ROOT/'runs/pipeline/conditional_origins_validation_v15b.json';lock=status.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    state={'stage':'waiting_for_conditional_origin_calibration','finished':False,'no_promotion':True,'launcher_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()};atomic(status,state)
    cal='runs/sets/conditional_origins_calibration_v15b';hold='runs/sets/conditional_origins_holdout_v15b'
    while not read(cal+'/report.json'):time.sleep(5)
    if not valid(read(cal+'/report.json')):state.update(stage='failed_calibration_prerequisite',finished=True);atomic(status,state);return
    if not tracker_gate_passes():raise RuntimeError('Tracker gate no longer current')
    state['stage']='running_conditional_origin_holdout';atomic(status,state)
    with (ROOT/(hold+'.log')).open('a') as log:subprocess.run([sys.executable,'-u','scripts/audit_conditional_origins_v15b.py','--observations','300','--start-seed','200000','--output',hold],cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT)},stdout=log,stderr=subprocess.STDOUT,check=True)
    if not valid(read(hold+'/report.json')):state.update(stage='failed_holdout',finished=True);atomic(status,state);return
    if domain(cal)&domain(hold):raise RuntimeError('Actual simulator seed domains overlap')
    r=read(hold+'/report.json');r.update(seed_domains_disjoint=True,calibration_report_sha256=hashlib.sha256((ROOT/cal/'report.json').read_bytes()).hexdigest());atomic(ROOT/hold/'report.json',r)
    state.update(stage='correctness_passed_strength_untested',finished=True,no_promotion=True);atomic(status,state)

if __name__=='__main__':main()
