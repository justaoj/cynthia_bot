import json
from pathlib import Path
from cynthia.battle.no_target_v45 import NoTargetItemTracker,NoTargetMovesTracker
from cynthia.battle.borrowed_items_v32 import BorrowedItemTracker
from cynthia.engine.clean_episodes_v45 import CleanEpisodeTracker,CleanEpisodeFloor
from cynthia.client.worker import policy_snapshot,restore
from cynthia.eval.simulator import Simulator
from cynthia.engine.worlds import canonical


def test_actual_self_faint_illusion_target_does_not_create_a_phantom():
 with Simulator() as sim:
  s=sim.call(op='init',seed=[45,17,31,9],p1={'team':[{'species':'Zoroark','ability':'Illusion','moves':['memento']},{'species':'Alomomola','ability':'Regenerator','moves':['splash']}]},p2={'team':[{'species':'Slowking','ability':'Regenerator','moves':['tackle']}]})
  s=sim.call(op='choose',side='p1',choice='move 1');s=sim.call(op='choose',side='p2',choice='move 1');log=s['views'][1]['log'];assert '|p1: Zoroark|[notarget]' in log
  old=BorrowedItemTracker('p2');old.feed(log);assert 'Zoroark' in old.sides['p1'].pokemon
  t=NoTargetMovesTracker('p2');t.feed(log)
  for branch in (t,t.inference,t.no_illusion):assert 'Zoroark' not in branch.sides['p1'].pokemon
  assert 'Zoroark' not in restore(policy_snapshot(t)).sides['p1'].pokemon


def test_actual_no_target_move_does_not_charge_fainted_pressure():
 with Simulator() as sim:
  s=sim.call(op='init',seed=[45,18,31,9],p1={'team':[{'species':'Mew','ability':'Pressure','moves':['memento']},{'species':'Alomomola','ability':'Regenerator','moves':['splash']}]},p2={'team':[{'species':'Slowking','ability':'Regenerator','moves':['tackle']}]});old=BorrowedItemTracker('p2');t=NoTargetItemTracker('p2');v=s['views'][1];offset=len(v['log'])
  for tracker in (old,t):tracker.feed(v['log']);tracker.update_request(v['request'])
  start=t.sides['p2'].pokemon['Slowking'].moves['tackle']['pp'];s=sim.call(op='choose',side='p1',choice='move 1');s=sim.call(op='choose',side='p2',choice='move 1');v=s['views'][1];assert '[notarget]' in v['log']
  for tracker in (old,t):tracker.feed(v['log'][offset:])
  oracle=sim.call(op='frame');actual=next(m['pp'] for m in oracle['sides'][1]['pokemon'][0]['moves'] if m['id']=='tackle')
  assert t.sides['p2'].pokemon['Slowking'].moves['tackle']['pp']==actual==start-1
  assert old.sides['p2'].pokemon['Slowking'].moves['tackle']['pp']==start-2


def test_normal_live_pressure_still_charges_two():
 t=NoTargetItemTracker('p1');t.feed('|start\n|switch|p1a: Mew|Mew|100/100\n|switch|p2a: Entei|Entei|100/100\n|-ability|p2a: Entei|Pressure');t.sides['p1'].pokemon['Mew'].moves={'tackle':{'pp':10}};t.feed('|move|p1a: Mew|Tackle|p2a: Entei');assert t.sides['p1'].pokemon['Mew'].moves['tackle']['pp']==8


def test_exact_failed_randombattle_constructs_without_phantom_second_form():
 x=json.loads((Path(__file__).parent/'fixtures/no_target_illusion_v45.json').read_text());t=CleanEpisodeTracker('p2');t.feed(x['public_log']);t.update_request(x['request']);assert 'Zoroark' not in t.inference.sides['p1'].pokemon
 p=CleanEpisodeFloor(5,1,seed=480449*2+1);p.observe_public(x['public_log'],'p2');p.speed_memory.start(t,x['request']);p.item_memory.start(t,x['request']);w=p.build_world(t,x['request'],x['world_seed']);p.convert_world(w)
 species=[canonical(c['species']) for c in w.sampled_sets];assert len(species)==len(set(species))==6 and species.count('zoroark')==1 and 'zoroarkhisui' not in species
