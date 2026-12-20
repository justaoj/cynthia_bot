"""Experimental payoff-matrix candidate on top of the default engine. Not the default; nothing imports it for play.

Per decision:
  1. Run the default search with 85% of the budget (the matrix step measured under 0.1 s at 2 s budgets).
     Its move is the fallback for every failure below.
  2. Take our top moves and the opponent's top moves from the search's own root statistics.
  3. For every pair, in every sampled world, step the native engine one turn (all chance branches,
     weighted by probability) and score each resulting position with the value ensemble. Only public
     information and our own team are shown to the networks (search.view.native_view).
  4. Average over worlds and apply cynthia.engine.matrix_rule.decide.
The opponent prediction is the search's opponent visit shares (a model of a search bot). The human
model (GRU) and the linear-program mix come in a later step.
"""
import time
from pathlib import Path

import numpy as np
from poke_engine import generate_instructions

from cynthia.battle.actions import legal_actions
from cynthia.battle.tracker import to_id
from cynthia.learn.value import ValueEnsemble
from cynthia.learn.value_features import encode, encode_field
from cynthia.search.view import native_view, public_knowledge
from .default_engine import DefaultEngine
from .identity_history_v7 import inference_view
from .matrix_rule import decide, top_options
from .time_manager import TimeManager

ROOT = Path(__file__).resolve().parents[2]


def native_option(action, world):
    """The native engine's name for one of our legal actions in this world, or None."""
    if action.command.startswith('switch '):
        slot = int(action.command.split()[1])
        return next(('switch ' + species for species, index in world.own_switches.items() if index == slot), None)
    if not action.move_id:
        return None
    return action.move_id + ('-tera' if 'terastallize' in action.command else '')


def transition_option(option):
    if to_id(option) in {'nomove', 'none'}:
        return 'none'
    return option[7:] if option.startswith('switch ') else option


def terminal(state):
    alive = [any(p.hp > 0 for p in side.pokemon) for side in (state.side_one, state.side_two)]
    return None if all(alive) else 0.5 if not any(alive) else float(alive[0])


class MatrixEngine(DefaultEngine):
    def __init__(self, *args, value_path='runs/models/value_ensemble_v4/ensemble.pt', search_share=0.85, top=3,
                 caution=0.3, margin=0.03, max_disagreement=0.12, **kwargs):
        super().__init__(*args, **kwargs)
        self.ensemble = ValueEnsemble.load(ROOT / value_path)
        self.search_share, self.top = search_share, top
        self.rule = dict(caution=caution, margin=margin, max_disagreement=max_disagreement)
        self._captured = None

    def convert_world(self, world):
        state = super().convert_world(world)
        if self._captured is not None:
            self._captured.append((world, state))
        return state

    def choose(self, tracker, request):
        started = time.perf_counter()
        full = self.time
        self.time = TimeManager(max(1, int(full.budget_ms * self.search_share)), full.adaptive)
        self._captured = []
        try:
            action = super().choose(tracker, request)
        finally:
            self.time, worlds, self._captured = full, self._captured, None
        report = {'used': False}
        self.last_diagnostics['matrix'] = report
        shares = self.last_diagnostics.get('shares') or {}
        opponent = self.last_diagnostics.get('opponent_root_distribution') or {}
        if len(shares) < 2 or not opponent or not worlds or self.last_diagnostics.get('fallback_reason'):
            report['reason'] = 'search gave nothing to compare'
            return action
        try:
            deadline = started + full.budget_ms / 1000 - 0.05
            choice = self.matrix_choice(tracker, request, action, shares, opponent, worlds, deadline, report)
        except Exception as error:                       # any failure keeps the search move
            report['reason'] = 'error: ' + type(error).__name__ + ': ' + str(error)
            return action
        report['seconds'] = time.perf_counter() - started
        return choice

    def matrix_choice(self, tracker, request, action, shares, opponent, worlds, deadline, report):
        actions = {a.command: a for a in legal_actions(request)}
        rows = top_options(shares, self.top, always=[action.command])
        columns = top_options(opponent, self.top)
        view = inference_view(tracker)
        known = public_knowledge(view, view.own)
        turn = (getattr(tracker, 'turn', 0) or 0) + 1
        cells, inputs, fixed = [], [], []                 # one entry per (world, row, column, branch)
        counts = np.zeros((len(rows), len(columns)))     # worlds in which each reply exists
        usable = 0
        for index, (world, state) in enumerate(worlds):
            names = [native_option(actions[r], world) for r in rows]
            if any(n is None for n in names):
                continue
            usable += 1
            for j, theirs in enumerate(columns):
                for i, ours in enumerate(names):
                    try:
                        branches = generate_instructions(state, transition_option(ours), transition_option(theirs))
                    except ValueError:
                        if i:
                            raise
                        break                           # worlds differ in hidden sets: this reply does not exist in this one
                    mass = sum(max(0.0, float(b.percentage)) for b in branches)
                    if not branches or mass <= 0:
                        raise ValueError('no native transition for ' + ours + ' / ' + theirs)
                    counts[:, j] += i == 0
                    for branch in branches:
                        if time.perf_counter() > deadline:
                            report['reason'] = 'out of time'
                            return action
                        child = state.apply_instructions(branch)
                        cells.append((index, i, j, max(0.0, float(branch.percentage)) / mass))
                        done = terminal(child)
                        fixed.append(done)
                        if done is None:
                            snapshot = native_view(child, 0, known)[0].snapshot()
                            snapshot['turn'] = turn
                            inputs.append((encode(snapshot), encode_field(snapshot)))
        if not usable:
            report['reason'] = 'no world could name our moves'
            return action
        probability = spread = np.zeros(0)
        if inputs:
            batch = {'slots': np.stack([e[0][0] for e in inputs]), 'species': np.stack([e[0][1] for e in inputs]),
                     'moves': np.stack([e[0][2] for e in inputs]), 'field': np.stack([e[1] for e in inputs])}
            probability, spread = self.ensemble.predict(batch)
        sums = np.zeros((len(worlds), len(rows), len(columns)))
        scored = iter(probability)
        for (index, i, j, weight), done in zip(cells, fixed):
            sums[index, i, j] += weight * (done if done is not None else float(next(scored)))
        kept = [j for j in range(len(columns)) if counts[0, j] > 0]
        columns = [columns[j] for j in kept]
        matrix = (sums.sum(0)[:, kept] / counts[:, kept]).tolist() if kept else []
        disagreement = float(spread.mean()) if len(spread) else 0.0
        chosen, reason, values = decide(action.command, rows, matrix, [opponent[c] for c in columns], disagreement, **self.rule)
        report.update(used=chosen != action.command, reason=reason, rows=rows, columns=columns, matrix=matrix, values=values,
                      disagreement=disagreement, positions_scored=len(inputs), worlds=usable, search_move=action.command)
        return actions[chosen]
