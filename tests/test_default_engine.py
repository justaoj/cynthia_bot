"""DefaultEngine must behave exactly like the historical SnowAbilityDamageFloor chain."""
import gzip, hashlib, json, random, subprocess
from pathlib import Path
from types import SimpleNamespace
import pytest
import cynthia.engine.floor as floor
import cynthia.engine.damage_search_v28 as damage_search
import cynthia.engine.default_engine as default_engine
from cynthia.engine.ability_effects_v108 import AbilityMovesTracker
from cynthia.engine.default_engine import DefaultEngine
from cynthia.engine.snow_state_v130 import SnowAbilityDamageFloor

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / 'runs/positions/native_assistance/positions.jsonl.gz'


@pytest.fixture
def data_free_policy(monkeypatch, tmp_path):
    """The interface needs no generated sets or live battle data."""
    from cynthia.eval import policies
    dex = tmp_path / 'dex.json'
    dex.write_text(json.dumps({'species': {}, 'moves': {}, 'types': {}}))
    monkeypatch.setattr(policies, 'DEX_PATH', dex)
    monkeypatch.setattr(floor, 'catalogs', lambda: None)
    monkeypatch.setattr(floor, 'priors', lambda: None)


def test_public_interface_matches(data_free_policy):
    names = ['reset_episode', 'observe_public', 'choose', 'build_world', 'convert_world']
    old, new = SnowAbilityDamageFloor(seed=1), DefaultEngine(seed=1)
    assert all(callable(getattr(new, n)) for n in names)
    assert set(vars(old)) == set(vars(new))


def test_observation_and_episode_reset_match_without_generated_data(data_free_policy):
    old, new = SnowAbilityDamageFloor(seed=1), DefaultEngine(seed=1)
    for policy in (old, new):
        policy.observe_public('|start|\n|turn|1\n|move|p1a: Unit|Tackle|p2a: Other')
    assert old.turn_moves == new.turn_moves == ['p1']
    for name in ('speed_memory', 'item_memory', 'damage_memory'):
        assert vars(getattr(old, name)) == vars(getattr(new, name))
    for policy in (old, new):
        policy.reset_episode()
    assert old.turn_moves == new.turn_moves == []
    assert old.damage_preprocess_ms == new.damage_preprocess_ms == 0.
    for name in ('speed_memory', 'item_memory', 'damage_memory'):
        assert vars(getattr(old, name)) == vars(getattr(new, name))


@pytest.mark.skipif(not (ROOT / 'vendor').exists(), reason='needs the vendored Showdown build')
def test_snow_fixture_worlds_are_identical():
    r = json.loads(subprocess.check_output(['node', 'scripts/snow_fixture_v130.cjs'], text=True, cwd=ROOT))
    t = AbilityMovesTracker('p1'); t.feed(r['log']); t.update_request(r['request'])
    for seed in range(12):
        old, new = SnowAbilityDamageFloor(seed=seed), DefaultEngine(seed=seed)
        a, b = old.build_world(t, r['request'], seed), new.build_world(t, r['request'], seed)
        assert a.frame == b.frame and a.sampled_sets == b.sampled_sets
        assert old.convert_world(a).to_string() == new.convert_world(b).to_string()


@pytest.mark.skipif(not CORPUS.exists(), reason='needs the generated position corpus')
def test_corpus_decisions_are_identical(monkeypatch):
    """Both engines must send byte-identical states to search and return the same action.

    Search results are cached by state string, so the second engine reuses the first engine's
    native results; any difference in a sampled world shows up as a new state or a new action.
    """
    from cynthia.eval.position_corpus import load_position
    frozen = SimpleNamespace(perf_counter=lambda: 0.)
    for module in (floor, damage_search, default_engine):
        monkeypatch.setattr(module, 'time', frozen)
    native, cache = floor.monte_carlo_tree_search, {}

    def run(cls, row, log):
        def search(state, **_):
            key = state.to_string(); log.append(key)
            if key not in cache:
                cache[key] = native(state, duration_ms=0, iterations=300, threads=1)
            return cache[key]
        monkeypatch.setattr(floor, 'monte_carlo_tree_search', search)
        random.seed(row['search_seed'])
        policy = cls(budget_ms=500, worlds=4, seed=row['search_seed'])
        tracker, request = load_position(policy, row)
        action = policy.choose(tracker, request).command
        return action, json.dumps(policy.last_diagnostics, sort_keys=True, default=str)

    with gzip.open(CORPUS, 'rt') as f:
        rows = sorted((json.loads(l) for l in f), key=lambda r: hashlib.sha256(r['id'].encode()).hexdigest())[:40]
    for row in rows:
        old_log, new_log = [], []
        old = run(SnowAbilityDamageFloor, row, old_log)
        new = run(DefaultEngine, row, new_log)
        assert old == new and old_log == new_log, row['id']
