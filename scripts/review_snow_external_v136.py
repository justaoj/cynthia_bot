"""Independent completed-record review; own captured opponent allocation metadata only."""
import argparse,collections,hashlib,json
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.compute import allocation_report
from cynthia.eval.snow_gate_v133 import tracker_gate_passes
from cynthia.eval.statistics import paired_interval,wilson
ROOT=Path(__file__).resolve().parents[1]

def review(path,n,offset,full):
 expected_head=json.loads((ROOT/'runs/pipeline/snow_external_precommit_v135.json').read_text())['snapshot_head']
 d=json.loads(path.read_text());rows=d['results'];assert d['complete'] and d['games']==len(rows)==n and tracker_gate_passes()
 assert d['paired_seeds'] and d['sides_swapped'] and d['source_unchanged'] and d['equal_compute_verified'] and not d['failures']
 for k in ('crashes','game_timeouts','candidate_decision_timeouts','candidate_budget_overruns','choice_errors'):assert d[k]==0,k
 if full:
  assert n==400 and d['attempted_games']==400 and d['supervision']['finished'] and d['supervision']['source_unchanged'] and not d['supervision']['events']
  for k in ('process_crashes','opponent_search_failure_attempts','cynthia_process_crashes'):assert d[k]==0
  assert hashlib.sha256((ROOT/'scripts/supervise_snow_v134.py').read_bytes()).hexdigest()==d['supervision']['source_sha256']
 assert {(r['pair'],r['swap']) for r in rows}=={(i,s) for i in range(offset,offset+n//2) for s in (False,True)}
 pairs=[]
 for pair in range(offset,offset+n//2):
  a,b=[r for r in rows if r['pair']==pair];x,y=a['fixture'],b['fixture'];assert x['team_hashes']==y['team_hashes'] and x['battle_seed']==y['battle_seed'] and x['team_seeds']==y['team_seeds'] and {x['candidate_side'],y['candidate_side']}=={'p1','p2'};pairs.append(sum({'win':1,'loss':0,'tie':.5}[r['result']] for r in (a,b))/2)
 wins=sum(r['result']=='win' for r in rows);losses=sum(r['result']=='loss' for r in rows);ties=sum(r['result']=='tie' for r in rows)
 assert (wins,losses,ties)==(d['wins'],d['losses'],d['ties']) and paired_interval(pairs)==d['ci95_paired'] and wilson(wins,losses,ties)==d['ci95_wilson'] and (wins+.5*ties)/n==d['score']
 settings=d['settings'];assert settings['policy']=='supported' and settings['budget_ms']==500 and settings['opponent_search_ms']==250 and settings['cpu_decision_workers_per_bot']==settings['native_search_threads_per_bot']==1 and settings['worlds']==4 and settings['choice']=='argmax' and not settings['adaptive'] and settings['deadline_ms']==1000
 for hashes in [settings['source_hashes']]+[part['settings']['source_hashes'] for part in d['partitions']]:
  for source,sha in hashes.items():
   assert 'foul-play-bridge' not in source
   assert hashlib.sha256((ROOT/source).read_bytes()).hexdigest()==sha,source
 allocations=0
 for part in d['partitions']:
  child=json.loads((ROOT/part['report']).read_text());folder=(ROOT/part['report']).parent;compute=json.loads(json.dumps(allocation_report(sorted(folder.glob('foulplay_attempt_*.log')),500)));assert compute==part['aggregate_compute_audit']==child['aggregate_compute_audit'] and compute['passed'];allocations+=compute['allocation_announcements'];assert not child['failure']
 for r in rows:assert r['native_identity']['binary_sha256']=='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c' and r['policy_cpu_workers']==1 and r['separate_worker_process'] and r['policy']=='supported'
 assert {r['code_version'] for r in rows}=={expected_head}
 assert d['code_version']==expected_head
 for r in rows:
  assert r['search_config']['worlds']==4 and r['search_config']['budget_ms']==500
  assert Path(r['native_identity']['module']).is_relative_to(Path(Path.home(),'.codex/worktrees/cynthia-snow-v134/cynthia_bot/runs/engine/versions/struggle_pr29'))
 passed=full and d['score']>=.55 and d['ci95_paired'][0]>.5
 assert d['external_better_than_foulplay_gate_pass']==passed and not d['release_promotion_gate_pass']
 diag=collections.Counter()
 for row in rows:diag.update({k:v for k,v in row['search_diagnostics'].items() if isinstance(v,(int,float))})
 return {'verified':True,'report':str(path.relative_to(ROOT)),'report_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'games':n,'all_sources_current':True,'corrected_tracker_gate':True,'legacy_tracker_gate_held':not json.loads((ROOT/'runs/tracker/current_gate.json').read_text())['passed'],'all_paired_fixtures_verified':True,'all_actual_native_identities_verified':True,'verified_native_allocation_announcements':allocations,'native_budget_ms_each':500,'worker_threads_each':1,'operational_failures':0,'external_score_gate':passed,'no_promotion':True,'diagnostics':dict(diag),'timing':d['server_decision_timing']}

def main():
 p=argparse.ArgumentParser();p.add_argument('--report',required=True);p.add_argument('--proof',required=True);p.add_argument('--full',action='store_true');a=p.parse_args();proof=review(ROOT/a.report,400 if a.full else 2,12800 if a.full else 13200,a.full);atomic(ROOT/a.proof,proof);print(json.dumps(proof,indent=2))
if __name__=='__main__':main()
