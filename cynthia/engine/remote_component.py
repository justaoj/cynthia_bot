"""Symmetric one-process transport for corrected-floor component comparisons."""
import os,selectors,subprocess,sys
from pathlib import Path
from .remote_native import RemoteNativePolicy
ROOT=Path(__file__).resolve().parents[2]
class RemoteComponent(RemoteNativePolicy):
 def __init__(self,kind,checkpoint,budget_ms=500,worlds=4,seed=0):
  if kind not in {'floor','actionlikelihood','learningsearch'}:raise ValueError('Unknown component')
  target=ROOT/'runs/engine/versions/struggle_pr29';env={k:v for k,v in os.environ.items() if 'PASSWORD' not in k.upper()};env.update(PYTHONPATH=str(target)+os.pathsep+str(ROOT),OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
  self.budget_ms=budget_ms;self.wall_guard=max(1.,2*budget_ms/1000);self.component_metrics={'weighted_decisions':0,'nonuniform_decisions':0,'max_worker_seconds':0.,'world_errors':0,'fallbacks':0,'budget_overruns':0,'python_iterations':0,'network_batches':0};self.turn_moves=[];self.last_diagnostics={};self.public_delta=''
  self.proc=subprocess.Popen([sys.executable,'-u','scripts/component_worker.py'],cwd=ROOT,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1)
  self.selector=selectors.DefaultSelector();self.selector.register(self.proc.stdout,selectors.EVENT_READ)
  try:r=self._call({'op':'init','kind':kind,'checkpoint':str(checkpoint),'budget_ms':budget_ms,'worlds':worlds,'seed':seed},60)
  except BaseException:self.close();raise
  self.native_identity=r['native_identity']
 def _call(self,message,timeout=None):return super()._call(message,self.wall_guard if timeout is None else timeout)
 def choose(self,tracker,request):
  action=super().choose(tracker,request)
  for k in ['weighted_decisions','nonuniform_decisions','max_worker_seconds']:self.component_metrics[k]=max(self.component_metrics[k],self.last_diagnostics.get(k,0))
  for k in ['python_iterations','network_batches']:self.component_metrics[k]+=self.last_diagnostics.get(k,0)
  self.component_metrics['world_errors']+=len(self.last_diagnostics.get('world_errors',[]))
  self.component_metrics['fallbacks']+=int(bool(self.last_diagnostics.get('fallback_reason')))
  self.component_metrics['budget_overruns']+=int(self.last_diagnostics.get('native_ms_requested',0)>self.budget_ms)
  return action
 def close(self):
  proc=getattr(self,'proc',None)
  try:super().close()
  finally:
   if proc is not None and proc.stderr:
    error=proc.stderr.read();proc.stderr.close()
    if error:
     folder=ROOT/'runs/eval/component_worker_errors';folder.mkdir(exist_ok=True);(folder/(str(proc.pid)+'.log')).write_text(error)
