from cynthia.engine.damage_search_v28 import DamageSearchFloor
from cynthia.engine.live_pressure_v17 import LivePressureMovesTracker
from cynthia.engine.conditional_damage_v20 import damage_likelihood
from cynthia.engine.worlds import priors
from cynthia.eval.simulator import Simulator


def test_actual_specs_damage_preserves_true_role_and_native_world_consistency():
 with Simulator() as sim:
  state=sim.call(op='init',seed=[101,27,33,44],p1={'team':[{'species':'Blissey','moves':['splash'],'ability':'Natural Cure'}]},p2={'team':[{'species':'Iron Bundle','level':78,'moves':['freezedry','hydropump'],'ability':'Quark Drive','item':'Choice Specs'}]})
  t=LivePressureMovesTracker('p1');view=state['views'][0];t.feed(view['log']);t.update_request(view['request']);floor=DamageSearchFloor(100,4,seed=42);floor.damage_memory.start(t,view['request']);assert floor.damage_memory.pending
  offset=len(view['log']);state=sim.call(op='choose',side='p1',choice='move 1');state=sim.call(op='choose',side='p2',choice='move 1');view=state['views'][0];delta=view['log'][offset:];floor.observe_public(delta,'p1');t.feed(delta);t.update_request(view['request']);obs=floor.damage_memory.history['ironbundle'];true=next(c for c in priors().data['species']['ironbundle']['sets'] if c['item']=='choicespecs');assert damage_likelihood(true,obs)==1
  assert any(damage_likelihood(c,obs)<1 for c in priors().data['species']['ironbundle']['sets'])
  resampled=0
  for seed in range(20):
   world=floor.build_world(t,view['request'],seed);resampled+=bool(getattr(world,'conditional_damage_resampled',False));floor.convert_world(world)
   for mon in world.frame['sides'][1]['pokemon']:
    if mon['id']=='ironbundle':assert 'freezedry' in {m['id'] for m in mon['moves']}
  assert resampled
  floor.reset_episode();assert floor.damage_memory.history=={} and floor.damage_preprocess_ms==0
