"""One independent journal/statistics/fixture/compute review per internal400."""
import argparse,hashlib,json
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.statistics import paired_interval,wilson
ROOT=Path(__file__).resolve().parents[1]
def review(path):
 d=json.loads(path.read_text());config=d['settings'];journal=path.with_suffix('.games.jsonl');rows=[json.loads(s) for s in journal.read_text().splitlines()];assert rows==d['results'] and len(rows)==config['games']==400
 expected={(i,s) for i in range(config['pair_offset'],config['pair_offset']+200) for s in [False,True]};assert {(r['seed'],r['swap']) for r in rows}==expected
 valid=[r for r in rows if r['score'] is not None];wins=sum(r['score']==1 for r in valid);losses=sum(r['score']==0 for r in valid);ties=sum(r['score']==.5 for r in valid);assert (wins,losses,ties)==(d['wins'],d['losses'],d['ties']);pairs=[]
 for seed in range(config['pair_offset'],config['pair_offset']+200):
  pair=[r for r in valid if r['seed']==seed]
  if len(pair)==2:
   a,b=[r['fixture'] for r in pair];assert a['team_hashes']==b['team_hashes'] and a['battle_seed']==b['battle_seed'] and a['team_seeds']==b['team_seeds'] and {a['candidate_side'],b['candidate_side']}=={'p1','p2'};pairs.append(sum(r['score'] for r in pair)/2)
 assert len(valid)==d['games'] and paired_interval(pairs)==d['ci95_paired'] and wilson(wins,losses,ties)==d['ci95_wilson'] and (wins+.5*ties)/len(valid)==d['score']
 for source,h in config['source_hashes'].items():assert hashlib.sha256((ROOT/source).read_bytes()).hexdigest()==h,source
 for row in rows:
  assert row['code_version']==config['code_version']
  for kind,identity in row['policy_native_identities'].items():
   assert identity['budget_ms']==config['budget_ms'] and identity['worlds']==config['worlds'] and identity['native_threads']==identity['decision_workers']==1
   assert identity['binary_sha256']=='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c'
   if kind!='floor':assert identity['checkpoint_sha256']==config['source_hashes'][config['checkpoint']]
 complete=len(valid)==400 and len(pairs)==200;operations={'crashes':sum(r['crashes'] for r in rows),'timeouts':sum(r['timeouts'] for r in rows),'budget_overruns':sum(m.get('budget_overruns',0) for r in rows for m in r.get('component_metrics',{}).values())};assert operations==d['operations'];activity=d['diagnostics'][d['candidate']]['nonuniform_decisions']>0 if d['candidate']=='actionlikelihood' else d['diagnostics'][d['candidate']]['python_iterations']>0 and d['diagnostics'][d['candidate']]['network_batches']>0;assert activity==d['component_activity_verified'];passed=complete and activity and not any(operations.values()) and d['ci95_paired'][0]>.5 and d['source_unchanged'];assert d['internal_gate_pass']==d['eligible_for_foulplay']==passed
 return {'verified':True,'report':str(path.relative_to(ROOT)),'report_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'journal_sha256':hashlib.sha256(journal.read_bytes()).hexdigest(),'candidate':d['candidate'],'opponent':d['opponent'],'games':len(valid),'attempts':400,'paired_fixtures_verified':True,'current_sources_and_checkpoint_verified':True,'equal_configured_total_budget_ms_each':config['budget_ms'],'workers_threads_each':1,'score':d['score'],'ci95_paired':d['ci95_paired'],'operations':operations,'internal_gate_pass':passed,'eligible_for_foulplay':passed}
def main():
 p=argparse.ArgumentParser();p.add_argument('--report',required=True);p.add_argument('--proof',required=True);a=p.parse_args();d=review(ROOT/a.report);atomic(ROOT/a.proof,d);print(json.dumps(d,indent=2))
if __name__=='__main__':main()
