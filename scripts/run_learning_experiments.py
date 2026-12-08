"""Finite current-task learning experiments with honest promotion/drop gates."""
import json
import fcntl
from pathlib import Path
import subprocess
import sys
import time
from cynthia.data.collect import atomic
from cynthia.eval.gates import tracker_gate_passes

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'runs/pipeline/learning_experiments.json'


def read(path):
    try:return json.loads((ROOT/path).read_text())
    except (FileNotFoundError,ValueError):return {}


def command(args,log):
    with (ROOT/log).open('a') as output:subprocess.run([sys.executable,'-u',*args],cwd=ROOT,stdout=output,stderr=subprocess.STDOUT,check=True)


def main():
    record=read('runs/pipeline/learning_experiments.json') or {'experiments':{},'cycles':{},'finished':False}
    def save(stage,**fields):record.update(stage=stage,**fields);atomic(OUT,record)
    def compare(name,candidate,baseline):
        while not tracker_gate_passes():save('waiting_for_tracker_gate');time.sleep(15)
        if name in record['experiments']:return record['experiments'][name]
        result=None
        for n in (100,400):
            path=f'runs/eval/{name}_{n}.json';save('evaluating_'+name+f'_{n}')
            if not read(path):command(['scripts/evaluate.py','--one',candidate,'--two',baseline,'--games',str(n),'--workers','2','--output',path],f'runs/eval/{name}_{n}.log')
            result=read(path)
            identities={(row['seed'],row['swap']) for row in result['results']}
            expected={(seed,swap) for seed in range(n//2) for swap in (False,True)}
            if len(result['results'])!=n or identities!=expected:raise RuntimeError('Duplicate or incomplete paired-seed journal: '+name)
            if result['crashes'] or not result['source_unchanged']:raise RuntimeError('Invalid experiment: '+name)
            if n==100 and result['ci95_paired'][1]<.5:break
        summary={k:result[k] for k in ('candidate','opponent','games','wins','losses','ties','score','ci95_paired','crashes','timeouts','promotion_gate_pass','code_version','source_unchanged')}
        summary['dropped_after_screen']=result['games']==100;record['experiments'][name]=summary;save('completed_'+name);return summary
    try:
        while not read('runs/models/replays_20000_v2/report.json').get('finished'):
            save('waiting_for_complete_20000_model');time.sleep(15)
        while not read('runs/eval/floor_10ms_vs_maxdamage_scripted_pressure_400.json'):
            save('waiting_for_validated_selfplay_engine');time.sleep(15)
        floor=read('runs/eval/floor_10ms_vs_maxdamage_scripted_pressure_400.json')
        if not floor['promotion_gate_pass']:raise RuntimeError('The proposed self-play floor did not beat the current best; no current-best search targets available')
        while not read('runs/pipeline/selected_floor.json'):
            save('waiting_for_selected_floor');time.sleep(15)
        baseline=read('runs/pipeline/selected_floor.json')['policy'];parts=baseline.split(':');worlds=int(parts[2]);deep_baseline=':'.join([parts[0],'100',*parts[2:]])
        record['selected_floor']=baseline
        checkpoint='runs/models/replays_20000_v2/model_100.pt'
        compare('v2_direct_vs_maxdamage_scripted_pressure','learned:'+checkpoint,'maxdamage')
        compare('v2_direct_vs_selected_floor','learned:'+checkpoint,baseline)
        compare('v2_action_weighted_vs_selected_floor',f'weighted:100:{worlds}:'+checkpoint,deep_baseline)
        compare('v2_learning_search_vs_selected_floor',f'learning:100:{worlds}:'+checkpoint,deep_baseline)
        # Three finite attempts, fresh seeds and varied old/new data balance. A
        # successful candidate still needs external Foul Play evaluation.
        for cycle,mix in enumerate((.5,.25,.75),1):
            directory=f'runs/selfplay/scripted_pressure_cycle_{cycle:02}'
            if not read(directory+'/training.json').get('finished'):
                save('selfplay_training_cycle_'+str(cycle))
                command(['scripts/selfplay_cycle.py','--output',directory,'--games','100','--budget-ms','10','--worlds',str(worlds),'--workers','2','--seed-offset',str(cycle*1000),'--checkpoint',checkpoint,'--selfplay-fraction',str(mix)],'runs/pipeline/selfplay_cycle_'+str(cycle)+'.log')
            candidate=directory+'/candidate.pt'
            outcome=compare(f'selfplay_scripted_pressure_cycle_{cycle:02}_learning_vs_floor',f'learning:100:{worlds}:'+candidate,deep_baseline)
            record['cycles'][cycle]={'directory':directory,'selfplay_fraction':mix,'promotion_gate_pass':outcome['promotion_gate_pass']};save('completed_cycle_'+str(cycle))
            if outcome['promotion_gate_pass']:break
        save('finished',finished=True)
    except Exception as error:
        save('failed',finished=False,error={'type':type(error).__name__,'message':str(error)});raise

if __name__=='__main__':
    with (ROOT/'runs/pipeline/learning_experiments.lock').open('a') as instance_lock:
        try:fcntl.flock(instance_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise SystemExit('Learning experiment coordinator already running')
        main()
