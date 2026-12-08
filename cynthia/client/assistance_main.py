"""Actual assistant websocket client, retaining the validated tracker/client flow.

The parent's 'supported' name selects its corrected tracker and fallback path.
Every result additionally records the actual assistant, factory and checkpoint
in native_identity and search_config, verified before an external gate can pass.
"""
import argparse
import asyncio
import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor
from websockets.asyncio.client import connect
from .snow_main_v134 import Client as CorrectedClient,ROOT
from .assistance_initializer import initialize_assistance,identity

class Client(CorrectedClient):
    def __init__(self,assistant,**kwargs):
        from cynthia.eval.assistance_protocol import CANDIDATES,CHECKPOINT,NATIVE
        if assistant not in CANDIDATES and assistant not in {'fullresponse:0','fullresponse:0.25','fullresponse:0.5','expert-network','expert-blend:0.1','expert-blend:0.2','expert-blend:0.3'}:raise ValueError('Unknown assistant')
        if kwargs.get('processes',1)!=1:raise ValueError('Exactly one decision worker required')
        if kwargs.get('worlds',4)!=4 or kwargs.get('adaptive',False) or kwargs.get('choice','argmax')!='argmax':raise ValueError('Assistant confirmation uses fixedK4/argmax')
        kwargs.update(policy='supported',processes=1,worlds=4,adaptive=False,choice='argmax',checkpoint=kwargs.get('checkpoint') or CHECKPOINT,native_target=kwargs.get('native_target') or NATIVE)
        kwargs.setdefault('search_ms',500);kwargs.setdefault('decision_budget_ms',1000)
        super().__init__(**kwargs)
        self.assistant=assistant;self.search_config['assistant']=assistant
    async def run(self):
        from cynthia.client.worker import ready
        self.pool=ProcessPoolExecutor(max_workers=1,mp_context=multiprocessing.get_context('spawn'),initializer=initialize_assistance,initargs=(self.assistant,self.seed,self.checkpoint,self.search_config,self.native_target))
        try:
            await asyncio.get_running_loop().run_in_executor(self.pool,ready)
            self.native_identity=await asyncio.get_running_loop().run_in_executor(self.pool,identity)
            assert self.native_identity['assistant']==self.assistant
            self.policy.checkpoint_sha256=self.native_identity['checkpoint_sha256']
            async with connect(self.uri,max_size=8*1024*1024,open_timeout=20,ping_interval=20,proxy=None) as ws:
                self.ws=ws
                async for message in ws:
                    await self.handle(message)
                    if self.completed>=self.games:return self.rows
            raise RuntimeError('Connection closed before requested games completed')
        finally:self.pool.shutdown(wait=True,cancel_futures=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--assistant',required=True)
    p.add_argument('--uri',default='ws://127.0.0.1:8000/showdown/websocket');p.add_argument('--username',default=os.environ.get('CYNTHIA_PS_USERNAME','cynthia_local'));p.add_argument('--mode',choices=['accept','challenge','ladder'],default='accept');p.add_argument('--opponent');p.add_argument('--games',type=int,default=1);p.add_argument('--seed',type=int,default=0);p.add_argument('--results');p.add_argument('--policy',choices=['supported'],default='supported');p.add_argument('--checkpoint');p.add_argument('--native-target');p.add_argument('--search-ms',type=int,default=500);p.add_argument('--worlds',type=int,default=4);p.add_argument('--adaptive',action='store_true');p.add_argument('--choice',choices=['argmax'],default='argmax');p.add_argument('--decision-budget-ms',type=int,default=1000);p.add_argument('--processes',type=int,choices=[1],default=1);p.add_argument('--challenge-cooldown',type=float,default=0)
    a=p.parse_args()
    if a.games<1 or a.search_ms<1:p.error('Positive game count and budget required')
    if a.mode=='challenge' and not a.opponent:p.error('--opponent required')
    asyncio.run(Client(**vars(a)).run())
if __name__=='__main__':main()
