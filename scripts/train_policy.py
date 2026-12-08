"""Reproducible 25/50/100% policy/value pretraining; never promotes a model."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import subprocess
import time
import numpy as np
import torch
from cynthia.learn.model import PolicyValue
from cynthia.data.collect import atomic

ROOT=Path(__file__).resolve().parents[1]


def load(root):
    columns={k:[] for k in ('state','actions','mask','label','value','battle_id','split','prediction_switch')}
    files=sorted(root.glob('shard_[0-9][0-9][0-9].npz'))
    for p in files:
        with np.load(p,allow_pickle=False) as d:
            for k in columns:columns[k].append(d[k])
    if not files:raise RuntimeError('No dataset shards')
    return {k:np.concatenate(v) for k,v in columns.items()}


def evaluate(model,data,indices,device):
    scores=[];labels=[];values=[];targets=[];switch=[];nonobvious=[]
    model.eval()
    with torch.no_grad():
        for start in range(0,len(indices),1024):
            ix=indices[start:start+1024]
            state=torch.from_numpy(data['state'][ix]).to(device)
            actions=torch.from_numpy(data['actions'][ix]).to(device)
            mask=torch.from_numpy(data['mask'][ix]).to(device)
            logits,value=model(state,actions,mask)
            scores.append(torch.softmax(logits,dim=-1).cpu().numpy());labels.extend(data['label'][ix]);values.extend(torch.sigmoid(value).cpu().tolist());targets.extend(data['value'][ix]);switch.extend(data['prediction_switch'][ix])
            obvious=np.where(data['mask'][ix],data['actions'][ix,:,3],-np.inf).argmax(1)
            nonobvious.extend(data['label'][ix]!=obvious)
    if not scores:raise RuntimeError('Evaluation split is empty')
    probs=np.concatenate(scores);labels=np.array(labels);prediction=probs.argmax(1);correct=prediction==labels
    top3=np.argsort(-probs,axis=1)[:,:3];confidence=probs.max(1)
    ece=0
    for left in np.arange(0,1,.1):
        in_bin=(confidence>=left)&(confidence<(left+.1) if left<.9 else confidence<=1)
        if in_bin.any():ece+=in_bin.mean()*abs(confidence[in_bin].mean()-correct[in_bin].mean())
    situation=np.array(switch)|np.array(nonobvious)
    return {'decisions':len(labels),'top1':float(correct.mean()),'top3':float((top3==labels[:,None]).any(1).mean()),
        'ece_10bins':float(ece),'nll':float(-np.log(probs[np.arange(len(labels)),labels].clip(1e-12)).mean()),
        'prediction_proxy':{'definition':'chosen switch OR chosen action differs from highest-base-power action (public features only)',
            'decisions':int(situation.sum()),'top1':float(correct[situation].mean()) if situation.any() else None},
        'routine':{'decisions':int((~situation).sum()),'top1':float(correct[~situation].mean()) if (~situation).any() else None},
        'value_brier':float(np.mean((np.array(values)-np.array(targets))**2))}


def main():
    p=argparse.ArgumentParser();p.add_argument('--dataset',default='runs/datasets/replays_v1');p.add_argument('--output',default='runs/models/policy_v1');p.add_argument('--epochs',type=int,default=3);p.add_argument('--device',choices=['auto','cpu','mps'],default='auto');a=p.parse_args()
    torch.set_num_threads(2);seed=20261206;torch.manual_seed(seed);np.random.seed(seed);random.seed(seed)
    device='mps' if a.device=='auto' and torch.backends.mps.is_available() else 'cpu' if a.device=='auto' else a.device
    if device=='mps' and not torch.backends.mps.is_available():raise RuntimeError('MPS is unavailable')
    source=ROOT/a.dataset;out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
    data=load(source);train=np.flatnonzero(data['split']=='train');validation=np.flatnonzero(data['split']=='validation');test=np.flatnonzero(data['split']=='test')
    battles=np.unique(data['battle_id'][train]);rng=np.random.default_rng(seed);rng.shuffle(battles)
    assert not(set(data['battle_id'][train])&set(data['battle_id'][test]))
    manifest=json.loads((source/'manifest.json').read_text())
    record={'code_version':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'seed':seed,'device':device,
        'dataset':str(source),'dataset_manifest_sha256':hashlib.sha256((source/'manifest.json').read_bytes()).hexdigest(),
        'epochs':a.epochs,'models':[],'promoted':False,'gate':'Use A requires a valid floor baseline and 400-game paired A/B; not satisfied',
        'limitations':['tracker parity has not passed','hidden truth is never loaded','prediction situations use the documented public base-power proxy']}
    for fraction in (.25,.5,1.):
        checkpoint=out/f'model_{int(100*fraction)}.pt';metrics=out/f'metrics_{int(100*fraction)}.json'
        if checkpoint.exists() and metrics.exists():record['models'].append(json.loads(metrics.read_text()));continue
        subset=train[np.isin(data['battle_id'][train],battles[:max(1,int(fraction*len(battles)))])]
        torch.manual_seed(seed);model=PolicyValue().to(device);opt=torch.optim.Adam(model.parameters(),lr=.001)
        result={'fraction':fraction,'training_battles':len(np.unique(data['battle_id'][subset])),'training_decisions':len(subset),'epochs':[]}
        start_epoch=0
        if checkpoint.exists():
            saved=torch.load(checkpoint,map_location=device,weights_only=False)
            if saved.get('seed')!=seed or saved.get('fraction')!=fraction:raise RuntimeError('Checkpoint settings mismatch')
            model.load_state_dict(saved['model'])
            if 'optimizer' in saved:opt.load_state_dict(saved['optimizer'])
            start_epoch=saved['epoch'];result=saved.get('metrics',result)
            if 'numpy_rng' in saved:rng.bit_generator.state=saved['numpy_rng']
            if 'torch_rng' in saved:torch.set_rng_state(saved['torch_rng'].cpu())
        for epoch in range(start_epoch,a.epochs):
            model.train();rng.shuffle(subset);total=0;started=time.monotonic()
            for start in range(0,len(subset),512):
                ix=subset[start:start+512]
                x=torch.from_numpy(data['state'][ix]).to(device);actions=torch.from_numpy(data['actions'][ix]).to(device);mask=torch.from_numpy(data['mask'][ix]).to(device)
                y=torch.from_numpy(data['label'][ix]).to(device);value=torch.from_numpy(data['value'][ix]).to(device)
                logits,predicted=model(x,actions,mask)
                loss=torch.nn.functional.cross_entropy(logits,y)+.25*torch.nn.functional.binary_cross_entropy_with_logits(predicted,value)
                opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),5);opt.step();total+=float(loss.detach())*len(ix)
            result['epochs'].append({'epoch':epoch+1,'loss':total/len(subset),'seconds':time.monotonic()-started,'validation':evaluate(model,data,validation,device)})
            torch.save({'model':{k:v.cpu() for k,v in model.state_dict().items()},'epoch':epoch+1,'fraction':fraction,'seed':seed,'code_version':record['code_version'],'promoted':False,'optimizer':opt.state_dict(),'metrics':result,'numpy_rng':rng.bit_generator.state,'torch_rng':torch.get_rng_state()},checkpoint)
            print(json.dumps({'fraction':fraction,**result['epochs'][-1]}),flush=True)
        result['test']=evaluate(model,data,test,device);atomic(metrics,result);record['models'].append(result);atomic(out/'report.json',record)
    record['finished']=True;atomic(out/'report.json',record)


if __name__=='__main__':main()
