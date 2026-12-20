"""Candidate fix for switch-ins after our own pivot move (U-turn, Volt Switch, Flip Turn, ...).
Not the default; nothing imports it for play.

The native engine has one flag for this situation, ``slow_uturn_move``: it marks the side whose move
for this turn is still to come while the OTHER side chooses its pivot switch-in. The default sets it
on our own side after a slow pivot, which has two effects (measured on 80 probe games, 19 Dec 2026):

  * Slow pivot (opponent already moved): the engine offers our outgoing Pokemon's moves instead of
    switches, none of them is legal, and the choice falls to the max-damage fallback.
  * Fast pivot (opponent still to move): the engine gives the opponent "No Move", so the switch-in is
    chosen as if nothing will hit it.

This class clears the flag on our side and sets it on the opponent's side only when the opponent
still has a move to make this turn. Everything else is the default engine.
"""
from .default_engine import DefaultEngine

ACTION_LINES = ('|move|', '|switch|', '|drag|', '|cant|')


def opponent_move_pending(turn_moves, acted, own, foe):
    """True when we have moved this turn and the opponent has done nothing yet (no move, switch or failed action)."""
    return own in turn_moves and foe not in turn_moves and foe not in acted


def correct_pivot_flags(frame, pending):
    """Apply the engine's pivot flags to a world frame in place. ``frame['sides']`` is [ours, theirs]."""
    own, foe = frame['sides']
    if not own.get('force_switch') or own['pokemon'][own['active_index']]['hp'] <= 0:
        return frame                                   # not a pivot switch: leave the default's flags alone
    own['slow_uturn_move'] = False
    foe_can_move = not foe.get('force_switch') and foe['pokemon'][foe['active_index']]['hp'] > 0
    foe['slow_uturn_move'] = bool(pending and foe_can_move)
    return frame


class PivotEngine(DefaultEngine):
    def reset_episode(self):
        super().reset_episode()
        self.acted_this_turn = set()

    def observe_public(self, text, own_side=None):
        super().observe_public(text, own_side)
        acted = getattr(self, 'acted_this_turn', set())
        for line in text.splitlines():
            if line.startswith('|turn|'):
                acted = set()
            elif line.startswith(ACTION_LINES) and '[from]' not in line:
                acted.add(line.split('|')[2][:2])
        self.acted_this_turn = acted

    def build_world(self, tracker, request, seed):
        world = super().build_world(tracker, request, seed)
        foe = 'p2' if tracker.own == 'p1' else 'p1'
        pending = opponent_move_pending(getattr(tracker, 'turn_moves', []), getattr(self, 'acted_this_turn', set()), tracker.own, foe)
        correct_pivot_flags(world.frame, pending)
        return world
