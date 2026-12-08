import copy
from functools import lru_cache
from scripts.probe_bench_conversion_v48 import probe
from cynthia.engine.conditional_recovery_v48 import ConditionalRecoveryTracker,correct_conditional_recovery
from cynthia.engine.worlds import World
from cynthia.client.worker import restore,policy_snapshot
from cynthia.battle.borrowed_items_v32 import BorrowedMovesTracker


@lru_cache(maxsize=1)
def actual_case():return probe('regenerator')


def public_case():
 row=actual_case()
 t=ConditionalRecoveryTracker('p1');old=BorrowedMovesTracker('p1')
 for tracker in (t,old):tracker.feed(row['public_log']);tracker.update_request(row['own_request'])
 ex=row['examples'][0];mon=copy.deepcopy(ex['parent']);w=World({'sides':[{}, {'active_index':1,'pokemon':[mon,{'id':'kingambit','hp':100,'ability':'defiant'}]}]},ex['world_seed'],{},sampled_sets=ex['sampled_sets'])
 return row,t,old,w


def test_actual_unconfirmed_mienshao_recovers_only_in_sampled_regenerator_world():
 row,t,old,w=public_case();assert not t.inference.appearance_confirmed['p2'] and not t.public_mechanics['bench_recovery'];before=t.snapshot();plain=old.snapshot();left=copy.deepcopy(before);left.pop('public_mechanics');plain.pop('public_mechanics');assert left==plain
 assert w.frame['sides'][1]['pokemon'][0]['hp_interval'][1]<row['examples'][0]['actual_label']['hp']
 direct=correct_conditional_recovery(copy.deepcopy(w),t);restored=correct_conditional_recovery(copy.deepcopy(w),restore(policy_snapshot(t)));assert direct.frame==restored.frame
 mon=direct.frame['sides'][1]['pokemon'][0];assert mon['hp_interval'][0]<=row['examples'][0]['actual_label']['hp']<=mon['hp_interval'][1];assert t.snapshot()==before
 assert correct_conditional_recovery(copy.deepcopy(direct),t).frame==direct.frame


def test_illusion_active_reckless_and_disabled_worlds_preserve_parent():
 _,t,_,w=public_case()
 for mode in ['illusion','active','reckless','disabled','gas']:
  candidate=copy.deepcopy(w);tracker=copy.deepcopy(t)
  if mode=='illusion':candidate.sampled_sets[-1]['ability']='illusion'
  if mode=='active':candidate.frame['sides'][1]['active_index']=0
  if mode=='reckless':candidate.frame['sides'][1]['pokemon'][0]['ability']='reckless'
  if mode=='disabled':tracker.conditional_items_disabled=True
  if mode=='gas':tracker.public_mechanics['recovery_gas_seen']=True
  before=copy.deepcopy(candidate.frame);correct_conditional_recovery(candidate,tracker);assert candidate.frame==before


def test_reentry_faint_suppression_and_ability_changes_drop_or_block_exit_fact():
 for effect in ['|-start|p2a: Mienshao|Gastro Acid','|-endability|p2a: Mienshao|Regenerator','|-ability|p2a: Mienshao|Truant|[from] move: Skill Swap','|-ability|p1a: Weezing|Neutralizing Gas']:
  t=ConditionalRecoveryTracker('p1');t.feed('|start\n|switch|p1a: Weezing|Weezing|100/100\n|switch|p2a: Mienshao|Mienshao, L83|28/100\n'+effect+'\n|switch|p2a: Kingambit|Kingambit|100/100')
  w=public_case()[3];before=copy.deepcopy(w.frame);correct_conditional_recovery(w,t);assert w.frame==before
 _,t,_,_=public_case();assert t.public_mechanics['conditional_bench_recovery'];t.feed('|switch|p2a: Mienshao|Mienshao, L83|60/100');assert 'Mienshao' not in t.public_mechanics['conditional_bench_recovery']
