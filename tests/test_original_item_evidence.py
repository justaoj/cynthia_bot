from cynthia.engine.mechanics import MechanicsTracker
from cynthia.engine.original_item_evidence import OriginalItemMemory,item_likelihood


def tracker_and_memory():
    tracker=MechanicsTracker('p1');memory=OriginalItemMemory()
    text='|start\n|switch|p1a: Eevee|Eevee|100/100\n|switch|p2a: Iron Bundle|Iron Bundle, L80|100/100'
    tracker.feed(text);memory.feed(text)
    return tracker,memory


def feed(tracker,memory,text):tracker.feed(text);memory.feed(text);memory.start(tracker,{})


def test_booster_consumption_retains_original_item_without_resurrecting_current():
    tracker,memory=tracker_and_memory()
    feed(tracker,memory,'|-enditem|p2a: Iron Bundle|Booster Energy\n|-start|p2a: Iron Bundle|quarkdrive|spe')
    assert memory.history['ironbundle'][0]['item']=='boosterenergy'
    assert tracker.sides['p2'].pokemon['Iron Bundle'].item==''
    assert item_likelihood({'item':'boosterenergy'},memory.history['ironbundle'])==1
    assert item_likelihood({'item':'heavydutyboots'},memory.history['ironbundle'])==0


def test_received_item_cannot_be_misidentified_as_original():
    tracker,memory=tracker_and_memory()
    feed(tracker,memory,'|-item|p2a: Iron Bundle|Booster Energy|[from] move: Trick\n|-enditem|p2a: Iron Bundle|Booster Energy\n|-start|p2a: Iron Bundle|quarkdrive|spe')
    assert not memory.history


def test_verified_past_original_fact_survives_later_transfer():
    tracker,memory=tracker_and_memory();feed(tracker,memory,'|-enditem|p2a: Iron Bundle|Booster Energy\n|-start|p2a: Iron Bundle|quarkdrive|spe')
    feed(tracker,memory,'|-item|p2a: Iron Bundle|Leftovers|[from] move: Trick')
    assert memory.history['ironbundle'][0]['item']=='boosterenergy'


def test_unconfirmed_disguise_cannot_create_original_item_fact():
    tracker,memory=tracker_and_memory();feed(tracker,memory,'|-enditem|p2a: Iron Bundle|Life Orb')
    assert not memory.history


def test_actual_showdown_booster_protocol_proves_identity_and_original_item():
    from cynthia.eval.simulator import Simulator
    with Simulator() as sim:
        state=sim.call(op='init',seed=[222,0,7,6],p1={'team':[{'species':'Eevee','moves':['splash'],'ability':'Run Away','level':100}]},p2={'team':[{'species':'Iron Bundle','moves':['icebeam'],'ability':'Quark Drive','item':'Booster Energy','level':80}]})
        view=state['views'][0];tracker=MechanicsTracker('p1');tracker.feed(view['log']);tracker.update_request(view['request']);memory=OriginalItemMemory();memory.feed(view['log']);memory.start(tracker,view['request'])
        assert memory.history['ironbundle'][0]['item']=='boosterenergy'
        assert tracker.sides['p2'].pokemon['Iron Bundle'].item==''


def test_original_item_sampling_keeps_current_item_empty():
    from cynthia.engine.original_item_evidence import OriginalItemFloor
    tracker=MechanicsTracker('p1');memory=OriginalItemMemory()
    feed(tracker,memory,'|switch|p1a: Eevee|Eevee|100/100\n|switch|p2a: Great Tusk|Great Tusk, L80|100/100\n|-enditem|p2a: Great Tusk|Booster Energy\n|-start|p2a: Great Tusk|protosynthesisatk')
    request={'active':[{'moves':[{'id':'splash','pp':40}]}],'side':{'pokemon':[{'ident':'p1: Eevee','details':'Eevee','condition':'100/100','active':True,'stats':{k:100 for k in ['atk','def','spa','spd','spe']},'moves':['splash'],'item':'','baseAbility':'runaway'}]}}
    tracker.update_request(request);policy=OriginalItemFloor(10,1,seed=5);policy.item_memory=memory
    for seed in [4,5,6]:
        world=policy.build_world(tracker,request,seed);foe=world.frame['sides'][1];active=foe['pokemon'][foe['active_index']]
        assert active['item']==''
        assert next(c for c in world.sampled_sets if c['species']=='Great Tusk')['item']=='boosterenergy'
