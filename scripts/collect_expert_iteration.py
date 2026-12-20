"""Checkpointed completed self-play battles with corrected-floor2s soft labels."""
import argparse,fcntl,hashlib,json,os,selectors,subprocess,time
from concurrent.futures import ProcessPoolExecutor,ThreadPoolExecutor,wait,FIRST_COMPLETED
from pathlib import Path
import numpy as np
from cynthia.battle.actions import legal_actions
from cynthia.client.worker import policy_snapshot
from cynthia.engine.ability_effects_v108 import AbilityMovesTracker
from cynthia.eval.simulator import Simulator
from cynthia.data.collect import atomic
from cynthia.eval.assistance_protocol import ROOT,NATIVE,NATIVE_SHA,digest,core_limit
PYTHON=str(ROOT/'.venv/bin/python3')
class Actor:
 def __init__(self,seed):
  env={k:v for k,v in os.environ.items() if 'PASSWORD' not in k.upper() and k!='CYNTHIA_PS_USERNAME'};env.update(PYTHONPATH=str(ROOT/NATIVE)+os.pathsep+str(ROOT),OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
  self.proc=subprocess.Popen([PYTHON,'-u','-m','scripts.expert_teacher_worker'],cwd=ROOT,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1);self.selector=selectors.DefaultSelector();self.selector.register(self.proc.stdout,selectors.EVENT_READ)
  identity=self.call({'op':'init','seed':seed});assert identity['native_sha256']==NATIVE_SHA
 def call(self,q):
  self.proc.stdin.write(json.dumps(q,default=list)+'\n');self.proc.stdin.flush()
  if not self.selector.select(60):raise TimeoutError('Expert teacher worker deadline')
  line=self.proc.stdout.readline()
  if not line:raise RuntimeError('Expert teacher worker exited')
  return json.loads(line)
 def close(self):
  try:
   if self.proc.poll() is None:self.proc.stdin.write('{"op":"stop"}\n');self.proc.stdin.flush();self.proc.wait(5)
  except (BrokenPipeError,subprocess.TimeoutExpired):self.proc.kill();self.proc.wait()
  finally:
   self.proc.stdin.close();self.proc.stdout.close();self.selector.close();self.error=self.proc.stderr.read();self.proc.stderr.close()

SLOT_FIELDS={'slots':np.float32,'slot_species':np.int64,'slot_moves':np.int64,'slot_items':np.int64,'slot_abilities':np.int64,'action_moves':np.int64,'action_species':np.int64}
def slot_arrays(data):
 """v3 slot features, saved only when every row of the battle has them."""
 if not data or not all('slots' in r for r in data):return {}
 return {k:np.asarray([r[k] for r in data],dtype=t) for k,t in SLOT_FIELDS.items()}

def read_rows(p):
 if not p.exists():return []
 lines=p.read_text().splitlines();rows=[]
 for i,line in enumerate(lines):
  try:rows.append(json.loads(line))
  except ValueError:
   if i!=len(lines)-1:raise
 return rows

def collect_game(task):
 gameid,root=task;out=Path(root)/f'game_{gameid:07}';out.mkdir(parents=True,exist_ok=True)
 if (out/'complete.json').exists():return json.loads((out/'complete.json').read_text())
 seed=1000000+gameid;checkpoint=out/'frontier.json';front=json.loads(checkpoint.read_text()) if checkpoint.exists() else {'batches':[],'rows':0,'actor_states':[None,None],'metrics':{'decisions':0,'native_ms_requested':0,'native_visits':0,'teacher_seconds':0.,'excluded_search_errors':0}}
 journal=out/'positions.jsonl';pending=read_rows(journal)
 if len(pending)!=front['rows']:
  journal.rename(out/f'interrupted_positions_{time.time_ns()}.jsonl');journal.write_text(''.join(json.dumps(x)+'\n' for x in pending[:front['rows']]))
 trackers=[AbilityMovesTracker('p1'),AbilityMovesTracker('p2')];offsets=[0,0];pending_deltas=['',''];actors=[];started=time.time()
 def observe(state):
  ready=[]
  for i,v in enumerate(state['views']):
   delta=v['log'][offsets[i]:];offsets[i]=len(v['log']);pending_deltas[i]+=delta;trackers[i].feed(delta);trackers[i].update_request(v['request'])
   if v['request'] and not v['request'].get('wait') and legal_actions(v['request']):ready.append((i,v['request'],pending_deltas[i]))
  return ready
 try:
  with Simulator() as sim,ThreadPoolExecutor(max_workers=2) as choices:
   init={'op':'init','seed':[seed&65535,seed>>16,7,6],'p1':{'seed':[seed&65535,seed>>16,2026,1]},'p2':{'seed':[seed&65535,seed>>16,2026,2]}}
   state=sim.call(**init)
   for batch in front['batches']:
    observe(state)
    for i,command in batch:
     pending_deltas[i]='';state=sim.call(op='choose',side='p'+str(i+1),choice=command)
   actors=[Actor(seed*2+i) for i in range(2)]
   for i,saved in enumerate(front['actor_states']):
    if saved is not None:actors[i].call({'op':'restore','state':saved})
   with journal.open('a') as stream:
    while not state['ended']:
     if len(front['batches'])>2500:raise RuntimeError('Expert battle exceeded2500 choice batches')
     ready=observe(state)
     if not ready:raise RuntimeError('No expert requests before terminal')
     jobs=[]
     for i,q,delta in ready:
      snapshot=policy_snapshot(trackers[i]);snapshot['policy_public_delta']=delta;pending_deltas[i]='';jobs.append((i,choices.submit(actors[i].call,{'op':'choose','snapshot':snapshot,'request':q})))
     batch=[]
     for i,f in jobs:
      result=f.result();front['actor_states'][i]=result['policy_state'];batch.append([i,result['command']]);m=front['metrics'];m['decisions']+=1;m['teacher_seconds']+=result['seconds'];d=result['diagnostics'];m['native_ms_requested']+=d.get('native_ms_requested') or 0;m['native_visits']+=d.get('native_visits') or 0;m['excluded_search_errors']+=bool(d.get('world_errors'))
      if (row:=result['row']) is not None:
       row.update(player=i,batch=len(front['batches']),turn=state['turn'],native_ms_requested=d['native_ms_requested']);stream.write(json.dumps(row)+'\n');front['rows']+=1
     stream.flush()
     for i,command in batch:state=sim.call(op='choose',side='p'+str(i+1),choice=command)
     front['batches'].append(batch);atomic(checkpoint,front)
   data=read_rows(journal);assert len(data)==front['rows'];winner=state['winner'];value=[.5 if not winner else float(winner=='Cynthia '+str(r['player']+1)) for r in data]
   # Entire battles are assigned together; held-out positions never train.
   split_number=int(hashlib.sha256(f'expert:{seed}'.encode()).hexdigest()[:8],16)%10;split='train' if split_number<8 else 'validation' if split_number==8 else 'test'
   path=out/'labels.npz';tmp=out/'labels.tmp.npz'
   np.savez_compressed(tmp,state=np.asarray([r['state'] for r in data],dtype=np.float32),actions=np.asarray([r['actions'] for r in data],dtype=np.float32),mask=np.asarray([r['mask'] for r in data],dtype=bool),target=np.asarray([r['target'] for r in data],dtype=np.float32),value=np.asarray(value,dtype=np.float32),split=np.full(len(data),split),battle_id=np.full(len(data),f'expert:{seed}'),**slot_arrays(data))
   tmp.replace(path);report={'finished':True,'gameid':gameid,'seed':seed,'init':init,'positions':len(data),'split':split,'winner':winner,'turns':state['turn'],'label_sha256':digest(path),'native_sha256':NATIVE_SHA,'teacher_ms':2000,'worlds':4,'threads':1,'seconds_this_session':time.time()-started,'metrics':front['metrics']};atomic(out/'complete.json',report);return report
 finally:
  for i,a in enumerate(actors):
   a.close()
   if a.error:(out/f'worker_{i}.stderr.log').write_text(a.error)

def run(output,target):
 out=ROOT/output;out.mkdir(parents=True,exist_ok=True);lock=(out/'run.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 if (out/'report.json').exists():return json.loads((out/'report.json').read_text())
 from cynthia.eval.gate import tracker_gate_passes
 assert tracker_gate_passes();cores,cap=core_limit();assert cap==3
 replay_manifest=ROOT/'runs/datasets/replays_full_pool_v2/manifest.json';provenance=json.loads(replay_manifest.read_text())['encoder_versions']
 config={'target_positions':target,'teacher_ms':2000,'worlds':4,'parallel_games':cap,'performance_cores':cores,'native_threads_per_side':1,'sources':{s:digest(ROOT/s) for s in ['scripts/collect_expert_iteration.py','scripts/expert_teacher_worker.py','cynthia/engine/snow_state_v130.py','cynthia/engine/floor.py']},'feature_versions':provenance,'replay_manifest_sha256':digest(replay_manifest),'native_sha256':NATIVE_SHA,'code_version':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()}
 settings=out/'settings.json'
 if settings.exists():
  old=json.loads(settings.read_text());config['code_version']=old['code_version'];assert config==old
 else:atomic(settings,config)
 completed=[json.loads(p.read_text()) for p in sorted(out.glob('game_*/complete.json'))];done={r['gameid'] for r in completed};positions=sum(r['positions'] for r in completed);existing=sorted(int(p.name.split('_')[1]) for p in out.glob('game_*') if p.is_dir());todo=[i for i in existing if i not in done];nextid=max(existing,default=-1)+1;started=time.time();initial=positions
 with ProcessPoolExecutor(max_workers=cap) as pool:
  active={}
  def submit():
   nonlocal nextid
   if todo:i=todo.pop(0)
   else:i=nextid;nextid+=1
   active[pool.submit(collect_game,(i,str(out)))]=i
  for _ in range(cap):
   if positions<target:submit()
  while active:
   ready,_=wait(active,return_when=FIRST_COMPLETED)
   for f in ready:
    i=active.pop(f)
    try:r=f.result()
    except BaseException as e:atomic(out/'failure.json',{'gameid':i,'type':type(e).__name__,'message':str(e)});raise
    completed.append(r);positions+=r['positions'];elapsed=time.time()-started;rate=(positions-initial)/max(1,elapsed)
    progress={'positions':positions,'target':target,'completed_games':len(completed),'parallel_games':cap,'seconds_this_session':elapsed,'positions_per_hour_this_session':rate*3600,'eta_seconds':max(0,target-positions)/rate if rate else None,'finished':False};atomic(out/'progress.json',progress);print(json.dumps(progress),flush=True)
    if positions<target:submit()
 report={'finished':positions>=target,'positions':positions,'games':len(completed),'settings':config,'splits':{s:sum(r['positions'] for r in completed if r['split']==s) for s in ('train','validation','test')},'metrics':{k:sum(r['metrics'][k] for r in completed) for k in ('decisions','native_ms_requested','native_visits','teacher_seconds','excluded_search_errors')},'completed_game_records':[str((out/f"game_{r['gameid']:07}/complete.json").relative_to(ROOT)) for r in completed]};atomic(out/'report.json',report);return report

def main():
 p=argparse.ArgumentParser();p.add_argument('--output',default='runs/datasets/expert_iteration');p.add_argument('--positions',type=int,default=200000);a=p.parse_args()
 if a.positions<200000:p.error('At least200000 expert-labelled positions required')
 print(json.dumps(run(a.output,a.positions)),flush=True)
if __name__=='__main__':main()
