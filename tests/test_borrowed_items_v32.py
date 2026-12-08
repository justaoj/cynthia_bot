from cynthia.battle.borrowed_items_v32 import BorrowedItemTracker,BorrowedMovesTracker
from cynthia.battle.tracker import Tracker
from cynthia.client.worker import policy_snapshot,restore
from cynthia.eval.simulator import Simulator


def test_actual_bug_bite_consumed_berry_does_not_replace_eviolite_in_any_view():
 with Simulator() as sim:
  state=sim.call(op='init',seed=[101,32,44,71],p1={'team':[{'species':'Greedent','ability':'Cheek Pouch','item':'Sitrus Berry','moves':['tackle']}]},p2={'team':[{'species':'Scyther','ability':'Technician','item':'Eviolite','moves':['bugbite','swordsdance']}]})
  # Damage Scyther first without consuming the target's Sitrus Berry.
  state=sim.call(op='choose',side='p1',choice='move 1');state=sim.call(op='choose',side='p2',choice='move 2');state=sim.call(op='choose',side='p1',choice='move 1');state=sim.call(op='choose',side='p2',choice='move 1')
  for i in (0,1):
   view=state['views'][i];t=BorrowedMovesTracker(f'p{i+1}');old=Tracker(f'p{i+1}');t.feed(view['log']);old.feed(view['log']);t.update_request(view['request']);old.update_request(view['request'])
   assert '[from] stealeat' in view['log'] and '|-heal|p2a: Scyther|' in view['log']
   expected='eviolite' if i==1 else None
   for branch in (t,t.inference,t.no_illusion):assert branch.sides['p2'].pokemon['Scyther'].item==expected
   assert t.sides['p1'].pokemon['Greedent'].item==''
   if i==0:assert old.sides['p2'].pokemon['Scyther'].item=='sitrusberry'
   restored=restore(policy_snapshot(t));assert restored.sides['p2'].pokemon['Scyther'].item==expected
   if i==0:
    assert restored.public_mechanics['conditional_current_items']['Scyther']['item']==expected
    assert 'bugbite' in restored.public_mechanics['conditional_move_history']['Scyther']['moves']


def test_ordinary_berry_consumption_and_held_leftovers_still_update_normally():
 t=BorrowedItemTracker('p1');t.feed('|start\n|switch|p1a: Mew|Mew|100/100\n|switch|p2a: Scyther|Scyther|50/100\n|-heal|p2a: Scyther|56/100|[from] item: Leftovers');assert t.sides['p2'].pokemon['Scyther'].item=='leftovers'
 t.feed('|-enditem|p2a: Scyther|Sitrus Berry|[eat]\n|-heal|p2a: Scyther|81/100|[from] item: Sitrus Berry');assert t.sides['p2'].pokemon['Scyther'].item==''


def test_actual_flung_berry_does_not_equip_the_target():
 with Simulator() as sim:
  s=sim.call(op='init',seed=[102,32,44,71],p1={'team':[{'species':'Mew','ability':'Synchronize','item':'Sitrus Berry','moves':['fling']}]},p2={'team':[{'species':'Scyther','ability':'Technician','item':'Eviolite','moves':['tackle']}]})
  s=sim.call(op='choose',side='p1',choice='move 1');s=sim.call(op='choose',side='p2',choice='move 1');view=s['views'][0];t=BorrowedMovesTracker('p1');t.feed(view['log']);t.update_request(view['request'])
  assert '[from] move: Fling' in view['log'] and '|-heal|p2a: Scyther|' in view['log']
  assert t.sides['p1'].pokemon['Mew'].item==''
  for branch in (t,t.inference,t.no_illusion):assert branch.sides['p2'].pokemon['Scyther'].item is None
