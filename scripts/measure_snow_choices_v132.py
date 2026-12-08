"""Actual native before/after Snow conversion on exactly14 frozen positions."""
import collections,gzip,hashlib,json,time
from pathlib import Path
import poke_engine
from poke_engine import monte_carlo_tree_search
from cynthia.engine.convert import convert
from cynthia.engine.snow_state_v130 import normalize_weather_frame
ROOT=Path(__file__).resolve().parents[1]
def main():
 pre=json.loads((ROOT/'runs/pipeline/snow_choice_precommit_v132.json').read_text())
 for p,h in pre['source_hashes'].items():assert hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h
 sha=hashlib.sha256(next(Path(poke_engine.__file__).parent.glob('*.so')).read_bytes()).hexdigest();assert sha==pre['native_binary_sha256']
 base={r['index']:r for r in map(json.loads,(ROOT/'runs/engine/damage_causes_v98/cases.jsonl').read_text().splitlines())};out=ROOT/'runs/engine/snow_choice_impact_v132';out.mkdir(exist_ok=True);journal=out/'cases.jsonl';saved={r['index']:r for r in map(json.loads,journal.read_text().splitlines())} if journal.exists() else {};cache={};start=time.time()
 with journal.open('a') as stream:
  for index in pre['position_indices']:
   if index in saved:continue
   b=base[index];file=b['file']
   if file not in cache:cache[file]=json.loads(gzip.decompress((ROOT/file).read_bytes()))
   frame=cache[file]['positions'][b['within_file']]['frame'];states={'before':convert(frame),'after':convert(normalize_weather_frame(frame))};choices={k:[] for k in states};visits={k:[] for k in states}
   for repeat in range(3):
    for variant in (['before','after'] if repeat%2==0 else ['after','before']):
     r=monte_carlo_tree_search(states[variant],duration_ms=500,threads=1);choices[variant].append([max(rows,key=lambda m:m.visits).move_choice if rows else None for rows in (r.side_one,r.side_two)]);visits[variant].append(r.total_visits)
   stable=all(all(v==values[0] for v in values) for values in choices.values());different=stable and choices['before'][0]!=choices['after'][0];row={'index':index,'choices':choices,'visits':visits,'stable_both_players_and_variants':stable,'stable_different_either_player':different};stream.write(json.dumps(row)+'\n');stream.flush();saved[index]=row;(out/'progress.json').write_text(json.dumps({'completed':len(saved),'target':14,'finished':False})+'\n')
 rows=[saved[i] for i in pre['position_indices']];report={'finished':True,'positions':len(rows),'stable_unchanged':sum(r['stable_both_players_and_variants'] and not r['stable_different_either_player'] for r in rows),'stable_different':sum(r['stable_different_either_player'] for r in rows),'unstable':sum(not r['stable_both_players_and_variants'] for r in rows),'results':rows,'native_binary_sha256':sha,'budget_ms':500,'repeats':3,'threads':1,'native_rng_seed_available':False,'scope':'Native MCTS on14 fixed true-state positions whose damage changes under the confirmed Snow conversion fix. Both players checked; not historical Cynthia decisions, not a four-world sampled-policy counterfactual, not a classification of all5373 mismatches.','gate_replacement_supported':False,'elapsed_seconds':time.time()-start};(out/'report.json').write_text(json.dumps(report,indent=2)+'\n');(out/'progress.json').write_text(json.dumps({'completed':14,'target':14,'finished':True})+'\n');print(json.dumps({k:v for k,v in report.items() if k!='results'}))
if __name__=='__main__':main()
