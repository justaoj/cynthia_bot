"""Finite, checkpointed self-play collection and mixed replay fine-tuning.

Search visit shares are policy targets; final outcomes are value targets.
Unsearched fallback decisions are excluded from policy/value training here.
"""
import argparse
import fcntl
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path
import random
import subprocess
import time
import numpy as np
import torch
from cynthia.battle.actions import legal_actions
from cynthia.battle.tracker import Tracker
from cynthia.data.collect import atomic
from cynthia.engine.floor import FloorPolicy
from cynthia.eval.simulator import Simulator
from cynthia.learn.features_v2 import features
from cynthia.learn.inference import NeuralPolicy
from cynthia.learn.model_v2 import PolicyValueV2

ROOT=Path(__file__).resolve().parents[1]
SOURCES=['scripts/selfplay_cycle.py','cynthia/learn/model_v2.py','cynthia/learn/inference.py','cynthia/engine/floor.py','cynthia/engine/worlds.py','cynthia/engine/convert.py','cynthia/engine/time_manager.py','cynthia/battle/tracker.py','cynthia/battle/actions.py','cynthia/learn/features_v2.py','cynthia/learn/features.py','cynthia/beliefs/model.py','cynthia/beliefs/evidence.py','data/sets_gen9.json','data/dex_gen9.json','data/dex_engine.json','data/dex_features_v2.json','data/tracker_feature_compatibility.json','scripts/simulator.cjs']


def generate(task):
    game_index,budget,worlds,directory,seed_offset=task;seed=2026120600+game_index+seed_offset;rows=[];players=[FloorPolicy(budget,worlds,seed=seed+i) for i in range(2)]
    trackers=[Tracker('p1'),Tracker('p2')];offsets=[0,0];dex=players[0].fallback.dex
    with Simulator() as sim:
        state=sim.call(op='init',seed=[seed&65535,seed>>16,8,12],p1={'seed':[seed&65535,seed>>16,8,1]},p2={'seed':[seed&65535,seed>>16,8,2]})
        count=0
        while not state['ended']:
            if count>5000:raise TimeoutError('Self-play 5000-choice limit')
            pending=[]
            for i,view in enumerate(state['views']):
                delta=view['log'][offsets[i]:];offsets[i]=len(view['log']);players[i].observe_public(delta,trackers[i].own);trackers[i].feed(delta)
                request=view['request'];trackers[i].update_request(request)
                if not request or request.get('wait'):continue
                actions=legal_actions(request);action=players[i].choose(trackers[i],request);diagnostic=players[i].last_diagnostics
                shares=diagnostic.get('shares',{});total=sum(shares.get(a.command,0) for a in actions)
                if total>0:
                    encoded=features(trackers[i],request,actions,dex);target=np.zeros(20,dtype='float32')
                    for j,a in enumerate(actions):target[j]=shares.get(a.command,0)/total
                    rows.append((i,*encoded,target))
                pending.append((i,action.command));count+=1
            if not pending:raise RuntimeError('No actionable self-play requests')
            for i,command in pending:state=sim.call(op='choose',side='p'+str(i+1),choice=command)
        values=[.5 if not state['winner'] else float(state['winner']==f'Cynthia {row[0]+1}') for row in rows]
    fields={name:np.stack([row[j] for row in rows]) for j,name in enumerate(('state','actions','mask','policy_target'),start=1)}
    fields['value']=np.array(values,dtype='float32');fields['battle_id']=np.array([str(game_index)]*len(rows));fields['label']=fields['policy_target'].argmax(1)
    path=Path(directory)/f'game_{game_index:05}.npz';tmp=path.with_suffix('.tmp.npz');np.savez_compressed(tmp,**fields);tmp.replace(path)
    return {'game':game_index,'seed':seed,'decisions':len(rows),'turns':state['turn'],'winner':state['winner'],'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}


def collect(out,games,budget,worlds,workers,seed_offset=0):
    directory=out/'games';directory.mkdir(parents=True,exist_ok=True);journal=out/'games.jsonl'
    previous=[json.loads(x) for x in journal.read_text().splitlines()] if journal.exists() else [];done={x['game'] for x in previous}
    config={'seed_offset':seed_offset,'games':games,'budget_ms':budget,'worlds':worlds,'policy':'floor','source_hashes':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in SOURCES}}
    lock=out/'collection_settings.json'
    if lock.exists() and json.loads(lock.read_text())!=config:raise RuntimeError('Self-play sources/settings changed; use a new output directory')
    atomic(lock,config)
    version=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    with ProcessPoolExecutor(max_workers=workers) as pool,journal.open('a') as log:
        for row in pool.map(generate,[(i,budget,worlds,str(directory),seed_offset) for i in range(games) if i not in done]):
            log.write(json.dumps(row)+'\n');log.flush();previous.append(row);print(json.dumps(row),flush=True)
    unchanged=all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in config['source_hashes'].items())
    if not unchanged:raise RuntimeError('Self-play source changed during collection')
    atomic(out/'collection.json',{'code_version':version,'source_unchanged':unchanged,'finished':True,'games':len(previous),'decisions':sum(x['decisions'] for x in previous),'settings':config})


