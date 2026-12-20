"""Recover search errors and add telemetry without modifying cynthia/ files."""
import argparse,asyncio,html,json,multiprocessing,os,re,time
from concurrent.futures import ProcessPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from cynthia.client import ladder_main,worker
from cynthia.client.ladder_executor import LadderExecutor
from scripts.ladder_trace_worker import append

class PlainText(HTMLParser):
 def __init__(self):super().__init__(convert_charrefs=True);self.parts=[];self.suppressed=0
 def handle_starttag(self,tag,attrs):
  if tag in {'script','style'}:self.suppressed+=1
 def handle_endtag(self,tag):
  if tag in {'script','style'}:self.suppressed=max(0,self.suppressed-1)
 def handle_data(self,data):
  if not self.suppressed:self.parts.append(data)

def sanitized(text):
 parser=PlainText();parser.feed(html.unescape(text));plain=' '.join(parser.parts)
 for key,value in os.environ.items():
  if value and any(word in key.upper() for word in ('PASSWORD','TOKEN','ASSERTION','CHALLSTR')):plain=plain.replace(value,'[redacted]')
 plain=re.sub(r'(?i)\b(assertion|challstr|password|passwd|token|csrf|sessionid)\b\s*[:=]\s*(?:"[^"\n]*"|\x27[^\x27\n]*\x27|[^\s&;]+)',r'\1=[redacted]',plain)
 plain=re.sub(r'\b[A-Za-z0-9_+/=-]{32,}\b','[redacted]',plain)
 return ' '.join(''.join(c if c.isprintable() else ' ' for c in plain).split())[:2000]

def login_failure(text):
 plain=html.unescape(text).lower()
 return bool(re.search(r'(?:log[ -]?in|authenticat|password|assertion|challstr|not registered|invalid token|expired token|nametaken)',plain))

class TraceExecutor(LadderExecutor):
 def __init__(self,*args,**kwargs):
  from scripts.ladder_trace_worker import initialize
  kwargs['initializer']=initialize;super().__init__(*args,**kwargs);self.outcomes={}
 def submit(self,fn,/,*args,**kwargs):
  if fn.__module__=='cynthia.client.worker' and fn.__name__=='choose_result':
   from scripts.ladder_trace_worker import choose_result
   snapshot,request=args;snapshot={**snapshot,'policy_deadline_monotonic':self.decision_deadline_monotonic};key=(snapshot.get('policy_episode'),request.get('rqid'))
   future=ProcessPoolExecutor.submit(self,choose_result,snapshot,request,**kwargs)
   def completed(f):
    if not f.cancelled() and f.exception() is None:self.outcomes[key]=f.result()['diagnostics']
   future.add_done_callback(completed);return future
  return super().submit(fn,*args,**kwargs)

class StableClient(ladder_main.Client):
 def __init__(self,**kwargs):
  super().__init__(**kwargs);self.retry_task=None;self.telemetry=self.results.parent/'telemetry';self.prefix=self.results.stem
 def event(self,row):append(self.telemetry/(self.prefix+'.server_events.jsonl'),{'at':time.time(),**row})
 async def retry_search(self):
  await asyncio.sleep(30)
  active=any(s.get('side') and not s.get('done') for s in self.rooms.values())
  if self.completed<self.games and self.ready.is_set() and not active:
   self.event({'event':'retrying_search','wait_seconds':30});await self.send('|/search gen9randombattle')
 async def queue(self):
  if self.retry_task is not None and not self.retry_task.done():return
  await super().queue()
 async def handle(self,payload):
  lines=payload.split('\n');room=lines[0][1:] if lines and lines[0].startswith('>') else ''
  if not room.startswith('battle-'):
   kept=[]
   for line in lines:
    if line.startswith(('|popup|','|error|')):
     text=line.split('|',2)[2]
     if login_failure(text):raise RuntimeError('Showdown login/authentication failure; retry disabled')
     self.event({'event':'outside_battle_search_rejection','server_text':sanitized(text),'retry_after_seconds':30})
     if self.retry_task is None or self.retry_task.done():self.retry_task=asyncio.create_task(self.retry_search())
    else:kept.append(line)
   payload='\n'.join(kept)
  await super().handle(payload)
 async def send(self,text):
  if '|/choose ' in text:
   room,raw=text.split('|/choose ',1);action=raw.split('|',1)[0];s=self.rooms[room];rqid=s.get('request',{}).get('rqid');diag=getattr(self.pool,'outcomes',{}).pop((room,rqid),None)
   details={k:diag.get(k) for k in ('top_actions','predicted_opponent_action_distribution','opponent_distribution_kind','explicit_learned_opponent_model','mean_value_kind','no_search_reason')} if diag else {'top_actions':[],'predicted_opponent_action_distribution':{},'no_search_reason':'Worker result not available before client deadline'}
   append(self.telemetry/(self.prefix+'.decision_details.jsonl'),{'at':time.time(),'room':room,'turn':s.get('turn'),'rqid':rqid,'chosen_action':action,'worker_result_available':diag is not None,**details})
  await super().send(text)
 async def run(self):
  try:return await super().run()
  finally:
   if self.retry_task and not self.retry_task.done():self.retry_task.cancel()

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--uri',required=True);p.add_argument('--mode',default='ladder');p.add_argument('--games',type=int,required=True);p.add_argument('--time-control',default='ladder');p.add_argument('--results',required=True);p.add_argument('--seed',type=int,default=0)
 a=p.parse_args();assert a.mode=='ladder' and a.time_control=='ladder'
 ladder_main.LadderExecutor=TraceExecutor
 asyncio.run(StableClient(uri=a.uri,username=os.environ['CYNTHIA_PS_USERNAME'],mode=a.mode,games=a.games,results=a.results,seed=a.seed).run())
if __name__=='__main__':main()
