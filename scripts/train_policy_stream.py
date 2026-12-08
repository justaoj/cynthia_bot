"""Memory-bounded training and exact epoch-resume for large replay datasets."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time
import numpy as np
import torch
from cynthia.learn.model import PolicyValue
from cynthia.data.collect import atomic

ROOT=Path(__file__).resolve().parents[1]


def shard_paths(root):return sorted(p for p in root.glob('shard_*.npz') if re.fullmatch(r'shard_\d+\.npz',p.name))


def metadata(paths):
    battles=set();counts={'train':0,'validation':0,'test':0}
    for path in paths:
        with np.load(path,allow_pickle=False) as d:
            battles.update(d['battle_id'][d['split']=='train'].tolist())
            for split in counts:counts[split]+=int((d['split']==split).sum())
    return sorted(battles),counts


def batches(paths,split,selected=None,shuffle_seed=None,size=512):
    order=list(paths);rng=np.random.default_rng(shuffle_seed)
    if shuffle_seed is not None:rng.shuffle(order)
    for index,path in enumerate(order):
        with np.load(path,allow_pickle=False) as source:
            keep=source['split']==split
            if selected is not None:keep &= np.isin(source['battle_id'],selected)
            ix=np.flatnonzero(keep)
            if not len(ix):continue
            data={k:source[k] for k in ('state','actions','mask','label','value','prediction_switch')}
            data['prediction_situation']=source['prediction_situation'] if 'prediction_situation' in source.files else source['prediction_switch']
            data['forced_switch']=source['forced_switch'] if 'forced_switch' in source.files else np.zeros(len(keep),dtype=bool)
        if shuffle_seed is not None:rng.shuffle(ix)
        for start in range(0,len(ix),size):
            selected_ix=ix[start:start+size];batch={k:v[selected_ix] for k,v in data.items()}
            if not batch['mask'][np.arange(len(selected_ix)),batch['label']].all():raise ValueError('Dataset contains an illegal action label')
            yield batch


def evaluate(model,paths,split,device):
    model.eval();n=top1=top3=prediction_n=prediction_ok=routine_n=routine_ok=forced_n=forced_ok=0;nll=brier=0.
    bins=np.zeros((10,3),dtype=np.float64)
    with torch.no_grad():
        for batch in batches(paths,split,size=1024):
            x=torch.from_numpy(batch['state']).to(device);actions=torch.from_numpy(batch['actions']).to(device);mask=torch.from_numpy(batch['mask']).to(device)
            logits,values=model(x,actions,mask);probs=torch.softmax(logits,-1).cpu().numpy();values=torch.sigmoid(values).cpu().numpy()
            labels=batch['label'];correct=probs.argmax(1)==labels;confidence=probs.max(1);count=len(labels)
            n+=count;top1+=int(correct.sum());top3+=int((np.argsort(-probs,axis=1)[:,:3]==labels[:,None]).any(1).sum())
            nll+=float(-np.log(probs[np.arange(count),labels].clip(1e-12)).sum());brier+=float(((values-batch['value'])**2).sum())
            prediction=batch['prediction_situation'];forced=batch['forced_switch']
            prediction_n+=int(prediction.sum());prediction_ok+=int(correct[prediction].sum());routine_n+=int((~prediction).sum());routine_ok+=int(correct[~prediction].sum());forced_n+=int(forced.sum());forced_ok+=int(correct[forced].sum())
            for i in range(10):
                selected=(confidence>=i/10)&(confidence<(i+1)/10 if i<9 else confidence<=1)
                bins[i]+=[int(selected.sum()),float(confidence[selected].sum()),int(correct[selected].sum())]
    if not n:raise ValueError('Empty evaluation split')
    return {'decisions':n,'top1':top1/n,'top3':top3/n,'nll':nll/n,'value_brier':brier/n,
        'ece_10bins':float(sum(abs(confidence-correct)/n for count,confidence,correct in bins if count)),
        'prediction_situations':{'decisions':prediction_n,'top1':prediction_ok/prediction_n if prediction_n else None},
        'routine':{'decisions':routine_n,'top1':routine_ok/routine_n if routine_n else None},
        'forced_switches':{'decisions':forced_n,'top1':forced_ok/forced_n if forced_n else None}}


def fit_fraction(paths,battles,fraction,out,epochs,device,manifest_hash,seed=20261206,encoder='v1',feature_versions=None):
    model_class=PolicyValue
    if encoder=='v2':
        from cynthia.learn.model_v2 import PolicyValueV2
        model_class=PolicyValueV2
    torch.manual_seed(seed);model=model_class().to(device);optimizer=torch.optim.Adam(model.parameters(),lr=.001)
    selected=np.array(battles[:max(1,int(fraction*len(battles)))])
    checkpoint=out/f'model_{int(fraction*100)}.pt';metric_file=out/f'metrics_{int(fraction*100)}.json'
    result={'fraction':fraction,'training_battles':len(selected),'epochs':[]};start_epoch=0
    if checkpoint.exists():
        saved=torch.load(checkpoint,map_location=device,weights_only=True)
        if saved['manifest_sha256']!=manifest_hash or saved['fraction']!=fraction or saved['seed']!=seed or saved.get('encoder','v1')!=encoder:raise ValueError('Checkpoint provenance mismatch')
        if 'feature_versions' in saved and saved['feature_versions']!=(feature_versions or {}):raise ValueError('Checkpoint feature provenance mismatch')
        model.load_state_dict(saved['model']);optimizer.load_state_dict(saved['optimizer']);start_epoch=saved['epoch'];result=saved['metrics']
    for epoch in range(start_epoch,epochs):
        model.train();loss_sum=0.;count=0;started=time.monotonic()
        epoch_seed=seed+int(fraction*100)*1000+epoch
        for batch in batches(paths,'train',selected,shuffle_seed=epoch_seed):
            x=torch.from_numpy(batch['state']).to(device);actions=torch.from_numpy(batch['actions']).to(device);mask=torch.from_numpy(batch['mask']).to(device)
            y=torch.from_numpy(batch['label']).to(device);target=torch.from_numpy(batch['value']).to(device)
            logits,value=model(x,actions,mask);loss=torch.nn.functional.cross_entropy(logits,y)+.25*torch.nn.functional.binary_cross_entropy_with_logits(value,target)
            optimizer.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),5);optimizer.step();loss_sum+=float(loss.detach())*len(y);count+=len(y)
        result['training_decisions']=count;result['epochs'].append({'epoch':epoch+1,'loss':loss_sum/max(1,count),'seconds':time.monotonic()-started,'validation':evaluate(model,paths,'validation',device)})
        tmp=checkpoint.with_suffix('.tmp');torch.save({'model':{k:v.cpu() for k,v in model.state_dict().items()},'optimizer':optimizer.state_dict(),'epoch':epoch+1,'metrics':result,
            'fraction':fraction,'seed':seed,'encoder':encoder,'feature_versions':feature_versions or {},'manifest_sha256':manifest_hash,'promoted':False},tmp);tmp.replace(checkpoint)
        print(json.dumps({'fraction':fraction,**result['epochs'][-1]}),flush=True)
    result['test']=evaluate(model,paths,'test',device);atomic(metric_file,result);return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--dataset',required=True);p.add_argument('--output',required=True);p.add_argument('--epochs',type=int,default=3);p.add_argument('--encoder',choices=['auto','v1','v2'],default='auto');p.add_argument('--device',choices=['auto','cpu','mps'],default='auto');a=p.parse_args()
    torch.set_num_threads(2);root=ROOT/a.dataset;out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((root/'manifest.json').read_text())
    if not manifest.get('finished') or manifest.get('errors'):raise ValueError('Training requires a completed dataset without conversion errors')
    encoder=manifest.get('encoder','v1') if a.encoder=='auto' else a.encoder
    if encoder!=manifest.get('encoder','v1'):raise ValueError('Encoder differs from dataset manifest')
    paths=shard_paths(root);battles,counts=metadata(paths);np.random.default_rng(20261206).shuffle(battles)
    device='mps' if a.device=='auto' and torch.backends.mps.is_available() else 'cpu' if a.device=='auto' else a.device
    digest=hashlib.sha256((root/'manifest.json').read_bytes()).hexdigest()
    report={'code_version':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'dataset':str(root),'dataset_manifest_sha256':digest,'device':device,
            'encoder':encoder,'seed':20261206,'split_decisions':counts,'epochs':a.epochs,'models':[],'promoted':False,'loading':'one compressed shard at a time; hidden truth files excluded'}
    for fraction in (.25,.5,1.):
        report['models'].append(fit_fraction(paths,battles,fraction,out,a.epochs,device,digest,encoder=encoder,feature_versions=manifest.get('encoder_versions',{})));atomic(out/'report.json',report)
    report['finished']=True;atomic(out/'report.json',report)


if __name__=='__main__':main()
