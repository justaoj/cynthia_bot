"""Ladder-specific timing; corrected floor policy and comparison client unchanged."""
import argparse,asyncio,html,json,multiprocessing,os,re,time
from cynthia.client.ladder_executor import LadderExecutor
from cynthia.client.search_recovery import SearchRecoveryMixin
from websockets.asyncio.client import connect
from cynthia.client.snow_main_v134 import Client as CorrectedClient,ROOT
from cynthia.client.ladder_initializer import initialize,identity
from cynthia.engine.ladder_clock import TimerBank,ladder_cap
from cynthia.client.replay_log import ReplayLogs

def prioritize_private_clock(payload):
    lines=payload.split('\n');requests=[i for i,l in enumerate(lines) if l.startswith('|request|')]
    clocks=[l for l in lines if l.startswith('|inactive|Time left: ')]
    if not requests or not clocks:return payload
    first=requests[0]
    if all(lines.index(l)<first for l in clocks):return payload
    body=[l for l in lines if not l.startswith('|inactive|Time left: ')]
    at=next(i for i,l in enumerate(body) if l.startswith('|request|'))
    return '\n'.join(body[:at]+clocks+body[at:])

class Client(SearchRecoveryMixin,CorrectedClient):
    def __init__(self,**kwargs):
        if kwargs.get('processes',1)!=1:raise ValueError('Ladder manager requires one decision worker')
        kwargs.update(policy='supported',processes=1,search_ms=8000,worlds=4,adaptive=False,choice='argmax')
        
        if kwargs.get('decision_budget_ms') is None:kwargs['decision_budget_ms']=8000
        kwargs['native_target']=kwargs.get('native_target') or 'runs/engine/versions/struggle_pr29'
        super().__init__(**kwargs);self.banks={};self.search_config['time_control']='ladder8s8percent'
        self.pending_ratings={};self.deferred_leaves=set();self.ratings_seen=set();self.replay_logs=ReplayLogs(ROOT/'runs/replays')
        if not self.local:
            from cynthia.eval.gate import approved
            if not approved():raise RuntimeError('Public ladder requires the verified50-game real timer gate')
    def rating_event(self,row):
        path=self.results.with_suffix('.ratings.jsonl');path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('a') as stream:stream.write(json.dumps({'at':time.time(),**row})+'\n')
    def save(self,room,result):
        self.rooms[room]['search_retries']=getattr(self,'pending_search_retries',0)
        super().save(room,result)
        self.replay_logs.finish(room,result)
        self.pending_search_retries=0
        if not self.local and not self.rooms[room].get('rating_after'):self.pending_ratings[room]=time.monotonic()
    async def send(self,text):
        if '|/choose ' in text:
            from cynthia.client.decision_trace import append
            room,raw=text.split('|/choose ',1);s=self.rooms[room]
            # Send immediately. Evidence serialization follows the actual socket send.
            await super().send(text)
            elapsed=append(self.results.with_suffix('.decisions.jsonl'),room,s.get('turn'),s.get('request',{}).get('rqid'),raw.split('|',1)[0],s.pop('decision_diagnostics',{}))
            s['trace_seconds_max']=max(s.get('trace_seconds_max',0),elapsed/1000)
            return
        if not self.local and text.endswith('|/leave') and text.split('|',1)[0] in self.pending_ratings:
            self.deferred_leaves.add(text.split('|',1)[0]);return
        await super().send(text)
    async def finish_ratings(self,force=False):
        for room,started in list(self.pending_ratings.items()):
            if self.rooms[room].get('rating_after') or force or time.monotonic()-started>20:
                if not self.rooms[room].get('rating_after'):self.rating_event({'room':room,'status':'rating notification missing','source':'server protocol'})
                self.pending_ratings.pop(room)
                if room in self.deferred_leaves:self.deferred_leaves.remove(room);await super().send(room+'|/leave')
    async def handle(self,payload):
        handle_started=time.monotonic()
        self.replay_logs.feed(payload)
        payload=prioritize_private_clock(payload);lines=payload.split('\n');room=lines[0][1:] if lines and lines[0].startswith('>') else None
        ledger=self.banks.setdefault(room,TimerBank()) if room else None
        if not self.local and room:
            # Observe only our public numeric rating update; never log raw HTML.
            pattern=re.compile(re.escape(self.username)+r"'s rating: ([0-9]+) .*?<strong>([0-9]+)</strong>")
            for line in lines:
                if line.startswith('|raw|') and (m:=pattern.search(html.unescape(line))):
                    before,after=map(int,m.groups());self.rooms.setdefault(room,{})['rating_after']=after
                    self.rooms[room]['rating_before']=before
                    if room not in self.ratings_seen:
                        self.ratings_seen.add(room);self.rating_event({'room':room,'status':'recorded','rating_before':before,'rating_after':after,'source':'server protocol'})
        if ledger:
            ledger.observe(payload);self.decision_budget_ms=max(25,ladder_cap(ledger.remaining()))
        if getattr(self,'pool',None) is not None:self.pool.decision_deadline_monotonic=handle_started+self.decision_budget_ms/1000
        before=len(self.rooms.get(room,{}).get('decision_seconds',[])) if room else 0
        await super().handle(payload)
        if ledger:
            times=self.rooms.get(room,{}).get('decision_seconds',[])
            if len(times)>before:ledger.spent(times[-1])
        if not self.local:await self.finish_ratings()
    async def run(self):
        from cynthia.client.worker import ready
        trace=self.results.with_suffix('.decisions.jsonl');trace.parent.mkdir(parents=True,exist_ok=True)
        self.pool=LadderExecutor(max_workers=1,mp_context=multiprocessing.get_context('spawn'),initializer=initialize,initargs=(self.seed,self.search_config,self.native_target,str(trace)))
        try:
            await asyncio.get_running_loop().run_in_executor(self.pool,ready);self.native_identity=await asyncio.get_running_loop().run_in_executor(self.pool,identity)
            async with connect(self.uri,max_size=8*1024*1024,open_timeout=20,ping_interval=20,proxy=None) as ws:
                self.ws=ws
                async for message in ws:
                    await self.handle(message)
                    if self.completed>=self.games:
                        deadline=time.monotonic()+20
                        while self.pending_ratings and time.monotonic()<deadline:
                            try:message=await asyncio.wait_for(ws.recv(),deadline-time.monotonic())
                            except asyncio.TimeoutError:break
                            await self.handle(message)
                        await self.finish_ratings(force=True);return self.rows
            raise RuntimeError('Connection closed before requested games completed')
        finally:
            await self.stop_search_retry()
            self.pool.shutdown(wait=True,cancel_futures=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--uri',default='ws://127.0.0.1:8000/showdown/websocket');p.add_argument('--username',default=os.environ.get('CYNTHIA_PS_USERNAME','cynthia_time'));p.add_argument('--mode',choices=['accept','challenge','ladder'],default='ladder');p.add_argument('--opponent');p.add_argument('--games',type=int,default=100);p.add_argument('--seed',type=int,default=0);p.add_argument('--results');p.add_argument('--native-target');p.add_argument('--challenge-cooldown',type=float,default=0)
    a=p.parse_args()
    if a.games<1:p.error('Positive game count required')
    if a.mode=='challenge' and not a.opponent:p.error('--opponent required')
    asyncio.run(Client(**vars(a)).run())
if __name__=='__main__':main()
