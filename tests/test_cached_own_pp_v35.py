import copy
from cynthia.engine.cached_own_pp_v35 import CachedOwnPPTracker,correct_cached_own_pp
from cynthia.battle.borrowed_items_v32 import BorrowedMovesTracker
from cynthia.engine.worlds import World
from cynthia.client.worker import policy_snapshot,restore
from cynthia.eval.simulator import Simulator


def test_actual_continuation_preserves_exact_pp_without_core_or_clock_changes():
 with Simulator() as sim:
  state=sim.call(op='init',seed=[98,17,23,77],p1={'team':[{'species':'Garchomp','level':50,'ability':'Rough Skin','moves':['outrage','splash']}]},p2={'team':[{'species':'Blissey','ability':'Natural Cure','moves':['splash']}]})
  t=CachedOwnPPTracker('p1');parent=BorrowedMovesTracker('p1');offset=0;changed=0
  for turn in range(4):
   view=state['views'][0];delta=view['log'][offset:];offset=len(view['log'])
   for tracker in (t,parent):tracker.feed(delta);tracker.update_request(view['request'])
   snap=t.snapshot();old=parent.snapshot();snap.pop('public_mechanics');old.pop('public_mechanics');assert snap==old and 'residual_clocks' not in t.public_mechanics
   oracle=sim.call(op='frame');real=next(m['pp'] for m in oracle['sides'][0]['pokemon'][0]['moves'] if m['id']=='outrage')
   move=next((m for m in view['request']['active'][0]['moves'] if m['id']=='outrage'),None)
   if move and move.get('pp') is None:
    changed+=1;assert real==15
    frame=copy.deepcopy(oracle);frame['sides'][0]['pokemon'][0]['moves'][0]['pp']=16;world=World(frame,0,{})
    correct_cached_own_pp(world,t);assert next(m['pp'] for m in world.frame['sides'][0]['pokemon'][0]['moves'] if m['id']=='outrage')==real
    other=World(copy.deepcopy(frame),0,{});correct_cached_own_pp(other,restore(policy_snapshot(t)));assert other.frame==world.frame
   state=sim.call(op='choose',side='p1',choice='move 1');state=sim.call(op='choose',side='p2',choice='move 1')
  assert changed


def test_unknown_pp_is_never_seeded_and_unmodeled_modifiers_invalidate():
 t=CachedOwnPPTracker('p1');t.feed('|start\n|switch|p1a: Garchomp|Garchomp|100/100\n|switch|p2a: Mew|Mew|100/100\n|move|p1a: Garchomp|Outrage|p2a: Mew')
 assert t.public_mechanics['private_pp_cache']=={}
 t.public_mechanics['private_pp_cache']={'Garchomp':{'outrage':15}};t.feed('|move|p2a: Mew|Spite|p1a: Garchomp');assert 'Garchomp' not in t.public_mechanics['private_pp_cache']
 t.feed('|move|p1a: Garchomp|Outrage|p2a: Mew');assert 'Garchomp' not in t.public_mechanics['private_pp_cache']
 t.feed('|start');assert not t.public_mechanics['private_pp_cache']
