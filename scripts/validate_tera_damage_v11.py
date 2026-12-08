"""Guarded disjoint correctness pipeline; never promotes a gameplay policy."""
import fcntl,hashlib,json,os,signal,subprocess,sys,time
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.gates import tracker_gate_passes
ROOT=Path(__file__).resolve().parents[1]


def read(path):
    try:return json.loads((ROOT/path).read_text())
    except (FileNotFoundError,ValueError):return {}


def valid(record):
    hashes=record.get('source_hashes',{})
    return record.get('gate_pass') and record.get('source_unchanged') and hashes and all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items())


def domain(folder):return {json.loads(p.read_text())['seed']&65535 for p in (ROOT/folder).glob('game_*.json')}


def main():
    status=ROOT/'runs/pipeline/tera_damage_validation_v11.json';lock=status.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    state={'stage':'waiting_for_tera_calibration','finished':False,'no_promotion':True,'launcher_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()};atomic(status,state)
    cal='runs/engine/tera_return_calibration_v11c';hold='runs/engine/tera_return_holdout_v11'
    while not read(cal+'/report.json'):time.sleep(5)
    if not valid(read(cal+'/report.json')):state.update(stage='failed_tera_calibration_prerequisite',finished=True);atomic(status,state);return
    if not tracker_gate_passes():raise RuntimeError('Tracker gate no longer current')
    state['stage']='running_tera_holdout';atomic(status,state);env={**os.environ,'PYTHONPATH':str(ROOT)}
    with (ROOT/(hold+'.log')).open('a') as log:subprocess.run([sys.executable,'-u','scripts/audit_tera_return_v11.py','--decisions','10000','--start-seed','118000','--output',hold],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
    if not valid(read(hold+'/report.json')):state.update(stage='failed_tera_holdout',finished=True);atomic(status,state);return
    if domain(cal)&domain(hold):raise RuntimeError('Tera calibration/holdout actual seed domains overlap')
    report=read(hold+'/report.json');report.update(seed_domains_disjoint=True,calibration_report_sha256=hashlib.sha256((ROOT/cal/'report.json').read_bytes()).hexdigest());atomic(ROOT/hold/'report.json',report)
    env['PYTHONPATH']=str(ROOT/'runs/engine/versions/struggle_pr29')+os.pathsep+str(ROOT)
    damage_cal='runs/sets/damage_evidence_calibration_v11';damage_hold='runs/sets/damage_evidence_holdout_v11'
    for stage,seed,folder in [('damage_calibration',125000,damage_cal),('damage_holdout',140000,damage_hold)]:
        if not valid(read(cal+'/report.json')) or not valid(read(hold+'/report.json')):raise RuntimeError('Tera correctness sources changed')
        if stage=='damage_holdout' and seed&65535 in domain(damage_cal):raise RuntimeError('Damage holdout start overlaps calibration')
        state.update(stage='running_'+stage,output=folder);atomic(status,state)
        with (ROOT/(folder+'.log')).open('a') as log:
            proc=subprocess.Popen([sys.executable,'-u','scripts/audit_damage_evidence_v11.py','--observations','300','--start-seed',str(seed),'--output',folder],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
            state['child_pid']=proc.pid;atomic(status,state);seen=set()
            while proc.poll() is None:
                for p in (ROOT/folder).glob('game_*.json'):
                    if p in seen:continue
                    r=json.loads(p.read_text());seen.add(p)
                    if r['contradictions']:
                        proc.send_signal(signal.SIGINT);proc.wait(timeout=15)
                        state.update(stage='failed_'+stage+'_true_set_contradiction',finished=True,failing_checkpoint=str(p.relative_to(ROOT)),no_promotion=True);atomic(status,state)
                        atomic(ROOT/folder/'STOPPED_FAILED_CALIBRATION.json',state);return
                time.sleep(1)
            if proc.returncode:raise RuntimeError('Damage correctness audit process failed')
        if not valid(read(folder+'/report.json')):state.update(stage='failed_'+stage,finished=True);atomic(status,state);return
    if domain(damage_cal)&domain(damage_hold):raise RuntimeError('Damage calibration/holdout actual seed domains overlap')
    report=read(damage_hold+'/report.json');report['seed_domains_disjoint']=True;atomic(ROOT/damage_hold/'report.json',report)
    state.update(stage='correctness_passed_strength_untested',finished=True,no_promotion=True);atomic(status,state)

if __name__=='__main__':main()
