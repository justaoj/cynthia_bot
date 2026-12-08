"""Finalize only strict completed actual-class correctness, never promotion."""
import hashlib,json
from pathlib import Path
from cynthia.eval.supported_input_gate_v63 import tracker_gate_passes as original_gate
ROOT=Path(__file__).resolve().parents[1]
def main():
 assert original_gate()
 reports={};total={k:0 for k in ['battles','decisions','checks','mismatches']}
 sources={}
 for name,n in [('refresh',3256),('original',3499),('previous_new',24898)]:
  path=ROOT/f'runs/tracker/ability_effects_v109_{name}.json';r=json.loads(path.read_text())
  assert r['finished'] is True and r['passed'] is True and r['source_unchanged'] is True and r['battles']==n and r['mismatches']==0
  assert r['runtime_tracker']=='cynthia.engine.ability_effects_v108.AbilityMovesTracker'
  for p,h in r['runtime_source_hashes'].items():assert hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h;sources[p]=h
  reports[str(path.relative_to(ROOT))]=hashlib.sha256(path.read_bytes()).hexdigest()
  for k in total:total[k]+=r[k]
 assert total['battles']==31653 and total['mismatches']==0
 for path,needle in [('runs/ability_effects_v108_tests_v3.log','8 passed'),('runs/ability_v106_full_tests.log','passed')]:
  p=ROOT/path;text=p.read_text();assert needle in text and 'failed' not in text.lower();reports[path]=hashlib.sha256(p.read_bytes()).hexdigest()
 for path in ['cynthia/eval/ability_gate_v106.py','scripts/finalize_ability_gate_v106.py','scripts/ability_effect_fixtures_v108.cjs','tests/test_ability_effects_v108.py','tests/test_ability_transport_v106.py']:
  sources[path]=hashlib.sha256((ROOT/path).read_bytes()).hexdigest()
 gate={'passed':True,'runtime_tracker':'cynthia.engine.ability_effects_v108.AbilityMovesTracker',**total,'source_hashes':sources,'report_hashes':reports,'scope':'Experimental additional public ability-state input prerequisite only. Does not clear native99, internal A/B, external strength or release gates.','native99_gate':'FAILED','release_promotion_gate_pass':False}
 output=ROOT/'runs/tracker/ability_effects_gate_v106.json';assert not output.exists();output.write_text(json.dumps(gate,indent=2)+'\n')
 from cynthia.eval.ability_gate_v106 import tracker_gate_passes
 assert tracker_gate_passes();print(json.dumps(total))
if __name__=='__main__':main()
