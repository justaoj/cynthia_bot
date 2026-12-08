import copy
from cynthia.battle.tracker import Tracker
from cynthia.client.worker import policy_snapshot,restore
from cynthia.engine.residual_clock_v23 import ResidualClockTracker,correct_residual_clocks
from cynthia.engine.worlds import World
from cynthia.engine.context_v4 import convert_context
from cynthia.eval.simulator import Simulator
from scripts.audit_public_state_v23 import game


def test_actual_mid_residual_faint_weather_request_and_worker_restore():
 r=game(270000,10000);e=next(e for e in r['errors'] if e['field']=='public_weather_duration');assert (e['actual'],e['expected'])==(4,3)
 t=ResidualClockTracker('p'+str(e['side']+1));t.feed(e['public_log']);t.update_request(e['request']);before=policy_snapshot(t);world=World(copy.deepcopy(e['world']),0,{})
 correct_residual_clocks(world,t);assert world.frame['weather_turns']==e['expected']
 assert convert_context(world.frame).weather_turns_remaining==3
 restored=restore(before);again=World(copy.deepcopy(e['world']),0,{});correct_residual_clocks(again,restored);assert again.frame==world.frame and policy_snapshot(t)==before
 plain=Tracker(t.own);plain.feed(e['public_log']);plain.update_request(e['request']);snapshot=t.snapshot();snapshot.pop('public_mechanics');assert snapshot==plain.snapshot()


def test_actual_initial_terrain_starts_with_five_turns_not_four():
 with Simulator() as sim:
  state=sim.call(op='init',seed=[44,23,19,80],p1={'team':[{'species':'Indeedee-F','ability':'Psychic Surge','moves':['splash']}]},p2={'team':[{'species':'Mew','ability':'Synchronize','moves':['splash']}]})
  t=ResidualClockTracker('p1');offset=0
  for expected in (5,4,3):
   view=state['views'][0];t.feed(view['log'][offset:]);offset=len(view['log']);t.update_request(view['request']);oracle=sim.call(op='frame');assert oracle['terrain_turns']==expected
   frame=copy.deepcopy(oracle);frame['terrain_turns']=max(1,5-(t.turn-t.field['psychicterrain']['since']));w=World(frame,0,{});correct_residual_clocks(w,t);assert w.frame['terrain_turns']==expected
   state=sim.call(op='choose',side='p1',choice='move 1');state=sim.call(op='choose',side='p2',choice='move 1')


def test_start_resets_clock_and_missing_memory_fails_closed():
 import pytest
 t=ResidualClockTracker('p1');t.feed('|start\n|-weather|RainDance\n|upkeep');assert t.public_mechanics['residual_clocks']['weather']['elapsed']==1
 t.feed('|start');assert t.public_mechanics['residual_clocks']['weather'] is None
 with pytest.raises(ValueError,match='clock memory'):correct_residual_clocks(World({},0,{}),Tracker('p1'))