def load_selfplay(out,train=True):
    selected=[]
    for path in sorted((out/'games').glob('*.npz')):
        index=int(path.stem.split('_')[-1]);is_train=index%10!=0
        if is_train==train:
            with np.load(path,allow_pickle=False) as pack:selected.append({k:pack[k] for k in ('state','actions','mask','policy_target','value')})
    if not selected:raise ValueError('No self-play split rows')
    return {k:np.concatenate([p[k] for p in selected]) for k in selected[0]}


def replay_subset(dataset,count,rng):
    selected=[];remaining=count
    paths=sorted(dataset.glob('shard_*.npz'));rng.shuffle(paths)
    for path in paths:
        if '.truth.' in path.name:continue
        with np.load(path,allow_pickle=False) as pack:
            indices=np.flatnonzero(pack['split']=='train');rng.shuffle(indices);indices=indices[:remaining]
            if not len(indices):continue
            rows={k:pack[k][indices] for k in ('state','actions','mask','value')};rows['policy_target']=np.eye(20,dtype='float32')[pack['label'][indices]];selected.append(rows);remaining-=len(indices)
        if remaining<=0:break
    if remaining>0:raise ValueError('Insufficient original training decisions')
    return {k:np.concatenate([p[k] for p in selected]) for k in selected[0]}


