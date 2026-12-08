import copy,inspect,json,subprocess
from types import SimpleNamespace
from poke_engine import calculate_damage
from cynthia.engine.ability_effects_v108 import AbilityMovesTracker
from cynthia.engine.context_v4 import convert_context
from cynthia.engine.snow_state_v130 import normalize_weather_frame,SnowAbilityDamageFloor

def fixture():return json.loads(subprocess.check_output(['node','scripts/snow_fixture_v130.cjs'],text=True))

def test_real_protocol_snow_is_preserved_and_native_ice_defense_is_restored():
 r=fixture();t=AbilityMovesTracker('p1');t.feed(r['log']);t.update_request(r['request'])
 assert t.weather==r['frame']['weather']=='snowscape'
 before=convert_context(r['frame']);after=convert_context(normalize_weather_frame(r['frame']))
 assert before.weather=='none' and after.weather=='snow'
 old=calculate_damage(before,*r['moves'],False)[1][0];new=calculate_damage(after,*r['moves'],False)[1][0];truth=r['showdown_damage'][1][0]
 assert abs(new-truth)<abs(old-truth) and new<old*.75
 def canonical(value):
  if isinstance(value,(str,int,float,bool,type(None))):return value
  if isinstance(value,(list,tuple,set)):return [canonical(v) for v in value]
  return {k:canonical(getattr(value,k)) for k in inspect.signature(type(value)).parameters}
 assert canonical(before.side_one)==canonical(after.side_one) and canonical(before.side_two)==canonical(after.side_two)

def test_actual_candidate_world_and_evidence_start_receive_canonical_weather():
 r=fixture();t=AbilityMovesTracker('p1');t.feed(r['log']);t.update_request(r['request']);policy=SnowAbilityDamageFloor(seed=130,budget_ms=500,worlds=4,choice='argmax',adaptive=False)
 world=policy.build_world(t,r['request'],130)
 assert world.frame['weather']=='snow' and policy.convert_world(world).weather=='snow'
 assert t.weather=='snowscape'
 # The unchanged evidence model must retain its active-weather abstention.
 policy.damage_memory.start(t,r['request'])
 assert policy.damage_memory.pending is None

def test_other_weather_and_inputs_remain_identical():
 for weather in ['','sunnyday','raindance','sandstorm','snow']:
  t=SimpleNamespace(weather=weather);f={'weather':weather,'sentinel':object()}
  assert normalize_weather_frame(f) is f
 r=fixture();saved=copy.deepcopy(r['frame']);normalize_weather_frame(r['frame']);assert r['frame']==saved
