"""Verify completed diagnostic evidence while preserving failed promotion gates.

Apply the current user-approved Cynthia-only failure rule while preserving all
interrupted opponent attempts and ordinary/conservative paired statistics.
No Foul Play source is accessed; allocation_report reads only own captured metadata.
"""
import argparse,collections,hashlib,json
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.compute import allocation_report
from cynthia.eval.snow_gate_v133 import tracker_gate_passes
from cynthia.eval.promotion import evaluate_external
from cynthia.eval.statistics import paired_interval,wilson
ROOT=Path(__file__).resolve().parents[1]
SCORE={'win':1.,'loss':0.,'tie':.5}
def failed_fixtures(d,folder):
 identities=set();restarts=[]
 for event in d['supervision']['events']:
  if event['action']!='supervised restart':continue
  schedules={r['room']:r for r in map(json.loads,(folder/f"partition_{event['partition']:02}"/'schedule.jsonl').read_text().splitlines())}
  fixture=schedules[event['room']];identities.add((fixture['pair'],fixture['swapped']));restarts.append({'partition':event['partition'],'completed_prefix':event['completed_prefix'],'exception_metadata_occurrences':event['exception_log_occurrences']})
 return identities,restarts

def review(path,precommit):
 d=json.loads(path.read_text());rows=d['results'];pre=json.loads(precommit.read_text());head=pre['snapshot_head'];offset=pre['pair_offset'];n=pre['games'];budget=pre['budget_ms_each'];opponent_ms=pre['foulplay_cli_ms'];deadline=pre['candidate_wall_guard_ms'];assert n==400
 assert d['complete'] and d['games']==len(rows)==400 and tracker_gate_passes()
 assert d['paired_seeds'] and d['sides_swapped'] and d['source_unchanged'] and d['equal_compute_verified'] and not d['failures']
 assert d['supervision']['finished'] and d['supervision']['source_unchanged']
 assert hashlib.sha256((ROOT/'scripts/supervise_snow_v134.py').read_bytes()).hexdigest()==d['supervision']['source_sha256']
 assert {(r['pair'],r['swap']) for r in rows}=={(i,s) for i in range(offset,offset+200) for s in (False,True)}
 failed,restarts=failed_fixtures(d,path.with_suffix(''));assert d['opponent_search_failure_attempts']==len(restarts) and d['attempted_games']==400+len(restarts)
 assert d['crashes']==d['process_crashes']+len(restarts)
 pairs=[];conservative=[]
 for pair in range(offset,offset+200):
  a,b=[r for r in rows if r['pair']==pair];x,y=a['fixture'],b['fixture'];assert x['team_hashes']==y['team_hashes'] and x['battle_seed']==y['battle_seed'] and x['team_seeds']==y['team_seeds'] and {x['candidate_side'],y['candidate_side']}=={'p1','p2'}
  pairs.append(sum(SCORE[r['result']] for r in (a,b))/2);conservative.append(sum(0. if (r['pair'],r['swap']) in failed else SCORE[r['result']] for r in (a,b))/2)
 wins=sum(r['result']=='win' for r in rows);losses=sum(r['result']=='loss' for r in rows);ties=sum(r['result']=='tie' for r in rows)
 assert (wins,losses,ties)==(d['wins'],d['losses'],d['ties']) and paired_interval(pairs)==d['ci95_paired'] and wilson(wins,losses,ties)==d['ci95_wilson'] and sum(pairs)/200==d['score']
 assert sum(conservative)/200==d['score_treating_replayed_opponent_failure_matches_as_losses'] and paired_interval(conservative)==d['conservative_ci95_paired']
 settings=d['settings'];assert settings['policy']=='supported' and settings['budget_ms']==budget and settings['opponent_search_ms']==opponent_ms and settings['cpu_decision_workers_per_bot']==settings['native_search_threads_per_bot']==1 and settings['worlds']==4 and settings['choice']=='argmax' and not settings['adaptive'] and settings['deadline_ms']==deadline
 for hashes in [settings['source_hashes']]+[part['settings']['source_hashes'] for part in d['partitions']]:
  for source,sha in hashes.items():
   assert 'foul-play-bridge' not in source
   assert hashlib.sha256((ROOT/source).read_bytes()).hexdigest()==sha,source
 allocations=0
 for part in d['partitions']:
  child=json.loads((ROOT/part['report']).read_text());folder=(ROOT/part['report']).parent;compute=json.loads(json.dumps(allocation_report(sorted(folder.glob('foulplay_attempt_*.log')),budget)));assert compute==part['aggregate_compute_audit']==child['aggregate_compute_audit'] and compute['passed'];allocations+=compute['allocation_announcements'];assert not child['failure']
 assert {r['code_version'] for r in rows}=={head} and d['code_version']==head
 for r in rows:
  assert r['native_identity']['binary_sha256']==pre['native_binary_sha256'] and r['policy_cpu_workers']==1 and r['separate_worker_process'] and r['policy']=='supported'
  assert r['search_config']['worlds']==4 and r['search_config']['budget_ms']==budget
  assert Path(r['native_identity']['module']).is_relative_to(Path(pre['snapshot'])/'runs/engine/versions/struggle_pr29')
 operation_keys=('crashes','game_timeouts','candidate_decision_timeouts','candidate_budget_overruns','choice_errors','process_crashes','opponent_search_failure_attempts','cynthia_process_crashes')
 operations={k:d[k] for k in operation_keys};zero=not any(operations.values()) and not d['supervision']['events'];expected=bool(d['full_400_game_gate'] and zero and d['score']>=.55 and d['ci95_paired'][0]>.5)
 acceptance=evaluate_external(d);assert not d['release_promotion_gate_pass']
 diagnostics=collections.Counter()
 for row in rows:diagnostics.update({k:v for k,v in row['search_diagnostics'].items() if isinstance(v,(int,float))})
 return {'record_integrity_verified':True,'report':str(path.relative_to(ROOT)),'report_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'games_completed':400,'attempted_games':d['attempted_games'],'all_paired_fixtures_verified':True,'all_sources_current':True,'all_native_identities_verified':True,'additional_snow_input_gate':True,'verified_native_allocation_announcements':allocations,'native_budget_ms_each':budget,'worker_threads_each':1,'operations':operations,'supervisor_event_count':len(d['supervision']['events']),'restart_metadata':restarts,'all_programs_zero_operations':zero,'zero_operations_promotion_gate_pass':acceptance['cynthia_zero_failure_pass'],'external_promotion_gate_pass':acceptance['better_than_foulplay'],'current_user_acceptance':acceptance,'release_promotion_gate_pass':False,'score':d['score'],'ci95_paired':d['ci95_paired'],'failure_accounted_score':d['score_treating_replayed_opponent_failure_matches_as_losses'],'failure_accounted_ci95_paired':d['conservative_ci95_paired'],'diagnostics':dict(diagnostics),'timing':d['server_decision_timing'],'scope':'One independent score/CI/compute recompute under the user decisions2026-12-08. Opponent failures and conservative scores are reported separately; only Cynthia failures disqualify its zero-failure requirement. Exact damage parity is informational.'}

def main():
 p=argparse.ArgumentParser();p.add_argument('--report',required=True);p.add_argument('--proof',required=True);p.add_argument('--precommit',required=True);a=p.parse_args();result=review(ROOT/a.report,ROOT/a.precommit);atomic(ROOT/a.proof,result);print(json.dumps(result,indent=2))
if __name__=='__main__':main()
