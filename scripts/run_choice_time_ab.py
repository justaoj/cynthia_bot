"""Finite resumable Phase 10 comparisons; retention requires the 400-game gate."""
import json
import fcntl
from pathlib import Path
import subprocess
import sys
import time
from cynthia.data.collect import atomic
from cynthia.eval.gates import tracker_gate_passes

ROOT=Path(__file__).resolve().parents[1]


def main():
    instance_lock=(ROOT/'runs/eval/phase10_scripted_pressure.lock').open('a')
    try:fcntl.flock(instance_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:raise SystemExit('Choice/time coordinator already running')
    while not tracker_gate_passes():time.sleep(15)
    baseline='floor:10:2:fixed:argmax'
    experiments={'choice_weighted':'floor:10:2:fixed:weighted','time_adaptive':'floor:10:2:adaptive:argmax','worlds_one':'floor:10:1:fixed:argmax','worlds_four':'floor:10:4:fixed:argmax'}
    out=ROOT/'runs/eval/phase10_scripted_pressure';out.mkdir(parents=True,exist_ok=True)
    report={'baseline':baseline,'games_per_comparison':400,'equal_available_budget_ms':10,'one_cpu_lane_per_player':True,'experiments':{},'finished':False}
    for name,candidate in experiments.items():
        path=out/(name+'.json')
        if not path.exists():
            with (out/(name+'.log')).open('a') as log:
                subprocess.run([sys.executable,'-u','scripts/evaluate.py','--one',candidate,'--two',baseline,'--games','400','--workers','2','--output',str(path)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
        record=json.loads(path.read_text())
        report['experiments'][name]={k:record[k] for k in ('games','wins','losses','ties','score','ci95_paired','crashes','timeouts','promotion_gate_pass','code_version','source_unchanged')}
        report['experiments'][name]['retain_change']=record['promotion_gate_pass'];atomic(out/'report.json',report)
    report['finished']=True;atomic(out/'report.json',report)

if __name__=='__main__':main()
