"""Checkpointed current-task coordinator: strict 20k curve, then full finite pool."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
from cynthia.data.collect import atomic

ROOT=Path(__file__).resolve().parents[1]

def read(path):
    try:return json.loads((ROOT/path).read_text())
    except (FileNotFoundError,ValueError):return {}

def strict_count():return 3499+read('runs/reconstruction/new/report.json').get('strict_passed',0)

def command(args,log):
    with (ROOT/log).open('a') as output:subprocess.run([sys.executable,'-u',*args],cwd=ROOT,stdout=output,stderr=subprocess.STDOUT,check=True)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--workers',type=int,default=4);parser.add_argument('--encoder',choices=['v1','v2'],default='v1');a=parser.parse_args()
    directory=ROOT/'runs/pipeline';directory.mkdir(parents=True,exist_ok=True)
    record=read('runs/pipeline/expanded_training.json');record.setdefault('stages',{});record.pop('hold_reason',None);record['encoder']=a.encoder
    def save(stage,**fields):
        record.update(stage=stage,strict_battles_available=strict_count(),**fields);atomic(directory/'expanded_training.json',record)
    def train(name,limit=0):
        if a.encoder=='v2':name+='_v2'
        dataset=f'runs/datasets/{name}';model=f'runs/models/{name}'
        save('encoding_'+name)
        args=['scripts/build_combined_dataset.py','--output',dataset,'--minimum-battles','20000','--workers',str(a.workers),'--encoder',a.encoder]
        if limit:args+=['--limit',str(limit)]
        if not read(dataset+'/manifest.json').get('finished'):command(args,f'runs/pipeline/{name}_encoding.log')
        save('training_'+name)
        if not read(model+'/report.json').get('finished'):command(['scripts/train_policy_stream.py','--dataset',dataset,'--output',model,'--epochs','3'],f'runs/pipeline/{name}_training.log')
        report=read(model+'/report.json');metrics={r['fraction']:r['test'] for r in report['models']}
        result={'dataset':dataset,'model':model,'source_battles':read(dataset+'/manifest.json')['source_battles'],
                'top1_25_50_100':[metrics[f]['top1'] for f in (.25,.5,1.)],
                'prediction_top1_25_50_100':[metrics[f]['prediction_situations']['top1'] for f in (.25,.5,1.)],
                'accuracy_improved_50_to_100':metrics[1.]['top1']>metrics[.5]['top1'],'promoted':False}
        record['stages'][name]=result;save('completed_'+name);return result
    try:
        while strict_count()<20000:
            save('waiting_for_20000_strict_battles')
            if read('runs/collection/top200/download.json').get('finished') and read('runs/reconstruction/new/report.json').get('finished'):raise RuntimeError('Finite eligible pool exhausted below 20000 strict battles')
            time.sleep(30)
        curve=train('replays_20000',20000)
        # Complete the already enumerated finite collection. If the 20k curve is flat,
        # surface that stop condition before starting a further expanded training run.
        if not curve['accuracy_improved_50_to_100']:
            save('collection_stop_rule_reached',stop_reason='20k held-out action top1 does not improve from 50% to 100%',finished=True)
            return
        while not (read('runs/collection/top200/download.json').get('finished') and read('runs/reconstruction/new/report.json').get('finished')):
            save('waiting_for_finite_pool_reconstruction');time.sleep(30)
        if strict_count()>20000:train('replays_full_pool')
        save('finished',finished=True)
    except Exception as error:
        save('failed',finished=False,error={'type':type(error).__name__,'message':str(error)});raise

if __name__=='__main__':main()
