"""Resumable fixed-position screen for complete response and expert helpers."""
import argparse,fcntl,gzip,json,subprocess,time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
from cynthia.client.worker import restore
from cynthia.data.collect import atomic
from cynthia.eval.assistance_protocol import ROOT,NATIVE_SHA,digest,core_limit
from cynthia.eval.position_corpus import load_position
from cynthia.eval.statistics import wilson
from cynthia.learn.native_helpers import make_helper
from cynthia.learn.native_assistance import blend_scores
from cynthia.engine.full_payoff import response_scores
POLICY=None;KINDS=None

def initialize(kinds,checkpoint):
 global POLICY,KINDS
 import poke_engine
 assert digest(next(Path(poke_engine.__file__).parent.glob('*.so')))==NATIVE_SHA
 POLICY=make_helper(kinds[0],ROOT/checkpoint,500,4,0);KINDS=kinds

def score(row):
 if hasattr(POLICY,'damage_memory'):tracker,request=load_position(POLICY,row)
 else:tracker,request=restore(row['snapshot']),row['request']
 if hasattr(POLICY,'rng'):POLICY.rng.seed(row['search_seed'])
 if hasattr(POLICY,'public'):POLICY.public=restore(row['public_snapshot'])
 command=POLICY.choose(tracker,request).command;d=POLICY.last_diagnostics;commands={}
 for kind in KINDS:
  if kind.startswith('fullresponse:') and d.get('worlds_completed')==4:
   scores={a:0. for a in d['root_rows']}
   for table in d['tables']:
    for a,v in response_scores(table['matrix'],table['rows'],table['columns'],table['prior'],float(kind.split(':')[1])).items():scores[a]+=v/4
   commands[kind]=max(scores,key=scores.get)
  elif kind.startswith('expert-blend:') and d.get('shares'):
   scores=blend_scores(d['shares'],d['network_prior'],float(kind.split(':')[1]));commands[kind]=max(scores,key=scores.get)
  else:commands[kind]=command
 return {'index':row['index'],'id':row['id'],'commands':commands,'diagnostics':d}

def run(kinds,checkpoint,output):
 out=ROOT/output;out.mkdir(parents=True,exist_ok=True)
 if (out/'report.json').exists():return json.loads((out/'report.json').read_text())
 lock=(out/'run.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);corpus=ROOT/'runs/positions/native_assistance'
 label_proof=json.loads((corpus/'labels.verification.json').read_text());assert label_proof['verified']
 assert digest(corpus/'positions.jsonl.gz')==label_proof['positions_sha256'] and digest(corpus/'labels.jsonl')==label_proof['labels_sha256']
 with gzip.open(corpus/'positions.jsonl.gz','rt') as stream:positions=[json.loads(x) for x in stream]
 labels={r['index']:r for r in map(json.loads,(corpus/'labels.jsonl').read_text().splitlines())};base=sum(v['agreement'] for v in labels.values());cores,cap=core_limit()
 sources=['scripts/score_native_helpers.py','cynthia/learn/native_helpers.py','cynthia/learn/native_assistance.py','cynthia/learn/full_response.py','cynthia/engine/full_payoff.py',checkpoint]
 if kinds[0].startswith('expert'):sources.append('cynthia/learn/expert_model.py')
 config={'kinds':kinds,'checkpoint':checkpoint,'budget_ms':500,'worlds':4,'workers':cap,'threads':1,'performance_cores':cores,'sources':{s:digest(ROOT/s) for s in sources},'positions_sha256':digest(corpus/'positions.jsonl.gz'),'labels_sha256':digest(corpus/'labels.jsonl'),'code_version':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()}
 settings=out/'settings.json'
 if settings.exists():
  old=json.loads(settings.read_text());config['code_version']=old['code_version'];assert config==old
 else:atomic(settings,config)
 journal=out/'choices.jsonl';rows=[json.loads(x) for x in journal.read_text().splitlines()] if journal.exists() else [];done={r['index'] for r in rows};started=time.time()
 with ProcessPoolExecutor(max_workers=cap,initializer=initialize,initargs=(kinds,checkpoint)) as pool,journal.open('a') as stream:
  for f in as_completed([pool.submit(score,r) for r in positions if r['index'] not in done]):
   row=f.result();rows.append(row);stream.write(json.dumps(row)+'\n');stream.flush();atomic(out/'progress.json',{'positions':len(rows),'target':2000,'finished':False})
 assert len(rows)==2000 and len({r['index'] for r in rows})==2000
 results={}
 for kind in kinds:
  n=sum(r['commands'][kind]==labels[r['index']]['label'] for r in rows)
  results[kind]={'candidate':kind,'agreement_count':n,'agreement':n/2000,'ci95_wilson':wilson(n,2000-n),'baseline_agreement_count':base,'baseline_agreement':base/2000,'passes_position_gate':n>base,'passes_network_readiness_gate':n>=1200 if kind=='expert-network' else None}
 report={'finished':True,'settings':config,'positions':2000,'results':results,'seconds':time.time()-started,'world_errors':sum(len(r['diagnostics'].get('world_errors',[])) for r in rows),'fallbacks':sum(bool(r['diagnostics'].get('fallback_reason')) for r in rows),'complete_cells':sum(r['diagnostics'].get('complete_cells',0) for r in rows),'expected_cells':sum(r['diagnostics'].get('expected_cells',0) for r in rows),'journal_sha256':digest(journal)}
 atomic(out/'report.json',report)
 # Exactly one independent read of raw choices, labels and compute allowances.
 raw=[json.loads(x) for x in journal.read_text().splitlines()];truth={r['index']:r for r in map(json.loads,(corpus/'labels.jsonl').read_text().splitlines())}
 from cynthia.battle.actions import legal_actions
 for r in raw:
  d=r['diagnostics'];assert d.get('native_ms_requested',0)+d.get('network_ms',0)<=501
  legal={a.command for a in legal_actions(positions[r['index']]['request'])};assert all(v in legal for v in r['commands'].values())
  if d.get('worlds_completed')==4 and kinds[0].startswith('fullresponse:'):assert d['complete_cells']==d['expected_cells'] and len(d['tables'])==4
 for kind in kinds:
  n=sum(r['commands'][kind]==truth[r['index']]['label'] for r in raw);assert n==results[kind]['agreement_count'];assert wilson(n,2000-n)==results[kind]['ci95_wilson']
  atomic(out/(kind.replace(':','_')+'.verification.json'),{'verified':True,**results[kind],'compute_verified':True,'report_sha256':digest(out/'report.json'),'choices_sha256':digest(journal),'checkpoint_sha256':digest(ROOT/checkpoint),'sources':config['sources']})
 atomic(out/'progress.json',{'positions':2000,'target':2000,'finished':True});return report

def main():
 p=argparse.ArgumentParser();p.add_argument('--kinds',nargs='+',required=True);p.add_argument('--checkpoint',required=True);p.add_argument('--output',required=True);a=p.parse_args();print(json.dumps(run(a.kinds,a.checkpoint,a.output)),flush=True)
if __name__=='__main__':main()
