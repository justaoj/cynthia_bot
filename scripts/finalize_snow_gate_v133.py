"""Reuse unchanged actual tracker proof; require isolated Snow constructor proof."""
import hashlib,json
from pathlib import Path
from cynthia.eval.ability_gate_v106 import tracker_gate_passes as parent_gate
ROOT=Path(__file__).resolve().parents[1]
def main():
 assert parent_gate();p=ROOT/'runs/engine/snow_audit_v131/report.json';r=json.loads(p.read_text());assert r['finished'] and r['passed'] and r['counts']['positions']==10000 and r['counts']['snow_positions']==r['counts']['only_native_weather_field_changed']==100 and r['no_nonweather_constructor_differences'] and r['all_10000_original_native_outputs_reproduced']
 sources=dict(r['source_hashes'])
 for path,h in sources.items():assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==h
 for s in ['cynthia/eval/snow_gate_v133.py','scripts/finalize_snow_gate_v133.py','cynthia/client/snow_main_v134.py','cynthia/client/snow_initializer_v134.py','scripts/benchmark_snow_child_v134.py','scripts/benchmark_snow_parallel_v134.py','scripts/supervise_snow_v134.py','tests/test_snow_gate_v133.py']:sources[s]=hashlib.sha256((ROOT/s).read_bytes()).hexdigest()
 reports={}
 for s,needle in [('runs/engine/snow_audit_v131/report.json',''),('runs/snow_state_v130_tests_v2.log','3 passed'),('runs/snow_v134_full_tests.log','326 passed')]:
  p=ROOT/s;t=p.read_text();assert needle in t and 'failed' not in t.lower();reports[s]=hashlib.sha256(p.read_bytes()).hexdigest()
 output=ROOT/'runs/tracker/snow_input_gate_v133.json';assert not output.exists();output.write_text(json.dumps({'passed':True,'runtime_policy':'cynthia.engine.snow_state_v130.SnowAbilityDamageFloor','runtime_tracker_unchanged':'cynthia.engine.ability_effects_v108.AbilityMovesTracker','positions':10000,'nonweather_differences':0,'source_hashes':sources,'report_hashes':reports,'parent_actual_tracker_proof_reused_without_changes':True,'scope':'Additional input-correctness prerequisite only; no native99/internal/external/release waiver.','release_promotion_gate_pass':False},indent=2)+'\n')
 from cynthia.eval.snow_gate_v133 import tracker_gate_passes
 assert tracker_gate_passes();print('Snow input proof passed; unchanged actual31653 tracker proof retained.')
if __name__=='__main__':main()
