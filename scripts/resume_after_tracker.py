"""Resume the authorized finite jobs only after all strict tracker audits pass."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from cynthia.data.collect import atomic

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'runs/pipeline/tracker_recovery.json'
NEW='runs/tracker/new_pool_scripted_pressure_fix.json'
ORIGINAL='runs/tracker/original_3499_strict_scripted_pressure_fix.json'


def read(name):
    try:return json.loads((ROOT/name).read_text())
    except (FileNotFoundError,ValueError):return {}


def main():
    lock=(ROOT/'runs/pipeline/tracker_recovery.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    record={'finished':False,'jobs':{}}
    def save(stage,**fields):record.update(stage=stage,**fields);atomic(OUT,record)
    def start(name,args,log):
        with (ROOT/log).open('a') as output:process=subprocess.Popen([sys.executable,'-u',*args],cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT)},stdout=output,stderr=subprocess.STDOUT)
        record['jobs'][name]={'pid':process.pid,'args':args,'log':log};save('started_'+name)
    try:
        while not (read(ORIGINAL).get('finished') and read(NEW).get('finished')):
            save('waiting_for_full_strict_audits');time.sleep(5)
        if not read(ORIGINAL).get('passed') or not read(NEW).get('passed'):raise RuntimeError('Strict tracker audit failed; all dependent jobs remain held')
        while not read('runs/reconstruction/new/report.json').get('finished'):save('waiting_for_finite_reconstruction');time.sleep(5)
        expected=read('runs/reconstruction/new/report.json')['strict_passed']
        if read(NEW)['battles']<expected:
            save('auditing_last_reconstructed_battles')
            with (ROOT/'runs/tracker/new_pool_scripted_pressure_fix.log').open('a') as output:
                subprocess.run([sys.executable,'-u','scripts/validate_tracker.py','--reconstructed','runs/reconstructed_new','--expected-battles','0','--workers','4','--resume','--output',NEW],cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT)},stdout=output,stderr=subprocess.STDOUT,check=True)
        original=read(ORIGINAL);new=read(NEW);digest=hashlib.sha256((ROOT/'cynthia/battle/tracker.py').read_bytes()).hexdigest()
        if not original['passed'] or not new['passed'] or new['battles']!=expected:raise RuntimeError('The completed finite cohort does not pass')
        if any(r['source_hashes']['cynthia/battle/tracker.py']!=digest for r in (original,new)):raise RuntimeError('Audit source changed')
        gate={'passed':True,'tracker_sha256':digest,'original_battles':original['battles'],'new_battles':new['battles'],'mismatches':0,
              'reports':{path:hashlib.sha256((ROOT/path).read_bytes()).hexdigest() for path in (ORIGINAL,NEW)}}
        atomic(ROOT/'runs/tracker/current_gate.json',gate);save('tracker_gate_passed',gate=gate)
        expanded=read('runs/pipeline/expanded_training.json');pid=expanded.get('hold_pid')
        if pid:
            command=subprocess.check_output(['ps','-p',str(pid),'-o','command='],text=True).strip()
            if 'scripts/run_expanded_training.py --workers 4 --encoder v2' not in command:raise RuntimeError('Held encoder process identity changed')
            os.kill(pid,signal.SIGCONT);record['resumed_encoder_pid']=pid
        start('floor_promotion',['scripts/evaluate.py','--one','floor:10:2:fixed:argmax','--two','maxdamage','--games','400','--workers','2','--output','runs/eval/floor_10ms_vs_maxdamage_scripted_pressure_400.json'],'runs/eval/floor_10ms_vs_maxdamage_scripted_pressure_400.log')
        start('choice_time_ab',['scripts/run_choice_time_ab.py'],'runs/eval/phase10_scripted_pressure_coordinator.log')
        start('learning_experiments',['scripts/run_learning_experiments.py'],'runs/pipeline/learning_experiments.log')
        start('parallel_external_smoke',['scripts/benchmark_parallel.py','--games','4','--partitions','2','--base-port','8010','--budget-ms','10','--deadline-ms','100','--worlds','2','--output','runs/eval/parallel_external_scripted_pressure_smoke_4.json','--max-seconds','600'],'runs/eval/parallel_external_scripted_pressure_smoke_4.log')
        save('resumed_authorized_finite_jobs',finished=True)
    except Exception as error:save('failed',error={'type':type(error).__name__,'message':str(error)});raise

if __name__=='__main__':main()
