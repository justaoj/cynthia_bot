"""The default decision engine in one place.

Historically the default was built as a chain of 16 small subclasses, one per experiment
(``SnowAbilityDamageFloor`` -> ``AbilityDamageFloor`` -> ... -> ``FloorPolicy``). That chain is kept
unchanged so every recorded experiment can be rerun from its pinned source. This module performs
exactly the same steps, in the same order, as one class, so the current engine can be read top to
bottom. ``tests/test_default_engine.py`` checks that both build identical worlds and engine states.

Per decision (``choose``):
  1. Record conditional damage, speed and original-item evidence for this request (``start``).
  2. Charge that preprocessing time against the decision's budget.
  3. Cache one inference view of the tracker (Illusion-aware identities) for every world.
  4. Run ``FloorPolicy.choose``: sample worlds with ``build_world``, convert each with
     ``convert_world``, search each with native MCTS, average visit shares, pick the best.

Per world (``build_world``), in order:
  a. Draw a world from the belief model (mechanics.build_world).
  b. Speed / original-item evidence: resample opposing sets in proportion to how well they explain
     observed move order and item facts (former BayesFloor).
  c. Volatile-effect lifecycles: Encore, Taunt, sleep, Protosynthesis, ... (former ContextMixin).
  d. Original items kept after they are consumed or stolen, per hypothesis (former
     ConditionalOriginFloor), then the shared finishing pass: current items, Choice lock, context,
     Regenerator bench healing, Tera state of returning Pokemon (finish_conditional_world).
  e. Original moves and PP per no-Illusion hypothesis (former ConditionalMovesFloor), then PP.
  f. Damage evidence: resample sets by the likelihood of observed damage, abstaining when no
     generated set explains it (former DamageSearchFloor with SupportedDamageMemory).
  g. Public ability lifecycles: Slow Start, Flash Fire, suppression (former AbilityDamageFloor).
  h. Snowscape mapped to the engine's snow weather (former SnowAbilityDamageFloor).
"""
import copy
import random
import time

from cynthia.beliefs.evidence import original_set_evidence
from .floor import FloorPolicy
from .time_manager import TimeManager
from .mechanics import build_world as draw_world, prepare_tracker
from .worlds import priors, canonical, effective_mon
from .speed_evidence import SpeedMemory, constraint_likelihood
from .original_item_evidence import OriginalItemMemory, item_likelihood, species_key
from .context_v4 import correct_context, convert_context
from .identity_history_v7 import inference_view
from .conditional_items_v14 import family, finish_conditional_world
from .conditional_origins_v15 import origin_facts, origin_entries
from .conditional_moves_v16 import move_facts, move_entries, project_move_pp
from .conditional_damage_v20 import damage_likelihood
from .supported_damage_v60 import SupportedDamageMemory
from .ability_effects_v108 import correct_ability_effects
from .snow_state_v130 import normalize_weather_frame


def _conditional_view(prepared, foe, name, side):
    """A copy of the prepared tracker where ``name`` is treated as the real (non-Illusion) Pokemon."""
    mon = effective_mon(side, name)
    conditional = copy.copy(prepared)
    conditional.sides = dict(prepared.sides)
    branch = copy.copy(side)
    branch.pokemon = {**side.pokemon, name: mon}
    conditional.sides[foe] = branch
    if name == side.active:
        conditional.appearance_confirmed = {**prepared.appearance_confirmed, foe: True}
    return conditional


# Iteration-limited measurement mode (scripts/run_screen.py --iterations): wall budget that never binds.
UNLIMITED_MS = 10 ** 9


