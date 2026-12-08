"""Three-game paired SPRT with deterministic pair-prefix stopping and audit tails."""
import argparse,fcntl,json,math,subprocess,time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,wait,FIRST_COMPLETED
from scripts.evaluate_assistance_sprt import initialize,play
from cynthia.data.collect import atomic
from cynthia.eval.assistance_protocol import ROOT,NATIVE_SHA,digest,core_limit,paired_sprt
from cynthia.eval.statistics import paired_interval,wilson

def prefix(rows,offset):
 by={(r['seed'],r['swap']):r for r in rows};scored=[];pairs=[];decision=paired_sprt([])
 for seed in range(offset,offset+400):
  pair=[by.get((seed,s)) for s in (False,True)]
  if any(r is None or r['score'] is None for r in pair):break
  scored.extend(pair);pairs.append(sum(r['score'] for r in pair)/2);decision=paired_sprt(pairs)
  if decision['decision']!='continue':break
 return scored,pairs,decision

def ops(rows):
 return {'crashes':sum(r['crashes'] for r in rows),'timeouts':sum(r['timeouts'] for r in rows),'budget_overruns':sum(m['budget_overruns'] for r in rows for m in r['component_metrics'].values())}

def report(rows,config,elapsed,scheduled):
 scored,pairs,sprt=prefix(rows,config['pair_offset']);wins=sum(r['score']==1 for r in scored);losses=sum(r['score']==0 for r in scored);ties=sum(r['score']==.5 for r in scored);operations=ops(rows);unchanged=all(digest(ROOT/p)==h for p,h in config['source_hashes'].items());used={(r['seed'],r['swap']) for r in scored}
 return {'finished':True,'candidate':config['candidate'],'opponent':'floor','games':len(scored),'attempts':len(rows),'scheduled_games':len(scheduled),'wins':wins,'losses':losses,'ties':ties,'score':(wins+.5*ties)/len(scored) if scored else None,'ci95_paired':paired_interval(pairs),'ci95_wilson':wilson(wins,losses,ties),'ci_interpretation':'descriptive at sequential stopping','sprt':sprt,'operations':operations,'source_unchanged':unchanged,'internal_gate_pass':sprt['decision']=='accept_h1' and not any(operations.values()) and unchanged,'settings':config,'seconds':elapsed,'results':scored,'all_attempts':rows,'surplus_results':[r for r in rows if (r['seed'],r['swap']) not in used]}

def verify(path):
 proof=path.with_suffix('.verification.json')
 if proof.exists():
  old=json.loads(proof.read_text());assert old['report_sha256']==digest(path);return old
 d=json.loads(path.read_text());c=d['settings'];rows=[json.loads(x) for x in path.with_suffix('.games.jsonl').read_text().splitlines()];assert rows==d['all_attempts'];assert len(rows)==len({(r['seed'],r['swap']) for r in rows})<=800
 # Independently rebuild the precommitted paired prefix and first crossing.
 ordered=sorted(rows,key=lambda r:(r['seed'],r['swap']));by={(r['seed'],r['swap']):r for r in ordered};scored=[];pairs=[];llr=0.;first=None
 for seed in range(c['pair_offset'],c['pair_offset']+400):
  pair=[by.get((seed,s)) for s in (False,True)]
  if any(r is None or r['score'] is None for r in pair):break
  a,b=pair;assert a['fixture']['team_hashes']==b['fixture']['team_hashes'] and a['fixture']['battle_seed']==b['fixture']['battle_seed'] and a['fixture']['team_seeds']==b['fixture']['team_seeds'];assert {a['fixture']['candidate_side'],b['fixture']['candidate_side']}=={'p1','p2'}
  scored.extend(pair);v=sum(r['score'] for r in pair)/2;pairs.append(v);llr+=v*math.log(1.1)+(1-v)*math.log(.9)
  if llr>=math.log(20) or llr<=math.log(.05):first=len(scored);break
 wins=sum(r['score']==1 for r in scored);losses=sum(r['score']==0 for r in scored);ties=sum(r['score']==.5 for r in scored)
 assert scored==d['results'] and (wins,losses,ties,len(scored))==(d['wins'],d['losses'],d['ties'],d['games'])
 assert d['score']==((wins+.5*ties)/len(scored) if scored else None);assert paired_interval(pairs)==d['ci95_paired'] and wilson(wins,losses,ties)==d['ci95_wilson'];assert abs(llr-d['sprt']['log_likelihood_ratio'])<1e-10
 assert d['sprt']['stopping_game']==len(scored) and d['sprt']['lower_bound']==math.log(.05) and d['sprt']['upper_bound']==math.log(20)
 assert first is None or first==len(scored)
 assert c['parallel_games']==c['performance_cores']//2==3 and d['scheduled_games']<=800
 for row in rows:
  for kind,identity in row['policy_native_identities'].items():
   assert identity['component']==kind and identity['budget_ms']==c['budget_ms'] and identity['worlds']==4 and identity['binary_sha256']==NATIVE_SHA and identity['native_threads']==identity['decision_workers']==1 and identity['checkpoint_sha256']==c['source_hashes'][c['checkpoint']]
   m=row['component_metrics'][kind];assert m['native_ms_requested']+m['network_ms']<=(c['budget_ms']+1)*m['decisions']
 assert ops(rows)==d['operations'];assert all(digest(ROOT/p)==h for p,h in c['source_hashes'].items())
 assert d['internal_gate_pass']==(d['sprt']['decision']=='accept_h1' and not any(d['operations'].values()) and d['source_unchanged'])
 result={'verified':True,'candidate':c['candidate'],'checkpoint':c['checkpoint'],'budget_ms':c['budget_ms'],'checkpoint_sha256':c['source_hashes'][c['checkpoint']],'source_hashes':c['source_hashes'],'report_sha256':digest(path),'games':len(scored),'attempts':len(rows),'score':d['score'],'ci95_paired':d['ci95_paired'],'sprt':d['sprt'],'operations':d['operations'],'compute_verified':True,'internal_gate_pass':d['internal_gate_pass']};atomic(proof,result);return result

