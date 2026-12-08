"""Mixed expert-visit/replay policy learning, with battle-level held-out splits."""
import argparse,json,subprocess,time
from pathlib import Path
import numpy as np
import torch
from cynthia.data.collect import atomic
from cynthia.eval.assistance_protocol import ROOT,digest
from cynthia.learn.expert_model import ExpertPolicyValue
from cynthia.learn.inference import compatible_feature_change
from scripts.train_policy_stream import shard_paths

FIELDS=('state','actions','mask','target','value')
def batches(paths,split,seed=None,size=256):
 rng=np.random.default_rng(seed);order=list(paths)
 if seed is not None:rng.shuffle(order)
 for p in order:
  with np.load(p,allow_pickle=False) as d:
   ix=np.flatnonzero(d['split']==split)
   if not len(ix):continue
   data={k:d[k] for k in ('state','actions','mask','value')}
   if 'target' in d.files:data['target']=d['target']
   else:
    data['target']=np.zeros(d['mask'].shape,dtype=np.float32);data['target'][np.arange(len(d['label'])),d['label']]=1.
  if seed is not None:rng.shuffle(ix)
  for at in range(0,len(ix),size):
   selected=ix[at:at+size];batch={k:v[selected] for k,v in data.items()}
   assert np.allclose(batch['target'].sum(1),1.) and not (batch['target'][~batch['mask']]>0).any()
   yield batch

def validation(model,paths,device):
 model.eval();n=correct=0;nll=brier=0.
 with torch.inference_mode():
  for batch in batches(paths,'validation',size=1024):
   x={k:torch.from_numpy(batch[k]).to(device) for k in FIELDS};logits,value=model(x['state'],x['actions'],x['mask']);logp=logits.log_softmax(-1)
   count=len(batch['value']);n+=count;correct+=int((logits.argmax(1)==x['target'].argmax(1)).sum().cpu());nll+=float(-(x['target']*logp).sum().cpu());brier+=float(((value.sigmoid()-x['value'])**2).sum().cpu())
 if not n:raise ValueError('Empty expert validation split')
 return {'positions':n,'agreement':correct/n,'soft_target_nll':nll/n,'value_brier':brier/n}

def train(dataset,output,epochs=10):
 torch.set_num_threads(2);out=ROOT/output;out.mkdir(parents=True,exist_ok=True);root=ROOT/dataset;manifest=json.loads((root/'report.json').read_text());assert manifest['finished'] and manifest['positions']>=200000
 config={'model_kind':'expert_policy_value','model_config':{'width':256,'layers':3},'seed':20261208,'epochs':epochs,'batch_size':512,'expert_fraction':.5,'optimizer':'AdamW','learning_rate':.0003,'value_loss_weight':.25,'expert_report_sha256':digest(root/'report.json'),'expert_positions':manifest['positions'],'replay_manifest_sha256':digest(ROOT/'runs/datasets/replays_full_pool_v2/manifest.json'),'sources':{s:digest(ROOT/s) for s in ['scripts/train_expert_iteration.py','cynthia/learn/expert_model.py']}}
 settings=out/'settings.json'
 if settings.exists():assert json.loads(settings.read_text())==config
 else:atomic(settings,config)
 expert=[root/Path(p).parent.name/'labels.npz' for p in manifest['completed_game_records']];replay_root=ROOT/'runs/datasets/replays_full_pool_v2';replays=shard_paths(replay_root)
 # Existing replay features are accepted only with their documented bitwise proof.
 versions=json.loads((replay_root/'manifest.json').read_text())['encoder_versions']
 for name,old in versions.items():
  if name=='encoder':continue
  actual=digest(ROOT/name)
  if actual!=old and compatible_feature_change(name,old,actual,'v2') is None:raise ValueError('Replay encoder drift: '+name)
 device='mps' if torch.backends.mps.is_available() else 'cpu';torch.manual_seed(config['seed']);model=ExpertPolicyValue().to(device);optim=torch.optim.AdamW(model.parameters(),lr=config['learning_rate']);history=[];start_epoch=0;best=float('inf')
 checkpoint=out/'resume.pt'
 if checkpoint.exists():
  saved=torch.load(checkpoint,map_location=device,weights_only=True);assert saved['config']==config;model.load_state_dict(saved['model']);optim.load_state_dict(saved['optimizer']);history=saved['history'];start_epoch=saved['epoch'];best=saved['best'];torch.set_rng_state(saved['rng_cpu'].cpu())
  if device=='mps' and 'rng_mps' in saved:torch.mps.set_rng_state(saved['rng_mps'].cpu())
 for epoch in range(start_epoch,epochs):
  started=time.time();model.train();loss_sum=0.;n=0;rp=batches(replays,'train',seed=config['seed']+epoch*2+1)
  for eb in batches(expert,'train',seed=config['seed']+epoch*2):
   try:rb=next(rp)
   except StopIteration:rp=batches(replays,'train',seed=config['seed']+epoch*2+1);rb=next(rp)
   # Equal weights for the two data sources, including short final shard batches.
   losses=[]
   for batch in (eb,rb):
    x={k:torch.from_numpy(batch[k]).to(device) for k in FIELDS};logits,value=model(x['state'],x['actions'],x['mask']);losses.append(-(x['target']*logits.log_softmax(-1)).sum(-1).mean()+.25*torch.nn.functional.binary_cross_entropy_with_logits(value,x['value']))
   loss=sum(losses)/2;optim.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),5);optim.step();loss_sum+=float(loss.detach().cpu())*len(eb['value']);n+=len(eb['value'])
  metrics={'epoch':epoch+1,'training_expert_positions':n,'loss':loss_sum/n,'seconds':time.time()-started,'expert_validation':validation(model,expert,device),'replay_validation':validation(model,replays,device)};history.append(metrics)
  # Only expert validation chooses the checkpoint. The fixed2k test is unseen.
  improved=metrics['expert_validation']['soft_target_nll']<best
  if improved:best=metrics['expert_validation']['soft_target_nll']
  weights={k:v.detach().cpu() for k,v in model.state_dict().items()}
  inference={'model':weights,'model_kind':config['model_kind'],'model_config':config['model_config'],'encoder':'v2','feature_versions':versions,'expert_positions':manifest['positions'],'epoch':epoch+1,'seed':config['seed'],'provenance':config,'promoted':False}
  if improved:
   tmp=out/'best.tmp';torch.save(inference,tmp);tmp.replace(out/'best.pt')
  saved={'config':config,'model':weights,'optimizer':optim.state_dict(),'epoch':epoch+1,'history':history,'best':best,'rng_cpu':torch.get_rng_state()}
  if device=='mps':saved['rng_mps']=torch.mps.get_rng_state()
  tmp=out/'resume.tmp';torch.save(saved,tmp);tmp.replace(checkpoint);atomic(out/'progress.json',{'finished':False,'epoch':epoch+1,'epochs':epochs,'device':device,'metrics':metrics});print(json.dumps(metrics),flush=True)
 report={'finished':True,'settings':config,'device':device,'epochs':history,'best_checkpoint':str((out/'best.pt').relative_to(ROOT)),'best_sha256':digest(out/'best.pt'),'selection':'minimum expert validation soft-target NLL; test positions not used','promoted':False};atomic(out/'report.json',report);return report

def main():
 p=argparse.ArgumentParser();p.add_argument('--dataset',default='runs/datasets/expert_iteration');p.add_argument('--output',default='runs/models/expert_iteration');a=p.parse_args();print(json.dumps(train(a.dataset,a.output)),flush=True)
if __name__=='__main__':main()
