"""Same strict family review,plus explicit new simultaneous protocol proof."""
import importlib
REVIEWS={'remote41:':'scripts.internal_review_v41','remote49:':'scripts.internal_review_v49','remote53:':'scripts.internal_review_v53','remote64:':'scripts.internal_review_v64'}
def verify(record,n):
 one,two=record['settings']['policies'];prefix=next((p for p in REVIEWS if one.startswith(p) and two.startswith(p)),None);assert prefix
 passed=importlib.import_module(REVIEWS[prefix]).verify(record,n,True)
 assert record.get('parallel_source_hashes_verified') is True and record['settings']['decision_execution']=='simultaneous_isolated_workers' and record['settings']['native_workers_per_player']==1
 for row in record['results']:
  assert row['decision_execution']=='simultaneous_isolated_workers' and row['max_simultaneous_choose_calls'] in {1,2} and len(row['policy_worker_pids'])==2 and None not in row['policy_worker_pids'].values() and len(set(row['policy_worker_pids'].values()))==2
 return passed
