import copy,json,subprocess
from pathlib import Path
from types import SimpleNamespace
from cynthia.engine.ability_effects_v108 import AbilityMovesTracker,correct_ability_effects
from cynthia.battle.no_target_v45 import NoTargetMovesTracker
from cynthia.engine.context_v4 import convert_context

ROOT=Path(__file__).resolve().parents[1]
def fixtures():
 return json.loads(subprocess.check_output(['node','scripts/ability_effect_fixtures_v108.cjs'],cwd=ROOT,text=True))
def project(rows):
 tracker=AbilityMovesTracker('p1');parent=NoTargetMovesTracker('p1');offset=0
 for r in rows:
  if r['label'].endswith('_initial'):
   tracker=AbilityMovesTracker('p1');parent=NoTargetMovesTracker('p1');offset=0
  text=r['log'][offset:];offset=len(r['log']);tracker.feed(text);parent.feed(text)
  if r['request']:tracker.update_request(r['request']);parent.update_request(r['request'])
  actual=copy.deepcopy(r['frame']);world=correct_ability_effects(SimpleNamespace(frame=actual),tracker)
  yield r,tracker,parent,world,convert_context(world.frame)

def test_real_simulator_slow_start_counter_and_native_projection():
 seen=[]
 for r,tracker,parent,world,native in project(fixtures()):
  if not r['label'].startswith('slow'):continue
  expected=r['truth'][0]['slowstart_counter'] if r['truth'][0]['ability']=='slowstart' and 'gastroacid' not in r['frame']['sides'][0]['pokemon'][0].get('volatiles',{}) else 0
  assert ('slowstart' in native.side_one.volatile_statuses)==(expected>0),r['label']
  if expected:assert native.side_one.volatile_status_durations.slowstart==expected,r['label']
  seen.append(expected)
 assert 5 in seen and 1 in seen and 0 in seen

def test_real_simulator_flash_fire_activation_suppression_and_switch_reset():
 seen={}
 for r,tracker,parent,world,native in project(fixtures()):
  if not r['label'].startswith('flash'):continue
  volatile=r['frame']['sides'][0]['pokemon'][0].get('volatiles',{})
  expected=r['truth'][0]['flashfire'] and 'gastroacid' not in volatile
  assert ('flashfire' in native.side_one.volatile_statuses)==expected,r['label']
  seen[r['label']]=expected
 assert seen['flash_initial'] is False and seen['flash_activated'] is True and seen['flash_switched_back'] is False

def test_core_tracker_fields_unchanged_on_independent_real_protocol():
 for r,tracker,parent,world,native in project(fixtures()):
  one=tracker.snapshot();two=parent.snapshot()
  one.get('public_mechanics',{}).pop('ability_effects_v108',None)
  assert one==two,r['label']

def test_unknown_history_does_not_invent_ability_activation():
 tracker=AbilityMovesTracker('p1');tracker.feed('|switch|p1a: Regigigas|Regigigas|100/100\n|switch|p2a: Eevee|Eevee|100/100\n|turn|7')
 frame={'sides':[{'active_index':0,'pokemon':[{'name':'Regigigas','ability':'slowstart','volatiles':{}}]},{'active_index':0,'pokemon':[{'name':'Eevee','ability':'runaway','volatiles':{}}]}]}
 world=correct_ability_effects(SimpleNamespace(frame=frame),tracker)
 assert 'slowstart' not in world.frame['sides'][0]['pokemon'][0]['volatiles']


def test_actual_imposter_and_manual_transform_keep_entry_clock():
 seen={}
 for r,tracker,parent,world,native in project(fixtures()):
  if not r['label'].startswith(('copy','manual')):continue
  for i,side in enumerate([native.side_one,native.side_two]):
   expected=r['truth'][i]['slowstart_counter'] if r['truth'][i]['ability']=='slowstart' else 0
   assert ('slowstart' in side.volatile_statuses)==(expected>0),(r['label'],i)
   if expected:assert side.volatile_status_durations.slowstart==expected,(r['label'],i)
  seen[r['label']]=r['truth']
 assert seen['copy_after_upkeep'][1]['slowstart_counter']==4
 assert seen['manual_transformed'][0]['slowstart_counter']==4
