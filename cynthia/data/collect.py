"""Polite, resumable public-only top-200 replay collection (stdlib HTTP)."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import threading
import re
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import time
import urllib.parse
import urllib.request

ROOT=Path(__file__).resolve().parents[2]
UA='cynthia-bot/0.1 (original Gen9 Random Battle research; resumable; minimum 250ms between requests)'


def atomic(path,data):
    path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(data,separators=(',',':'))+'\n');tmp.replace(path)


class Collector:
    def __init__(self,output,interval=.3):
        if interval<.25:raise ValueError('Minimum collection interval is 250ms')
        self.output=Path(output);self.interval=interval;self.last=0;self.rate_lock=threading.Lock()
        self.checkpoint=self.output/'count.json'
        self.state=json.loads(self.checkpoint.read_text()) if self.checkpoint.exists() else {'players':{},'replays':{},'errors':[]}

    def get(self,url):
        for attempt in range(3):
            with self.rate_lock:
                time.sleep(max(0,self.interval-(time.monotonic()-self.last)))
                self.last=time.monotonic()
                self.output.mkdir(parents=True,exist_ok=True)
                with (self.output/'requests.jsonl').open('a') as log:
                    log.write(json.dumps({'utc':datetime.now(timezone.utc).isoformat(),'monotonic':self.last,'url':url})+'\n')
            try:
                request=urllib.request.Request(url,headers={'User-Agent':UA})
                with urllib.request.urlopen(request,timeout=30) as response:data=json.load(response)
                return data
            except Exception as error:
                if attempt==2:raise
                time.sleep(min(2**attempt,4))

    def count(self):
        snapshot=self.output/'ladder.json'
        if snapshot.exists():ladder=json.loads(snapshot.read_text())
        else:
            ladder=self.get('https://pokemonshowdown.com/ladder/gen9randombattle.json');atomic(snapshot,ladder)
        for row in ladder['toplist'][:200]:
            user=row['userid'];entry=self.state['players'].setdefault(user,{'page':1,'ids':[],'complete':False})
            if entry['complete']:continue
            while True:
                url='https://replay.pokemonshowdown.com/search.json?'+urllib.parse.urlencode({'user':user,'format':'gen9randombattle','page':entry['page']})
                try:records=self.get(url)
                except Exception as error:
                    self.state['errors'].append({'stage':'count','user':user,'page':entry['page'],'type':type(error).__name__})
                    atomic(self.checkpoint,self.state);raise
                if not isinstance(records,list):raise RuntimeError('Unexpected replay search response')
                accepted=records[:50]
                new_ids=[]
                for rec in accepted:
                    if rec['id'] not in entry['ids']:new_ids.append(rec['id']);entry['ids'].append(rec['id'])
                    # Never save replay access passwords; private/passworded records are excluded.
                    if rec.get('private') or rec.get('password'):continue
                    self.state['replays'][rec['id']]={k:rec.get(k) for k in ('id','uploadtime','format','players','rating')}
                entry['page']+=1
                entry['complete']=len(records)<=50
                if not new_ids and records:
                    entry['error']='Pagination repeated without progress';atomic(self.checkpoint,self.state)
                    raise RuntimeError('Replay search repeated a page; checkpoint retained')
                atomic(self.checkpoint,self.state)
                if entry['complete']:break
            print(json.dumps({'user':user,'count':len(entry['ids']),'complete_players':sum(x['complete'] for x in self.state['players'].values())}),flush=True)
        self.state['count_pass_complete']=True;atomic(self.checkpoint,self.state)

    def download(self,workers=4):
        if not self.state.get('count_pass_complete'):raise RuntimeError('Complete the count pass before downloading')
        cutoff=self.state.setdefault('download_cutoff_utc',(datetime.now(timezone.utc)-timedelta(days=365)).timestamp())
        source=Path.home()/'Downloads/data/replays/raw'
        candidates=[];eligible=original=0
        for ident,entry in self.state['replays'].items():
            if not re.fullmatch(r'gen9randombattle-\d+',ident):continue
            if not entry.get('rating') or entry.get('uploadtime',0)<cutoff:continue
            eligible+=1
            if (source/(ident+'.json')).exists():original+=1;continue
            if not (self.output/'raw'/(ident+'.json')).exists():candidates.append(ident)
        atomic(self.checkpoint,self.state)
        def fetch(ident):
            try:
                data=self.get('https://replay.pokemonshowdown.com/'+ident+'.json')
                if data.get('private') or data.get('password'):return ident,'private',None
                data.pop('password',None)
                atomic(self.output/'raw'/(ident+'.json'),data)
                return ident,'downloaded',None
            except Exception as error:return ident,'failed',{'stage':'download','id':ident,'type':type(error).__name__}
        counts={'downloaded':0,'private':0,'failed':0}
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for n,(ident,status,error) in enumerate(pool.map(fetch,candidates),1):
                counts[status]+=1
                if error:self.state['errors'].append(error)
                if n%250==0 or error:
                    atomic(self.checkpoint,self.state)
                    atomic(self.output/'download.json',{'eligible':eligible,'original':original,'pending_at_start':len(candidates),'processed_this_run':n,**counts,'finished':False,'workers':workers,'global_request_start_interval':self.interval})
                    if n%250==0:print(json.dumps({'download_processed':n,'pending_at_start':len(candidates),**counts}),flush=True)
        atomic(self.checkpoint,self.state)
        atomic(self.output/'download.json',{'eligible':eligible,'original':original,'pending_at_start':len(candidates),'processed_this_run':len(candidates),**counts,'finished':True,'workers':workers,'global_request_start_interval':self.interval,'cutoff_utc':cutoff})


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',default=str(ROOT/'runs/collection/top200'));p.add_argument('--stage',choices=['count','download','all'],default='all')
    a=p.parse_args();c=Collector(a.output)
    if a.stage in ('count','all'):c.count()
    if a.stage in ('download','all'):c.download()


if __name__=='__main__':main()
