"""Resume exact-commit reconstruction of the newly authorized replay refresh."""
import fcntl,hashlib,json,os,re,subprocess
from pathlib import Path
import reconstruct_new as job
from cynthia.data.collect import atomic
ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'runs/collection/top200_20261207';OUT=ROOT/'runs/reconstructed_refresh_20261207';STATE=ROOT/'runs/reconstruction/refresh_20261207'


def main():
 STATE.mkdir(parents=True,exist_ok=True);lock=(STATE/'reconstruction.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 paths=['scripts/reconstruct_refresh_v28.py','scripts/reconstruct_new.py','scripts/reconstruct.cjs','scripts/cache_simulator.py'];settings={'source':str(SOURCE),'output':str(OUT),'state':str(STATE),'source_hashes':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in paths},'workers':1,'priority_nice_increment':15,'dependencies':'Only previously licensed installed Node dependencies; automatic installation remains blocked','training_started':False};config=STATE/'settings.json'
 if config.exists() and json.loads(config.read_text())!=settings:raise RuntimeError('Reconstruction source/settings changed')
 atomic(config,settings);original=job.cache
 def licensed_cache(commit):
  assert re.fullmatch(r'[0-9a-f]{40}',commit)
  destination=ROOT/'runs/simulators'/commit;license=destination/'LICENSE'
  if license.exists():raw=license.read_bytes()
  else:
   with (STATE/'source_fetch.log').open('a') as log:subprocess.run(['git','fetch','--depth','1','origin',commit],cwd=ROOT/'vendor/pokemon-showdown',stdout=log,stderr=log,check=True)
   raw=subprocess.check_output(['git','show',commit+':LICENSE'],cwd=ROOT/'vendor/pokemon-showdown')
  if b'Permission is hereby granted, free of charge' not in raw or b'THE SOFTWARE IS PROVIDED "AS IS"' not in raw:raise RuntimeError('Exact simulator commit lacks expected MIT grant')
  with (STATE/'licenses.jsonl').open('a') as log:log.write(json.dumps({'commit':commit,'license':'MIT','license_sha256':hashlib.sha256(raw).hexdigest()})+'\n')
  built=original(commit)
  if (built/'LICENSE').read_bytes()!=raw:raise RuntimeError('Built simulator license differs from verified source')
  return built
 job.SOURCE=SOURCE;job.OUT=OUT;job.STATE=STATE;job.cache=licensed_cache
 os.nice(15);os.environ['GOMAXPROCS']='1';os.environ['UV_THREADPOOL_SIZE']='1';job.main()

if __name__=='__main__':main()
