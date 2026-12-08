"""Independent review of every corrected-tracker cohort before enabling its gate."""
import hashlib,json
from pathlib import Path
from cynthia.data.collect import atomic
ROOT=Path(__file__).resolve().parents[1]
COHORTS={'refresh':3256,'original':3499,'previous_new':24898}

def main():
 reports={};sources={};decisions=checks=0;all_files=set()
 for name,n in COHORTS.items():
  path=ROOT/('runs/tracker/borrowed_'+('v32_refresh' if name=='refresh' else 'v33_'+name)+'.json');r=json.loads(path.read_text());assert r['passed'] and r['finished'] and r['source_unchanged'] and r['battles']==r['audit_cohort_expected']==len(r['completed_files'])==len(set(r['completed_files']))==n and r['mismatches']==0 and not r['examples'] and r['runtime_tracker']=='cynthia.battle.borrowed_items_v32.BorrowedMovesTracker'
  names={Path(p).name for p in r['completed_files']};assert len(names)==n and not all_files.intersection(names);all_files.update(names)
  for p,h in {**r['source_hashes'],**r['runtime_source_hashes']}.items():
   assert hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h
   if p in sources:assert sources[p]==h
   sources[p]=h
  reports[str(path.relative_to(ROOT))]=hashlib.sha256(path.read_bytes()).hexdigest();decisions+=r['decisions'];checks+=r['checks']
 assert len(all_files)==31653
 sources['scripts/finalize_borrowed_tracker_gate_v33.py']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
 sources['cynthia/eval/borrowed_tracker_gate_v32.py']=hashlib.sha256((ROOT/'cynthia/eval/borrowed_tracker_gate_v32.py').read_bytes()).hexdigest()
 gate={'passed':True,'runtime_tracker':'cynthia.battle.borrowed_items_v32.BorrowedMovesTracker','battles':sum(COHORTS.values()),'cohorts':COHORTS,'decisions':decisions,'checks':checks,'mismatches':0,'source_hashes':sources,'report_hashes':reports,'legacy_gate_still_held':True,'no_promotion':True};assert json.loads((ROOT/'runs/tracker/current_gate.json').read_text())['passed'] is False;atomic(ROOT/'runs/tracker/borrowed_v32_gate.json',gate);print(json.dumps({k:v for k,v in gate.items() if k not in ('source_hashes','report_hashes')}))

if __name__=='__main__':main()
