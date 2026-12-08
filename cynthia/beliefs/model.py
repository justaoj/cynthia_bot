"""Original discrete empirical beliefs. Contradictions remain explicit."""
import json
import math
import random
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Evidence:
    moves: set = field(default_factory=set)
    item: str | None = None
    ability: str | None = None
    tera_type: str | None = None
    speed_min: float = 0
    speed_max: float = math.inf
    # Precomputed simulator/engine likelihoods can be supplied without coupling beliefs to search.
    likelihoods: dict = field(default_factory=dict)
    absent_residual_items: set = field(default_factory=set)


def speed(candidate):
    # Speed bounds require dex-derived base stats, supplied by the data export.
    return candidate.get('speed')


class Beliefs:
    def __init__(self, data):
        self.data=data

    @classmethod
    def load(cls,path):return cls(json.loads(Path(path).read_text()))

    def posterior(self, species, evidence=None):
        evidence=evidence or Evidence();entries=self.data['species'].get(species,{}).get('sets',[])
        weighted=[]
        for candidate in entries:
            valid=evidence.moves.issubset(candidate['moves'])
            for field in ('item','ability','tera_type'):
                observed=getattr(evidence,field)
                if observed is not None:valid &= candidate[field]==observed
            s=speed(candidate)
            if s is not None:valid &= evidence.speed_min<=s<=evidence.speed_max
            if valid:
                key='|'.join([candidate['species'],candidate['item'],candidate['ability'],','.join(candidate['moves']),candidate['tera_type']])
                likelihood=evidence.likelihoods.get(key,1.)
                if candidate['item'] in evidence.absent_residual_items:likelihood*=.05
                weighted.append((candidate,float(candidate['count'])*max(0.,likelihood)))
        total=sum(w for _,w in weighted)
        return [(c,w/total) for c,w in weighted] if total else []

    def sample(self, species, evidence, rng):
        entries=self.posterior(species,evidence)
        if not entries:raise ValueError('No candidate satisfies evidence for '+species)
        return rng.choices([c for c,_ in entries],weights=[w for _,w in entries],k=1)[0]

    def sample_team(self, revealed, rng=None):
        rng=rng or random.Random()
        type_caps={t:max(map(int,hist)) for t,hist in self.data.get('type_counts',{}).items()}
        weak_caps={t:max(map(int,hist)) for t,hist in self.data.get('weakness_counts',{}).items()}
        def allowed(team,candidate):
            if candidate.get('base_species',candidate['species']) in {x.get('base_species',x['species']) for x in team}:return False
            for field,caps in (('types',type_caps),('weaknesses',weak_caps)):
                for kind in candidate.get(field,[]):
                    if 1+sum(kind in x.get(field,[]) for x in team)>caps.get(kind,6):return False
            return True
        for attempt in range(100):
            team=[self.sample(s,e,rng) for s,e in revealed.items()]
            available={s:e['count'] for s,e in self.data['species'].items() if s not in revealed}
            tries=0
            while len(team)<6 and available and tries<500:
                tries+=1
                species=rng.choices(list(available),weights=list(available.values()),k=1)[0]
                del available[species]
                candidate=self.sample(species,Evidence(),rng)
                if allowed(team,candidate):team.append(candidate)
            if len(team)==6:return team
        raise ValueError('Could not sample a team consistent with observed empirical caps')
