"""Width256, three-layer policy/value helper; all search remains native."""
import hashlib,json
from pathlib import Path
import torch
from torch import nn
from cynthia.learn.features_v2 import STATE_DIM,ACTION_DIM,features,catalog,beliefs,posterior
from cynthia.learn.inference import NeuralPolicy,compatible_feature_change
from cynthia.eval.policies import DEX_PATH
from cynthia.learn.native_assistance import NetworkOnly,RootBlendFloor
from cynthia.engine.snow_state_v130 import SnowAbilityDamageFloor

class ExpertPolicyValue(nn.Module):
 def __init__(self,width=256,layers=3):
  super().__init__()
  def tower(inputs):
   parts=[]
   for _ in range(layers):parts.extend([nn.Linear(inputs,width),nn.ReLU()]);inputs=width
   return nn.Sequential(*parts)
  self.context=tower(STATE_DIM);self.action=tower(ACTION_DIM);self.score=nn.Linear(width,1);self.value=nn.Linear(width,1)
 def forward(self,state,actions,mask):
  context=self.context(state);logits=self.score(torch.tanh(context[:,None,:]+self.action(actions))).squeeze(-1)
  return logits.masked_fill(~mask,-1e9),self.value(context).squeeze(-1)

class ExpertNeuralPolicy(NeuralPolicy):
 def __init__(self,checkpoint,seed=0):
  torch.set_num_threads(1);self.path=Path(checkpoint);self.checkpoint_sha256=hashlib.sha256(self.path.read_bytes()).hexdigest();saved=torch.load(self.path,map_location='cpu',weights_only=True)
  if saved.get('model_kind')!='expert_policy_value' or saved.get('model_config')!={'width':256,'layers':3} or saved.get('encoder')!='v2':raise ValueError('Unexpected expert architecture')
  if saved.get('expert_positions',0)<200000:raise ValueError('Expert checkpoint lacks200000 teacher positions')
  self.feature_compatibility=[];self.encoder='v2';self.encode=features
  if not saved.get('feature_versions'):raise ValueError('Missing expert feature provenance')
  for name,old in saved['feature_versions'].items():
   if name=='encoder':continue
   actual=hashlib.sha256((DEX_PATH.parents[1]/name).read_bytes()).hexdigest()
   if actual!=old:
    proof=compatible_feature_change(name,old,actual,'v2')
    if proof is None:raise ValueError('Expert feature source changed: '+name)
    self.feature_compatibility.append(proof)
  self.model=ExpertPolicyValue(**saved['model_config']);self.model.load_state_dict(saved['model']);self.model.eval();self.dex=json.loads(DEX_PATH.read_text());catalog()
  for species in beliefs().data['species']:posterior(species,(),None,None,None)

class ExpertNetworkOnly(NetworkOnly):
 def __init__(self,checkpoint,budget_ms=500,worlds=4,seed=0):
  self.neural=ExpertNeuralPolicy(checkpoint,seed);self.last_diagnostics={};self.budget_ms=budget_ms

class ExpertRootBlend(RootBlendFloor):
 def __init__(self,checkpoint,mu=.1,**kwargs):
  SnowAbilityDamageFloor.__init__(self,**kwargs);self.neural=ExpertNeuralPolicy(checkpoint);self.mu=mu