def run(candidate,checkpoint,budget,offset,output,position_proof,screen_proof=None):
 out=ROOT/output;out.parent.mkdir(parents=True,exist_ok=True);lock=out.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 if out.exists():verify(out);return json.loads(out.read_text())
 gate=json.loads((ROOT/position_proof).read_text());assert gate['verified'] and gate['compute_verified'] and gate['candidate']==candidate and gate['passes_position_gate'] and gate['checkpoint_sha256']==digest(ROOT/checkpoint)
 assert gate['report_sha256']==digest((ROOT/position_proof).with_name('report.json'))
 assert all(digest(ROOT/p)==h for p,h in gate['sources'].items()),'Candidate changed after position screen'
 if budget==500:
  assert screen_proof;screen=json.loads((ROOT/screen_proof).read_text());assert screen['verified'] and screen['internal_gate_pass'] and screen['compute_verified'] and screen['candidate']==candidate and screen['budget_ms']==100 and screen['checkpoint_sha256']==digest(ROOT/checkpoint)
  assert all(digest(ROOT/p)==h for p,h in screen['source_hashes'].items()),'Candidate changed after100ms screen'
 cores,cap=core_limit();assert cap==3
 paths=list((ROOT/'cynthia').rglob('*.py'))+[Path(__file__),ROOT/'scripts/assistance_worker.py',ROOT/'scripts/evaluate_assistance_sprt.py',ROOT/'scripts/evaluate.py',ROOT/'scripts/simulator.cjs',ROOT/checkpoint]
 config={'candidate':candidate,'opponent':'floor','checkpoint':checkpoint,'budget_ms':budget,'worlds':4,'candidate_effective_worlds':1 if candidate.startswith('fullresponse:') and budget<250 else 4,'pair_offset':offset,'max_games':800,'performance_cores':cores,'parallel_games':cap,'native_threads_each':1,'decision_workers_each':1,'position_proof':position_proof,'screen_proof':screen_proof,'source_hashes':{str(p.relative_to(ROOT)):digest(p) for p in paths},'code_version':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'stopping':'first bound in precommitted complete-pair prefix; bounded in-flight audit tail retained'}
 settings=out.with_suffix('.settings.json')
 if settings.exists():
  old=json.loads(settings.read_text());config['code_version']=old['code_version'];assert old==config
 else:atomic(settings,config)
 journal=out.with_suffix('.games.jsonl');rows=[json.loads(x) for x in journal.read_text().splitlines()] if journal.exists() else [];started=time.time();scheduled=out.with_suffix('.scheduled.jsonl');schedule=[json.loads(x) for x in scheduled.read_text().splitlines()] if scheduled.exists() else [];known={(r['seed'],r['swap']) for r in rows};queued=[(r['seed'],r['swap'],candidate,'floor') for r in schedule if (r['seed'],r['swap']) not in known];nextindex=len(schedule)
 with ProcessPoolExecutor(max_workers=cap,initializer=initialize,initargs=(config,)) as pool,journal.open('a') as log,scheduled.open('a') as plan:
  active={}
  def fill():
   nonlocal nextindex
   scored,pairs,sprt=prefix(rows,offset)
   if sprt['decision']!='continue' or any(ops(rows).values()):return
   while len(active)<cap:
    if queued:task=queued.pop(0)
    elif nextindex<800 and nextindex<2*len(pairs)+4:
     task=(offset+nextindex//2,bool(nextindex%2),candidate,'floor');nextindex+=1;entry={'index':nextindex-1,'seed':task[0],'swap':task[1]};schedule.append(entry);plan.write(json.dumps(entry)+'\n');plan.flush()
    else:break
    active[pool.submit(play,task)]=task
  fill()
  while active:
   done,_=wait(active,return_when=FIRST_COMPLETED)
   for future in done:
    active.pop(future);r=future.result();rows.append(r);log.write(json.dumps(r,default=list)+'\n');log.flush()
   scored,pairs,sprt=prefix(rows,offset);atomic(out.with_suffix('.progress.json'),{'games':len(scored),'attempts':len(rows),'scheduled':len(schedule),'max_games':800,'sprt':sprt,'operations':ops(rows),'finished':False});fill()
 result=report(rows,config,time.time()-started,schedule);atomic(out,result);verify(out);return result

def main():
 p=argparse.ArgumentParser();p.add_argument('--candidate',required=True);p.add_argument('--checkpoint',required=True);p.add_argument('--budget-ms',type=int,choices=[100,500],required=True);p.add_argument('--pair-offset',type=int,required=True);p.add_argument('--output',required=True);p.add_argument('--position-proof',required=True);p.add_argument('--screen-proof');a=p.parse_args();r=run(a.candidate,a.checkpoint,a.budget_ms,a.pair_offset,a.output,a.position_proof,a.screen_proof);print(json.dumps({k:v for k,v in r.items() if k not in ('results','settings','all_attempts','surplus_results')}),flush=True)
if __name__=='__main__':main()