def train(out,checkpoint,dataset,mix=.5,epochs=3,device_override=None):
    torch.set_num_threads(1);seed=20261206;torch.manual_seed(seed);rng=np.random.default_rng(seed)
    old=torch.load(checkpoint,map_location='cpu',weights_only=True)
    if old.get('encoder')!='v2':raise ValueError('Self-play trainer requires V2 encoder')
    # Validate source compatibility through the same inference loader used in games.
    NeuralPolicy(checkpoint)
    journal=out/'games.jsonl'
    if journal.exists():
        for row in map(json.loads,journal.read_text().splitlines()):
            game_path=out/'games'/f"game_{row['game']:05}.npz"
            if hashlib.sha256(game_path.read_bytes()).hexdigest()!=row['sha256']:raise RuntimeError('Self-play input changed: '+game_path.name)
    new=load_selfplay(out);validation=load_selfplay(out,False);original=replay_subset(dataset,max(1,int(len(new['value'])*(1-mix)/mix)),rng)
    data={k:np.concatenate([new[k],original[k]]) for k in new};device=device_override or ('mps' if torch.backends.mps.is_available() else 'cpu')
    model=PolicyValueV2().to(device);model.load_state_dict(old['model']);optimizer=torch.optim.AdamW(model.parameters(),lr=.0001)
    report={'code_version':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'finished':False,'seed':seed,'device':device,'selfplay_fraction':mix,'epochs':[],'parent_checkpoint':str(checkpoint),'parent_sha256':hashlib.sha256(checkpoint.read_bytes()).hexdigest(),
            'selfplay_manifest_sha256':hashlib.sha256(journal.read_bytes()).hexdigest() if journal.exists() else None,'replay_manifest_sha256':hashlib.sha256((dataset/'manifest.json').read_bytes()).hexdigest(),'selfplay_train_decisions':len(new['value']),'replay_train_decisions':len(original['value']),'promoted':False}
    start_epoch=0
    previous=out/'candidate.pt'
    if previous.exists():
        saved=torch.load(previous,map_location='cpu',weights_only=True);prior=saved['selfplay_training']
        for key in ('parent_sha256','selfplay_manifest_sha256','replay_manifest_sha256','selfplay_fraction','selfplay_train_decisions','replay_train_decisions'):
            if prior[key]!=report[key]:raise RuntimeError('Self-play training settings changed: '+key)
        model.load_state_dict(saved['model']);optimizer.load_state_dict(saved['optimizer']);start_epoch=saved['epoch'];report=prior;report['finished']=False
        rng.bit_generator.state=json.loads(saved['numpy_rng_state']);torch.set_rng_state(saved['torch_rng_state'])
        if device=='mps' and saved.get('mps_rng_state') is not None:torch.mps.set_rng_state(saved['mps_rng_state'])
    for epoch in range(start_epoch,epochs):
        model.train();loss_sum=0.;order=rng.permutation(len(data['value']))
        for start in range(0,len(order),512):
            ix=order[start:start+512];inputs=[torch.from_numpy(data[k][ix]).to(device) for k in ('state','actions','mask')];target=torch.from_numpy(data['policy_target'][ix]).to(device);value=torch.from_numpy(data['value'][ix]).to(device)
            logits,predicted=model(*inputs);loss=-(target*logits.log_softmax(-1)).sum(-1).mean()+.5*torch.nn.functional.binary_cross_entropy_with_logits(predicted,value)
            optimizer.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),5.);optimizer.step();loss_sum+=float(loss.item())*len(ix)
        model.eval();brier=0.;policy_loss=0.
        with torch.inference_mode():
            for start in range(0,len(validation['value']),512):
                ix=slice(start,start+512);inputs=[torch.from_numpy(validation[k][ix]).to(device) for k in ('state','actions','mask')];logits,values=model(*inputs)
                target=torch.from_numpy(validation['policy_target'][ix]).to(device);truth=torch.from_numpy(validation['value'][ix]).to(device)
                policy_loss+=float((-(target*logits.log_softmax(-1)).sum(-1)).sum().item());brier+=float(((values.sigmoid()-truth)**2).sum().item())
        metrics={'epoch':epoch+1,'train_loss':loss_sum/len(order),'validation_policy_cross_entropy':policy_loss/len(validation['value']),'validation_value_brier':brier/len(validation['value'])};report['epochs'].append(metrics)
        payload={'model':{k:v.detach().cpu() for k,v in model.state_dict().items()},'optimizer':optimizer.state_dict(),'encoder':'v2','feature_versions':old['feature_versions'],'epoch':epoch+1,'seed':seed,'selfplay_training':report,'numpy_rng_state':json.dumps(rng.bit_generator.state),'torch_rng_state':torch.get_rng_state(),'mps_rng_state':torch.mps.get_rng_state() if device=='mps' else None}
        target=out/'candidate.pt';tmp=out/'candidate.tmp.pt';torch.save(payload,tmp);tmp.replace(target);atomic(out/'training.json',report)
    report['finished']=True;atomic(out/'training.json',report)


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--games',type=int,default=100);p.add_argument('--budget-ms',type=int,default=10);p.add_argument('--worlds',type=int,default=2);p.add_argument('--workers',type=int,default=2);p.add_argument('--seed-offset',type=int,default=0);p.add_argument('--checkpoint',required=True);p.add_argument('--wait-parent-report');p.add_argument('--dataset',default='runs/datasets/replays_20000_v2');p.add_argument('--selfplay-fraction',type=float,default=.5);a=p.parse_args()
    out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
    instance_lock=(out/'run.lock').open('a')
    try:fcntl.flock(instance_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:raise SystemExit('This self-play output already has a running job')
    collect(out,a.games,a.budget_ms,a.worlds,a.workers,a.seed_offset)
    if a.wait_parent_report:
        report=ROOT/a.wait_parent_report
        while not report.exists() or not json.loads(report.read_text()).get('finished'):
            atomic(out/'waiting.json',{'stage':'waiting_for_parent_training','report':str(report)});time.sleep(15)
    train(out,ROOT/a.checkpoint,ROOT/a.dataset,a.selfplay_fraction)

if __name__=='__main__':main()
