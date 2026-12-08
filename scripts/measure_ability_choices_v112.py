"""Actual native MCTS before/after public conversion; no surrogate gate claim."""
import collections,hashlib,json,time,subprocess
from pathlib import Path
from types import SimpleNamespace
from poke_engine import monte_carlo_tree_search
import poke_engine
from cynthia.engine.ability_effects_v108 import AbilityMovesTracker,correct_ability_effects
from cynthia.engine.context_v4 import convert_context
ROOT=Path(__file__).resolve().parents[1]
def main():
 out=ROOT/'runs/engine/ability_choice_impact_v112';out.mkdir(exist_ok=True);pre=json.loads((ROOT/'runs/pipeline/ability_choice_impact_precommit_v112.json').read_text())
 for p,h in pre['source_hashes'].items():assert hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h
 while True:
  ready=[]
  for p in ['runs/pipeline/ability_effects_replays_v109.json','runs/engine/damage_causes_v102/status.json']:
   try:ready.append(json.loads((ROOT/p).read_text()).get('finished') is True)
   except FileNotFoundError:ready.append(False)
  if all(ready):
   status=json.loads((ROOT/'runs/pipeline/ability_effects_replays_v109.json').read_text())
   if status.get('stage')!='all_replays_complete_independent_review_required':
    (out/'report.json').write_text(json.dumps({'finished':True,'skipped_due_to_input_correctness_failure':True,'gate_replacement_supported':False})+'\n');return
   break
  time.sleep(5)
 rows=json.loads(subprocess.check_output(['node','scripts/ability_effect_fixtures_v108.cjs'],cwd=ROOT,text=True));(out/'fixtures.json').write_text(json.dumps(rows)+'\n');tracker=None;offset=0;results=[]
 for row in rows:
  if row['label'] in {'slow_initial','flash_initial'}:tracker=AbilityMovesTracker('p1');offset=0
  tracker.feed(row['log'][offset:]);offset=len(row['log'])
  if row['request']:tracker.update_request(row['request'])
  baseline=convert_context(row['frame']);fixed_world=correct_ability_effects(SimpleNamespace(frame=json.loads(json.dumps(row['frame']))),tracker);fixed=convert_context(fixed_world.frame)
  variants={'before':baseline,'after':fixed};choices={};visits={}
  for kind,state in variants.items():
   picked=[];nvisits=[]
   for _ in range(pre['repeats_per_state']):
    r=monte_carlo_tree_search(state,duration_ms=pre['budget_ms'],threads=1);picked.append(max(r.side_one,key=lambda m:m.visits).move_choice);nvisits.append(r.total_visits)
   choices[kind]=picked;visits[kind]=nvisits
  votes={k:collections.Counter(v).most_common() for k,v in choices.items()};stable=all(len(v)==1 for v in votes.values())
  results.append({'label':row['label'],'choices':choices,'visits':visits,'stable_both_variants':stable,'stable_different_choice':stable and choices['before'][0]!=choices['after'][0],'native_volatile_flags_before':sorted(baseline.side_one.volatile_statuses),'native_volatile_flags_after':sorted(fixed.side_one.volatile_statuses)})
  (out/'progress.json').write_text(json.dumps({'complete_fixtures':len(results),'target':len(rows),'finished':False})+'\n')
 binary=next(Path(poke_engine.__file__).parent.glob('*.so'))
 report={'finished':True,'fixtures':len(rows),'results':results,'budget_ms':pre['budget_ms'],'repeats_per_state':pre['repeats_per_state'],'native_threads':1,'native_binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'stable_different_choices':sum(x['stable_different_choice'] for x in results),'unstable_fixtures':sum(not x['stable_both_variants'] for x in results),'scope':'Actual native MCTS on independent single-world simulator fixtures; measures public ability conversion only. Does not classify the5373 historical damage mismatches as move-changing or number-only and does not validate four-world production counterfactuals.','native_mcts_rng_seed_available':False,'gate_replacement_supported':False}
 (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items() if k!='results'}))
if __name__=='__main__':main()
