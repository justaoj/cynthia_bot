import copy,json
from pathlib import Path
from cynthia.engine.supported_damage_v60 import SupportedDamageMemory
from cynthia.engine.conditional_damage_v20 import ConditionalDamageMemory,damage_likelihood
from cynthia.engine.worlds import priors

def pending():return copy.deepcopy(json.loads((Path(__file__).parent/'fixtures/native_abstention_v60.json').read_text())['pending'])

def test_actual_native_counterexample_is_retained_as_abstention_without_widening_interval():
 old=ConditionalDamageMemory();new=SupportedDamageMemory();old.pending=pending();new.pending=pending();old._finish();new._finish();obs=old.history['chiyu'][0]
 assert set(obs['factors'].values())=={.02} and obs['damage']==188 and not new.history
 assert new.abstention_count==1 and new.abstentions[0]['factors']==obs['factors'] and new.abstentions[0]['predicted_normal_maxima_ranges']==obs['predicted_normal_maxima_ranges']


def test_repeated_unexplained_hits_cannot_flatten_informative_posterior_odds():
 old=ConditionalDamageMemory();new=SupportedDamageMemory();a,b=priors().data['species']['chiyu']['sets'][:2]
 from cynthia.engine.damage_evidence_v10 import candidate_key
 observation={'factors':{candidate_key(a):1.,candidate_key(b):.02}}
 for memory in (old,new):memory.history={'chiyu':[copy.deepcopy(observation)]}
 for _ in range(10):
  for memory in (old,new):memory.pending=pending();memory._finish()
 assert damage_likelihood(a,new.history['chiyu'])/damage_likelihood(b,new.history['chiyu'])==50
 assert damage_likelihood(a,old.history['chiyu'])==damage_likelihood(b,old.history['chiyu'])
 assert new.abstention_count==10


def test_informative_native_observation_is_preserved_exactly():
 old=ConditionalDamageMemory();new=SupportedDamageMemory()
 for memory in (old,new):memory.pending=pending();memory.pending['damage']=210;memory._finish()
 assert set(old.history['chiyu'][0]['factors'].values())=={1.,.02}
 assert new.history==old.history and new.abstention_count==0


def test_new_battle_resets_abstentions_and_history():
 memory=SupportedDamageMemory();memory.pending=pending();memory._finish();assert memory.abstention_count==1;memory.feed('|start');assert memory.pending is None and not memory.history and memory.abstention_count==0 and not memory.abstentions
