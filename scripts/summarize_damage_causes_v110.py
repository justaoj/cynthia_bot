"""Summarize exact audit counts with explicit attribution and impact limits."""
import collections,hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def main():
 basepath=ROOT/'runs/engine/damage_causes_v98/cases.jsonl';refpath=ROOT/'runs/engine/damage_causes_v102/cases.jsonl'
 base={r['index']:r for r in map(json.loads,basepath.read_text().splitlines())};rows=list(map(json.loads,refpath.read_text().splitlines()));assert len(base)==10000 and sum(r['legacy_mismatch'] for r in base.values())==len(rows)==5373 and len({r['index'] for r in rows})==5373
 counts=collections.Counter();side_labels=collections.Counter();impact=collections.Counter();unresolved=[]
 for r in rows:
  labels=r['side_labels'];side_labels.update(labels)
  if any(l.startswith('unresolved') for l in labels):key='unresolved';unresolved.append(r['index'])
  elif any(l.startswith('audit_') for l in labels):key='audit_semantics'
  else:key=next((k for k in ['item','ability','volatile','field','Tera','rounding'] if k in labels),'audit_semantics')
  counts[key]+=1
  old=base[r['index']]
  from scripts.refine_damage_causes_v102 import norm
  if old['oracle_roundtrip_matches'] and norm(old['native_api_order_aligned'])==old['showdown_first_hit_repaired']:impact['mismatches_eliminated_by_audit_repairs_only']+=1
  if r['oracle_roundtrip_matches'] and len(r['raw_damage_rankings'])==2:
   impact['positions_with_both_attack_rankings']+=1
   impact['any_disjoint_best_damage_action']+=any(x['disjoint_best_damage_actions'] for x in r['raw_damage_rankings'])
   impact['any_best_damage_set_changed']+=any(x['best_set_changed'] for x in r['raw_damage_rankings'])
   impact['normal_max_ko_boundary_changed']+=any(x['normal_max_ko_changed'] for x in r['maximum_damage_ko_checks'])
   impact['critical_max_ko_boundary_changed']+=any(x['critical_max_ko_changed'] for x in r['maximum_damage_ko_checks'])
 counts['stat']=0
 impact['attack_ranking_best_sets_identical']=impact['positions_with_both_attack_rankings']-impact['any_best_damage_set_changed']
 impact['attack_ranking_no_disjoint_best_choice']=impact['positions_with_both_attack_rankings']-impact['any_disjoint_best_damage_action']
 report={'positions':10000,'original_exact_matches':4627,'original_mismatches':5373,'primary_categories':dict(counts),'primary_assignment_order':'Unresolved first; audit issue next; otherwise item, ability, volatile, field, Tera, rounding. Per-side witnesses recorded; feature/rounding interactions count once. These are controlled dependency categories, not proof of a unique underlying implementation defect.','top_five_requested_feature_categories':sorted([(k,v) for k,v in counts.items() if k not in ['audit_semantics','unresolved']],key=lambda x:-x[1])[:5],'constructor_field_report':'runs/engine/damage_causes_v98/constructor_fields.json','conversion_vs_engine':{'stat':'No mismatched explicit stat/level field in720000 constructor checks; this is not a test of runtime hidden-set stat inference.','item':'Item-dependent differences persist with correct item fields; numeric placement/interaction differs from Showdown. No wrong serialized item value found.','ability':'Ability-dependent differences; names correctly serialized. Public effect-state conversion separately fixed/tested; this count is not claimed eliminated by that fix.','volatile':'Volatile-dependent native/reference differences, sometimes interacting with numeric rounding. Public ability-prefixed effect names separately corrected.','field':'Field-dependent native/reference arithmetic or interaction, not established as a wrong constructor value.','Tera':'Tera-dependent native/reference differences; native Tera flags and type fields match the saved input.','rounding':'At least one rounding-only reference intervention reproduces each mismatching side pair. Native and Showdown numeric staging differ with the same serialized input.','audit_semantics':'Fixed-damage singleton shape, missing hit-index reference, or speed/priority comparison semantics; old mismatches preserved rather than relabeled all as engine bugs.','unresolved':'Do not assert a conversion or engine cause without a valid witness.'},'unresolved_positions':unresolved,'unresolved_missing_saved_state':sum(not base[i]['oracle_roundtrip_matches'] for i in unresolved),'damage_sensitivity_proxies':dict(impact),'native_mcts_historical_counterfactual':{'changed':None,'unchanged':None,'unmeasured_positions':5373,'reason':'Historical corpus is random-v-random damage probes, not Cynthia decision traces. Native internal MCTS cannot be re-run with Showdown damage substituted through its Python API. A raw damage ranking/KO boundary is not the production search choice.'},'decision_gate_replacement_justified':False,'exact_99_gate_unchanged':True,'separate_actual_native_ability_search_diagnostic':'Pending current corrected-runtime replay gate; independently versioned and not extrapolated to all historical mismatches.','no_alternative_native_builds':True,'source_and_artifact_hashes':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in ['scripts/audit_damage_causes_v98.py','scripts/damage_frame_oracle_v98.cjs','scripts/refine_damage_causes_v102.py','scripts/damage_numeric_oracle_v102.cjs','scripts/summarize_damage_causes_v110.py',str(basepath.relative_to(ROOT)),str(refpath.relative_to(ROOT))]}}
 assert sum(counts.values())==5373
 target=ROOT/'runs/engine/damage_cause_summary_v110.json';target.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:report[k] for k in ['primary_categories','top_five_requested_feature_categories','damage_sensitivity_proxies','unresolved_missing_saved_state','decision_gate_replacement_justified']},indent=2))
if __name__=='__main__':main()
