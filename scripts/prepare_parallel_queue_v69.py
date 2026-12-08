"""Freeze a new protocol and safely supersede only provably unstarted waiters."""
import hashlib,json,os,shlex,signal,subprocess,time
from pathlib import Path
from cynthia.data.collect import atomic
from scripts.review_parallel_v67 import verify
ROOT=Path(__file__).resolve().parents[1]
def digest(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
def build():
 assert not (ROOT/'runs/pipeline/parallel_queue_precommit_v69.json').exists()
 transport=json.loads((ROOT/'runs/pipeline/parallel_transports_v68.json').read_text());assert transport['finished'] and transport['stage']=='all_transports_verified' and len(transport['verified'])==6
 paths=['scripts/prepare_parallel_queue_v69.py','scripts/parallel_study_queue_v69.py','scripts/run_parallel_transports_v68.py','scripts/review_parallel_v67.py','scripts/evaluate_parallel_v67.py','cynthia/eval/simultaneous_v67.py','tests/test_parallel_queue_v69.py','tests/test_simultaneous_v67.py','runs/pipeline/parallel_transports_v68.json','runs/pipeline/parallel_transports_precommit_v68.json','runs/parallel_queue_v69_full_tests.log','runs/parallel_queue_v69_focused_tests.log']
 assert '297 passed' in (ROOT/'runs/parallel_queue_v69_full_tests.log').read_text()
 pins={p:digest(p) for p in paths};families=[]
 for v,name,policy,snapshot,commit in [(49,'known_clocks','knownclocks','cynthia-external-v57','1773cea5b7a76d3bc93f4bda229a7604a8f8c3ac'),(53,'conditional_recovery','conditionalrecovery','cynthia-external-v57','1773cea5b7a76d3bc93f4bda229a7604a8f8c3ac'),(64,'supported_k1','supported','cynthia-supported-k1-v64','fa4da3187acb935ef40a0f18b744110bbb0bfaf0')]:
  original=f'runs/pipeline/{name}_trials_v{v}.json';old=json.loads((ROOT/original).read_text());pins[original]=digest(original)
  for p,h in old['precommitted_runtime_and_controller_hashes'].items():assert digest(p)==h,p;pins[p]=h
  smokes=[];trials=[]
  for side,t in zip(['parent','floor'],old['trials']):
   for p in [t['screen'],t['full']]:assert not (ROOT/p).exists() and not (ROOT/p).with_suffix('.games.jsonl').exists(),p
   smoke=f'runs/eval/parallel_v68_{name}_{side}_transport_2.json';verify(json.loads((ROOT/smoke).read_text()),2);pins[smoke]=digest(smoke);smokes.append(smoke)
   trial={**t,'name':f'parallel_v69_{name}_vs_{side}','screen':f'runs/eval/parallel_v69_{name}_vs_{side}_screen_100.json','full':f'runs/eval/parallel_v69_{name}_vs_{side}_400.json'}
   assert not (ROOT/trial['screen']).exists() and not (ROOT/trial['full']).exists();trials.append(trial)
  ext={**old['external'],'output':f'runs/eval/parallel_v69_{name}_500_vs_foulplay_400.json'};assert not (ROOT/ext['output']).with_suffix('').exists()
  families.append({'name':name,'policy':policy,'original_manifest':original,'study_module':f'scripts.launch_{name}_studies_v{v}','parallel_transports':smokes,'trials':trials,'external':ext,'external_runtime':f'{__import__("pathlib").Path.home()}/.codex/worktrees/{snapshot}/cynthia_bot','external_runtime_commit':commit,'benchmark_script':f'scripts/benchmark_{name}_parallel_v{v}.py','supervisor_script':f'scripts/supervise_{name}_v{v}.py','external_review_module':f'scripts.review_{name}_external_v{v}'})
 reserved={p for e in families for p in range(e['external']['pairs'][0],e['external']['pairs'][1]+1)};checked=0
 for path in (ROOT/'runs/eval').rglob('schedule.jsonl'):
  for line in path.read_text().splitlines():
   row=json.loads(line);assert row.get('pair') not in reserved,('Reserved external pair already used',str(path),row.get('pair'));checked+=1
 pre={'protocol':'simultaneous_isolated_workers_v69','original_PP_serial_unchanged':True,'policies_and_controls_unchanged':True,'source_hashes':pins,'families':families,'screen_games':100,'full_internal_games_each':400,'paired_internal_seeds':list(range(200)),'drop_only_if_complete100_paired95_upper_below':.5,'internal_paired95_lower_must_exceed':.5,'external_games':400,'external_score_at_least':.55,'external_paired95_lower_must_exceed':.5,'native_budget_ms_each':500,'native_workers_threads_per_player':1,'internal_game_workers_each_comparison':2,'comparisons_concurrent':2,'zero_operations_and_current_hashes_required':True,'external_schedule_rows_checked_for_unused_windows':checked,'native_damage_gate':'FAILED','no_default_or_automatic_promotion':True}
 atomic(ROOT/'runs/pipeline/parallel_queue_precommit_v69.json',pre)
 return pre

def process_table():
 table={}
 for line in subprocess.check_output(['ps','-axo','pid=,ppid=,uid=,command='],text=True).splitlines():
  parts=line.split(None,3)
  if len(parts)==4:
   try:args=shlex.split(parts[3])
   except ValueError:args=[]
   table[int(parts[0])]={'ppid':int(parts[1]),'uid':int(parts[2]),'args':args}
 return table

def migrate(pre):
 inventory=json.loads((ROOT/'runs/pipeline/active_jobs_v44.json').read_text());roots=[];archive=ROOT/'runs/pipeline/parallel_v69_original_unstarted_archive';assert not archive.exists();archive.mkdir()
 for e in pre['families']:
  v={'known_clocks':49,'conditional_recovery':53,'supported_k1':64}[e['name']]
  for suffix,module in [('studies',e['study_module']),('external_launch',f"scripts.launch_verified_{e['name']}_external_v{v}")]:
   matches=[j for j in inventory['jobs'] if j['module']==module];assert len(matches)==1,(module,matches)
   path=f"runs/pipeline/{e['name']}_{suffix}_v{v}.json";state=json.loads((ROOT/path).read_text());assert not state.get('finished') and not state.get('jobs') and state['stage'].startswith('waiting_')
   roots.append({**matches[0],'status':path,'state':state})
 stopped=[]
 try:
  for j in roots:
   table=process_table();p=table[j['pid']];assert p['uid']==os.getuid() and '-m' in p['args'] and p['args'][p['args'].index('-m')+1]==j['module'];assert not any(x['ppid']==j['pid'] for x in table.values())
   os.kill(j['pid'],signal.SIGSTOP);stopped.append(j['pid'])
  table=process_table()
  for j in roots:
   assert not any(x['ppid']==j['pid'] for x in table.values());current=json.loads((ROOT/j['status']).read_text());assert current==j['state'];atomic(archive/Path(j['status']).name,current)
  # All six old roots are held before any completion status can wake successors.
  for pid in stopped:os.kill(pid,signal.SIGTERM);os.kill(pid,signal.SIGCONT)
  for _ in range(100):
   remaining=set(stopped)&process_table().keys()
   if not remaining:break
   time.sleep(.1)
  assert not remaining,'Old roots did not exit; do not launch replacement'
 except BaseException:
  for pid in stopped:
   try:os.kill(pid,signal.SIGCONT)
   except ProcessLookupError:pass
  raise
 for j in roots:
  state={**j['state'],'stage':'superseded_unstarted_parallel_protocol_v69','finished':True,'no_strength_games_started':True,'no_external_games_started':True,'superseded_by':'runs/pipeline/parallel_queue_precommit_v69.json'};atomic(ROOT/j['status'],state)
 proof={'original_unstarted_roots_stopped':True,'roots':[{'pid':j['pid'],'module':j['module'],'status':j['status']} for j in roots],'no_completed_strength_data_discarded':True,'all_original_manifests_sources_smokes_preserved':True,'active_PP_untouched':True,'all_restrictions_promotion_gates_unchanged':True,'new_manifest_sha256':digest('runs/pipeline/parallel_queue_precommit_v69.json'),'archive':str(archive.relative_to(ROOT))};atomic(ROOT/'runs/pipeline/parallel_queue_migration_v69.json',proof);print(json.dumps(proof,indent=2))
if __name__=='__main__':migrate(build())
