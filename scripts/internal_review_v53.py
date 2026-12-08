"""Current-source paired study review for stricter future launch scheduling."""
import hashlib,json
from pathlib import Path
from cynthia.eval.conditional_recovery_gate_v53 import tracker_gate_passes
from cynthia.eval.statistics import paired_interval,wilson
ROOT=Path(__file__).resolve().parents[1]
def read(path):
 try:return json.loads((ROOT/path).read_text())
 except (FileNotFoundError,ValueError):return {}
def unchanged(r):
 hashes={**r.get('source_hashes',{}),**r.get('adapter_source_hashes',{})}
 return bool(hashes) and r.get('source_unchanged') and all('foul-play-bridge' not in p and hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items())
def verify(r,n,require_ids=False):
 assert r['games']==r['attempted_games']==len(r['results'])==n and not r['crashes'] and not r['timeouts'] and unchanged(r) and tracker_gate_passes()
 assert r['settings']['projection_tracker']=='ConditionalRecoveryTracker' and all(s.startswith('remote53:') for s in r['settings']['policies'])
 assert r['paired_seeds'] and r['sides_swapped'] and r['equal_compute'] and r['settings']['native_search_budgets_ms']==[500,500] and r['settings']['processes_per_player']==1
 rows=r['results'];assert r.get('promotion_gate_pass') is (n>=400 and r['ci95_paired'][0]>.5)
 assert {(x['seed'],x['swap']) for x in rows}=={(i,b) for i in range(n//2) for b in (False,True)}
 wins=sum(x['score']==1 for x in rows);losses=sum(x['score']==0 for x in rows);ties=sum(x['score']==.5 for x in rows);assert (wins,losses,ties)==(r['wins'],r['losses'],r['ties'])
 assert paired_interval([sum(x['score'] for x in rows if x['seed']==i)/2 for i in range(n//2)])==r['ci95_paired'] and wilson(wins,losses,ties)==r['ci95_wilson']
 if require_ids:
  for row in rows:
   assert len(row['policy_native_identities'])==2
   for spec,identity in row['policy_native_identities'].items():
    expected='d11aee770c283fee1eec65fb6db928f8cabd90cc15cb195466d8e12bcc98d9ef' if spec.endswith(':current-original') else 'f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c'
    assert identity['binary_sha256']==expected
 return n==400 and r['ci95_paired'][0]>.5
def completed_gate(prefix,require_ids=False):
 state=read(prefix+'_400.extension_state.json')
 if not state.get('finished'):return None
 record=read(state['result']);n=state['games'];passed=verify(record,n,require_ids)
 if n==100:assert state['stage']=='dropped_clear_loser' and record['ci95_paired'][1]<.5
 return passed
def wait_full_gates(prefix,status,state):
 import time
 while True:
  outcomes=[completed_gate(prefix+'_vs_'+name,True) for name in ('parent','floor')]
  if False in outcomes:
   state.update(stage='rejected_internal_full_gate',finished=True,no_external_games_started=True,release_promotion_gate=False);from cynthia.data.collect import atomic;atomic(status,state);return False
  if outcomes==[True,True]:return True
  time.sleep(5)
