"""Freeze and encode strict original/new replays into resumable, leak-safe shards."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import sys
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import numpy as np
from cynthia.battle.tracker import Tracker,to_id
from cynthia.eval.policies import Policy
from cynthia.learn.features import features,chosen_index
from cynthia.data.collect import atomic

ROOT=Path(__file__).resolve().parents[1]
SOURCE=Path.home()/'Downloads/data/replays'


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',default='runs/datasets/replays_combined_v1');p.add_argument('--minimum-battles',type=int,default=20000);p.add_argument('--limit',type=int,default=0);p.add_argument('--workers',type=int,default=1);p.add_argument('--shard',type=int);p.add_argument('--encoder',choices=['v1','v2'],default='v1');a=p.parse_args()
    out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True);frozen=out/'sources.json'
    versions={f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in ('cynthia/battle/tracker.py','cynthia/learn/features.py','cynthia/eval/policies.py','data/dex_gen9.json')}
    versions['encoder']=a.encoder
    if a.encoder=='v2':
        for name in ['cynthia/learn/features_v2.py','cynthia/beliefs/evidence.py','cynthia/beliefs/model.py','data/dex_features_v2.json','data/sets_gen9.json']:versions[name]=hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
    lock=out/'encoder_versions.json'
    if lock.exists():
        if json.loads(lock.read_text())!=versions:raise RuntimeError('Encoder changed: choose a new dataset output directory')
    else:atomic(lock,versions)
    if frozen.exists():source_manifest=json.loads(frozen.read_text());records=source_manifest['records'];top_players=set(source_manifest['top_players'])
    else:
        base=json.loads((SOURCE/'manifest.json').read_text());accepted=json.loads((SOURCE/'accepted-manifest.json').read_text())
        ids={r['id'] for r in accepted['records']}
        records=[{**r,'snapshot':str(ROOT/'runs/reconstructed_strict'/(r['id']+'.json.gz'))} for r in base['records'] if r['id'] in ids]
        top_players={to_id(s.split(' (rank ')[0]) for r in records for s in r['sources']}
        extra=ROOT/'runs/reconstruction/new/accepted.json'
        if extra.exists():
            for r in json.loads(extra.read_text()):
                if r.get('passed') and r['id'] not in ids:
                    records.append({'id':r['id'],'snapshot':r['snapshot'],'uploadtime':r['uploadtime'],'players':r['players'],'sources':[],'version':r['commit']});ids.add(r['id'])
        ladder=ROOT/'runs/collection/top200/ladder.json'
        if ladder.exists():top_players.update(r['userid'] for r in json.loads(ladder.read_text())['toplist'][:200])
        records.sort(key=lambda r:(r.get('uploadtime') or 0,r['id']))
        if a.limit:records=records[:a.limit]
        if len(records)<a.minimum_battles:raise RuntimeError(f'Need {a.minimum_battles} strict battles; {len(records)} currently available')
        source_manifest={'records':records,'top_players':sorted(top_players),'chronological_order':'uploadtime, battle_id'};atomic(frozen,source_manifest)
    if a.workers>1 and a.shard is None:
        pending=[i for i in range((len(records)+99)//100) if not (out/f'shard_{i:03}.npz').exists() or not (out/f'shard_{i:03}.json').exists()]
        def build(index):
            with (out/f'shard_{index:03}.build.log').open('a') as log:
                result=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--output',str(out),'--minimum-battles','1','--shard',str(index),'--encoder',a.encoder],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
            if result.returncode:raise RuntimeError(f'Shard {index} failed; inspect its build log')
            print(json.dumps({'completed_shard':index}),flush=True)
        with ThreadPoolExecutor(max_workers=a.workers) as pool:list(pool.map(build,pending))
    encode=features
    if a.encoder=='v2':
        from cynthia.learn.features_v2 import features as encode
    dex=json.loads((ROOT/'data/dex_gen9.json').read_text());baseline=Policy('maxdamage')
    report={'code_version':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'encoder':a.encoder,'source_battles':len(records),'processed_battles':0,'strict_verified_battles':0,
            'decisions':0,'quality_rejected':0,'action_rejected':0,'errors':[],'splits':{s:{'battles':0,'decisions':0} for s in ('train','validation','test')},
            'encoder_versions':versions,'hidden_truth_is_model_input':False,'sources_sha256':hashlib.sha256(frozen.read_bytes()).hexdigest(),
            'prediction_definition':'chosen switch OR action differs from public-information maxdamage baseline; forced switches also reported separately'}
    cut1=int(len(records)*.8);cut2=int(len(records)*.9)
    for start in range(0,len(records),100):
        index=start//100
        if a.shard is not None and a.shard!=index:continue
        target=out/f'shard_{index:03}.npz';meta=out/f'shard_{index:03}.json'
        if target.exists() and meta.exists():
            delta=json.loads(meta.read_text())
            for k in ('processed_battles','strict_verified_battles','decisions','quality_rejected','action_rejected'):report[k]+=delta[k]
            report['errors']+=delta['errors']
            for split in report['splits']:
                for k in ('battles','decisions'):report['splits'][split][k]+=delta['splits'][split][k]
            continue
        before=json.loads(json.dumps(report));rows=[];truths=[]
        with gzip.open(out/f'shard_{index:03}.public.jsonl.gz','wt',compresslevel=3) as public:
            for ordinal,record in enumerate(records[start:start+100],start):
                split='train' if ordinal<cut1 else 'validation' if ordinal<cut2 else 'test';n=0
                try:
                    data=json.loads(gzip.decompress(Path(record['snapshot']).read_bytes()))
                    if not data.get('strict_validation',{}).get('passed'):raise ValueError('Source replay failed strict validation')
                    report['strict_verified_battles']+=1
                    trackers={s:Tracker(s) for s in ('p1','p2')};offsets={'p1':0,'p2':0};ratings={}
                    for d in data['decisions']:
                        for line in d['publicLog'].splitlines():
                            fields=line.split('|')
                            if len(fields)>5 and fields[1]=='player':
                                try:ratings[fields[2]]=float(fields[5])
                                except ValueError:pass
                        player=d['player'];t=trackers[player];t.feed(d['publicLog'][offsets[player]:]);offsets[player]=len(d['publicLog']);t.update_request(d['request'])
                        name=d['request'].get('side',{}).get('name','');rating=ratings.get(player,0)
                        if to_id(name) not in top_players and rating<1700:report['quality_rejected']+=1;continue
                        actions=t.actions();label=chosen_index(d['action'],actions,d['request'])
                        if label is None:report['action_rejected']+=1;continue
                        x,candidates,mask=encode(t,d['request'],actions,dex)
                        chosen=actions[label].command;is_switch=chosen.startswith('switch');forced=any(d['request'].get('forceSwitch',[]))
                        prediction=is_switch or chosen!=baseline.choose(t,d['request']).command
                        value=.5 if not data.get('winner') else float(to_id(name)==to_id(data['winner']))
                        rows.append((x,candidates,mask,label,value,rating,record['id'],d['turn'],split,is_switch,prediction,forced))
                        truths.append(json.dumps({'battle_id':record['id'],'player':player,'turn':d['turn'],'opponent_sets':[m['set'] for side in d['fullState']['sides'] if side['id']!=player for m in side['pokemon']]},separators=(',',':')))
                        public.write(json.dumps({'battle_id':record['id'],'player':player,'turn':d['turn'],'state':t.snapshot(),'request':d['request'],
                            'legal_actions':[action.command for action in actions],'chosen':chosen,'rating':rating,'result':value},separators=(',',':'))+'\n');n+=1
                except Exception as error:report['errors'].append({'battle':record['id'],'type':type(error).__name__,'message':str(error)})
                report['processed_battles']+=1;report['decisions']+=n;report['splits'][split]['battles']+=1;report['splits'][split]['decisions']+=n
        if rows:
            columns=list(zip(*rows));np.savez_compressed(target,state=np.stack(columns[0]),actions=np.stack(columns[1]),mask=np.stack(columns[2]),
                label=np.array(columns[3],dtype=np.int64),value=np.array(columns[4],dtype=np.float32),rating=np.array(columns[5],dtype=np.float32),
                battle_id=np.array(columns[6]),turn=np.array(columns[7]),split=np.array(columns[8]),prediction_switch=np.array(columns[9]),
                prediction_situation=np.array(columns[10]),forced_switch=np.array(columns[11]))
            np.savez_compressed(out/f'shard_{index:03}.truth.npz',verified_hidden_truth=np.array(truths))
        delta={'errors':report['errors'][len(before['errors']):],'splits':{s:{k:report['splits'][s][k]-before['splits'][s][k] for k in ('battles','decisions')} for s in report['splits']}}
        for key in ('processed_battles','strict_verified_battles','decisions','quality_rejected','action_rejected'):delta[key]=report[key]-before[key]
        atomic(meta,delta)
        if a.shard is None:atomic(out/'manifest.json',report)
        print(json.dumps({'battles':report['processed_battles'],'decisions':report['decisions'],'errors':len(report['errors'])}),flush=True)
    if a.shard is not None:return
    report['finished']=True;report['hidden_truth_verified']=report['strict_verified_battles']==len(records)
    report['phase_gate_pass']=len(records)>=20000 and report['hidden_truth_verified'] and not report['errors']
    atomic(out/'manifest.json',report)


if __name__=='__main__':main()
