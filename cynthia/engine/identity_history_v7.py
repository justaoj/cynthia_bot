"""Separate public-only inference view; core Tracker remains untouched.

An original move absent from the conservative legal learnset union of every
modeled Illusion form identifies a supported displayed species. Historical,
pre-evolution and event moves are included in that union; empirical pool
absence alone is never evidence that an Illusion form cannot know a move. A shadow public tracker may then retain
its observations across switches. Calibration/holdout and strength gates are
required before use. Simulator truth is never accepted by this module.
"""
import copy,json
from functools import lru_cache
from pathlib import Path
from cynthia.battle.tracker import Tracker,to_id
from cynthia.beliefs.model import Evidence
from cynthia.client.worker import policy_snapshot,restore
from .worlds import canonical,priors
from .choice_context_v5 import ChoiceTracker,ChoiceBayesFloor

@lru_cache(maxsize=1)
def illusion_legal_moves():
    data=json.loads((Path(__file__).resolve().parents[2]/'data/illusion_legal_moves_gen9.json').read_text())
    if not data.get('union'):raise ValueError('Missing conservative Illusion legal support')
    return frozenset(data['union'])


BORROWED={'mimic','sketch','transform','copycat','metronome','assist','instruct'}


class IdentityTracker(ChoiceTracker):
    def __init__(self,side):
        super().__init__(side);self.inference=Tracker(side);self.identity_notes=[];self.identity_disabled=False;self.identity_disable_reason='';self.identity_entries={'p1':0,'p2':0}

    def update_request(self,request):
        super().update_request(request)
        if hasattr(self,'inference'):self.inference.update_request(request)

    def line(self,line):
        super().line(line)
        if not line.startswith('|request|'):self.inference.line(line)
        if not line.startswith('|'):return
        parts=line.split('|')[1:];event,args=parts[0],parts[1:]
        if not args:return
        if event in {'switch','drag'} and args[0][:2] in self.identity_entries:self.identity_entries[args[0][:2]]+=1
        if event=='move' and len(args)>1 and to_id(args[1]) in {'lunardance','healingwish','mimic','sketch'}:
            self.identity_disabled=True;self.identity_disable_reason='Unsupported public PP reset or permanent move modification'
        if event=='replace' and args[0][:2]!=self.own:
            sid=args[0][:2];mon=self.inference.sides[sid].pokemon.get(self.inference.sides[sid].active)
            previous=next((n for n in reversed(self.identity_notes) if n['side']==sid and n['entry']==self._entry_key(sid)),None)
            if previous and mon and canonical(mon.species)!=previous['species']:
                self.identity_disabled=True;self.identity_disable_reason='Public replacement contradicted an inferred appearance'
        if self.identity_disabled or event!='move' or len(args)<2 or '[from]' in line:return
        sid=args[0][:2]
        if sid==self.own or sid not in self.inference.sides or self.inference.appearance_confirmed.get(sid,False):return
        side=self.inference.sides[sid];mon=side.pokemon.get(side.active)
        if not mon or mon.transformed or mon.temporary_ability:return
        moves=set(self.inference.appearance_moves.get(sid,{}))-{'struggle'}
        if not moves or moves&BORROWED:return
        species=canonical(mon.species);b=priors();evidence=Evidence(moves=moves)
        if b.posterior(species,evidence) and not moves.issubset(illusion_legal_moves()):
            self.inference.appearance_confirmed[sid]=True
            self.identity_notes.append({'side':sid,'name':mon.name,'species':species,'moves':sorted(moves),'turn':self.turn,'entry':self._entry_key(sid),'basis':'Displayed species supported; an original move is absent from conservative legal support for every modeled Illusion form'})

    def _entry_key(self,sid):
        return self.identity_entries.get(sid,0)

    def snapshot(self):
        snapshot=super().snapshot();memo=snapshot['public_mechanics']
        memo['inferred_public_state']=copy.deepcopy(policy_snapshot(self.inference))
        memo['identity_inferences']=copy.deepcopy(self.identity_notes)
        memo['identity_inference_disabled']=self.identity_disabled
        memo['identity_disable_reason']=self.identity_disable_reason
        return snapshot


def inference_view(tracker):
    memo=getattr(tracker,'public_mechanics',{})
    if getattr(tracker,'identity_disabled',memo.get('identity_inference_disabled',False)):return tracker
    if hasattr(tracker,'inference'):view=copy.copy(tracker.inference)
    elif memo.get('inferred_public_state'):view=restore(memo['inferred_public_state'])
    else:return tracker
    view.public_mechanics={k:v for k,v in memo.items() if k not in {'inferred_public_state','identity_inferences','identity_inference_disabled','identity_disable_reason'}}
    view.turn_moves=list(getattr(tracker,'turn_moves',[]));view.remaining_seconds=getattr(tracker,'remaining_seconds',None)
    return view


class IdentityBayesFloor(ChoiceBayesFloor):
    def choose(self,tracker,request):
        self._identity_view_cache=None;self._identity_cache_active=True
        try:action=super().choose(tracker,request)
        finally:self._identity_view_cache=None;self._identity_cache_active=False
        memo=getattr(tracker,'public_mechanics',{});self.last_diagnostics.update(identity_inferences=len(getattr(tracker,'identity_notes',memo.get('identity_inferences',[]))),identity_inference_disabled=getattr(tracker,'identity_disabled',memo.get('identity_inference_disabled',False)))
        return action

    def build_world(self,tracker,request,seed):
        active=getattr(self,'_identity_cache_active',False)
        view=getattr(self,'_identity_view_cache',None) if active else None
        if view is None:
            view=inference_view(tracker)
            if active:self._identity_view_cache=view
        return super().build_world(view,request,seed)
