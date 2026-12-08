"""Compile exact unchanged MIT sources with pip; never alter active engines."""
import hashlib,json,os,subprocess,sys,urllib.request,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
VARIANTS=[('lompta_overlay_7d50','7d50fa5d99cc88d45207c4e1910523e81153b4d0'),('lompta_perf_2034','2034da4e5e37a3337732f98fee690c411ae826eb')]
ACTIVE=ROOT/'.venv/lib/python3.12/site-packages/poke_engine/poke_engine.cpython-312-darwin.so'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path,value):path.write_text(json.dumps(value,indent=2)+'\n')
def download(url,path):
 request=urllib.request.Request(url,headers={'User-Agent':'cynthia-bot/0.1 original Gen9 licensed-engine diagnostics'})
 with urllib.request.urlopen(request,timeout=120) as response:path.write_bytes(response.read())
def main():
 active=sha(ACTIVE);assert active=='d11aee770c283fee1eec65fb6db928f8cabd90cc15cb195466d8e12bcc98d9ef'
 status=ROOT/'runs/pipeline/native_candidates_v19.json';state={'stage':'building_isolated_unchanged_mit_sources','finished':False,'active_binary_before':active,'original_rust_authored':False,'candidates':[]};save(status,state)
 sources=ROOT/'runs/engine/sources';sources.mkdir(parents=True,exist_ok=True)
 for name,commit in VARIANTS:
  target=ROOT/'runs/engine/versions'/name;target.mkdir(parents=True,exist_ok=True);manifest=target/'source_provenance.json'
  if manifest.exists():
   previous=json.loads(manifest.read_text())
   if previous.get('build_complete'):
    assert sha(next((target/'poke_engine').glob('*.so')))==previous['binary_sha256'];state['candidates'].append(previous);save(status,state);continue
  archive=sources/(name+'_'+commit+'.zip');license_path=target/'LICENSE.upstream';license_url=f'https://raw.githubusercontent.com/Lompta/poke-engine/{commit}/LICENSE';archive_url=f'https://codeload.github.com/Lompta/poke-engine/zip/{commit}'
  if not license_path.exists():download(license_url,license_path)
  text=license_path.read_text();assert text.startswith('MIT License\n') and 'Permission is hereby granted, free of charge' in text
  if not archive.exists():download(archive_url,archive)
  with zipfile.ZipFile(archive) as z:
   matches=[n for n in z.namelist() if len(n.strip('/').split('/'))==2 and n.endswith('/LICENSE')];assert len(matches)==1
   assert z.read(matches[0])==license_path.read_bytes()
  command=[sys.executable,'-m','pip','install','--no-deps','--target',str(target),'--config-settings','build-args=--features poke-engine/terastallization --no-default-features',archive.as_uri()+'#subdirectory=poke-engine-py']
  record={'repository':'Lompta/poke-engine','commit':commit,'name':name,'archive_url':archive_url,'archive_sha256':sha(archive),'license':'MIT','license_url':license_url,'license_sha256':sha(license_path),'unchanged_third_party_code':True,'original_rust_authored':False,'native_sources_merged_or_edited':False,'pip_command':command,'cargo_build_jobs':1,'active_binary_before':active,'build_complete':False};save(manifest,record)
  if list((target/'poke_engine').glob('*.so')):raise RuntimeError('Unverified partial native target; review before reuse')
  with (ROOT/'runs/engine'/f'{name}_install.log').open('a') as log:
   result=subprocess.run(command,cwd=ROOT,env={**os.environ,'CARGO_BUILD_JOBS':'1'},stdout=log,stderr=subprocess.STDOUT)
  record.update(pip_exit_code=result.returncode,active_environment_unchanged=sha(ACTIVE)==active);assert record['active_environment_unchanged']
  if result.returncode==0:
   binary=next((target/'poke_engine').glob('*.so'));record.update(build_complete=True,binary_sha256=sha(binary),python_api_sha256=sha(target/'poke_engine/__init__.py'))
  save(manifest,record);state['candidates'].append(record);save(status,state);print(json.dumps({'candidate':name,'build_complete':record['build_complete'],'active_environment_unchanged':record['active_environment_unchanged']}),flush=True)
 state.update(stage='built_candidates_review_required',finished=True,active_environment_unchanged=sha(ACTIVE)==active);save(status,state)
if __name__=='__main__':main()
