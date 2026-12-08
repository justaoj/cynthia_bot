"""Finite revisit of failed learned methods after the larger dataset arrives."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from cynthia.data.collect import atomic
from cynthia.eval.gates import tracker_gate_passes
from scripts.selfplay_cycle import train

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'runs/pipeline/full_pool_validation.json'


def read(name):
    try:return json.loads((ROOT/name).read_text())
    except (FileNotFoundError,ValueError):return {}


def main():
    lock=(ROOT/'runs/pipeline/full_pool_validation.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    record=read('runs/pipeline/full_pool_validation.json') or {'experiments':{},'finished':False}
    def save(stage,**fields):record.update(stage=stage,**fields);atomic(OUT,record)
    def compare(name,candidate,baseline):
        if name in record['experiments']:return record['experiments'][name]
        for n in (100,400):
            path=f'runs/eval/{name}_{n}.json';save('evaluating_'+name+f'_{n}')
            if not read(path):
                with (ROOT/f'runs/eval/{name}_{n}.log').open('a') as log:
                    subprocess.run([sys.executable,'-u','scripts/evaluate.py','--one',candidate,'--two',baseline,'--games',str(n),'--workers','2','--output',path],cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT)},stdout=log,stderr=subprocess.STDOUT,check=True)
            result=read(path);identities={(x['seed'],x['swap']) for x in result['results']}
            if len(result['results'])!=n or identities!={(s,b) for s in range(n//2) for b in (False,True)}:raise RuntimeError('Invalid paired fixture set')
            if result['crashes'] or not result['source_unchanged']:raise RuntimeError('Invalid full-pool comparison')
            if n==100 and result['ci95_paired'][1]<.5:break
        summary={k:result[k] for k in ('candidate','opponent','games','wins','losses','ties','score','ci95_paired','crashes','timeouts','promotion_gate_pass','code_version','source_unchanged')}
        record['experiments'][name]=summary;save('completed_'+name);return summary
    try:
        while not (tracker_gate_passes() and read('runs/models/replays_full_pool_v2/report.json').get('finished') and read('runs/pipeline/learning_experiments.json').get('finished') and read('runs/pipeline/full_pool_validation_baseline.json')):
            save('waiting_for_full_model_initial_experiments_and_baseline');time.sleep(15)
        baseline=read('runs/pipeline/full_pool_validation_baseline.json')['floor_baseline'];parts=baseline.split(':')
        if parts[0]!='floor':raise RuntimeError('Expected the selected floor control')
        worlds=int(parts[2]);deep_baseline=':'.join([parts[0],'100',*parts[2:]])
        report=read('runs/models/replays_full_pool_v2/report.json');selected=max(report['models'],key=lambda row:row['epochs'][-1]['validation']['top1']);fraction=round(selected['fraction']*100)
        checkpoint=f'runs/models/replays_full_pool_v2/model_{fraction}.pt'
        save('selected_full_pool_checkpoint',checkpoint=checkpoint,selection_rule='highest final validation top1 across fractions; test metrics not used',selected_fraction=selected['fraction'],floor_baseline=baseline)
        compare('full_pool_direct_vs_selected_floor','learned:'+checkpoint,baseline)
        compare('full_pool_action_weighted_vs_selected_floor',f'weighted:100:{worlds}:'+checkpoint,deep_baseline)
        compare('full_pool_learning_search_vs_selected_floor',f'learning:100:{worlds}:'+checkpoint,deep_baseline)
        # Revisit self-play once with the new parent, retaining the original
        # independent holdout groups and mixing all completed corrected cycles.
        out=ROOT/'runs/selfplay/full_pool_revisit';games=out/'games';games.mkdir(parents=True,exist_ok=True);journal=[];sources=[];offset=0
        for directory in sorted((ROOT/'runs/selfplay').glob('scripted_pressure_cycle_*')):
            collection=read(str(directory/'collection.json'))
            if not collection.get('finished') or not collection.get('source_unchanged'):continue
            sources.append({'collection':str(directory/'collection.json'),'sha256':hashlib.sha256((directory/'collection.json').read_bytes()).hexdigest()})
            rows=[json.loads(l) for l in (directory/'games.jsonl').read_text().splitlines()]
            for row in rows:
                target=games/f"game_{offset+row['game']:05}.npz";original=directory/'games'/f"game_{row['game']:05}.npz"
                if not target.exists():os.link(original,target)
                journal.append({**row,'game':offset+row['game'],'source':str(original)})
            offset+=len(rows)
        if journal:
            encoded=''.join(json.dumps(row)+'\n' for row in journal);manifest=out/'games.jsonl'
            if manifest.exists() and manifest.read_text()!=encoded:raise RuntimeError('Combined self-play sources changed')
            manifest.write_text(encoded);atomic(out/'collection.json',{'finished':True,'games':len(journal),'source_collections':sources,'method':'immutable hardlinks; each source holdout index retained by 100-game offsets'})
            if not read(str(out/'training.json')).get('finished'):
                save('fine_tuning_full_pool_with_combined_selfplay');train(out,ROOT/checkpoint,ROOT/'runs/datasets/replays_full_pool_v2',.5)
            compare('full_pool_selfplay_revisit_vs_selected_floor',f'learning:100:{worlds}:runs/selfplay/full_pool_revisit/candidate.pt',deep_baseline)
        save('finished',finished=True)
    except Exception as error:save('failed',finished=False,error={'type':type(error).__name__,'message':str(error)});raise

if __name__=='__main__':main()
