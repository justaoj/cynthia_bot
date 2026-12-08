import copy
from types import SimpleNamespace
from poke_engine import generate_instructions
from cynthia.battle.tracker import Tracker
from cynthia.client.worker import policy_snapshot,restore
from cynthia.engine.mechanics import MechanicsTracker,correct_frame,convert_mechanics
from cynthia.engine.worlds import World,blank


def fixture():
    tracker=MechanicsTracker('p1')
    tracker.feed('|switch|p1a: Eevee|Eevee|100/160\n|switch|p2a: Pikachu|Pikachu|50/100\n|turn|1')
    own=blank();own.update(id='eevee',name='Eevee',hp=100,maxhp=160,moves=[{'id':'splash'}],volatiles={})
    foe=blank();foe.update(id='pikachu',name='Pikachu',hp=51,maxhp=101,moves=[{'id':'splash'}],volatiles={})
    frame={'sides':[{'pokemon':[own],'active_index':0},{'pokemon':[foe],'active_index':0}]}
    return tracker,World(frame,7,{}),{}


def test_no_resurrection_of_inactive_consumed_or_removed_item():
    tracker,world,request=fixture()
    tracker.feed('|-ability|p2a: Pikachu|Static\n|-enditem|p2a: Pikachu|Light Ball\n|switch|p2a: Raichu|Raichu|100/100')
    bench=world.frame['sides'][1]['pokemon'][0];bench['item']='lightball';bench['ability']='lightningrod'
    active=copy.deepcopy(bench);active.update(id='raichu',name='Raichu');world.frame['sides'][1]['pokemon'].append(active);world.frame['sides'][1]['active_index']=1
    projected=correct_frame(world,tracker,request).frame['sides'][1]['pokemon'][0]
    assert projected['item']=='' and projected['ability']=='static'


def test_public_percentage_is_projected_inside_ceil_display_bin():
    tracker,world,request=fixture()
    result=correct_frame(world,tracker,request).frame['sides'][1]['pokemon'][0]
    assert result['hp']==50 and result['hp_interval']==[50,50]


def test_substitute_positive_hp_and_suppression_survive_projection():
    tracker,world,request=fixture();world.frame['sides'][0]['pokemon'][0]['volatiles']={'substitute':{},'abilitysuppressed':{}}
    native=convert_mechanics(correct_frame(world,tracker,request).frame)
    assert native.side_one.substitute_health==40
    assert 'gastroacid' in native.side_one.volatile_statuses


def test_wish_heals_at_next_end_of_turn_in_native_transition():
    tracker,world,request=fixture();tracker.feed('|move|p1a: Eevee|Wish|p1a: Eevee\n|turn|2')
    state=convert_mechanics(correct_frame(world,tracker,request).frame)
    assert state.side_one.wish==(1,80)
    for branch in generate_instructions(state,'splash','splash'):
        assert state.apply_instructions(branch).side_one.pokemon[0].hp==160
    tracker.feed('|turn|3');assert not tracker.public_mechanics['wish']


def test_toxic_progression_is_not_restarted_every_decision():
    tracker,world,request=fixture();tracker.feed('|-status|p1a: Eevee|tox\n|-damage|p1a: Eevee|90/160 tox|[from] psn\n|upkeep\n|-damage|p1a: Eevee|70/160 tox|[from] psn\n|upkeep')
    world.frame['sides'][0]['pokemon'][0]['status']='tox'
    state=convert_mechanics(correct_frame(world,tracker,request).frame)
    assert state.side_one.side_conditions.toxic_count==2
    for branch in generate_instructions(state,'splash','splash'):
        assert state.apply_instructions(branch).side_one.pokemon[0].hp==70


def test_rest_has_two_full_sleep_actions_then_wakes():
    tracker,world,request=fixture();tracker.feed('|move|p1a: Eevee|Rest|p1a: Eevee\n|-status|p1a: Eevee|slp|[from] move: Rest\n|turn|2')
    world.frame['sides'][0]['pokemon'][0]['status']='slp'
    for expected in [3,2,1]:
        state=convert_mechanics(correct_frame(world,tracker,request).frame)
        assert state.side_one.pokemon[0].rest_turns==expected
        for branch in generate_instructions(state,'splash','splash'):
            after=state.apply_instructions(branch).side_one.pokemon[0]
            assert str(after.status).lower()==('none' if expected==1 else 'sleep')
        tracker.feed('|cant|p1a: Eevee|slp')


def test_nonrest_sleep_remembers_observed_failed_actions():
    tracker,world,request=fixture();tracker.feed('|-status|p1a: Eevee|slp\n|cant|p1a: Eevee|slp\n|cant|p1a: Eevee|slp')
    world.frame['sides'][0]['pokemon'][0]['status']='slp'
    state=convert_mechanics(correct_frame(world,tracker,request).frame)
    assert state.side_one.pokemon[0].sleep_turns==2 and not state.side_one.pokemon[0].rest_turns


