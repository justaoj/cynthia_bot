"""Canonical client: the validated Snow/ability candidate is the default floor."""
import argparse
import asyncio
import os
from .snow_main_v134 import Client as CorrectedClient,ROOT,PUBLIC,check_identity,userid,assertion

class Client(CorrectedClient):
 def __new__(cls,*args,**kwargs):
  import inspect
  bound=inspect.signature(cls.__init__).bind(None,*args,**kwargs);bound.apply_defaults();values=dict(bound.arguments);values.pop('self')
  control=values.pop('time_control')
  if values['mode']=='ladder' and values['policy'] in {'floor','supported'} and control in {'auto','ladder'}:
   from cynthia.eval.gate import approved
   if not approved():raise RuntimeError('Ladder time manager is awaiting its real50-game timer gate')
   from .ladder_main import Client as LadderClient
   return LadderClient(**values)
  if control=='ladder':raise ValueError('Ladder timing requires the corrected floor in ladder mode')
  return super().__new__(cls)
 def __init__(self,uri,username,mode='accept',opponent=None,games=1,seed=0,results=None,policy='floor',decision_budget_ms=None,processes=1,challenge_cooldown=0,checkpoint=None,search_ms=500,worlds=4,adaptive=False,choice='argmax',native_target=None,time_control='auto'):
  if policy=='floor':policy='supported'
  if policy=='supported' and native_target is None:native_target='runs/engine/versions/struggle_pr29'
  if decision_budget_ms is None:decision_budget_ms=max(1000,2*search_ms)
  super().__init__(uri,username,mode,opponent,games,seed,results,policy,decision_budget_ms,processes,challenge_cooldown,checkpoint,search_ms,worlds,adaptive,choice,native_target)

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--uri',default='ws://127.0.0.1:8000/showdown/websocket');p.add_argument('--username',default=os.environ.get('CYNTHIA_PS_USERNAME','cynthia_local'));p.add_argument('--mode',choices=['accept','challenge','ladder'],default='accept');p.add_argument('--opponent');p.add_argument('--games',type=int,default=1);p.add_argument('--seed',type=int,default=0);p.add_argument('--results')
 p.add_argument('--policy',choices=['floor','supported','random','maxdamage','learned','mechanics','stratified','speed','bayes','contextbayes','choicebayes','expectedvalue','identity'],default='floor');p.add_argument('--checkpoint');p.add_argument('--native-target');p.add_argument('--search-ms',type=int,default=500);p.add_argument('--worlds',type=int,default=4);p.add_argument('--adaptive',action='store_true');p.add_argument('--choice',choices=['argmax','weighted'],default='argmax');p.add_argument('--decision-budget-ms',type=int);p.add_argument('--processes',type=int,choices=[0,1],default=1);p.add_argument('--challenge-cooldown',type=float,default=0)
 p.add_argument('--time-control',choices=['auto','fixed','ladder'],default='auto')
 a=p.parse_args()
 if a.games<1:p.error('--games must be positive')
 if a.mode=='challenge' and not a.opponent:p.error('--opponent is required')
 if a.search_ms<1 or a.worlds<1:p.error('Search budget and world count must be positive')
 asyncio.run(Client(**vars(a)).run())

if __name__=='__main__':main()
