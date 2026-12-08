from types import SimpleNamespace
import pytest
from cynthia.engine.ladder_time import TimerBank,ladder_cap,visit_gap,LadderFloor
from cynthia.engine.snow_state_v130 import SnowAbilityDamageFloor
from cynthia.engine.time_manager import TimeManager

@pytest.mark.parametrize('bank,cap',[(150,8000),(100,8000),(50,4000),(1,80),(0,0),(-1,0)])
def test_exact_bank_ceiling(bank,cap):assert ladder_cap(bank)==cap

def test_private_clock_is_conservative_and_ignores_chat():
 b=TimerBank();assert b.remaining(now=0)==60
 b.spent(7);b.observe('|c|opponent|Time left: 150 sec this turn | 150 sec total',now=10);assert b.remaining(now=10)==50
 b.observe('|inactive|Time left: 120 sec this turn | 90 sec total',now=20)
 assert b.remaining(now=22)==76

def test_gap_boundary():
 assert visit_gap({'a':.56,'b':.44})<.15
 assert visit_gap({'a':1.})==1

def test_close_decision_extends_on_identical_worlds_and_keeps_probe(monkeypatch):
 from cynthia.battle.actions import Action
 import cynthia.engine.ladder_time as m
 actions=[Action('move 1','tackle'),Action('move 2','splash')];seen=[]
 monkeypatch.setattr(m,'legal_actions',lambda r:actions)
 def fake(self,t,r):
  seed=self.rng.getrandbits(32);seen.append((seed,self.time.budget_ms));i=len(seen)
  self.last_diagnostics={'shares':{'move 1':.54 if i==1 else .2,'move 2':.46 if i==1 else .8},'native_ms_requested':self.time.budget_ms-2,'native_visits':20,'world_seeds':[seed]}
  return actions[0 if i==1 else 1]
 monkeypatch.setattr(SnowAbilityDamageFloor,'choose',fake)
 p=LadderFloor(budget_ms=8000,seed=5);t=SimpleNamespace(remaining_seconds=150)
 assert p.choose(t,{}).command=='move 2'
 assert len(seen)==2 and seen[0][0]==seen[1][0]
 assert p.last_diagnostics['native_ms_requested']<=p.last_diagnostics['ladder_cap_ms']
 assert p.time.budget_ms==8000

def test_forced_choice_uses_short_budget(monkeypatch):
 import cynthia.engine.ladder_time as m
 from cynthia.battle.actions import Action
 monkeypatch.setattr(m,'legal_actions',lambda r:[Action('switch 2'),Action('switch 3')])
 def fake(self,t,r):
  assert self.time.budget_ms<=250;self.last_diagnostics={'shares':{'switch 2':.51,'switch 3':.49},'native_ms_requested':100};return Action('switch 2')
 monkeypatch.setattr(SnowAbilityDamageFloor,'choose',fake)
 p=LadderFloor();p.choose(SimpleNamespace(remaining_seconds=150),{'forceSwitch':[True]})
 assert not p.last_diagnostics['ladder_extended']

def test_shared_client_deadline_limits_extension_even_with_a_full_timer_bank(monkeypatch):
 import cynthia.engine.ladder_time as m
 from cynthia.battle.actions import Action
 clock={'now':100.};seen=[]
 monkeypatch.setattr(m.time,'monotonic',lambda:clock['now'])
 monkeypatch.setattr(m.time,'perf_counter',lambda:clock['now'])
 actions=[Action('move 1','tackle'),Action('move 2','splash')]
 monkeypatch.setattr(m,'legal_actions',lambda r:actions)
 def search(self,t,r):
  duration=self.time.budget_ms;seen.append(duration);clock['now']+=duration/1000
  self.last_diagnostics={'shares':{'move 1':.52,'move 2':.48},'native_ms_requested':duration-2,'world_seeds':[self.rng.getrandbits(32)]}
  return actions[0]
 monkeypatch.setattr(SnowAbilityDamageFloor,'choose',search)
 p=LadderFloor();p.choose(SimpleNamespace(remaining_seconds=150,policy_deadline_monotonic=104.),{})
 assert len(seen)==2 and seen[0]==2000 and seen[1]<=1250
 assert clock['now']<=103.25 and p.last_diagnostics['ladder_deadline_remaining_ms']>=750
 assert p.last_diagnostics['ladder_cap_ms']==8000

def test_expired_ipc_budget_returns_without_starting_native_search(monkeypatch):
 import cynthia.engine.ladder_time as m
 from cynthia.battle.actions import Action
 monkeypatch.setattr(m.time,'monotonic',lambda:100.)
 actions=[Action('move 1','tackle'),Action('move 2','splash')];monkeypatch.setattr(m,'legal_actions',lambda r:actions)
 def forbidden(*a):raise AssertionError('Native search must not start after shared reserve is exhausted')
 monkeypatch.setattr(SnowAbilityDamageFloor,'choose',forbidden)
 p=LadderFloor();p.fallback=SimpleNamespace(choose=lambda *a:actions[0])
 assert p.choose(SimpleNamespace(remaining_seconds=150,policy_deadline_monotonic=100.1),{}).command=='move 1'
 assert p.last_diagnostics['native_ms_requested']==0 and 'reserve' in p.last_diagnostics['fallback_reason']