def test_context_survives_worker_roundtrip_without_changing_core_tracker():
    tracker,world,request=fixture();tracker.feed('|move|p1a: Eevee|Wish|p1a: Eevee\n|turn|2')
    restored=restore(policy_snapshot(tracker))
    assert restored.public_mechanics==tracker.public_mechanics
    assert correct_frame(world,restored,request).frame['sides'][0]['wish']==(1,80)
    base=Tracker('p1');text='|switch|p1a: Eevee|Eevee|100/160\n|switch|p2a: Pikachu|Pikachu|50/100\n|turn|1\n|move|p1a: Eevee|Wish|p1a: Eevee\n|turn|2';base.feed(text)
    snapshot=tracker.snapshot();snapshot.pop('public_mechanics');assert snapshot==base.snapshot()


def test_future_sight_source_and_turn_counter():
    tracker,world,request=fixture();tracker.feed('|move|p1a: Eevee|Future Sight|p2a: Pikachu\n|turn|2')
    state=convert_mechanics(correct_frame(world,tracker,request).frame)
    assert state.side_two.future_sight==(2,'0')


def test_toxic_ticks_advance_without_residual_damage_message():
    tracker,world,request=fixture();tracker.feed('|-status|p1a: Eevee|tox\n|upkeep\n|turn|2\n|upkeep')
    world.frame['sides'][0]['pokemon'][0]['status']='tox'
    state=convert_mechanics(correct_frame(world,tracker,request).frame)
    assert state.side_one.side_conditions.toxic_count==2


def test_transform_copies_sampled_target_stats_types_and_ability():
    tracker,world,request=fixture();own=tracker.sides['p1'].pokemon['Eevee'];own.transformed=True;own.original_species='Ditto';own.species='Pikachu'
    target=world.frame['sides'][1]['pokemon'][0];target.update(types=['Electric'],ability='static',weightkg=6,stats={'atk':123,'def':90,'spa':80,'spd':90,'spe':200})
    corrected=correct_frame(world,tracker,request).frame['sides'][0]['pokemon'][0]
    assert corrected['types']==['Electric'] and corrected['base_types']==['Electric']
    assert corrected['stats']==target['stats'] and corrected['ability']=='static'
    assert corrected['maxhp']==160 and corrected['hp']==100


def test_toxic_orb_does_not_tick_on_activation_turn():
    tracker,world,request=fixture();tracker.feed('|-status|p1a: Eevee|tox|[from] item: Toxic Orb\n|upkeep\n|turn|2')
    assert tracker.public_mechanics['pokemon']['p1:Eevee']['toxic_ticks']==0
    tracker.feed('|upkeep\n|turn|3');assert tracker.public_mechanics['pokemon']['p1:Eevee']['toxic_ticks']==1


def test_wish_expires_before_post_residual_replacement_request():
    tracker,world,request=fixture();tracker.feed('|move|p1a: Eevee|Wish|p1a: Eevee\n|upkeep\n|turn|2\n|faint|p1a: Eevee\n|upkeep')
    assert not tracker.public_mechanics['wish']


def test_impossible_inactive_appearance_is_attached_to_illusion_hypothesis():
    from cynthia.engine.mechanics import prepare_tracker
    from cynthia.engine.worlds import effective_mon,canonical
    tracker=MechanicsTracker('p1');tracker.feed('|switch|p2a: Entei|Entei, L80|100/100\n|move|p2a: Entei|Flamethrower|p1a: Eevee\n|switch|p2a: Electivire|Electivire, L85|100/100')
    prepared,resolved=prepare_tracker(tracker,12)
    assert resolved and resolved[0]['apparent']=='Entei'
    source=prepared.sides['p2'];inferred=next(m for m in source.pokemon.values() if m.name.startswith('inferred:'))
    assert canonical(inferred.species) in {'zoroark','zoroarkhisui'} and 'flamethrower' in inferred.moves
    assert 'flamethrower' not in effective_mon(source,'Entei').moves
    assert tracker.sides['p2'].identity_history  # Original tracker remains intact.


def test_inactive_battle_bond_history_uses_correct_prior_species():
    from cynthia.engine.mechanics import prepare_tracker
    from cynthia.engine.worlds import effective_mon
    tracker=MechanicsTracker('p1');tracker.feed('|switch|p2a: Greninja|Greninja, L80|100/100\n|-ability|p2a: Greninja|Battle Bond|boost\n|move|p2a: Greninja|Gunk Shot|p1a: Eevee\n|switch|p2a: Eevee|Eevee|100/100')
    prepared,_=prepare_tracker(tracker,12)
    assert effective_mon(prepared.sides['p2'],'Greninja').species=='Greninja-Bond'
