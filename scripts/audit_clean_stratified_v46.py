"""Prespecified Illusion-team correctness cohort; team selection precedes play.

This changes only diagnostic sampling. Frozen appearance runtime stays unselected.
The full random negative cohort remains required and its coverage failure retained.
Private team labels select the cohort and audit identity; no label enters policy.
"""
import argparse,collections,hashlib,json,subprocess,os
from pathlib import Path
from scripts.audit_clean_episodes_v46 import configure
audit=configure()
from cynthia.data.collect import atomic
ROOT=Path(__file__).resolve().parents[1]
RANDOM=ROOT/'runs/engine/clean_episodes_random_calibration_v46'

def eligible(seed):
 with audit.EpisodeSimulator() as sim:
  state=sim.call(op='init',seed=[seed&65535,2026,1207,95],p1={'seed':[seed&65535,0,2026,1]},p2={'seed':[seed&65535,0,2026,2]},truth=True)
  # Return only a sampling predicate; never return truth to the game/policies.
  return any(p['set']['ability'].lower()=='illusion' for side in state['fullState']['sides'] for p in side['pokemon'])

def main():
 p=argparse.ArgumentParser();p.add_argument('--start-seed',type=int,required=True);p.add_argument('--output',required=True);p.add_argument('--calibration');a=p.parse_args();os.nice(15);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
 random=json.loads((RANDOM/'report.json').read_text());assert random['decisions']>=100000 and random['gate_pass'] and random['audit_role']=='random_negative_only' and random['runtime_tracker']=='cynthia.engine.clean_episodes_v45.CleanEpisodeTracker' and random['source_unchanged'] and not any(random['counts'].get(k,0) for k in audit.ERRORS)
 base=json.loads((RANDOM/'settings.json').read_text())['source_hashes'];hashes={**base,'scripts/audit_clean_stratified_v46.py':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()};assert all(hashlib.sha256((ROOT/s).read_bytes()).hexdigest()==h for s,h in hashes.items())
 settings={**vars(a),'distribution':'All generated teams with at least one Illusion user;predicate checked before any play/outcome','minimum_decisions':20000,'minimum_distinct_refutations':20,'maximum_decisions':100000,'maximum_scanned_seeds':15000,'source_hashes':hashes,'required_random_negative_report_sha256':hashlib.sha256((RANDOM/'report.json').read_bytes()).hexdigest()};path=out/'settings.json'
 if path.exists():assert json.loads(path.read_text())==settings
 else:atomic(path,settings)
 selection=out/'selection.jsonl';scans=[json.loads(l) for l in selection.read_text().splitlines()] if selection.exists() else []
 assert [x['seed'] for x in scans]==list(range(a.start_seed,a.start_seed+len(scans)))
 rows=[json.loads(p.read_text()) for p in sorted(out.glob('game_*.json'))];done={r['seed'] for r in rows};counts=collections.Counter();n=sum(r['decisions'] for r in rows)
 for row in rows:counts.update(row['counts'])
 while (n<20000 or counts['distinct_refutations']<20) and n<100000 and not any(counts[k] for k in audit.ERRORS):
  pending=next((x['seed'] for x in scans if x['eligible'] and x['seed'] not in done),None)
  if pending is None:
   if len(scans)>=15000:break
   seed=a.start_seed+len(scans);entry={'seed':seed,'eligible':eligible(seed)}
   with selection.open('a') as f:f.write(json.dumps(entry)+'\n');f.flush()
   scans.append(entry)
   if not entry['eligible']:continue
   pending=seed
  row=audit.game(pending,100000-n);atomic(out/f'game_{pending:06}.json',row);rows.append(row);done.add(pending);n+=row['decisions'];counts.update(row['counts']);print(json.dumps({'games':len(rows),'scanned':len(scans),'decisions':n,'refutations':counts['distinct_refutations'],'errors':{k:counts[k] for k in audit.ERRORS if counts[k]}}),flush=True)
 assert done=={x['seed'] for x in scans if x['eligible']}
 unchanged=all(hashlib.sha256((ROOT/s).read_bytes()).hexdigest()==h for s,h in hashes.items());old=[json.loads(p.read_text()) for p in RANDOM.glob('game_*.json')];independent=not ({x['seed']&65535 for x in scans}&{r['seed']&65535 for r in old});calhash=None
 if a.calibration:
  cal=ROOT/a.calibration;cr=json.loads((cal/'report.json').read_text());cs=[json.loads(l) for l in (cal/'selection.jsonl').read_text().splitlines()];calhash=hashlib.sha256((cal/'report.json').read_bytes()).hexdigest();independent &= cr['gate_pass'] and cr['source_hashes']==hashes and not ({x['seed']&65535 for x in scans}&{x['seed']&65535 for x in cs})
 record={'gate_pass':n>=20000 and counts['distinct_refutations']>=20 and not any(counts[k] for k in audit.ERRORS) and unchanged and independent,'games':len(rows),'decisions':n,'scanned_seeds':len(scans),'counts':dict(counts),'source_hashes':hashes,'source_unchanged':unchanged,'seed_domains_disjoint':independent,'calibration_sha256':calhash,'required_random_negative_report_sha256':settings['required_random_negative_report_sha256'],'distribution':settings['distribution'],'no_strength_or_native99_claim':True,'runtime_unselected':True,'runtime_tracker':'cynthia.engine.clean_episodes_v45.CleanEpisodeTracker','code_version':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'examples':[e for r in rows for e in r['examples']][:20]};atomic(out/'report.json',record);print(json.dumps({k:v for k,v in record.items() if k not in ('source_hashes','examples')},indent=2))

if __name__=='__main__':main()
