from cynthia.client.main import Client
from cynthia.engine.snow_state_v130 import SnowAbilityDamageFloor
from cynthia.engine.ability_effects_v108 import AbilityDamageFloor
from cynthia.eval.promotion import evaluate_external

def test_default_client_uses_complete_corrected_floor(tmp_path):
 client=Client('ws://127.0.0.1:8000/showdown/websocket','cynthia_local',results=tmp_path/'result.csv')
 assert isinstance(client.policy,SnowAbilityDamageFloor) and isinstance(client.policy,AbilityDamageFloor)
 assert client.search_config=={'budget_ms':500,'worlds':4,'adaptive':False,'choice':'argmax'}
 assert client.native_target.endswith('/runs/engine/versions/struggle_pr29') and client.processes==1

def test_opponent_failure_and_damage_exactness_are_not_cynthia_failures():
 r={'complete':True,'games':400,'paired_seeds':True,'sides_swapped':True,'source_unchanged':True,'equal_compute_verified':True,'score':.5125,'ci95_paired':[.4675,.5575],'crashes':1,'cynthia_process_crashes':0,'opponent_search_failure_attempts':1,'damage_exact_rate':.4633}
 assert evaluate_external(r)['floor_reached']
 r['candidate_decision_timeouts']=1;assert not evaluate_external(r)['valid_400_game_evidence']
 r['candidate_decision_timeouts']=0;r.update(score=.56,ci95_paired=[.515,.605]);assert evaluate_external(r)['better_than_foulplay']
