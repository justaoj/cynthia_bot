import numpy as np
import torch
import pytest
from cynthia.learn.expert_model import ExpertPolicyValue,ExpertNeuralPolicy
from scripts.train_expert_iteration import batches

def test_three_layer_model_preserves_mask_and_value_gradients():
 m=ExpertPolicyValue();mask=torch.tensor([[True,False]+[True]*18]);logits,value=m(torch.zeros(1,256),torch.zeros(1,20,64),mask)
 assert logits.shape==(1,20) and value.shape==(1,) and logits[0,1]<-1e8
 assert sum(isinstance(x,torch.nn.Linear) for x in m.context)==3
 assert m.context[0].out_features==256
 loss=-logits.log_softmax(-1)[0,0]+value.square().mean();loss.backward()
 assert all(p.grad is not None for p in m.parameters())

def test_expert_soft_targets_and_replay_onehot_keep_battle_split(tmp_path):
 common=dict(state=np.zeros((2,256),np.float32),actions=np.zeros((2,20,64),np.float32),mask=np.ones((2,20),bool),value=np.array([1.,0.],np.float32),split=np.array(['train','test']))
 target=np.zeros((2,20),np.float32);target[0,:2]=[.7,.3];target[1,1]=1.
 ep=tmp_path/'expert.npz';rp=tmp_path/'replay.npz';np.savez(ep,**common,target=target);np.savez(rp,**common,label=np.array([3,4]))
 e=list(batches([ep],'train'));r=list(batches([rp],'train'))
 assert len(e)==len(r)==1 and len(e[0]['value'])==len(r[0]['value'])==1
 assert e[0]['target'][0,:2].tolist()==pytest.approx([.7,.3]) and r[0]['target'][0,3]==1
 assert e[0]['value'].tolist()==[1.]

def test_inference_rejects_expert_checkpoints_without_required_collection(tmp_path):
 path=tmp_path/'bad.pt';torch.save({'model_kind':'expert_policy_value','model_config':{'width':256,'layers':3},'encoder':'v2','expert_positions':199999},path)
 with pytest.raises(ValueError,match='200000'):ExpertNeuralPolicy(path)
