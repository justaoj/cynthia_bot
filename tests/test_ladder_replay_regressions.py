"""Historical public-state regressions; missing private requests never pass search gates."""
import json
from pathlib import Path
import pytest
from cynthia.engine.ability_effects_v108 import AbilityMovesTracker
from scripts.prepare_ladder_regressions import active_facts
FIXTURES=Path(__file__).parent/'fixtures/ladder_regressions'
CASES=[json.loads(p.read_text()) for p in sorted(FIXTURES.glob('*_turn*.json'))]

@pytest.mark.parametrize('case',CASES,ids=lambda c:c['id'])
def test_exact_historical_public_information_and_no_future_opponent_reveals(case):
 t=AbilityMovesTracker(case['own_side']);t.feed(case['public_prefix']);foe='p2' if t.own=='p1' else 'p1'
 assert t.turn==case['turn']
 assert active_facts(t,t.own)==case['own_active_public_facts']
 assert active_facts(t,foe)==case['opponent_public_facts']
 assert t.snapshot()['weather_turns_elapsed']==case['weather_turns_elapsed']
 assert not case['eligible_for_full_search_regression_gate'] and not case['exact_private_request_available']


def test_requested_boundaries_keep_saturation_substitute_and_life_orb_facts():
 by={(c['replay'],c['turn']):c for c in CASES}
 assert len(CASES)==13
 for turn in (1,2,3,4):
  c=by['gen9randombattle-2726020274',turn]
  assert 'psyshock' not in c['opponent_public_facts']['revealed_moves']
 for turn in (11,12,13):
  c=by['gen9randombattle-2726020274',turn]
  assert c['opponent_public_facts']['boosts']=={'spa':6,'spd':6}
  assert not c['own_active_public_facts']['substitute']
  assert c['historical_actual_action']=={'kind':'move','name':'Substitute'}
 c=by['gen9randombattle-2726032344',18]
 assert c['own_active_public_facts']['species']=='Araquanid' and c['own_active_public_facts']['hp']==129
 assert c['opponent_public_facts']['item']=='lifeorb' and c['opponent_public_facts']['hp']==71
 assert c['historical_actual_action']['name'].startswith('Pawmot,')
 for turn in (9,10,11,12):
  c=by['gen9randombattle-2726023591',turn]
  assert c['weather']=='sandstorm' and c['weather_turns_elapsed']==turn-8

@pytest.mark.parametrize('case',CASES,ids=lambda c:c['id'])
def test_full_search_choice_requires_original_private_request(case):
 if not case['exact_private_request_available']:pytest.skip('Original private-own request and exact historical belief state are unavailable; gate remains blocked')
 raise AssertionError('A newly recovered exact case must be wired into native search before qualifying')
