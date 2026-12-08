import numpy as np
from cynthia.battle.tracker import Tracker
from cynthia.learn.features import features,chosen_index


def test_features_require_no_truth_and_actions_match_names():
    t=Tracker('p1');r={'active':[{'moves':[{'id':'tackle','pp':5}],'canTerastallize':'Normal'}],
        'side':{'name':'ours','pokemon':[{'ident':'p1: Eevee','details':'Eevee, L90','condition':'100/100','active':True}]}}
    t.update_request(r);actions=t.actions()
    state,candidate,mask=features(t,r,actions,{'moves':{}})
    assert state.shape==(128,) and candidate.shape==(20,32) and mask.sum()==2
    assert np.isfinite(state).all() and np.isfinite(candidate).all()
    assert chosen_index('move tackle terastallize',actions,r)==1
