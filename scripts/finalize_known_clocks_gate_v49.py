"""Independently verify actual tracker corpus, counter totals and holdout seeds."""
import collections,hashlib,json
from pathlib import Path
from cynthia.data.collect import atomic
ROOT=Path(__file__).resolve().parents[1]
COHORTS={'refresh':3256,'original':3499,'previous_new':24898}
ERRORS=('core_errors','worker_errors','counter_truth_errors','introduced_failures','outside_counter_changes')
def main():
 sources={};reports={};names=set();decisions=checks=0
 def add_sources(hashes):
  for p,h in hashes.items():
   assert 'foul-play-bridge' not in p and hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h
   if p in sources:assert sources[p]==h
   sources[p]=h
 for name,n in COHORTS.items():
  p=ROOT/f'runs/tracker/known_clocks_v47_{name}.json';r=json.loads(p.read_text());files={Path(x).name for x in r['completed_files']};assert r['finished'] and r['passed'] and r['source_unchanged'] and r['spawned_worker_exact_regression_verified'] and r['battles']==r['audit_cohort_expected']==len(files)==len(r['completed_files'])==n and r['mismatches']==0 and not r['examples'] and r['runtime_tracker']=='cynthia.engine.known_clocks_v42.KnownClockTracker' and not names.intersection(files);names.update(files);add_sources({**r['source_hashes'],**r['runtime_source_hashes']});reports[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest();decisions+=r['decisions'];checks+=r['checks']
 assert len(names)==31653
 cal=ROOT/'runs/engine/known_clocks_calibration_v42';hold=ROOT/'runs/engine/known_clocks_holdout_v42';cr=json.loads((cal/'report.json').read_text());hr=json.loads((hold/'report.json').read_text());assert cr['source_hashes']==hr['source_hashes'] and hr['seed_domains_disjoint'] and hr['calibration_sha256']==hashlib.sha256((cal/'report.json').read_bytes()).hexdigest();domains=[]
 for d,r,start in [(cal,cr,590100),(hold,hr,593100)]:
  rows=[json.loads(p.read_text()) for p in sorted(d.glob('game_*.json'))];counts=collections.Counter()
  for row in rows:counts.update(row['counts'])
  assert [row['seed'] for row in rows]==list(range(start,start+len(rows))) and len(rows)==r['games'] and sum(row['decisions'] for row in rows)==r['decisions'] and counts==collections.Counter(r['counts'])
  seeds={row['seed']&65535 for row in rows};assert len(seeds)==len(rows);domains.append(seeds)
  assert r['gate_pass'] and r['source_unchanged'] and r['decisions']>=20000 and counts['changed_counter_values']>=100 and not any(counts[k] for k in ERRORS);add_sources(r['source_hashes']);p=d/'report.json';reports[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest();v=json.loads((d/'verification_v44.json').read_text());assert v['verified'] and v['report_sha256']==reports[str(p.relative_to(ROOT))]
 assert not domains[0].intersection(domains[1])
 for name in ['cynthia/eval/known_clocks_gate_v49.py','scripts/finalize_known_clocks_gate_v49.py']:sources[name]=hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
 assert json.loads((ROOT/'runs/tracker/current_gate.json').read_text())['passed'] is False
 gate={'passed':True,'runtime_tracker':'cynthia.engine.known_clocks_v42.KnownClockTracker','battles':31653,'cohorts':COHORTS,'decisions':decisions,'checks':checks,'mismatches':0,'known_duration_calibration_and_holdout_verified':True,'source_hashes':sources,'report_hashes':reports,'no_strength_or_promotion_claim':True,'legacy_gate_held':True};atomic(ROOT/'runs/tracker/known_clocks_gate_v49.json',gate);print(json.dumps({k:v for k,v in gate.items() if k not in ('source_hashes','report_hashes')},indent=2))
if __name__=='__main__':main()
