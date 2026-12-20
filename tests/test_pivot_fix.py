"""Pivot switch-in flags (cynthia/engine/pivot_fix.py)."""
import copy
import unittest

from cynthia.engine.pivot_fix import correct_pivot_flags, opponent_move_pending, PivotEngine


def frame(own_force=True, own_hp=100, own_slow=False, foe_force=False, foe_hp=100):
    side = lambda force, hp, slow: {'force_switch': force, 'slow_uturn_move': slow, 'active_index': 0, 'pokemon': [{'hp': hp}, {'hp': 50}]}
    return {'sides': [side(own_force, own_hp, own_slow), side(foe_force, foe_hp, False)]}


class PivotFlags(unittest.TestCase):
    def test_slow_pivot_clears_our_flag_and_gives_the_opponent_no_move(self):
        f = correct_pivot_flags(frame(own_slow=True), pending=False)
        self.assertFalse(f['sides'][0]['slow_uturn_move'])
        self.assertFalse(f['sides'][1]['slow_uturn_move'])

    def test_fast_pivot_marks_the_opponent_as_still_to_move(self):
        f = correct_pivot_flags(frame(), pending=True)
        self.assertFalse(f['sides'][0]['slow_uturn_move'])
        self.assertTrue(f['sides'][1]['slow_uturn_move'])

    def test_fainted_or_switching_opponent_has_no_pending_move(self):
        self.assertFalse(correct_pivot_flags(frame(foe_hp=0), True)['sides'][1]['slow_uturn_move'])
        self.assertFalse(correct_pivot_flags(frame(foe_force=True), True)['sides'][1]['slow_uturn_move'])

    def test_replacement_after_a_faint_and_normal_turns_are_untouched(self):
        for original in (frame(own_hp=0, own_slow=False), frame(own_force=False)):
            self.assertEqual(correct_pivot_flags(copy.deepcopy(original), True), original)

    def test_pending_needs_our_move_and_no_opponent_action(self):
        self.assertTrue(opponent_move_pending(['p1'], set(), 'p1', 'p2'))
        self.assertFalse(opponent_move_pending(['p2', 'p1'], set(), 'p1', 'p2'))      # opponent moved first
        self.assertFalse(opponent_move_pending(['p1'], {'p2'}, 'p1', 'p2'))            # opponent switched or could not move
        self.assertFalse(opponent_move_pending([], set(), 'p1', 'p2'))                 # Eject Button and similar: we have not moved


class PublicLog(unittest.TestCase):
    def acted(self, text):
        engine = PivotEngine.__new__(PivotEngine)
        engine.turn_moves, engine.acted_this_turn = [], set()
        for name in ('speed_memory', 'item_memory', 'damage_memory'):
            setattr(engine, name, type('M', (), {'feed': lambda self, text: None})())
        engine.damage_preprocess_ms = 0.
        engine.observe_public(text, 'p1')
        return engine.acted_this_turn

    def test_opponent_switch_or_failed_action_counts_as_acted(self):
        self.assertEqual(self.acted('|turn|5\n|switch|p2a: Skarmory|Skarmory, L79|100/100\n|move|p1a: Rotom|Volt Switch|p2a: Skarmory\n'), {'p1', 'p2'})
        self.assertEqual(self.acted('|turn|5\n|cant|p2a: Snorlax|slp\n|move|p1a: Rotom|Volt Switch|p2a: Snorlax\n'), {'p1', 'p2'})

    def test_new_turn_resets_and_called_moves_are_ignored(self):
        self.assertEqual(self.acted('|switch|p2a: Skarmory|Skarmory, L79|100/100\n|turn|6\n|move|p1a: Rotom|Volt Switch|p2a: Skarmory\n'), {'p1'})
        self.assertEqual(self.acted('|turn|6\n|move|p2a: X|Thunderbolt|p1a: Y|[from]Sleep Talk\n'), set())


class NativeRootOptions(unittest.TestCase):
    """With the corrected flags the engine offers switches to us and moves to an opponent who is still to act."""
    def test_engine_options(self):
        try:
            from poke_engine import State, Side, Pokemon, Move, mcts
        except ImportError:
            self.skipTest('native engine not on the path')
        def mon(name, moves):
            return Pokemon(id=name, level=85, types=('normal', 'typeless'), hp=300, maxhp=300, attack=200, defense=200, special_attack=200,
                           special_defense=200, speed=100, status='none', moves=[Move(id=m, pp=16) for m in moves])
        def options(own, foe):
            state = State(side_one=Side(pokemon=[mon('rotomwash', ['voltswitch', 'hydropump']), mon('garchomp', ['earthquake'])], **own),
                          side_two=Side(pokemon=[mon('greattusk', ['headlongrush', 'rapidspin']), mon('dragonite', ['extremespeed'])], **foe))
            result = mcts(state, 0, 2000, 1)
            return {m.move_choice for m in result.s1}, {m.move_choice for m in result.s2}
        ours, theirs = options({'force_switch': True, 'slow_uturn_move': True}, {})          # what the default sends after a slow pivot
        self.assertFalse(any(o.startswith('switch') for o in ours))
        ours, theirs = options({'force_switch': True}, {})                                   # corrected slow pivot
        self.assertEqual(ours, {'switch garchomp'})
        ours, theirs = options({'force_switch': True}, {'slow_uturn_move': True})            # corrected fast pivot
        self.assertEqual(ours, {'switch garchomp'})
        self.assertIn('headlongrush', theirs)


if __name__ == '__main__':
    unittest.main()
