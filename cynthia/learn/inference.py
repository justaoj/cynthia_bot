"""Experimental direct policy inference from public state and own request only."""
import hashlib
from pathlib import Path
import torch
from cynthia.battle.actions import legal_actions
from cynthia.eval.policies import DEX_PATH
from cynthia.learn.features import features
from cynthia.learn.model import PolicyValue
import json


def compatible_feature_change(path,old_digest,new_digest,encoder):
    manifest=DEX_PATH.parent/'tracker_feature_compatibility.json'
    if not manifest.exists():return None
    return next((row for row in json.loads(manifest.read_text()).get('changes',[]) if row['path']==path and row['from_sha256']==old_digest and row['to_sha256']==new_digest and encoder in row['encoders'] and row.get('bitwise_equal')),None)


class NeuralPolicy:
    def __init__(self,checkpoint,seed=0):
        torch.set_num_threads(1)
        self.path=Path(checkpoint);self.checkpoint_sha256=hashlib.sha256(self.path.read_bytes()).hexdigest()
        data=torch.load(self.path,map_location='cpu',weights_only=True)
        self.encoder=data.get('encoder','v1');self.encode=features;self.feature_compatibility=[]
        model_class=PolicyValue
        if self.encoder=='v2':
            provenance=data.get('feature_versions')
            if not provenance:raise ValueError('V2 checkpoint lacks feature provenance')
            for name,digest in provenance.items():
                if name=='encoder':continue
                actual=hashlib.sha256((DEX_PATH.parents[1]/name).read_bytes()).hexdigest()
                if actual!=digest:
                    compatible=compatible_feature_change(name,digest,actual,self.encoder)
                    if compatible is None:raise ValueError('Checkpoint feature source changed: '+name)
                    self.feature_compatibility.append(compatible)
            from cynthia.learn.features_v2 import features as features_v2
            from cynthia.learn.model_v2 import PolicyValueV2
            self.encode=features_v2;model_class=PolicyValueV2
            from cynthia.learn.features_v2 import beliefs,catalog,posterior
            catalog()
            for species in beliefs().data['species']:posterior(species,(),None,None,None)
        self.model=model_class();self.model.load_state_dict(data['model']);self.model.eval()
        self.dex=json.loads(DEX_PATH.read_text())

    def choose(self,tracker,request):
        actions=legal_actions(request)
        if not actions:raise ValueError('No legal actions')
        state,candidates,mask=self.encode(tracker,request,actions,self.dex)
        active=(request.get('active') or [{}])[0] or {}
        if active.get('maybeTrapped') and not any(request.get('forceSwitch',[])):
            for i,action in enumerate(actions):
                if action.command.startswith('switch '):mask[i]=False
            if not mask.any():mask[:len(actions)]=True
        with torch.inference_mode():
            logits,_=self.model(torch.from_numpy(state)[None],torch.from_numpy(candidates)[None],torch.from_numpy(mask)[None])
            index=int(logits.argmax(1).item())
        if index>=len(actions) or not mask[index]:raise RuntimeError('Neural policy selected an illegal action')
        return actions[index]
