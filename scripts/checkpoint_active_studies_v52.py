"""Save append-only prefixes and owned job identities without reading scores.

This is a live continuation snapshot, never a user pause or permission to restart
already-running work. It cannot signal a process or launch an evaluation.
"""
import hashlib,json,subprocess,time
from pathlib import Path
from cynthia.data.collect import atomic
ROOT=Path(__file__).resolve().parents[1]

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def journal_prefix(path):
 data=path.read_bytes();end=data.rfind(b'\n')+1;prefix=data[:end];rows=[json.loads(line) for line in prefix.splitlines()];fixtures=[(r['seed'],r['swap']) for r in rows];assert len(fixtures)==len(set(fixtures))
 return {'path':str(path.relative_to(ROOT)),'complete_rows':len(rows),'prefix_bytes':len(prefix),'prefix_sha256':hashlib.sha256(prefix).hexdigest(),'partial_tail_bytes_excluded':len(data)-end,'fixture_identities_unique':True,'scores_not_inspected':True}

def main():
 inventory=json.loads((ROOT/'runs/pipeline/active_jobs_v44.json').read_text());jobs=[]
 raw=subprocess.check_output(['ps','-axo','pid=,ppid=,pgid=,stat='],text=True);processes={}
 for line in raw.splitlines():
  fields=line.split()
  if len(fields)==4:processes[int(fields[0])]={'ppid':int(fields[1]),'pgid':int(fields[2]),'state':fields[3]}
 for job in inventory['jobs']:
  pid=job['pid'];record={k:job[k] for k in ('pid','module')};record['root_process_present']=pid in processes
  if pid in processes:
   query=subprocess.run(['ps','-p',str(pid),'-o','command='],text=True,capture_output=True);command=query.stdout.strip()
   if query.returncode or not command:
    record.update(root_process_present=False,exited_during_snapshot=True);jobs.append(record);continue
   record['expected_module_verified']=job['module'] in command;record['command_sha256']=hashlib.sha256(command.encode()).hexdigest();record.update(processes[pid]);descendants={pid}
   while True:
    grown=descendants|{p for p,info in processes.items() if info['ppid'] in descendants}
    if grown==descendants:break
    descendants=grown
   record['descendant_pids']=sorted(descendants-{pid});record['owned_process_groups']=sorted({processes[p]['pgid'] for p in descendants}) if record['expected_module_verified'] else []
  jobs.append(record)
 manifests=['runs/pipeline/borrowed_damage_trials_v33.json','runs/pipeline/cached_pp_trials_v41.json','runs/pipeline/known_clocks_trials_v49.json','runs/pipeline/known_clocks_precommit_v44.json','runs/pipeline/clean_episodes_precommit_v46.json','runs/pipeline/conditional_recovery_precommit_v48.json','runs/pipeline/conditional_recovery_trials_v53.json','runs/pipeline/no_target_input_precommit_v55.json','runs/pipeline/supported_damage_precommit_v61.json','runs/pipeline/supported_k1_trials_v64.json'];pins={};manifests_sha={}
 for name in manifests:
  p=ROOT/name;r=json.loads(p.read_text());manifests_sha[name]=digest(p)
  for path,h in r.get('precommitted_runtime_and_controller_hashes',r.get('sources',r.get('source_hashes',{}))).items():
   assert 'foul-play-bridge' not in path
   actual=digest(ROOT/path);assert actual==h,(name,path)
   if path in pins:assert pins[path]==h
   pins[path]=h
 gates={}
 for name in ['current_gate','borrowed_v32_gate','cached_pp_gate_v41','known_clocks_gate_v49','conditional_recovery_gate_v53']:
  p=ROOT/'runs/tracker'/(name+'.json');r=json.loads(p.read_text());gates[str(p.relative_to(ROOT))]={'passed':r['passed'],'sha256':digest(p)}
 assert not gates['runs/tracker/current_gate.json']['passed'] and all(v['passed'] for k,v in gates.items() if not k.endswith('/current_gate.json'))
 journal_paths=set((ROOT/'runs/eval').glob('*_vs_*_400.games.jsonl'))|set((ROOT/'runs/eval').glob('parallel_v69_*_vs_*_screen_100.games.jsonl'))
 journals=[journal_prefix(p) for p in sorted(journal_paths) if p.name.startswith(('borrowed_damage_','cached_pp_','known_clocks_','conditional_recovery_','supported_k1_','parallel_v69_'))]
 status_paths=['clean_episodes_audits_v46','conditional_recovery_replays_v50','known_clocks_smokes_v49','borrowed_damage_studies_v33','borrowed_damage_external_launch_v33','cached_pp_studies_v41','cached_pp_external_launch_v41','known_clocks_studies_v49','known_clocks_external_launch_v49','conditional_recovery_smokes_v53','conditional_recovery_studies_v53','conditional_recovery_external_launch_v53','no_target_replays_v55','supported_k1_smokes_v64','supported_k1_studies_v64','supported_k1_external_launch_v64'];statuses={}
 for name in status_paths:
  p=ROOT/'runs/pipeline'/(name+'.json')
  if p.exists():
   r=json.loads(p.read_text());statuses[str(p.relative_to(ROOT))]={k:r[k] for k in ('stage','finished') if k in r}
 parallel_prereg=ROOT/'runs/pipeline/parallel_queue_precommit_v69.json'
 if parallel_prereg.exists():
  parallel=json.loads(parallel_prereg.read_text());manifests_sha[str(parallel_prereg.relative_to(ROOT))]=digest(parallel_prereg)
  for path,h in parallel['source_hashes'].items():assert digest(ROOT/path)==h; pins[path]=h
  for name in ['parallel_queue_v69','parallel_transports_v68']:
   q=ROOT/'runs/pipeline'/(name+'.json')
   if q.exists():
    r=json.loads(q.read_text());statuses[str(q.relative_to(ROOT))]={k:r[k] for k in ('stage','finished','current_family') if k in r}
 native_pre=ROOT/'runs/pipeline/native_candidates_precommit_v90.json'
 if native_pre.exists():
  native=json.loads(native_pre.read_text());manifests_sha[str(native_pre.relative_to(ROOT))]=digest(native_pre)
  for path,h in {**native['source_hashes'],**native['unchanged_original_binaries']}.items():assert digest(ROOT/path)==h; pins[path]=h
  for name in ['native_candidates_v90','native_candidate_felix_gen9_v90','native_candidate_hugh_silent_v90']:
   q=ROOT/'runs/pipeline'/(name+'.json')
   if q.exists():
    r=json.loads(q.read_text());statuses[str(q.relative_to(ROOT))]={k:r[k] for k in ('stage','finished','resource_gate_pass','no_adoption') if k in r}
 checkpoint={'status':'live_active_continuation_snapshot','saved_at_epoch':time.time(),'code_version':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'jobs':jobs,'journal_prefixes':journals,'preregistrations':manifests_sha,'verified_frozen_hashes':pins,'tracker_gates':gates,'pipeline_stages':statuses,'supported_conditional_input_gate':{'path':'runs/tracker/supported_input_gate_v63.json','passed':json.loads((ROOT/'runs/tracker/supported_input_gate_v63.json').read_text())['passed'],'sha256':digest(ROOT/'runs/tracker/supported_input_gate_v63.json')},'supported_k1_snapshot_ledger':{'path':'runs/pipeline/supported_k1_snapshot_v64.json','sha256':digest(ROOT/'runs/pipeline/supported_k1_snapshot_v64.json')},'unselected_input_policy_gate':{'path':'runs/pipeline/no_target_policy_correctness_gate_v59.json','passed':json.loads((ROOT/'runs/pipeline/no_target_policy_correctness_gate_v59.json').read_text())['passed'],'sha256':digest(ROOT/'runs/pipeline/no_target_policy_correctness_gate_v59.json')},'external_snapshot_ledger':{'path':'runs/pipeline/isolated_external_snapshot_v57.json','sha256':digest(ROOT/'runs/pipeline/isolated_external_snapshot_v57.json')},'deferred_appearance_family_ledger':{'path':'runs/engine/clean_episodes_failure_v54/family_deferral.json','sha256':digest(ROOT/'runs/engine/clean_episodes_failure_v54/family_deferral.json')},'external_head_rule':'Keep Git HEAD fixed for every active external campaign,including matched smokes;everyrow must share onecodeversion. Source andallpromotion gates remain unchanged.','native_damage_gate':'FAILED','promotion_rules_unchanged':True,'no_signals_or_launches_performed':True,'no_partial_strength_scores_inspected':True,'restart_instruction':'Inspect actual owned process identities first. This is a LIVE snapshot,not a user pause. Never duplicate an active job or SIGCONT an expired search. A separate explicit pause ledger supersedes this snapshot.'};output=ROOT/'runs/pipeline/active_checkpoint_v52.json';atomic(output,checkpoint);print(json.dumps({'checkpoint':str(output.relative_to(ROOT)),'journal_counts':{r['path']:r['complete_rows'] for r in journals},'verified_owned_roots':sum(r.get('expected_module_verified',False) for r in jobs),'verified_frozen_files':len(pins),'legacy_gate_held':True,'scores_not_inspected':True},indent=2))
if __name__=='__main__':main()
