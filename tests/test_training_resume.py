import numpy as np
import torch
from scripts.train_policy_stream import shard_paths,metadata,fit_fraction


def test_hidden_truth_is_excluded_and_epoch_resume_is_exact(tmp_path):
    torch.set_num_threads(1);rng=np.random.default_rng(7);root=tmp_path/'data';root.mkdir()
    n=12;state=rng.normal(size=(n,128)).astype('float32');actions=rng.normal(size=(n,20,32)).astype('float32')
    mask=np.zeros((n,20),dtype=bool);mask[:,:2]=True
    fields={'state':state,'actions':actions,'mask':mask,'label':rng.integers(0,2,n,dtype=np.int64),
        'value':rng.integers(0,2,n).astype('float32'),'battle_id':np.array(['train_a']*4+['train_b']*4+['validation']*2+['test']*2),
        'split':np.array(['train']*8+['validation']*2+['test']*2),'prediction_switch':np.zeros(n,dtype=bool)}
    for i,ix in enumerate((slice(0,6),slice(6,12))):np.savez_compressed(root/f'shard_{i:03}.npz',**{k:v[ix] for k,v in fields.items()})
    np.savez_compressed(root/'shard_002.truth.npz',hidden_secret=np.array([999]))
    paths=shard_paths(root);assert len(paths)==2
    battles,counts=metadata(paths);assert counts=={'train':8,'validation':2,'test':2}
    resumed=tmp_path/'resumed';fresh=tmp_path/'fresh';resumed.mkdir();fresh.mkdir()
    fit_fraction(paths,battles,1.,resumed,1,'cpu','fixture',seed=7)
    fit_fraction(paths,battles,1.,resumed,2,'cpu','fixture',seed=7)
    fit_fraction(paths,battles,1.,fresh,2,'cpu','fixture',seed=7)
    a=torch.load(resumed/'model_100.pt',weights_only=True);b=torch.load(fresh/'model_100.pt',weights_only=True)
    assert a['epoch']==b['epoch']==2
    assert all(torch.equal(a['model'][key],b['model'][key]) for key in a['model'])
