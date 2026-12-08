"""Fixed public/own-private positions; original hidden truth is never copied.

Only three floor evidence memories are serialized. These contain observations
computed from public logs and our requests, never simulator hidden teams.
"""
import copy
import gzip
import hashlib
import json
import random
from pathlib import Path
from cynthia.battle.actions import legal_actions
from cynthia.battle.tracker import Tracker
from cynthia.client.worker import policy_snapshot, restore
from cynthia.engine.ability_effects_v108 import AbilityMovesTracker
from cynthia.engine.snow_state_v130 import SnowAbilityDamageFloor
from cynthia.eval.policies import Policy
from cynthia.eval.simulator import Simulator
from cynthia.eval.assistance_protocol import ROOT, digest
from cynthia.data.collect import atomic

MEMORIES = ('speed_memory', 'item_memory', 'damage_memory')

def save_memories(policy):
    return {name:copy.deepcopy(getattr(policy,name).__dict__) for name in MEMORIES}

def load_position(policy, row):
    policy.reset_episode()
    for name, state in row['memories'].items():
        getattr(policy,name).__dict__.clear()
        getattr(policy,name).__dict__.update(copy.deepcopy(state))
    policy.turn_moves = list(row['turn_moves'])
    policy.damage_preprocess_ms = 0.
    return restore(row['snapshot']), row['request']

class Collector:
    def __init__(self):
        self.trackers = {s:AbilityMovesTracker(s) for s in ('p1','p2')}
        self.public = {s:Tracker(s) for s in ('p1','p2')}
        self.policies = {s:SnowAbilityDamageFloor(budget_ms=500,worlds=4,seed=0) for s in ('p1','p2')}
        self.offsets = {'p1':0,'p2':0}
        self.rows = []
    def observe(self, side, log, request, battle_id, source):
        delta = log[self.offsets[side]:]; self.offsets[side] = len(log)
        tracker = self.trackers[side]; policy = self.policies[side]
        policy.observe_public(delta,side); tracker.feed(delta); self.public[side].feed(delta)
        tracker.update_request(request)
        if not request or request.get('wait'): return
        tracker.turn_moves = list(policy.turn_moves)
        if len(legal_actions(request)) > 1 and 2 <= tracker.turn <= 80:
            self.rows.append(dict(id=f'{source}:{battle_id}:{side}:{len(self.rows)}',
                source=source,battle_id=battle_id,turn=tracker.turn,player=side,
                snapshot=policy_snapshot(tracker),public_snapshot=policy_snapshot(self.public[side]),
                request=copy.deepcopy(request),memories=save_memories(policy),turn_moves=list(policy.turn_moves)))
        # Reproduce every pre-search evidence hook without running a search.
        for name in ('damage_memory','speed_memory','item_memory'):
            getattr(policy,name).start(tracker,request)
        policy.damage_preprocess_ms = 0.
    def sample(self, count=25):
        return sorted(self.rows,key=lambda r:hashlib.sha256(r['id'].encode()).hexdigest())[:count]

def build(directory):
    directory=Path(directory); directory.mkdir(parents=True,exist_ok=True)
    target=directory/'positions.jsonl.gz'; manifest=directory/'corpus.json'
    if manifest.exists():
        old=json.loads(manifest.read_text()); assert digest(target)==old['positions_sha256']; return old
    rows=[]; sources=[]
    # New completed games provide full public histories, unlike old damage frames.
    completed=directory/'completed_selfplay'; completed.mkdir(exist_ok=True)
    for seed in range(120):
        path=completed/f'game_{seed:05}.json.gz'; c=Collector()
        players=[Policy('random',seed*2),Policy('random',seed*2+1)]
        with Simulator() as sim:
            state=sim.call(op='init',seed=[seed&65535,2026,1206,8]); choices=0
            while not state['ended']:
                pending=[]
                for i,view in enumerate(state['views']):
                    side=f'p{i+1}'; c.observe(side,view['log'],view['request'],path.stem,'selfplay')
                    if view['request'] and not view['request'].get('wait'):
                        pending.append((side,players[i].choose(c.trackers[side],view['request']).command))
                if not pending or choices>5000: raise RuntimeError('Self-play reconstruction failed')
                for side,command in pending: state=sim.call(op='choose',side=side,choice=command); choices+=1
            path.write_bytes(gzip.compress(json.dumps(dict(seed=seed,winner=state['winner'],turns=state['turn'],completed=True,rows=c.rows),default=list,separators=(',',':')).encode()))
        selected=c.sample(min(25,1000-len(rows))); rows.extend(selected)
        sources.append(dict(source='selfplay',path=str(path.relative_to(ROOT)),sha256=digest(path),positions=len(selected),completed=True))
        if len(rows)==1000:break
    assert len(rows)==1000,'Insufficient completed self-play positions'
    records=json.loads((ROOT/'runs/datasets/replays_full_pool_v2/sources.json').read_text())['records']
    heldout=records[int(.9*len(records)):]
    heldout=sorted(heldout,key=lambda r:hashlib.sha256(r['id'].encode()).hexdigest())
    for record in heldout:
        path=Path(record['snapshot']); data=json.loads(gzip.decompress(path.read_bytes()))
        assert data['strict_validation']['passed']; c=Collector()
        for d in data['decisions']: c.observe(d['player'],d['publicLog'],d['request'],record['id'],'replay')
        selected=c.sample(min(25,2000-len(rows))); rows.extend(selected)
        sources.append(dict(source='replay',battle_id=record['id'],path=str(path),sha256=digest(path),positions=len(selected),split='test',completed=True))
        if len(rows)==2000:break
    assert len(rows)==2000 and len({r['id'] for r in rows})==2000
    temp=target.with_suffix('.tmp.gz')
    with gzip.open(temp,'wt') as stream:
        for i,row in enumerate(rows):
            row['index']=i; row['search_seed']=910000+i
            stream.write(json.dumps(row,default=list,separators=(',',':'))+'\n')
    temp.replace(target)
    report=dict(finished=True,positions=2000,selfplay_positions=1000,replay_positions=1000,
                replay_split='test, excluded from checkpoint training',selection='SHA256 position IDs, maximum25 per completed battle; frozen before labels',
                labels_budget_ms=10000,candidate_budget_ms=500,worlds=4,native_threads=1,
                hidden_truth_in_input=False,positions_sha256=digest(target),sources=sources)
    atomic(manifest,report);return report
