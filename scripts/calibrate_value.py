"""Held-out value calibration, raw evidence, and exactly one independent check."""
import argparse,json
from pathlib import Path
import numpy as np
import torch
from cynthia.data.collect import atomic
from cynthia.learn.inference import NeuralPolicy
from cynthia.eval.assistance_protocol import ROOT,CHECKPOINT,digest
from scripts.train_policy_stream import batches,shard_paths

def main():
 p=argparse.ArgumentParser();p.add_argument('--output',default='runs/eval/network_value_calibration.json');a=p.parse_args();out=ROOT/a.output
 if out.exists():print(out.read_text());return
 policy=NeuralPolicy(ROOT/CHECKPOINT);values=[];truth=[];correct=0;n=0
 with torch.inference_mode():
  for batch in batches(shard_paths(ROOT/'runs/datasets/replays_full_pool_v2'),'test',size=1024):
   logits,v=policy.model(*[torch.from_numpy(batch[k]) for k in ('state','actions','mask')])
   predicted=v.sigmoid().numpy();values.extend(predicted.tolist());truth.extend(batch['value'].tolist())
   correct+=int((logits.argmax(-1).numpy()==batch['label']).sum());n+=len(predicted)
 raw=out.with_suffix('.npz');out.parent.mkdir(parents=True,exist_ok=True);np.savez_compressed(raw,predicted=np.array(values),outcome=np.array(truth))
 x=np.array(values);y=np.array(truth);decisive=y!=.5;bins=[]
 for i in range(10):
  keep=(x>=i/10)&(x<(i+1)/10 if i<9 else x<=1)
  bins.append(dict(low=i/10,high=(i+1)/10,count=int(keep.sum()),mean_prediction=float(x[keep].mean()) if keep.any() else None,observed_score=float(y[keep].mean()) if keep.any() else None))
 report=dict(finished=True,split='held-out test battles, never trained',positions=n,value_brier=float(((x-y)**2).mean()),value_accuracy=float(((x[decisive]>=.5)==(y[decisive]==1)).mean()),decisive_positions=int(decisive.sum()),ties=int((~decisive).sum()),policy_top1=correct/n,bins=bins,checkpoint=CHECKPOINT,checkpoint_sha256=digest(ROOT/CHECKPOINT),raw_sha256=digest(raw),value_ece=sum(b['count']*abs(b['mean_prediction']-b['observed_score']) for b in bins if b['count'])/n)
 # A separate raw-file pass independently verifies the saved statistics once.
 with np.load(raw) as data:
  pairs=list(zip(data['predicted'],data['outcome']));brier=sum((float(p)-float(t))**2 for p,t in pairs)/len(pairs);accuracy=sum((float(p)>=.5)==bool(t) for p,t in pairs if t!=.5)/sum(t!=.5 for p,t in pairs)
 assert abs(brier-report['value_brier'])<1e-10 and abs(accuracy-report['value_accuracy'])<1e-10
 proof=dict(verified=True,positions=len(pairs),brier=brier,accuracy=float(accuracy),raw_sha256=digest(raw),checkpoint_sha256=digest(ROOT/CHECKPOINT),compute='one CPU inference thread; no search')
 atomic(out.with_suffix('.verification.json'),proof);atomic(out,report);print(json.dumps(report),flush=True)
if __name__=='__main__':main()
