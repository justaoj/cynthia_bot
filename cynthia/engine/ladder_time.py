"""Ladder-only timing over the unchanged corrected floor and sampled worlds."""
import copy
import time
from cynthia.battle.actions import legal_actions
from cynthia.engine.snow_state_v130 import SnowAbilityDamageFloor
from cynthia.engine.time_manager import TimeManager

from cynthia.engine.ladder_clock import TimerBank,ladder_cap,visit_gap
from cynthia.client.decision_trace import merge_phases


class LadderFloor(SnowAbilityDamageFloor):
    def __init__(self,budget_ms=8000,worlds=4,seed=0,adaptive=False,choice='argmax'):
        if choice!='argmax':raise ValueError('Ladder policy uses argmax')
        super().__init__(budget_ms=budget_ms,worlds=worlds,seed=seed,adaptive=False,choice=choice)
        self.maximum_ms=min(8000,budget_ms);self.bank=TimerBank()
    def reset_episode(self):
        super().reset_episode();self.bank=TimerBank()
    def observe_public(self,text,own_side=None):
        before=self.damage_preprocess_ms;started=time.perf_counter()
        super().observe_public(text,own_side);self.bank.observe(text)
        self.damage_preprocess_ms+=max(0.,(time.perf_counter()-started)*1000-(self.damage_preprocess_ms-before))
    def choose(self,tracker,request):
        started=time.perf_counter();prepaid=self.damage_preprocess_ms
        bank=self.bank.remaining(getattr(tracker,'remaining_seconds',None));cap=ladder_cap(bank,self.maximum_ms)
        # The failed50-game run observed up to190ms beyond the old100ms
        # reserve, plus IPC. Keep the original8s/8% hard cap; spend less.
        safety=min(cap,max(25,min(750,int(cap*.10))))
        deadline=getattr(tracker,'policy_deadline_monotonic',None)
        def remaining_wall():
            local=cap-prepaid-(time.perf_counter()-started)*1000
            return min(local,(deadline-time.monotonic())*1000) if deadline is not None else local
        actions=legal_actions(request)
        if not actions:raise ValueError('No legal actions')
        forced=any(request.get('forceSwitch',[])) or any(p.get('reviving') for p in request.get('side',{}).get('pokemon',[]))
        if remaining_wall()<safety+8:
            self.last_diagnostics={'engine':'corrected_floor_ladder_time','native_ms_requested':0,'native_visits':0,'timer_bank_bound_seconds':bank,'timer_bank_source':self.bank.source,'ladder_cap_ms':cap,'ladder_safety_ms':safety,'ladder_total_ms':prepaid+(time.perf_counter()-started)*1000,'fallback_reason':'Insufficient time after IPC/safety reserve'}
            self.bank.spent(time.perf_counter()-started)
            return self.fallback.choose(tracker,request)
        probe=min(max(1,int(remaining_wall()-safety)),250 if forced else max(1,min(2000,cap//4)))
        original=self.time;rng_before=self.rng.getstate();phases=[]
        try:
            self.time=TimeManager(probe,False);action=super().choose(tracker,request);first=copy.deepcopy(self.last_diagnostics);phases.append(first)
            rng_after=self.rng.getstate();gap=visit_gap(first.get('shares',{}))
            elapsed_ms=(time.perf_counter()-started)*1000
            # An early native return cannot recycle its unspent nominal allowance.
            remaining=int(min(remaining_wall()-safety,cap-prepaid-first.get('native_ms_requested',0)-safety))
            extended=bool(not forced and len(actions)>1 and gap<.15 and remaining>=8 and first.get('shares'))
            if extended:
                # Same sampled worlds; the first pass is retained in the decision.
                self.rng.setstate(rng_before);self.time=TimeManager(remaining,False)
                action=super().choose(tracker,request);second=copy.deepcopy(self.last_diagnostics);phases.append(second)
                self.rng.setstate(rng_after)
                weights=[max(1,p.get('native_ms_requested',0)) for p in phases]
                keys=sorted(set().union(*(p.get('shares',{}) for p in phases)))
                scores={k:sum(w*p.get('shares',{}).get(k,0.) for w,p in zip(weights,phases))/sum(weights) for k in keys}
                if scores:action=next(a for a in actions if a.command==max(scores,key=scores.get))
            else:scores=first.get('shares',{})
            elapsed=time.perf_counter()-started
            self.last_diagnostics={**phases[-1],'engine':'corrected_floor_ladder_time','shares':scores,
                'native_ms_requested':sum(p.get('native_ms_requested',0) for p in phases),
                'native_visits':sum(p.get('native_visits',0) for p in phases),
                'world_errors':[e for p in phases for e in p.get('world_errors',[])],
                'timer_bank_bound_seconds':bank,'timer_bank_source':self.bank.source,'ladder_cap_ms':cap,
                'ladder_safety_ms':safety,'ladder_deadline_remaining_ms':(deadline-time.monotonic())*1000 if deadline is not None else None,
                'ladder_probe_ms':probe,'ladder_gap':gap,'ladder_extended':extended,'ladder_forced':forced,
                'ladder_total_ms':prepaid+elapsed*1000,'ladder_phase_native_ms':[p.get('native_ms_requested',0) for p in phases],
                'ladder_world_seeds':[p.get('world_seeds',[]) for p in phases],'configured_aggregate_budget_ms':cap}
            self.last_diagnostics.update(merge_phases(phases))
            self.bank.spent(elapsed);return action
        finally:self.time=original
