"""Small original action-conditioned policy and public-state value network."""
import torch
from torch import nn
from .features import STATE_DIM,ACTION_DIM


class PolicyValue(nn.Module):
    def __init__(self,width=64):
        super().__init__()
        self.context=nn.Sequential(nn.Linear(STATE_DIM,width),nn.ReLU(),nn.Linear(width,width),nn.ReLU())
        self.action=nn.Sequential(nn.Linear(ACTION_DIM,width),nn.ReLU())
        self.score=nn.Linear(width,1)
        self.value=nn.Linear(width,1)

    def forward(self,state,actions,mask):
        context=self.context(state)
        logits=self.score(torch.tanh(context[:,None,:]+self.action(actions))).squeeze(-1)
        logits=logits.masked_fill(~mask,-1e9)
        return logits,self.value(context).squeeze(-1)
