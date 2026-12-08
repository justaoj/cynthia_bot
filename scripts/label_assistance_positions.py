"""Checkpoint labels and baseline from the exact same fixed public positions."""
import argparse,fcntl,gzip,json,os,subprocess,time
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.assistance_protocol import ROOT,core_limit,digest,NATIVE_SHA
from cynthia.eval.position_corpus import build,load_position
from cynthia.engine.snow_state_v130 import SnowAbilityDamageFloor

POLICY=None

def initialize():
 global POLICY
 import poke_engine
 assert digest(next(Path(poke_engine.__file__).parent.glob('*.so')))==NATIVE_SHA
 POLICY=SnowAbilityDamageFloor(budget_ms=10000,worlds=4,seed=0,adaptive=False,choice='argmax')

def label(row):
 from cynthia.engine.time_manager import TimeManager
 started=time.time(); tracker,request=load_position(POLICY,row)
 POLICY.rng.seed(row['search_seed']); POLICY.time=TimeManager(10000,False)
 chosen=POLICY.choose(tracker,request); teacher=dict(POLICY.last_diagnostics)
 tracker,request=load_position(POLICY,row); POLICY.rng.seed(row['search_seed']); POLICY.time=TimeManager(500,False)
 baseline=POLICY.choose(tracker,request); diagnostic=dict(POLICY.last_diagnostics)
 keys=('native_ms_requested','native_visits','worlds_completed','fallback_reason','world_errors','configured_aggregate_budget_ms')
 return dict(index=row['index'],id=row['id'],source=row['source'],label=chosen.command,
             baseline=baseline.command,agreement=chosen.command==baseline.command,
             teacher={k:teacher[k] for k in keys if k in teacher},baseline_diagnostics={k:diagnostic[k] for k in keys if k in diagnostic},seconds=time.time()-started)

def main():
 p=argparse.ArgumentParser();p.add_argument('--directory',default='runs/positions/native_assistance');a=p.parse_args();out=ROOT/a.directory;out.mkdir(parents=True,exist_ok=True)
 lock=(out/'label.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 cores,limit=core_limit(); started=time.time(); corpus=build(out)
 journal=out/'labels.jsonl'; rows=[json.loads(x) for x in journal.read_text().splitlines()] if journal.exists() else [];done={r['index'] for r in rows}
 with gzip.open(out/'positions.jsonl.gz','rt') as stream:positions=[json.loads(x) for x in stream]
 sources={str(p.relative_to(ROOT)):digest(p) for root in [ROOT/'cynthia/engine',ROOT/'cynthia/battle',ROOT/'cynthia/beliefs'] for p in root.glob('*.py')}
 for s in ['scripts/label_assistance_positions.py','cynthia/eval/position_corpus.py','cynthia/eval/assistance_protocol.py']:sources[s]=digest(ROOT/s)
 config=dict(positions_sha256=corpus['positions_sha256'],teacher_ms=10000,baseline_ms=500,worlds=4,workers=limit,performance_cores=cores,native_sha256=NATIVE_SHA,source_hashes=sources,code_version=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip())
 settings=out/'label_settings.json'
 if settings.exists():
  old=json.loads(settings.read_text());config['code_version']=old['code_version'];assert old==config,'Frozen label inputs changed'
 else:atomic(settings,config)
 with ProcessPoolExecutor(max_workers=limit,initializer=initialize) as pool,journal.open('a') as log:
  for future in as_completed([pool.submit(label,row) for row in positions if row['index'] not in done]):
   r=future.result(); log.write(json.dumps(r)+'\n');log.flush();rows.append(r)
   atomic(out/'progress.json',dict(stage='teacher_labels',completed=len(rows),total=2000,elapsed_seconds=time.time()-started,workers=limit,finished=False))
 assert len(rows)==2000 and len({r['index'] for r in rows})==2000
 assert all(digest(ROOT/p)==sha for p,sha in sources.items())
 report=dict(finished=True,positions=2000,baseline_agreement=sum(r['agreement'] for r in rows)/2000,agreement_count=sum(r['agreement'] for r in rows),settings=config,seconds=time.time()-started,labels_sha256=digest(journal))
 atomic(out/'labels.json',report);atomic(out/'progress.json',dict(stage='teacher_labels',completed=2000,total=2000,finished=True));print(json.dumps(report),flush=True)
if __name__=='__main__':main()
