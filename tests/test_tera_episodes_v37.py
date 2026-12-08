import json,copy
from pathlib import Path
from cynthia.engine.tera_episodes_v37 import TeraEpisodeTracker,episode_model,episode_inference_view,TeraEpisodeFloor
from cynthia.battle.borrowed_items_v32 import BorrowedMovesTracker
from cynthia.client.worker import restore,policy_snapshot
from cynthia.eval.simulator import Simulator
from cynthia.engine.worlds import canonical


def test_unique_tera_return_without_new_moves_links_conditional_owner_only():
 data=json.loads((Path(__file__).parent/'fixtures/tera_episode_return_v37.json').read_text());t=TeraEpisodeTracker('p1');core=BorrowedMovesTracker('p1')
 for tracker in (t,core):tracker.feed(data['public_log']);tracker.update_request(data['request'])
 a=t.snapshot();b=core.snapshot();a.pop('public_mechanics');b.pop('public_mechanics');assert a==b
 model=episode_model(t);assert [e['serial'] for e in model['episodes']]==[1,9] and model['episodes'][-1]['moves']=={}
 view,notes=episode_inference_view(t,data['world_seed']);assert notes['form']=='zoroarkhisui' and not notes['active_identity_hypothesis']
 assert set(view.sides['p2'].pokemon['Banette'].moves)=={'gunkshot'}
 inferred=view.sides['p2'].pokemon['hypothesis:zoroarkhisui'];assert inferred.tera=='Fighting' and inferred.item=='lifeorb' and set(inferred.moves)=={'hypervoice','focusblast'} and all(m['pp'] is None for m in inferred.moves.values())
 assert t.appearance_confirmed==core.appearance_confirmed
 other,other_notes=episode_inference_view(restore(policy_snapshot(t)),data['world_seed']);assert notes==other_notes and other.sides['p2'].pokemon['hypothesis:zoroarkhisui'].moves==inferred.moves
 p=TeraEpisodeFloor(5,1,seed=347027*2);p.observe_public(data['public_log'],'p1');p.speed_memory.start(t,data['request']);p.item_memory.start(t,data['request']);world=p.build_world(t,data['request'],data['world_seed']);p.convert_world(world)
 assert 'banette' in {canonical(s['species']) for s in world.sampled_sets} and 'zoroarkhisui' in {canonical(s['species']) for s in world.sampled_sets}


def test_borrowed_food_core_is_correct_and_episode_is_conservatively_unsupported():
 with Simulator() as sim:
  s=sim.call(op='init',seed=[101,32,44,71],p1={'team':[{'species':'Greedent','ability':'Cheek Pouch','item':'Sitrus Berry','moves':['tackle']}]},p2={'team':[{'species':'Scyther','ability':'Technician','item':'Eviolite','moves':['bugbite','swordsdance']}]})
  for move in ['move 2','move 1']:
   s=sim.call(op='choose',side='p1',choice='move 1');s=sim.call(op='choose',side='p2',choice=move)
  t=TeraEpisodeTracker('p1');t.feed(s['views'][0]['log']);t.update_request(s['views'][0]['request'])
  for branch in (t,t.inference,t.no_illusion):assert branch.sides['p2'].pokemon['Scyther'].item is None
  assert t.public_mechanics['appearance_episodes']['current']['unsupported']
  assert episode_model(t) is None
