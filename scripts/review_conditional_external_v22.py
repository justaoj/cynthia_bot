"""Independently review completed own benchmark records; opponent logs allocation only."""
import collections,hashlib,json
from pathlib import Path
from cynthia.eval.compute import allocation_report
from cynthia.eval.gates import tracker_gate_passes
from cynthia.eval.statistics import paired_interval,wilson
p=Path('runs/eval/conditional_bayes_500_vs_foulplay_400.json');d=json.loads(p.read_text());rows=d['results'];assert d['complete'] and d['games']==d['attempted_games']==len(rows)==400 and tracker_gate_passes()
assert d['source_unchanged'] and d['supervision']['finished'] and d['supervision']['source_unchanged'] and not d['supervision']['events']
for k in ('crashes','process_crashes','opponent_search_failure_attempts','cynthia_process_crashes','game_timeouts','candidate_decision_timeouts','candidate_budget_overruns','choice_errors'):assert d[k]==0,k
assert {(r['pair'],r['swap']) for r in rows}=={(i,s) for i in range(1800,2000) for s in (False,True)}
pairs=[]
for pair in range(1800,2000):
 a,b=[r for r in rows if r['pair']==pair];x,y=a['fixture'],b['fixture'];assert x['team_hashes']==y['team_hashes'] and x['battle_seed']==y['battle_seed'] and x['team_seeds']==y['team_seeds'];assert {x['candidate_side'],y['candidate_side']}=={'p1','p2'};pairs.append(sum({'win':1,'loss':0,'tie':.5}[r['result']] for r in (a,b))/2)
assert paired_interval(pairs)==d['ci95_paired'] and sum(r['result']=='win' for r in rows)==d['wins']==191 and d['losses']==209 and d['ties']==0 and wilson(191,209,0)==d['ci95_wilson']
assert d['settings']['budget_ms']==500 and d['settings']['opponent_search_ms']==250 and d['settings']['cpu_decision_workers_per_bot']==d['settings']['native_search_threads_per_bot']==1
for hashes in [d['settings']['source_hashes']]+[part['settings']['source_hashes'] for part in d['partitions']]:
 for path,sha in hashes.items():
  assert 'foul-play-bridge' not in path
  assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==sha,path
assert hashlib.sha256(Path('scripts/supervise_conditional_benchmark.py').read_bytes()).hexdigest()==d['supervision']['source_sha256']
allocations=0
for part in d['partitions']:
 child=json.loads(Path(part['report']).read_text());folder=Path(part['report']).parent;audit=json.loads(json.dumps(allocation_report(sorted(folder.glob('foulplay_attempt_*.log')),500)));assert audit==part['aggregate_compute_audit']==child['aggregate_compute_audit'] and audit['passed'];allocations+=audit['allocation_announcements']
for r in rows:assert r['native_identity']['binary_sha256']=='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c' and r['policy_cpu_workers']==1 and r['separate_worker_process']
versions={r['code_version'] for r in rows};assert len(versions)==1
if 'aggregation_code_version' not in d:d['aggregation_code_version']=d['code_version']
d['code_version']=versions.pop();diag=collections.Counter()
for r in rows:diag.update({k:v for k,v in r['search_diagnostics'].items() if isinstance(v,(int,float))})
d['candidate_search_diagnostics']=dict(diag);d['compute_scope']='Equal configured aggregate native maximum500ms and one worker/thread each. Actual CPU cycles and complete decision latency are not equal; overhead is reported separately.'
assert not d['external_better_than_foulplay_gate_pass'] and not d['release_promotion_gate_pass'];p.write_text(json.dumps(d,indent=2)+'\n')
proof={'verified':True,'report':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'games':400,'wins':191,'losses':209,'score':.4775,'ci95_paired':d['ci95_paired'],'all_source_hashes_current':True,'tracker_gate_current':True,'all_actual_native_identities_verified':True,'all_paired_fixtures_verified':True,'all_runtime_allocations_ms':500,'verified_allocations':allocations,'supervision_finished_without_restart':True,'operational_failures':0,'external_better_than_foulplay_gate_pass':False,'release_promotion_gate_pass':False,'diagnostics':dict(diag),'average_turns':d['average_turns'],'server_decision_timing':d['server_decision_timing'],'total_wall_seconds':d['total_wall_seconds']};Path('runs/eval/conditional500_external_verification.json').write_text(json.dumps(proof,indent=2)+'\n');print(json.dumps(proof))
