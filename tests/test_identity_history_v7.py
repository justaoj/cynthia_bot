import json
from cynthia.engine.identity_history_v7 import IdentityTracker,inference_view
from cynthia.battle.tracker import Tracker
from cynthia.client.worker import policy_snapshot,restore
from cynthia.eval.simulator import Simulator


def test_actual_public_revival_blessing_pp_survives_a_reappearance():
    with Simulator() as sim:
        state=sim.call(op='init',seed=[91,22,33,44],p1={'team':[{'species':'Pawmot','ability':'Iron Fist','moves':['revivalblessing','closecombat']},{'species':'Eevee','ability':'Run Away','moves':['splash']}]},p2={'team':[{'species':'Blissey','ability':'Natural Cure','moves':['softboiled']}]})
        for choice in ['move 1','switch 2','switch 2']:
            state=sim.call(op='choose',side='p1',choice=choice);state=sim.call(op='choose',side='p2',choice='move 1')
        view=state['views'][1];tracker=IdentityTracker('p2');tracker.feed(view['log']);tracker.update_request(view['request']);plain=Tracker('p2');plain.feed(view['log']);plain.update_request(view['request'])
        snapshot=tracker.snapshot();snapshot.pop('public_mechanics');assert snapshot==plain.snapshot()
        inferred=inference_view(tracker)
        assert tracker.identity_notes and inferred.sides['p1'].pokemon['Pawmot'].moves['revivalblessing']['pp']==0
        assert not tracker.sides['p1'].pokemon['Pawmot'].moves
        from cynthia.engine.identity_history_v7 import IdentityBayesFloor
        policy=IdentityBayesFloor(20,1,seed=0);world=policy.build_world(tracker,view['request'],0)
        pawmot=world.frame['sides'][1]['pokemon'][world.frame['sides'][1]['active_index']]
        assert next(m for m in pawmot['moves'] if m['id']=='revivalblessing')['pp']==0
        from poke_engine import monte_carlo_tree_search
        native=policy.convert_world(world);options=monte_carlo_tree_search(native,iterations=20,threads=1)
        assert not any(m.move_choice.startswith('revivalblessing') for m in options.side_two)
        restored=restore(policy_snapshot(tracker));assert inference_view(restored).sides['p1'].pokemon['Pawmot'].moves['revivalblessing']['pp']==0
        json.dumps(policy_snapshot(tracker),default=list)


def test_ambiguous_flamethrower_does_not_confirm_a_moltres_appearance():
    tracker=IdentityTracker('p1');tracker.feed('|switch|p2a: Moltres|Moltres|100/100\n|move|p2a: Moltres|Flamethrower|p1a: Eevee')
    assert not tracker.identity_notes and not tracker.inference.appearance_confirmed['p2']


def test_called_or_modified_moves_never_prove_original_identity():
    tracker=IdentityTracker('p1');tracker.feed('|switch|p2a: Pawmot|Pawmot|100/100\n|move|p2a: Pawmot|Copycat|p1a: Eevee\n|move|p2a: Pawmot|Revival Blessing|p2a: Pawmot|[from] move: Copycat')
    assert not tracker.identity_notes


def test_public_refutation_and_pp_reset_return_to_original_public_view():
    tracker=IdentityTracker('p1');tracker.feed('|switch|p2a: Pawmot|Pawmot|100/100\n|move|p2a: Pawmot|Revival Blessing|p2a: Pawmot')
    assert tracker.identity_notes
    tracker.feed('|replace|p2a: Zoroark|Zoroark|100/100')
    assert tracker.identity_disabled and inference_view(tracker) is tracker
    tracker=IdentityTracker('p1');tracker.feed('|switch|p2a: Pawmot|Pawmot|100/100\n|move|p2a: Pawmot|Revival Blessing|p2a: Pawmot\n|move|p1a: Cresselia|Lunar Dance|p1a: Cresselia')
    assert tracker.identity_disabled and inference_view(tracker) is tracker


def test_inference_policy_build_path_preserves_native_legality():
    from cynthia.engine.identity_history_v7 import IdentityBayesFloor
    from cynthia.battle.actions import legal_actions
    with Simulator() as sim:
        state=sim.call(op='init',seed=[888,0,7,6],p1={'seed':[888,0,2026,1]},p2={'seed':[888,0,2026,2]});view=state['views'][0]
        tracker=IdentityTracker('p1');tracker.feed(view['log']);tracker.update_request(view['request'])
        policy=IdentityBayesFloor(20,1,seed=0);policy.observe_public(view['log']);action=policy.choose(tracker,view['request'])
        assert action in legal_actions(view['request'])
        assert not policy._identity_cache_active and policy._identity_view_cache is None


def test_actual_illusion_keeps_a_shared_move_history_unresolved():
    with Simulator() as sim:
        state=sim.call(op='init',seed=[92,22,33,44],p1={'team':[{'species':'Zoroark-Hisui','ability':'Illusion','moves':['shadowball']},{'species':'Dragapult','ability':'Infiltrator','moves':['shadowball']}]},p2={'team':[{'species':'Blissey','ability':'Natural Cure','moves':['softboiled']}]})
        state=sim.call(op='choose',side='p1',choice='move 1');state=sim.call(op='choose',side='p2',choice='move 1')
        tracker=IdentityTracker('p2');tracker.feed(state['views'][1]['log']);tracker.update_request(state['views'][1]['request'])
        assert tracker.sides['p1'].active=='Dragapult' and not tracker.identity_notes
        state=sim.call(op='choose',side='p1',choice='switch 2');state=sim.call(op='choose',side='p2',choice='move 1')
        tracker=IdentityTracker('p2');tracker.feed(state['views'][1]['log']);tracker.update_request(state['views'][1]['request'])
        assert not tracker.identity_notes and not inference_view(tracker).sides['p1'].pokemon['Dragapult'].moves
