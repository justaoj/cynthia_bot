"""Versioned policy/value MLP for explicit public matchups and belief summaries."""
import torch
from torch import nn
from .features_v2 import STATE_DIM,ACTION_DIM

class PolicyValueV2(nn.Module):
    def __init__(self,width=128):
        super().__init__()
        self.context=nn.Sequential(nn.Linear(STATE_DIM,width),nn.ReLU(),nn.Linear(width,width),nn.ReLU())
        self.action=nn.Sequential(nn.Linear(ACTION_DIM,width),nn.ReLU(),nn.Linear(width,width),nn.ReLU())
        self.score=nn.Linear(width,1);self.value=nn.Linear(width,1)
    def forward(self,state,actions,mask):
        context=self.context(state);logits=self.score(torch.tanh(context[:,None,:]+self.action(actions))).squeeze(-1)
        return logits.masked_fill(~mask,-1e9),self.value(context).squeeze(-1)
