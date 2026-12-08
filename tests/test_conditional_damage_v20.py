import copy
from cynthia.engine.conditional_damage_v20 import ConditionalDamageMemory,conditional_damage_view,damage_likelihood,conditional_damage_likelihood,prediction_bounds
from cynthia.engine.live_pressure_v17 import LivePressureMovesTracker
from cynthia.engine.damage_evidence_v10 import candidate_key
from cynthia.engine.worlds import priors,stats_for
from cynthia.eval.simulator import Simulator
from cynthia.client.worker import restore,policy_snapshot

def test_actual_knock_off_return_does_not_reinsert_original_specs_into_damage():
 with Simulator() as sim:
  state=sim.call(op='init',seed=[101,22,33,44],p1={'team':[{'species':'Blissey','moves':['softboiled'],'ability':'Natural Cure'},{'species':'Iron Bundle','level':78,'moves':['freezedry','hydropump'],'ability':'Quark Drive','item':'Choice Specs'}]},p2={'team':[{'species':'Mew','moves':['knockoff','splash'],'ability':'Synchronize'}]})
  for ours,theirs in [('switch 2','move 1'),('switch 2','move 2'),('switch 2','move 2')]:
   state=sim.call(op='choose',side='p1',choice=ours);state=sim.call(op='choose',side='p2',choice=theirs)
  view=state['views'][1];t=LivePressureMovesTracker('p2');t.feed(view['log']);t.update_request(view['request']);snapshot=policy_snapshot(t);prepared=conditional_damage_view(t)
  assert prepared.sides['p1'].pokemon['Iron Bundle'].item=='' and t.sides['p1'].pokemon['Iron Bundle'].item is None
  m=ConditionalDamageMemory();m.start(t,view['request']);assert m.pending and m.pending['foe_item']==''
  true=next(c for c in priors().data['species']['ironbundle']['sets'] if c['item']=='choicespecs');pending=copy.deepcopy(m.pending);empty=prediction_bounds(true,pending,'freezedry');pending['foe_item']=None;ghost=prediction_bounds(true,pending,'freezedry');assert ghost[0]>empty[1]
  restored=ConditionalDamageMemory();restored.start(restore(snapshot),view['request']);assert restored.pending==m.pending
  offset=len(view['log']);state=sim.call(op='choose',side='p1',choice='move 1');state=sim.call(op='choose',side='p2',choice='move 2');m.feed(state['views'][1]['log'][offset:]);assert damage_likelihood(true,m.history.get('ironbundle',[]))==1.
  assert policy_snapshot(t)==snapshot

def test_soft_damage_is_neutral_for_illusion_worlds_and_never_removes_support():
 t=LivePressureMovesTracker('p1');t.feed('|start\n|switch|p1a: Mew|Mew|100/100\n|switch|p2a: Gengar|Gengar|100/100');c=priors().data['species']['gengar']['sets'][0];observations=[{'factors':{candidate_key(c):.02}}]*1000;team=[{'ability':'none'} for _ in range(6)]
 assert conditional_damage_likelihood(c,observations,team,t)==1e-12
 team[0]['ability']='illusion';assert conditional_damage_likelihood(c,observations,team,t)==1.
 m=ConditionalDamageMemory();m.history={'x':observations};m.feed('|start');assert m.history=={}
 m.pending={'move':None};m.feed('|cant|p1a: Mew|flinch');assert m.pending is None


def test_blaze_threshold_inside_public_hp_bin_keeps_both_native_predictions():
 with Simulator() as sim:
  state=sim.call(op='init',seed=[102,22,33,44],p1={'team':[{'species':'Blissey','moves':['splash'],'ability':'Natural Cure'}]},p2={'team':[{'species':'Charizard','level':80,'moves':['flamethrower'],'ability':'Blaze'}]})
  view=state['views'][0];t=LivePressureMovesTracker('p1');t.feed(view['log']);t.update_request(view['request']);m=ConditionalDamageMemory();m.start(t,view['request']);assert m.pending
  candidate=next(c for c in priors().data['species']['charizard']['sets'] if c['ability']=='blaze');maximum=stats_for(candidate)['hp'];display=next(d for d in range(1,101) if ((d-1)*maximum)//100+1<=maximum//3<(d*maximum)//100)
  p=copy.deepcopy(m.pending);p['foe_ability']='';p['foe_item']='';p['foe_hp_display']=(display,100)
  combined=prediction_bounds(candidate,p,'flamethrower');low=((display-1)*maximum)//100+1;high=display*maximum//100
  p['foe_hp_display']=(low,maximum);activated=prediction_bounds(candidate,p,'flamethrower');p['foe_hp_display']=(high,maximum);inactive=prediction_bounds(candidate,p,'flamethrower')
  assert activated[0]>inactive[1] and combined==(inactive[0],activated[1])
