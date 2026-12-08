from types import SimpleNamespace
from threading import Barrier
import pytest
from cynthia.eval import simultaneous_v67 as parallel

@pytest.mark.parametrize('swap',[False,True])
def test_private_views_isolated_and_choices_committed_only_after_both_finish(monkeypatch,swap):
 barrier=Barrier(2);finished=set();commits=[];seen=[]
 class Tracker:
  def __init__(self,own):self.own=own;self.public='';self.request=None
  def feed(self,text):self.public+=text
  def update_request(self,request):self.request=request
 class Policy:
  def __init__(self,spec):self.spec=spec;self.last_diagnostics={}
  def choose(self,tracker,request):
   assert not commits and request['private']==tracker.own and tracker.public=='public '+tracker.own
   seen.append((self.spec,tracker.own));barrier.wait(timeout=2);finished.add(tracker.own);return SimpleNamespace(command='move 1')
 class Simulator:
  def __enter__(self):return self
  def __exit__(self,*args):pass
  def call(self,**query):
   if query['op']=='init':return {'ended':False,'views':[{'log':'public '+sid,'request':{'private':sid}} for sid in ['p1','p2']]}
   assert finished=={'p1','p2'};commits.append(query['side']);return {'ended':len(commits)==2,'winner':'Cynthia 1','turn':1}
 monkeypatch.setattr(parallel.base,'Tracker',Tracker);monkeypatch.setattr(parallel.base,'Simulator',Simulator);monkeypatch.setattr(parallel.base,'make_policy',lambda spec,seed:Policy(spec));r=parallel.game((1,swap,'candidate','control'))
 assert not r['crashes'] and r['max_simultaneous_choose_calls']==2 and commits==['p1','p2']
 assert set(seen)==({('control','p1'),('candidate','p2')} if swap else {('candidate','p1'),('control','p2')})
 assert r['score']==int(not swap)


def test_waiting_side_does_not_receive_a_choice(monkeypatch):
 calls=[]
 class Tracker:
  def __init__(self,own):self.own=own
  def feed(self,text):pass
  def update_request(self,request):pass
 class Policy:
  last_diagnostics={}
  def choose(self,t,r):calls.append(t.own);return SimpleNamespace(command='switch 2')
 class Simulator:
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def call(self,**q):
   if q['op']=='init':return {'ended':False,'views':[{'log':'','request':{'forceSwitch':[True]}},{'log':'','request':{'wait':True}}]}
   assert q['side']=='p1';return {'ended':True,'winner':'Cynthia 1','turn':1}
 monkeypatch.setattr(parallel.base,'Tracker',Tracker);monkeypatch.setattr(parallel.base,'Simulator',Simulator);monkeypatch.setattr(parallel.base,'make_policy',lambda *a:Policy());r=parallel.game((2,False,'one','two'));assert not r['crashes'] and calls==['p1'] and r['max_simultaneous_choose_calls']==1
