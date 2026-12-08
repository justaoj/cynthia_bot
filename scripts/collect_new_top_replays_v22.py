"""Fresh top-200 count pass and cross-corpus deduplicated public replay download."""
import collections,fcntl,hashlib,json,re,subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone,timedelta
from pathlib import Path
from cynthia.data.collect import Collector,atomic,ROOT


def main():
 out=ROOT/'runs/collection/top200_20261207';out.mkdir(parents=True,exist_ok=True);lock=(out/'collection.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 paths=['scripts/collect_new_top_replays_v22.py','cynthia/data/collect.py'];hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in paths};config={'source_hashes':hashes,'top_players':200,'request_start_interval_seconds':.3,'download_workers':4,'public_rated_only':True,'maximum_age_days':365,'no_per_player_cap':True,'original_data_read_only':True};settings=out/'settings.json'
 if settings.exists() and json.loads(settings.read_text())!=config:raise RuntimeError('Collection source/settings changed')
 atomic(settings,config);collector=Collector(out,.3);collector.count()
 cutoff=collector.state.setdefault('download_cutoff_utc',(datetime.now(timezone.utc)-timedelta(days=365)).timestamp());atomic(collector.checkpoint,collector.state)
 roots=[Path.home()/'Downloads/data/replays/raw']+sorted((ROOT/'runs/collection').glob('*/raw'));known={p.stem for root in roots for p in root.glob('*.json')};own={p.stem for p in (out/'raw').glob('*.json')};eligible={ident:entry for ident,entry in collector.state['replays'].items() if re.fullmatch(r'gen9randombattle-\d+',ident) and entry.get('rating') and entry.get('uploadtime',0)>=cutoff};todo=sorted(set(eligible)-known);counts=collections.Counter();errors=[]
 baseline={'eligible_unique':len(eligible),'already_downloaded_elsewhere':len((set(eligible)&known)-own),'already_in_this_refresh':len(set(eligible)&own),'pending_at_start':len(todo),'cutoff_utc':cutoff,'source_hashes':hashes,'code_version':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'count_pass_complete':True,'finished':False}
 atomic(out/'download.json',baseline)
 def fetch(ident):
  try:
   data=collector.get('https://replay.pokemonshowdown.com/'+ident+'.json')
   if data.get('private') or data.get('password'):return ident,'private',None
   if data.get('id')!=ident or not data.get('log'):return ident,'invalid',None
   data.pop('password',None);atomic(out/'raw'/(ident+'.json'),data);return ident,'downloaded',None
  except Exception as error:return ident,'failed',{'id':ident,'type':type(error).__name__}
 with ThreadPoolExecutor(max_workers=4) as pool:
  for n,(ident,status,error) in enumerate(pool.map(fetch,todo),1):
   counts[status]+=1
   if error:errors.append(error)
   if n%100==0 or error:atomic(out/'download.json',{**baseline,'processed_this_run':n,**dict(counts),'errors':errors});print(json.dumps({'processed':n,'pending_at_start':len(todo),**dict(counts)}),flush=True)
 unchanged=all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items());atomic(out/'download.json',{**baseline,'processed_this_run':len(todo),**dict(counts),'errors':errors,'finished':True,'source_unchanged':unchanged,'all_raw_files_this_refresh':len(list((out/'raw').glob('*.json'))),'no_training_started':True});print(json.dumps({'finished':True,**dict(counts),'source_unchanged':unchanged}),flush=True)

if __name__=='__main__':main()
