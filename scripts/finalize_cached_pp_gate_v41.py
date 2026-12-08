"""Independent full-cohort and PP-truth proof for actual CachedOwnPPTracker."""
import hashlib,json
from pathlib import Path
from cynthia.data.collect import atomic
ROOT=Path(__file__).resolve().parents[1]
COHORTS={'refresh':3256,'original':3499,'previous_new':24898}
ERRORS=('core_errors','worker_cache_errors','cache_truth_errors','introduced_failures','outside_pp_changes','corrected_pp_errors')
def main():
 sources={};reports={};names=set();decisions=checks=0
 def add_sources(hashes):
  for p,h in hashes.items():
   assert 'foul-play-bridge' not in p and hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h
   if p in sources:assert sources[p]==h
   sources[p]=h
 for name,n in COHORTS.items():
  p=ROOT/f'runs/tracker/cached_pp_v39_{name}.json';r=json.loads(p.read_text());files={Path(x).name for x in r['completed_files']};assert r['finished'] and r['passed'] and r['source_unchanged'] and r['battles']==r['audit_cohort_expected']==len(files)==len(r['completed_files'])==n and r['mismatches']==0 and not r['examples'] and r['runtime_tracker']=='cynthia.engine.cached_own_pp_v35.CachedOwnPPTracker' and not names.intersection(files);names.update(files);add_sources({**r['source_hashes'],**r['runtime_source_hashes']});reports[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest();decisions+=r['decisions'];checks+=r['checks']
 assert len(names)==31653
 cal=ROOT/'runs/engine/cached_own_pp_calibration_v35b';hold=ROOT/'runs/engine/cached_own_pp_holdout_v35b';cr=json.loads((cal/'report.json').read_text());hr=json.loads((hold/'report.json').read_text());assert cr['source_hashes']==hr['source_hashes'] and hr['seed_domains_disjoint'] and hr['calibration_sha256']==hashlib.sha256((cal/'report.json').read_bytes()).hexdigest()
 for d,r in [(cal,cr),(hold,hr)]:
  assert r['gate_pass'] and r['source_unchanged'] and r['decisions']>=20000 and r['counts']['changed_worlds']>=100 and not any(r['counts'].get(k,0) for k in ERRORS);add_sources(r['source_hashes']);p=d/'report.json';reports[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest();v=json.loads((d/'verification.json').read_text());assert v['verified'] and v['report_sha256']==reports[str(p.relative_to(ROOT))]
 assert not ({json.loads(p.read_text())['seed']&65535 for p in cal.glob('game_*.json')}&{json.loads(p.read_text())['seed']&65535 for p in hold.glob('game_*.json')})
 for name in ['cynthia/eval/cached_pp_gate_v41.py','scripts/finalize_cached_pp_gate_v41.py']:sources[name]=hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
 assert json.loads((ROOT/'runs/tracker/current_gate.json').read_text())['passed'] is False
 gate={'passed':True,'runtime_tracker':'cynthia.engine.cached_own_pp_v35.CachedOwnPPTracker','battles':31653,'cohorts':COHORTS,'decisions':decisions,'checks':checks,'mismatches':0,'private_pp_calibration_and_holdout_verified':True,'source_hashes':sources,'report_hashes':reports,'no_strength_or_promotion_claim':True,'legacy_gate_held':True};atomic(ROOT/'runs/tracker/cached_pp_gate_v41.json',gate);print(json.dumps({k:v for k,v in gate.items() if k not in ('source_hashes','report_hashes')},indent=2))
if __name__=='__main__':main()