class DefaultEngine(FloorPolicy):
    def __init__(self, *args, iterations=0, **kwargs):
        super().__init__(*args, **kwargs)
        if iterations < 0:
            raise ValueError('iterations must be >= 0 (0 = time-limited search, the default)')
        # iterations > 0 (screens only): every native search runs exactly this many MCTS iterations per sampled
        # world per decision, whatever the clock says. 0: the normal time-limited search, unchanged.
        if iterations:
            self.iterations = int(iterations)      # not set at all by default: the default engine's state is unchanged
        self.speed_memory = SpeedMemory()
        self.item_memory = OriginalItemMemory()
        self.damage_memory = SupportedDamageMemory()
        self.damage_preprocess_ms = 0.

    # ----- episode and observation bookkeeping --------------------------------------------------
    def reset_episode(self):
        self.speed_memory = SpeedMemory()
        self.item_memory.reset()
        self.turn_moves = []
        self.damage_memory.reset()
        self.damage_preprocess_ms = 0.

    def observe_public(self, text, own_side=None):
        start = time.perf_counter()
        super().observe_public(text, own_side)
        self.speed_memory.feed(text)
        self.item_memory.feed(text)
        self.damage_memory.feed(text)
        self.damage_preprocess_ms += (time.perf_counter() - start) * 1000

    # ----- one decision --------------------------------------------------------------------------
    def choose(self, tracker, request):
        if getattr(self, 'iterations', 0):
            return self._choose_iteration_limited(tracker, request)
        start = time.perf_counter()
        self.damage_memory.start(tracker, request)
        spent = self.damage_preprocess_ms + (time.perf_counter() - start) * 1000
        self.damage_preprocess_ms = 0.
        original = self.time
        # Evidence work counts against the same configured per-decision budget.
        self.time = TimeManager(max(1, original.budget_ms - int(spent + .999)), original.adaptive)
        try:
            self._identity_view_cache = None
            self._identity_cache_active = True
            try:
                self.speed_memory.start(tracker, request)
                self.item_memory.start(tracker, request)
                action = super().choose(tracker, request)
                self.last_diagnostics.update(
                    speed_observations=sum(map(len, self.speed_memory.history.values())),
                    original_item_facts=sum(map(len, self.item_memory.history.values())))
            finally:
                self._identity_view_cache = None
                self._identity_cache_active = False
            memo = getattr(tracker, 'public_mechanics', {})
            self.last_diagnostics.update(
                identity_inferences=len(getattr(tracker, 'identity_notes', memo.get('identity_inferences', []))),
                identity_inference_disabled=getattr(tracker, 'identity_disabled', memo.get('identity_inference_disabled', False)))
        finally:
            self.time = original
        self.last_diagnostics.update(
            damage_observations=sum(map(len, self.damage_memory.history.values())),
            damage_preprocess_ms=spent, configured_aggregate_budget_ms=original.budget_ms)
        return action

    def _choose_iteration_limited(self, tracker, request):
        """One decision with a fixed number of native iterations per world (measurement mode, never live play).

        The time-limited code path is reused unchanged: for the duration of this call the wall budget is set so
        high that it never limits anything (all worlds are built and searched), and the native search that
        ``floor`` calls is replaced by an iteration-limited one. Both are restored afterwards. Screens run one
        engine at a time per process, so the temporary replacement cannot leak into the other side's decision.
        """
        from . import floor
        native, iterations, original = floor.monte_carlo_tree_search, self.iterations, self.time

        def search(state, duration_ms=1000, threads=1, **_):
            return native(state, duration_ms=1, iterations=iterations, threads=threads)

        floor.monte_carlo_tree_search = search
        self.time = TimeManager(UNLIMITED_MS, original.adaptive)
        self.iterations = 0
        try:
            action = DefaultEngine.choose(self, tracker, request)      # this class's steps only (subclasses wrap us)
        finally:
            floor.monte_carlo_tree_search = native
            self.time = original
            self.iterations = iterations
        self.last_diagnostics.update(native_ms_requested=0, iterations_per_world=iterations,
                                     configured_aggregate_budget_ms=original.budget_ms)
        return action

    def convert_world(self, world):
        return convert_context(world.frame)

    # ----- one sampled world ---------------------------------------------------------------------
    def _view(self, tracker):
        active = getattr(self, '_identity_cache_active', False)
        view = getattr(self, '_identity_view_cache', None) if active else None
        if view is None:
            view = inference_view(tracker)
            if active:
                self._identity_view_cache = view
        return view

    def _speed_and_item_world(self, tracker, request, seed):
        """Steps a and b."""
        world = draw_world(tracker, request, seed)
        if not self.speed_memory.history and not self.item_memory.history:
            return world
        prepared, _ = prepare_tracker(tracker, seed)
        foe = 'p2' if tracker.own == 'p1' else 'p1'
        side = prepared.sides[foe]
        profiles = {species_key(effective_mon(side, name)): name for name in side.pokemon}
        team = copy.deepcopy(world.sampled_sets)
        changed = False
        for index, candidate in enumerate(team):
            key = canonical(candidate['species'])
            speed = self.speed_memory.history.get(key, [])
            items = self.item_memory.history.get(key, [])
            if not (speed or items) or key not in profiles:
                continue
            name = profiles[key]
            entries = priors().posterior(key, original_set_evidence(_conditional_view(prepared, foe, name, side), foe, name))
            factors = [item_likelihood(c, items) * constraint_likelihood(c, speed) for c, w in entries]
            if not factors or max(factors) <= 0:
                raise ValueError('Public original-item/speed evidence has no supported set for ' + key)
            if max(factors) == min(factors):
                continue
            team[index] = self.rng.choices([c for c, w in entries], weights=[w * f for (c, w), f in zip(entries, factors)], k=1)[0]
            changed = True
        return draw_world(tracker, request, seed, team) if changed else world

    def _original_item_world(self, tracker, request, seed):
        """Steps a-d."""
        view = self._view(tracker)
        world = correct_context(self._speed_and_item_world(view, request, seed), view)
        facts = origin_facts(tracker, world.sampled_sets)
        if not facts:
            return finish_conditional_world(world, tracker, view)
        prepared, _ = prepare_tracker(view, seed)
        foe = 'p2' if tracker.own == 'p1' else 'p1'
        side = prepared.sides[foe]
        team = copy.deepcopy(world.sampled_sets)
        changed = False
        rng = random.Random(seed ^ 0xC15A)
        for index, candidate in enumerate(team):
            key = canonical(candidate['species'])
            match = next(((name, fact) for name, fact in facts.items() if family(fact['species']) == family(key) and name in side.pokemon), None)
            if not match:
                continue
            name, fact = match
            base, entries = origin_entries(key, original_set_evidence(_conditional_view(prepared, foe, name, side), foe, name),
                                           self.speed_memory.history.get(key, []), self.item_memory.history.get(key, []), fact)
            if not entries:
                raise ValueError('Conditional original item has no supported set for ' + key)
            if len(base) == len(entries):
                continue
            team[index] = rng.choices([c for c, w in entries], weights=[w for c, w in entries], k=1)[0]
            changed = True
        if changed:
            world = draw_world(view, request, seed, team)
        world.conditional_original_item_resampled = changed
        return finish_conditional_world(world, tracker, view)

    def _original_move_world(self, tracker, request, seed):
        """Steps a-e."""
        world = self._original_item_world(tracker, request, seed)
        facts = move_facts(tracker, world.sampled_sets)
        if not facts:
            return world
        view = getattr(self, '_identity_view_cache', None) or inference_view(tracker)
        prepared, _ = prepare_tracker(view, seed)
        foe = 'p2' if tracker.own == 'p1' else 'p1'
        side = prepared.sides[foe]
        team = copy.deepcopy(world.sampled_sets)
        origins = origin_facts(tracker, team)
        rng = random.Random(seed ^ 0xC16A)
        changed = False
        for index, candidate in enumerate(team):
            key = canonical(candidate['species'])
            match = next(((name, f) for name, f in facts.items() if not f['unsupported_body'] and f['moves'] and family(f['species']) == family(key) and name in side.pokemon), None)
            if not match:
                continue
            name, fact = match
            before, entries = move_entries(key, original_set_evidence(_conditional_view(prepared, foe, name, side), foe, name), fact,
                                           self.speed_memory.history.get(key, []), self.item_memory.history.get(key, []), origins.get(name))
            if not entries:
                raise ValueError('Conditional original moves have no supported role for ' + key)
            if len(before) == len(entries):
                continue
            team[index] = rng.choices([c for c, w in entries], weights=[w for c, w in entries], k=1)[0]
            changed = True
        if changed:
            world = finish_conditional_world(draw_world(view, request, seed, team), tracker, view)
        return project_move_pp(world, tracker)

    def _damage_world(self, tracker, request, seed):
        """Steps a-f."""
        world = self._original_move_world(tracker, request, seed)
        facts = move_facts(tracker, world.sampled_sets)
        if not facts or not self.damage_memory.history:
            return world
        view = getattr(self, '_identity_view_cache', None) or inference_view(tracker)
        prepared, _ = prepare_tracker(view, seed)
        foe = 'p2' if tracker.own == 'p1' else 'p1'
        side = prepared.sides[foe]
        team = copy.deepcopy(world.sampled_sets)
        origins = origin_facts(tracker, team)
        rng = random.Random(seed ^ 0xC28A)
        changed = False
        for index, candidate in enumerate(team):
            species = canonical(candidate['species'])
            observations = self.damage_memory.history.get(species, [])
            if not observations:
                continue
            match = next(((name, f) for name, f in facts.items() if not f['unsupported_body'] and family(f['species']) == family(species) and name in side.pokemon), None)
            if not match:
                continue
            name, fact = match
            _, entries = move_entries(species, original_set_evidence(_conditional_view(prepared, foe, name, side), foe, name), fact,
                                      self.speed_memory.history.get(species, []), self.item_memory.history.get(species, []), origins.get(name))
            if not entries:
                raise ValueError('Parent role posterior has no support for ' + species)
            factors = [damage_likelihood(c, observations) for c, w in entries]
            if max(factors) == min(factors):
                continue
            team[index] = rng.choices([c for c, w in entries], weights=[w * f for (c, w), f in zip(entries, factors)], k=1)[0]
            changed = True
        if not changed:
            return world
        world = finish_conditional_world(draw_world(view, request, seed, team), tracker, view)
        project_move_pp(world, tracker)
        world.conditional_damage_resampled = True
        return world

    def build_world(self, tracker, request, seed):
        """Steps a-h."""
        world = correct_ability_effects(self._damage_world(tracker, request, seed), tracker)
        world.frame = normalize_weather_frame(world.frame)
        return world
