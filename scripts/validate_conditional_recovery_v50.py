"""Parallel exact same tracker checks, with explicit per-worker class binding."""
import argparse,collections,hashlib,json,os,subprocess,time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from cynthia.engine.conditional_recovery_v48 import ConditionalRecoveryTracker
from cynthia.data.collect import atomic
from scripts import validate_tracker as audit
from scripts.validate_borrowed_tracker_v32 import SOURCES
ROOT=Path(__file__).resolve().parents[1]

def worker(path):
 audit.Tracker=ConditionalRecoveryTracker
 assert audit.audit_file.__globals__['Tracker'] is ConditionalRecoveryTracker
 r=audit.audit_file(path);r['runtime_tracker']='cynthia.engine.conditional_recovery_v48.ConditionalRecoveryTracker';return r

def main():
 p=argparse.ArgumentParser();p.add_argument('--reconstructed',required=True);p.add_argument('--expected-battles',required=True,type=int);p.add_argument('--output',required=True);p.add_argument('--workers',type=int,default=4);a=p.parse_args();output=ROOT/a.output;output.parent.mkdir(parents=True,exist_ok=True);paths=sorted((ROOT/a.reconstructed).glob('*.json.gz'));assert len(paths)==a.expected_battles
 source_paths=list(dict.fromkeys(SOURCES+['cynthia/engine/conditional_recovery_v48.py','scripts/validate_conditional_recovery_v50.py']));hashes={s:hashlib.sha256((ROOT/s).read_bytes()).hexdigest() for s in source_paths};settings={**vars(a),'runtime_source_hashes':hashes};config=output.with_suffix('.settings.json')
 if config.exists() and json.loads(config.read_text())!=settings:raise RuntimeError('Validator/source/settings changed')
 atomic(config,settings);report=json.loads(output.read_text()) if output.exists() else {'battles':0,'decisions':0,'checks':0,'mismatches':0,'examples':[],'completed_files':[],'mismatch_fields':{},'documented_exceptions':{},'unknown_events':{}};done=set(report['completed_files']);fields=collections.Counter(report['mismatch_fields']);exceptions=collections.Counter(report['documented_exceptions']);unknown=collections.Counter(report['unknown_events']);start=time.monotonic()
 report.update(runtime_tracker='cynthia.engine.conditional_recovery_v48.ConditionalRecoveryTracker',runtime_source_hashes=hashes,source_hashes={s:hashes[s] for s in ('cynthia/battle/tracker.py','cynthia/battle/actions.py','data/dex_gen9.json')},audit_cohort_expected=a.expected_battles,reconstructed_directory=str((ROOT/a.reconstructed).resolve()),code_version=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),workers=a.workers)
 def save(finished=False):
  unchanged=all(hashlib.sha256((ROOT/s).read_bytes()).hexdigest()==h for s,h in hashes.items());report.update(finished=finished,passed=finished and report['battles']==a.expected_battles and report['mismatches']==0 and unchanged,source_unchanged=unchanged,mismatch_fields=dict(fields),documented_exceptions=dict(exceptions),unknown_events=dict(unknown),seconds_this_attempt=time.monotonic()-start);atomic(output,report)
 os.nice(15)
 with ProcessPoolExecutor(max_workers=a.workers) as pool:
  sentinel=list(pool.map(worker,[ROOT/'runs/reconstructed_refresh_20261207/gen9randombattle-2671746773.json.gz']))[0];assert sentinel['mismatches']==0 and sentinel['runtime_tracker']==report['runtime_tracker'];report['spawned_worker_exact_regression_verified']=True
  for r in pool.map(worker,[p for p in paths if p.name not in done],chunksize=5):
   assert r['runtime_tracker']==report['runtime_tracker']
   for k in ('decisions','checks','mismatches'):report[k]+=r[k]
   fields.update(r['mismatch_fields']);exceptions.update(r['documented_exceptions']);unknown.update(r['unknown_events']);report['examples'].extend(r['examples'][:max(0,250-len(report['examples']))]);report['completed_files'].append(r['file']);report['battles']+=1
   if report['battles']%25==0:save()
 save(True);print(json.dumps({k:v for k,v in report.items() if k not in ('runtime_source_hashes','source_hashes','completed_files','examples','documented_exceptions')}))

if __name__=='__main__':main()
