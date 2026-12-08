import pytest
pytest.importorskip("typing_extensions", reason="PSF-2.0 dependency requires user license exception")
import torch
from cynthia.learn.model import PolicyValue


def test_masked_actions_cannot_win_and_gradients_flow():
    model=PolicyValue();state=torch.zeros(2,128);actions=torch.zeros(2,20,32);mask=torch.zeros(2,20,dtype=torch.bool);mask[:,2]=True
    logits,value=model(state,actions,mask)
    assert logits.argmax(1).tolist()==[2,2]
    loss=torch.nn.functional.cross_entropy(logits,torch.tensor([2,2]))+value.square().mean();loss.backward()
    assert any(p.grad is not None for p in model.parameters())
