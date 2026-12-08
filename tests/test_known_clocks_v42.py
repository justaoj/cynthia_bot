import copy
from cynthia.engine.known_clocks_v42 import KnownClockTracker,correct_known_clocks
from cynthia.battle.borrowed_items_v32 import BorrowedMovesTracker
from cynthia.engine.worlds import World
from cynthia.client.worker import policy_snapshot,restore
from cynthia.eval.simulator import Simulator


def test_actual_light_clay_removal_does_not_shorten_already_cast_reflect():
 with Simulator() as sim:
  s=sim.call(op='init',seed=[42,91,13,7],p1={'team':[{'species':'Mew','ability':'Synchronize','item':'Light Clay','moves':['reflect','splash']}]},p2={'team':[{'species':'Slowking','ability':'Regenerator','moves':['knockoff','splash']}]})
  t=KnownClockTracker('p1');offset=0
  v=s['views'][0];t.feed(v['log']);offset=len(v['log']);t.update_request(v['request']);s=sim.call(op='choose',side='p1',choice='move 1');s=sim.call(op='choose',side='p2',choice='move 1');v=s['views'][0];t.feed(v['log'][offset:]);t.update_request(v['request']);truth=sim.call(op='frame')
  assert t.sides['p1'].pokemon['Mew'].item=='' and truth['sides'][0]['conditions']['reflect']['duration']==7
  frame=copy.deepcopy(truth);frame['sides'][0]['conditions']['reflect']['duration']=4;w=World(frame,0,{});correct_known_clocks(w,t)
  assert w.frame['sides'][0]['conditions']['reflect']['duration']==7
  other=World(copy.deepcopy(frame),0,{});correct_known_clocks(other,restore(policy_snapshot(t)));assert other.frame==w.frame


def test_initial_own_terrain_extender_is_learned_from_first_private_request():
 with Simulator() as sim:
  s=sim.call(op='init',seed=[42,92,13,7],p1={'team':[{'species':'Indeedee-F','ability':'Psychic Surge','item':'Terrain Extender','moves':['splash']}]},p2={'team':[{'species':'Mew','ability':'Synchronize','moves':['splash']}]});t=KnownClockTracker('p1');core=BorrowedMovesTracker('p1');offset=0
  for expected in [8,7,6]:
   v=s['views'][0];delta=v['log'][offset:];offset=len(v['log'])
   for tracker in (t,core):tracker.feed(delta);tracker.update_request(v['request'])
   a=t.snapshot();b=core.snapshot();a.pop('public_mechanics');b.pop('public_mechanics');assert a==b
   truth=sim.call(op='frame');assert truth['terrain_turns']==expected;frame=copy.deepcopy(truth);frame['terrain_turns']=4;w=World(frame,0,{});correct_known_clocks(w,t);assert w.frame['terrain_turns']==expected
   s=sim.call(op='choose',side='p1',choice='move 1');s=sim.call(op='choose',side='p2',choice='move 1')


def test_unknown_opponent_cast_item_keeps_parent_projection_unchanged():
 t=KnownClockTracker('p1');t.feed('|start\n|switch|p1a: Mew|Mew|100/100\n|switch|p2a: Morgrem|Morgrem|100/100\n|move|p2a: Morgrem|Reflect|p2a: Morgrem\n|-sidestart|p2: Opponent|Reflect\n|upkeep')
 w=World({'weather':'','terrain':'','trickroom':False,'sides':[{'conditions':{}},{'conditions':{'reflect':{'duration':4}}}]},0,{})
 before=copy.deepcopy(w.frame);correct_known_clocks(w,t);assert w.frame==before and t.public_mechanics['known_clocks']['sides']['p2']['reflect']['base'] is None


def test_actual_court_change_keeps_original_known_cast_length():
 with Simulator() as sim:
  s=sim.call(op='init',seed=[42,93,13,7],p1={'team':[{'species':'Mew','ability':'Synchronize','item':'Light Clay','moves':['reflect','splash']}]},p2={'team':[{'species':'Cinderace','ability':'Blaze','moves':['courtchange','splash']}]});t=KnownClockTracker('p1');offset=0
  for one,two in [('move 1','move 2'),('move 2','move 1')]:
   v=s['views'][0];t.feed(v['log'][offset:]);offset=len(v['log']);t.update_request(v['request']);s=sim.call(op='choose',side='p1',choice=one);s=sim.call(op='choose',side='p2',choice=two)
  v=s['views'][0];t.feed(v['log'][offset:]);t.update_request(v['request']);truth=sim.call(op='frame');assert truth['sides'][1]['conditions']['reflect']['duration']==6
  frame=copy.deepcopy(truth);frame['sides'][1]['conditions']['reflect']['duration']=3;w=World(frame,0,{});correct_known_clocks(w,t)
  assert w.frame['sides'][1]['conditions']['reflect']['duration']==6 and t.public_mechanics['known_clocks']['sides']['p2']['reflect']['source']['side']=='p1'
