import copy
from cynthia.engine.private_pp_v24 import PrivatePPTracker,correct_private_pp
from cynthia.engine.worlds import World
from cynthia.client.worker import policy_snapshot,restore
from cynthia.battle.tracker import Tracker
from cynthia.eval.simulator import Simulator


def test_actual_outrage_continuations_preserve_exact_pp_through_worker():
 with Simulator() as sim:
  state=sim.call(op='init',seed=[98,17,23,77],p1={'team':[{'species':'Garchomp','level':50,'ability':'Rough Skin','moves':['outrage','splash']}]},p2={'team':[{'species':'Blissey','ability':'Natural Cure','moves':['splash']}]})
  t=PrivatePPTracker('p1');plain=Tracker('p1');offset=0;synthetic=0
  for turn in range(4):
   view=state['views'][0];delta=view['log'][offset:];offset=len(view['log'])
   for tracker in (t,plain):tracker.feed(delta);tracker.update_request(view['request'])
   snapshot=t.snapshot();snapshot.pop('public_mechanics');assert snapshot==plain.snapshot()
   oracle=sim.call(op='frame');real=next(m['pp'] for m in oracle['sides'][0]['pokemon'][0]['moves'] if m['id']=='outrage')
   move=next((m for m in view['request']['active'][0]['moves'] if m['id']=='outrage'),None)
   if move and move.get('pp') is None:
    synthetic+=1;assert real==15
    frame=copy.deepcopy(oracle);frame['sides'][0]['pokemon'][0]['moves'][0]['pp']=16
    w=World(frame,0,{});correct_private_pp(w,t);assert next(m['pp'] for m in w.frame['sides'][0]['pokemon'][0]['moves'] if m['id']=='outrage')==real
    again=World(copy.deepcopy(frame),0,{});correct_private_pp(again,restore(policy_snapshot(t)));assert again.frame==w.frame
   state=sim.call(op='choose',side='p1',choice='move 1');state=sim.call(op='choose',side='p2',choice='move 1')
  assert synthetic>=1


def test_private_values_win_and_start_reset_discards_cache():
 t=PrivatePPTracker('p1');t.feed('|start');t.public_mechanics['private_pp_cache']={'Garchomp':{'outrage':15}};t.feed('|start');assert t.public_mechanics['private_pp_cache']=={}
