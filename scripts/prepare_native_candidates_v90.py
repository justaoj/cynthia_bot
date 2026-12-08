"""Build unchanged MIT candidates only after the frozen study queue ends.

No adoption, Rust changes, environment replacement or strength games. Every
candidate stays isolated under runs/engine/versions and must pass the existing
resource probes before any later correctness/strength study is considered.
"""
import argparse,hashlib,json,os,subprocess,time
from pathlib import Path
from cynthia.data.collect import atomic
ROOT=Path(__file__).resolve().parents[1]
PYTHON3=str(__import__('pathlib').Path(__file__).resolve().parents[1]/'.venv/bin/python3')
MANIFEST='runs/pipeline/native_candidates_precommit_v90.json'
STATUS='runs/pipeline/native_candidates_v90.json'

def read(path):
 try:return json.loads((ROOT/path).read_text())
 except FileNotFoundError:return {}
def digest(path):return hashlib.sha256((ROOT/path).read_bytes()).hexdigest()
def assert_frozen(pre):
 for path,sha in {**pre['source_hashes'],**pre['unchanged_original_binaries']}.items():
  if digest(path)!=sha:raise RuntimeError('Pinned file changed: '+path)
def require_quiet_queue():
 if read('runs/pipeline/parallel_queue_v69.json').get('finished') is not True:raise RuntimeError('Frozen strength queue is still active; no build allowed')

def validate_install(candidate):
 target=ROOT/candidate['target'];files=list(target.glob('poke_engine-*.dist-info/direct_url.json'))
 if len(files)!=1:raise RuntimeError('Missing unique fixed-source install provenance')
 direct=json.loads(files[0].read_text());assert direct['vcs_info']['commit_id']==candidate['commit'] and direct['url'].removesuffix('.git')==candidate['repository'].removesuffix('.git')
 binaries=list((target/'poke_engine').glob('*.so'));assert len(binaries)==1
 return {'direct_url_sha256':digest(files[0]),'binary':str(binaries[0].relative_to(ROOT)),'binary_sha256':digest(binaries[0])}

def install(candidate,pre,state,status):
 require_quiet_queue();assert_frozen(pre)
 target=ROOT/candidate['target']
 if target.exists():raise RuntimeError('Existing candidate directory requires checkpoint review; never overwrite: '+candidate['target'])
 command=[PYTHON3,'-m','pip','install','--no-deps','--target',candidate['target'],'--config-settings','build-args=--features poke-engine/gen9,poke-engine/terastallization --no-default-features',f"git+{candidate['repository']}@{candidate['commit']}#subdirectory=poke-engine-py"]
 state.update(stage='building_unchanged_candidate',command=command);atomic(status,state)
 env={**os.environ,'CARGO_BUILD_JOBS':'1'}
 (ROOT/candidate['build_log']).parent.mkdir(parents=True,exist_ok=True)
 with (ROOT/candidate['build_log']).open('a') as log:
  process=subprocess.Popen(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT);state['build_pid']=process.pid;atomic(status,state);code=process.wait()
 state['build_exit_code']=code;assert_frozen(pre)
 if code:raise RuntimeError('Unchanged candidate pip build failed; preserve log and partial target')
 identity=validate_install(candidate);license_text=candidate['license_text'];assert hashlib.sha256(license_text.encode()).hexdigest()==candidate['license_sha256'];(target/'LICENSE.upstream').write_text(license_text)
 credit=f"\n- Unpromoted candidate build: {candidate['repository']} at {candidate['commit']} (MIT; isolated {candidate['target']}; no Rust authored, edited or merged).\n"
 with (ROOT/'CREDITS.md').open('a') as stream:stream.write(credit)
 state.update(stage='installed_unpromoted',installed=True,identity=identity);atomic(status,state)
 return identity

def probes(candidate,pre,state,status):
 require_quiet_queue();assert_frozen(pre);identity=validate_install(candidate)
 assert identity==state['identity'];folder=ROOT/candidate['output_dir'];folder.mkdir(parents=True,exist_ok=True)
 env={**os.environ,'PYTHONPATH':str(ROOT/candidate['target'])+os.pathsep+str(ROOT),'RAYON_NUM_THREADS':'1','OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1','NUMEXPR_NUM_THREADS':'1','VECLIB_MAXIMUM_THREADS':'1'}
 reports=[]
 for name,script in [('resources','scripts/probe_native_resources.py'),('hazards','scripts/probe_native_hazards.py')]:
  output=folder/(name+'.json')
  if not output.exists():
   state.update(stage='probing_'+name);atomic(status,state)
   with (folder/(name+'.log')).open('a') as log:code=subprocess.run([PYTHON3,'-u',script,'--output',str(output.relative_to(ROOT))],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
   state.setdefault('probe_exit_codes',{})[name]=code;atomic(status,state)
  r=read(output)
  if r:
   assert Path(r['binary']).resolve().is_relative_to((ROOT/candidate['target']).resolve()) and r['binary_sha256']==identity['binary_sha256']
  reports.append({'name':name,'path':str(output.relative_to(ROOT)),'sha256':digest(output) if output.exists() else None,'all_pass':r.get('all_pass') is True,'fixtures':r.get('fixtures',[]),'probe_exit_code':state.get('probe_exit_codes',{}).get(name)})
  assert_frozen(pre)
 state.update(stage='resources_passed_further_correctness_required' if all(r['all_pass'] for r in reports) else 'resource_or_api_gate_failed_review_required',finished=True,reports=reports,resource_gate_pass=all(r['all_pass'] for r in reports),no_strength_games_started=True,no_adoption=True,native99_gate='FAILED');atomic(status,state)

def build_all(pre):
 # Redundant guard inside the mutation operation, not just in main's wait loop.
 require_quiet_queue();assert_frozen(pre);summary=read(STATUS) or {'finished':False,'candidates':{},'no_adoption':True,'native99_gate':'FAILED'}
 summary['stage']='checking_unchanged_candidates';atomic(ROOT/STATUS,summary)
 for candidate in pre['candidates']:
  key=candidate['name'];status=ROOT/candidate['status'];state=read(status) or {'name':key,'finished':False,'no_adoption':True,'native99_gate':'FAILED'}
  if state.get('finished'):
   if state.get('installed'):assert validate_install(candidate)==state['identity']
   summary['candidates'][key]=state;continue
  try:
   if not state.get('installed'):install(candidate,pre,state,status)
   probes(candidate,pre,state,status)
  except Exception as error:
   state.update(stage='failed_preserved_review_required',finished=True,error_type=type(error).__name__,error=str(error),no_adoption=True,native99_gate='FAILED');atomic(status,state)
  assert_frozen(pre);summary['candidates'][key]=state;atomic(ROOT/STATUS,summary)
 summary.update(stage='finished_candidate_resource_review_required',finished=True,original_binaries_unchanged=True,no_strength_games_started=True,no_adoption=True,native99_gate='FAILED');atomic(ROOT/STATUS,summary)

def main():
 import fcntl
 p=argparse.ArgumentParser();p.add_argument('--manifest-sha',required=True);a=p.parse_args();assert digest(MANIFEST)==a.manifest_sha;pre=read(MANIFEST);assert_frozen(pre)
 lock=(ROOT/STATUS).with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 if not read(STATUS):atomic(ROOT/STATUS,{'stage':'waiting_for_frozen_queue_to_finish','finished':False,'no_adoption':True,'native99_gate':'FAILED'})
 while not read('runs/pipeline/parallel_queue_v69.json').get('finished'):assert_frozen(pre);time.sleep(5)
 build_all(pre)
if __name__=='__main__':main()
