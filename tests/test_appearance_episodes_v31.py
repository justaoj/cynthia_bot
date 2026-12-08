import json
from pathlib import Path
from cynthia.battle.tracker import Tracker
from cynthia.client.worker import policy_snapshot,restore
from cynthia.engine.appearance_episodes_v31 import AppearanceEpisodeTracker,AppearanceEpisodeFloor,episode_model,episode_inference_view


def test_public_history_ghosts_keep_real_species_facts_and_require_illusion_hypothesis():
 fixtures=json.loads((Path(__file__).parent/'fixtures/appearance_episodes_v31.json').read_text())
 for f in fixtures:
  t=AppearanceEpisodeTracker(f['own']);plain=Tracker(f['own'])
  for tracker in (t,plain):tracker.feed(f['public_log']);tracker.update_request(f['request'])
  core=t.snapshot();core.pop('public_mechanics');assert core==plain.snapshot();before=policy_snapshot(t);model=episode_model(t);assert model
  view,diagnostic=episode_inference_view(t,f['world_seed']);assert diagnostic and view is not t
  world=AppearanceEpisodeFloor(20,1,seed=42).build_world(t,f['request'],f['world_seed']);assert any(c['ability']=='illusion' for c in world.sampled_sets)
  again=AppearanceEpisodeFloor(20,1,seed=42).build_world(restore(before),f['request'],f['world_seed']);assert again.frame==world.frame and policy_snapshot(t)==before
  foe='p2' if t.own=='p1' else 'p1'
  if 'haxorus' in f['original_error']:
   assert view.sides[foe].pokemon['Haxorus'].ability=='moldbreaker';assert any(mon.item=='lifeorb' for name,mon in view.sides[foe].pokemon.items() if name.startswith('hypothesis:'))
  else:assert view.sides[foe].active=='Palafin'


def test_nonrefuted_or_disabled_history_stays_parent_view_and_start_resets():
 t=AppearanceEpisodeTracker('p1');t.feed('|start\n|switch|p1a: Mew|Mew|100/100\n|switch|p2a: Haxorus|Haxorus|100/100\n|-ability|p2a: Haxorus|Mold Breaker\n|move|p2a: Haxorus|Outrage|p1a: Mew');assert episode_model(t) is None
 t.conditional_items_disabled=True;assert episode_model(t) is None
 t.feed('|start');assert t.public_mechanics['appearance_episodes']['closed']==[] and t.public_mechanics['appearance_episodes']['current'] is None


def test_active_disguise_is_conditional_only_and_removed_items_never_resurrect():
 f=next(f for f in json.loads((Path(__file__).parent/'fixtures/appearance_episodes_v31.json').read_text()) if 'haxorus' in f['original_error']);text=f['public_log'].split('|switch|p2a: Venomoth')[0];t=AppearanceEpisodeTracker('p1');t.feed(text);before=policy_snapshot(t);view,model=episode_inference_view(t,42)
 assert model['active_identity_hypothesis'] and view.sides['p2'].active.startswith('hypothesis:')
 assert not t.inference.appearance_confirmed.get('p2',False) and policy_snapshot(t)==before
 assert view.sides['p2'].pokemon['Haxorus'].ability=='moldbreaker'
 t.feed('|-enditem|p2a: Haxorus|Life Orb|[from] move: Knock Off')
 assert episode_model(t) is None
