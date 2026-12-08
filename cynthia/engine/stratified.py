"""Systematic active-set sampling with a shared nuisance bench per decision.

Only public evidence and the player's own private request enter this policy.
It reduces Monte Carlo variation from resampling unrelated hidden bench sets.
"""
import copy
from .mechanics import MechanicsFloor,build_world,prepare_tracker
from .worlds import canonical,priors
from cynthia.beliefs.evidence import original_set_evidence


def systematic_indices(weights,n,offset):
    if not weights or n<1 or not 0<=offset<1:raise ValueError('Invalid systematic resampling input')
    total=sum(weights)
    if total<=0 or any(w<0 for w in weights):raise ValueError('Weights must be nonnegative with positive mass')
    result=[];index=0;cumulative=weights[0]/total
    for k in range(n):
        target=(k+offset)/n
        while index<len(weights)-1 and target>=cumulative:
            index+=1;cumulative+=weights[index]/total
        result.append(index)
    return result


class StratifiedFloor(MechanicsFloor):
    def choose(self,tracker,request):
        self._common_team=None;self._pool=None;self._plan=[];self._index=0;self._used=[]
        result=super().choose(tracker,request)
        self.last_diagnostics['sampling']='systematic active posterior; common sampled bench'
        self.last_diagnostics['active_set_indices']=list(getattr(self,'_used',[]))
        return result

    def build_world(self,tracker,request,seed):
        if getattr(self,'_common_team',None) is None:
            original=build_world(tracker,request,seed);self._common_team=copy.deepcopy(original.sampled_sets);self._used=[];self._index=0
            prepared,_=prepare_tracker(tracker,seed);foe='p2' if tracker.own=='p1' else 'p1';side=prepared.sides[foe]
            active=side.pokemon[side.active];active_key=canonical(active.original_species if active.transformed and active.original_species else active.species)
            world_active=original.frame['sides'][1]['pokemon'][original.frame['sides'][1]['active_index']]
            # Unresolved active Illusion and Transform keep the existing explicit
            # branch rather than accidentally mixing identities in a posterior.
            if active.transformed or canonical(world_active['id'])!=active_key:
                self._pool=[];return original
            conditional=copy.copy(prepared);conditional.appearance_confirmed={**prepared.appearance_confirmed,foe:True}
            entries=priors().posterior(active_key,original_set_evidence(conditional,foe,side.active))
            self._pool=[candidate for candidate,_ in entries];self._active_key=active_key
            self._plan=systematic_indices([weight for _,weight in entries],self.worlds,self.rng.random()) if entries else []
        if not self._pool:return build_world(tracker,request,seed,self._common_team)
        index=self._plan[min(self._index,len(self._plan)-1)];self._index+=1;self._used.append(index)
        team=[copy.deepcopy(self._pool[index]) if canonical(candidate['species'])==self._active_key else copy.deepcopy(candidate) for candidate in self._common_team]
        return build_world(tracker,request,seed,team)
