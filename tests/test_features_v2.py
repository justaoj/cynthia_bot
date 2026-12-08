import json
import numpy as np
from pathlib import Path
import torch
from cynthia.battle.tracker import Tracker
from cynthia.learn.features_v2 import features
from cynthia.learn.model_v2 import PolicyValueV2


def matchup(foe):
    t=Tracker('p1');t.feed(f'|switch|p2a: Target|{foe}, L80|100/100')
    request={'active':[{'moves':[{'id':'earthquake','pp':10,'maxpp':16},{'id':'dragonclaw','pp':10,'maxpp':24}]}],
        'side':{'pokemon':[{'ident':'p1: Garchomp','details':'Garchomp, L80','condition':'100/100','active':True,'stats':{'atk':200,'def':150,'spa':100,'spd':150,'spe':180},'ability':'roughskin','baseAbility':'roughskin','item':'lifeorb','moves':['earthquake','dragonclaw'],'teraType':'Fire'}]}}
    t.update_request(request);dex=json.loads((Path(__file__).resolve().parents[1]/'data/dex_gen9.json').read_text())
    return features(t,request,t.actions(),dex)


def test_v2_respects_public_flying_immunity_in_matchup_proxy():
    state,actions,mask=matchup('Corviknight')
    assert state.shape==(256,) and actions.shape==(20,64) and mask.sum()==2
    assert actions[0,34]==0 and actions[1,34]>0
    assert np.isfinite(state).all() and np.isfinite(actions).all()


def test_v2_uses_generated_ability_prior_without_hidden_truth():
    _,actions,_=matchup('Eelektross')
    assert actions[0,48]==1 and actions[0,34]==0


def test_v2_network_masks_illegal_actions():
    state,actions,mask=matchup('Corviknight')
    model=PolicyValueV2()
    logits,value=model(torch.from_numpy(state)[None],torch.from_numpy(actions)[None],torch.from_numpy(mask)[None])
    assert logits.shape==(1,20) and value.shape==(1,)
    assert torch.all(logits[0,2:]==-1e9)
