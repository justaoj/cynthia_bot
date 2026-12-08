"""Checkpointed original-dataset conversion; public features and hidden audit truth separated."""
import argparse
import gzip
import json
from pathlib import Path
import re
import subprocess
import numpy as np
from cynthia.battle.tracker import Tracker,to_id
from cynthia.learn.features import features,chosen_index
from cynthia.data.collect import atomic

ROOT=Path(__file__).resolve().parents[1]
SOURCE=Path.home()/'Downloads/data/replays'
OUT=ROOT/'runs/datasets/replays_v1'


def main():
    global OUT
    parser=argparse.ArgumentParser();parser.add_argument('--output',default='runs/datasets/replays_v1')
    args=parser.parse_args();OUT=ROOT/args.output
    OUT.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((SOURCE/'manifest.json').read_text())
    accepted=json.loads((SOURCE/'accepted-manifest.json').read_text())
    accepted_ids={r['id'] for r in accepted['records']}
    records=sorted((r for r in manifest['records'] if r['id'] in accepted_ids),key=lambda r:(r['uploadtime'],r['id']))
    top_players={to_id(s.split(' (rank ')[0]) for r in records for s in r['sources']}
    dex=json.loads((ROOT/'data/dex_gen9.json').read_text())
    version=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    report={'code_version':version,'source_battles':len(records),'processed_battles':0,'decisions':0,'quality_rejected':0,'action_rejected':0,'errors':[],
            'splits':{},'hidden_truth_verified':False,'source_acceptance_rule':accepted['acceptanceRule'],
            'warning':'Hidden truth is audit-only and known to contain public-evidence contradictions; not training input. Phase 8 reconstruction gate remains unpassed.'}
    for split in ('train','validation','test'):
        report['splits'][split]={'battles':0,'decisions':0}
    cut1=int(len(records)*.8);cut2=int(len(records)*.9)
    for start in range(0,len(records),100):
        target=OUT/f'shard_{start//100:03}.npz';meta=OUT/f'shard_{start//100:03}.json'
        if target.exists() and meta.exists():
            old=json.loads(meta.read_text())
            for k in ('processed_battles','decisions','quality_rejected','action_rejected'):report[k]+=old[k]
            report['errors']+=old['errors']
            for split in report['splits']:
                for k in ('battles','decisions'):report['splits'][split][k]+=old['splits'][split][k]
            continue
        before=json.loads(json.dumps(report));rows=[];truths=[]
        public_path=OUT/f'shard_{start//100:03}.public.jsonl.gz'
        with gzip.open(public_path,'wt') as public:
            for idx,r in enumerate(records[start:start+100],start):
                split='train' if idx<cut1 else 'validation' if idx<cut2 else 'test'
                data=json.loads(gzip.decompress((SOURCE/'reconstructed'/(r['id']+'.json.gz')).read_bytes()))
                trackers={s:Tracker(s) for s in ('p1','p2')};offsets={'p1':0,'p2':0};n=0
                ratings={}
                try:
                    for d in data['decisions']:
                        for line in d['publicLog'].splitlines():
                            p=line.split('|')
                            if len(p)>5 and p[1]=='player':
                                try:ratings[p[2]]=float(p[5])
                                except ValueError:pass
                        player=d['player'];t=trackers[player]
                        t.feed(d['publicLog'][offsets[player]:]);offsets[player]=len(d['publicLog']);t.update_request(d['request'])
                        name=d['request'].get('side',{}).get('name','')
                        rating=ratings.get(player,0)
                        if to_id(name) not in top_players and rating<1700:report['quality_rejected']+=1;continue
                        actions=t.actions();label=chosen_index(d['action'],actions,d['request'])
                        if label is None:report['action_rejected']+=1;continue
                        state,candidate,mask=features(t,d['request'],actions,dex)
                        value=.5 if not data.get('winner') else float(to_id(name)==to_id(data['winner']))
                        rows.append((state,candidate,mask,label,value,rating,r['id'],d['turn'],split,actions[label].command.startswith('switch')))
                        truths.append(json.dumps({'battle_id':r['id'],'player':player,'turn':d['turn'],
                            'opponent_sets':[m['set'] for s in d['fullState']['sides'] if s['id']!=player for m in s['pokemon']]},separators=(',',':')))
                        public.write(json.dumps({'battle_id':r['id'],'player':player,'turn':d['turn'],'state':t.snapshot(),
                            'request':d['request'],'legal_actions':[a.command for a in actions],'chosen':actions[label].command,'rating':rating,'result':value},separators=(',',':'))+'\n')
                        n+=1
                except Exception as e:report['errors'].append({'battle':r['id'],'type':type(e).__name__,'message':str(e)})
                report['processed_battles']+=1;report['decisions']+=n;report['splits'][split]['battles']+=1;report['splits'][split]['decisions']+=n
        if rows:
            columns=list(zip(*rows))
            np.savez_compressed(target,state=np.stack(columns[0]),actions=np.stack(columns[1]),mask=np.stack(columns[2]),
                label=np.array(columns[3],dtype=np.int64),value=np.array(columns[4],dtype=np.float32),rating=np.array(columns[5],dtype=np.float32),
                battle_id=np.array(columns[6]),turn=np.array(columns[7]),split=np.array(columns[8]),prediction_switch=np.array(columns[9]))
            np.savez_compressed(OUT/f'shard_{start//100:03}.truth.npz',unverified_hidden_truth=np.array(truths))
        delta={'errors':report['errors'][len(before['errors']):], 'splits':{s:{k:report['splits'][s][k]-before['splits'][s][k] for k in ('battles','decisions')} for s in report['splits']}}
        for k in ('processed_battles','decisions','quality_rejected','action_rejected'):delta[k]=report[k]-before[k]
        atomic(meta,delta);atomic(OUT/'manifest.json',report)
        print(json.dumps({'processed_battles':report['processed_battles'],'decisions':report['decisions'],'errors':len(report['errors'])}),flush=True)
    report['finished']=True;report['phase_gate_pass']=False
    atomic(OUT/'manifest.json',report)


if __name__=='__main__':main()
