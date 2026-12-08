from cynthia.engine.damage_evidence_v10 import DamageMemory,candidate_key,damage_likelihood
from cynthia.engine.mechanics import MechanicsTracker
from cynthia.engine.worlds import priors
from cynthia.eval.simulator import Simulator


def test_actual_first_special_hit_gives_soft_item_evidence_without_truth_inputs():
    # Pressure publicly confirms Kyurem. Boots/Specs are distinct supported priors.
    sets=priors().data['species']['kyurem']['sets'];specs=next(c for c in sets if c['item']=='choicespecs' and 'icebeam' in c['moves'])
    with Simulator() as sim:
        state=sim.call(op='init',seed=[93,22,33,44],p1={'team':[{'species':'Kyurem','level':specs['level'],'ability':'Pressure','item':'Choice Specs','nature':specs.get('nature','Serious'),'evs':specs.get('evs',{}),'ivs':specs.get('ivs',{}),'moves':['icebeam']}]},p2={'team':[{'species':'Blissey','ability':'Natural Cure','moves':['splash']}]})
        tracker=MechanicsTracker('p2');view=state['views'][1];tracker.feed(view['log']);tracker.update_request(view['request']);memory=DamageMemory();memory.start(tracker,view['request']);assert memory.pending
        previous=len(view['log']);state=sim.call(op='choose',side='p1',choice='move 1');state=sim.call(op='choose',side='p2',choice='move 1');memory.feed(state['views'][1]['log'][previous:])
        assert memory.history.get('kyurem')
        obs=memory.history['kyurem'];assert damage_likelihood(specs,obs)==1.
        boots=next(c for c in sets if c['item']=='heavydutyboots');assert damage_likelihood(boots,obs)<1.
        assert set(obs[0]['factors'].values())<={.02,1.}


def test_critical_multi_hit_switch_and_censored_damage_are_not_evidence():
    for lines in ['|-crit|p2a: Blissey\n|-damage|p2a: Blissey|400/600','|-damage|p2a: Blissey|400/600\n|-hitcount|p2a: Blissey|2','|-damage|p2a: Blissey|0 fnt','|switch|p2a: Eevee|Eevee|100/100\n|-damage|p2a: Blissey|400/600']:
        m=DamageMemory();m.pending={'own':'p2','foe':'p1','move':'icebeam','damage':None,'own_hp':600,'invalid':False};m.feed(lines+'\n|turn|2');assert not m.history
