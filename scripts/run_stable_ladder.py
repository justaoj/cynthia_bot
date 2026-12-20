"""Complete the existing100-game run with script-only stability and telemetry."""
import fcntl,hashlib,json,os,subprocess,time
from pathlib import Path
from cynthia.data.collect import atomic
ROOT=Path(__file__).resolve().parents[1]

def freeze_verified():
 manifest=json.loads((ROOT/'runs/pipeline/ladder_stability/cynthia_freeze.json').read_text())
 current={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'cynthia').rglob('*') if p.is_file()}
 if current!=manifest['files']:raise RuntimeError('Frozen cynthia tree changed before ladder completion')
 return True

def main():
 from scripts import run_public_ladder as base
 area=ROOT/'runs/pipeline/ladder_stability';area.mkdir(parents=True,exist_ok=True);lock=(area/'runner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 freeze_verified();out=ROOT/'runs/ladder/time_manager_100';attempt=1+len(list(out.glob('client_*.log')))
 sources={s:hashlib.sha256((ROOT/s).read_bytes()).hexdigest() for s in ['scripts/run_stable_ladder.py','scripts/stable_ladder_client.py','scripts/ladder_trace_worker.py']}
 provenance={'sources':sources,'cynthia_frozen':True,'retry_seconds':30,'decision_trace':'actual sent action plus native visits/mean values and sampled-world opponent root policy','code_version':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()}
 history=area/'attempt_history';history.mkdir(exist_ok=True)
 for name in ('report.json','verification.json'):
  path=out/name;archive=history/f'before_client_{attempt}.{name}'
  if path.exists() and not archive.exists():archive.write_bytes(path.read_bytes())
 original_popen=subprocess.Popen;original_atomic=base.atomic
 statepath=ROOT/'runs/pipeline/native_helpers.json'
 def status(stage,progress=None,failure=None):
  state=json.loads(statepath.read_text())
  if state.get('failure'):state.setdefault('prior_failures',[]).append({'recorded_at':state.get('updated'),'failure':state.pop('failure')})
  state.update(stage=stage,active={'pid':os.getpid(),'progress':progress,'runner':'scripts.run_stable_ladder'} if progress is not None else None,updated=time.time(),post_ladder_order=['replay_state_recovery','current_search_diagnosis','generic_fix','regression_position_sprt_foulplay_gates'])
  if failure:state['failure']=failure
  original_atomic(statepath,state)
  path=ROOT/'STATUS.md';text=path.read_text();a=text.find('<!-- CYNTHIA_CURRENT_START -->');b=text.find('<!-- CYNTHIA_CURRENT_END -->',a)
  block='<!-- CYNTHIA_CURRENT_START -->\n# Current status — frozen-code ladder recovery\n\nActive: '+stage+'. '+(json.dumps(progress) if progress is not None else '')+'\n\nThe cynthia/ tree is frozen until runs/ladder/time_manager_100/report.json complete is true. Script-only stability retries non-login outside-battle popup/error messages after30s with sanitized text. Native decisions use the unchanged corrected floor and8s/8%bank profile; logs now include actual sent action, top5visit shares/mean values, opponent MCTS root policy and structured own-private/public position snapshots. No raw authentication or server HTML is saved.\n\nThe50-game timer safety gate is already PASSED. Finish100ladder games before replay regression diagnosis and any evaluation/belief/search edits. The user-provided saved HTML replays are read-only evidence; exact-private information gaps will be explicit. Promotion still requires correct regression choices, no loss on the frozen2000positions, and equal-compute SPRT plus existing Foul Play gates.\n\nCheckpoints: runs/ladder/time_manager_100/, runs/pipeline/ladder_stability/, runs/replays/ladder_regressions/.\n<!-- CYNTHIA_CURRENT_END -->'
  if a>=0 and b>=0:text=text[:a]+block+text[b+len('<!-- CYNTHIA_CURRENT_END -->'):]
  else:text=block+'\n'+text
  path.write_text(text)
 def launch(args,*pos,**kwargs):
  if isinstance(args,list) and 'cynthia.client.main' in args:
   args=list(args);args[args.index('cynthia.client.main')]='scripts.stable_ladder_client'
   atomic(area/'job.json',{'at':time.time(),'attempt':attempt,'command':args,'provenance':provenance})
  return original_popen(args,*pos,**kwargs)
 def record(path,value):
  if Path(path)==out/'progress.json':status('scripts.run_stable_ladder',value)
  if Path(path)==out/'report.json':
   freeze_verified();value={**value,'stability_wrapper':provenance,'wrapper_sources_unchanged':all(hashlib.sha256((ROOT/s).read_bytes()).hexdigest()==h for s,h in sources.items()),'historical_incomplete_attempt_reports':sorted(str(p.relative_to(ROOT)) for p in history.glob('*.report.json'))}
  return original_atomic(path,value)
 subprocess.Popen=launch;base.atomic=record
 try:
  result=base.run('runs/ladder/time_manager_100');atomic(area/'result.json',{'at':time.time(),'complete':result['complete'],'games':result['games'],'report':'runs/ladder/time_manager_100/report.json'})
  if not result['complete']:
   status('stopped_on_stable_client_failure',failure={'type':'ClientExit','exit_code':result['operations']['client_exit_code']});raise SystemExit(1)
  status('ladder_complete_awaiting_regression_diagnosis')
 finally:subprocess.Popen=original_popen;base.atomic=original_atomic
if __name__=='__main__':main()
