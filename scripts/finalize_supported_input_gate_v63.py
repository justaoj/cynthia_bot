"""Independently combine actual tracker coverage and four strict support audits."""
import collections,hashlib,json,math
from pathlib import Path
from cynthia.data.collect import atomic
ROOT=Path(__file__).resolve().parents[1]
DAMAGE_ERRORS=('true_damage_contradictions','identity_errors','missing_role_labels','baseline_zero_support','new_zero_support','posterior_regressions','core_snapshot_mismatches','worker_pending_mismatches','illusion_passthrough_errors','invalid_native_abstentions','abstention_capture_overflow')
WORLD_ERRORS=('introduced_failures','neutral_world_changes','illusion_world_changes','own_projection_changes','species_changes','move_support_errors','public_pp_errors','origin_item_errors','worker_memory_mismatches','invalid_native_abstentions','abstention_capture_overflow')
def main():
 sources={};reports={};names=set();decisions=checks=positive=events=0
 def add_sources(hashes):
  for p,h in hashes.items():
   assert 'foul-play-bridge' not in p and hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h
   if p in sources:assert sources[p]==h
   sources[p]=h
 def pin(p):reports[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest()
 pre=ROOT/'runs/pipeline/supported_damage_precommit_v61.json';add_sources(json.loads(pre.read_text())['sources']);pin(pre)
 for label,n in [('refresh',3256),('original',3499),('previous_new',24898)]:
  p=ROOT/f'runs/tracker/no_target_v55_{label}.json';r=json.loads(p.read_text());files={Path(x).name for x in r['completed_files']};assert r['finished'] and r['passed'] and r['source_unchanged'] and r['spawned_worker_exact_regression_verified'] and r['battles']==r['audit_cohort_expected']==len(files)==len(r['completed_files'])==n and r['mismatches']==0 and not r['examples'] and r['runtime_tracker']=='cynthia.battle.no_target_v45.NoTargetMovesTracker' and not names.intersection(files);names.update(files);add_sources({**r['source_hashes'],**r['runtime_source_hashes']});pin(p);decisions+=r['decisions'];checks+=r['checks'];positive+=r['battles_with_no_target'];events+=r['no_target_events_in_player_views']
 assert len(names)==31653 and positive>=10 and events>=20
 for family,start,hold_start,errors in [('damage',870100,888100,DAMAGE_ERRORS),('worlds',910100,928100,WORLD_ERRORS)]:
  cal=ROOT/f'runs/engine/supported_{family}_calibration_v61';hold=ROOT/f'runs/engine/supported_{family}_holdout_v61';cr=json.loads((cal/'report.json').read_text());hr=json.loads((hold/'report.json').read_text());assert cr['source_hashes']==hr['source_hashes'] and hr['seed_domains_disjoint'] and hr['calibration_sha256']==hashlib.sha256((cal/'report.json').read_bytes()).hexdigest();domains=[]
  for d,r,seed in [(cal,cr,start),(hold,hr,hold_start)]:
   rows=[json.loads(p.read_text()) for p in sorted(d.glob('game_*.json'))];c=collections.Counter()
   for row in rows:c.update(row['counts'])
   assert [row['seed'] for row in rows]==list(range(seed,seed+len(rows))) and len(rows)==r['games'] and sum(row['decisions'] for row in rows)==r['decisions'] and c==collections.Counter(r['counts']) and r['gate_pass'] and r['source_unchanged'] and not any(c[k] for k in errors)
   domain={row['seed']&65535 for row in rows};assert len(domain)==len(rows);domains.append(domain)
   if family=='damage':
    before=sum(row['baseline_ll'] for row in rows);after=sum(row['damage_ll'] for row in rows);assert c['supported']>=300 and c['informative']>=10 and after>before and math.isclose(before/c['supported'],r['baseline_mean_ll'],abs_tol=1e-12) and math.isclose(after/c['supported'],r['damage_mean_ll'],abs_tol=1e-12)
   else:assert r['decisions']>=20000 and c['damage_resampled_worlds']>=100
   add_sources(r['source_hashes']);p=d/'report.json';pin(p);proof=json.loads((d/'verification_v62.json').read_text());assert proof['verified'] and proof['report_sha256']==reports[str(p.relative_to(ROOT))]
  assert not domains[0].intersection(domains[1])
 assert json.loads((ROOT/'runs/pipeline/no_target_policy_correctness_gate_v59.json').read_text())['passed'] is False
 assert json.loads((ROOT/'runs/tracker/current_gate.json').read_text())['passed'] is False
 devpath=ROOT/'runs/engine/supported_damage_development_v61.json';pin(devpath);dev=json.loads(devpath.read_text())['result'];assert dev['counts']['native_model_abstentions']>=1 and dev['counts']['native_abstention_checks']>=1 and not any(dev['counts'].get(k,0) for k in DAMAGE_ERRORS)
 log=ROOT/'runs/supported_damage_v60_full_tests.log';assert '276 passed' in log.read_text();pin(log)
 for p in ['cynthia/eval/supported_input_gate_v63.py','scripts/finalize_supported_input_gate_v63.py']:sources[p]=hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
 gate={'passed':True,'scope':'Experimental accepted-native-support/input correctness only;all rejectednativecontexts explicit. Native99 andoldholdout remainFAILED;no strength/release claim.','runtime_tracker':'cynthia.battle.no_target_v45.NoTargetMovesTracker','battles':31653,'decisions':decisions,'checks':checks,'mismatches':0,'positive_battles':positive,'no_target_events_in_player_views':events,'accepted_native_support_calibration_and_holdouts_verified':True,'source_hashes':sources,'report_hashes':reports,'old_input_gate_stays_failed':True,'native_damage_gate':'FAILED','no_strength_or_promotion':True};atomic(ROOT/'runs/tracker/supported_input_gate_v63.json',gate);print(json.dumps({k:v for k,v in gate.items() if k not in ('source_hashes','report_hashes')},indent=2))
if __name__=='__main__':main()
