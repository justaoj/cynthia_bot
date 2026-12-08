import json
from pathlib import Path
import numpy as np
from cynthia.battle.tracker import Tracker
from cynthia.client.worker import policy_snapshot,restore
from cynthia.learn.features_v2 import features


def test_worker_roundtrip_preserves_illusion_context_and_v2_features():
    tracker=Tracker('p1')
    tracker.feed('|switch|p2a: Hydrapple|Hydrapple, L83|100/100\n|move|p2a: Hydrapple|Dark Pulse|p1a: Eevee\n|-damage|p2a: Hydrapple|90/100|[from] item: Life Orb')
    request={'active':[{'moves':[{'id':'tackle','pp':20,'maxpp':56}]}], 'side':{'pokemon':[{'ident':'p1: Eevee','details':'Eevee, L90','condition':'100/100','active':True,'stats':{'atk':100,'spa':80,'def':90,'spd':90,'spe':100},'moves':['tackle'],'item':'leftovers','ability':'adaptability','baseAbility':'adaptability'}]}}
    tracker.update_request(request);copy=restore(policy_snapshot(tracker))
    dex=json.loads((Path(__file__).resolve().parents[1]/'data/dex_gen9.json').read_text())
    before=features(tracker,request,tracker.actions(),dex);after=features(copy,request,tracker.actions(),dex)
    for a,b in zip(before,after):assert np.array_equal(a,b)
