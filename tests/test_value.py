"""Value ensemble helpers: calibration maths and save/load, no dataset needed."""
from pathlib import Path

import numpy as np
import pytest
import torch

from cynthia.learn.value import ValueEnsemble, ValueNet, ValueSlotNet, brier, fit_curve, fit_temperature, reliability
from cynthia.learn.value_features import FIELD_DIM, encode, encode_field, resolved


def test_reliability_bins_and_calibration_error():
    predicted = np.array([0.05, 0.05, 0.95, 0.95])
    bins, error = reliability(predicted, np.array([0, 0, 1, 1]))
    assert bins[0]['count'] == 2 and bins[9]['count'] == 2 and abs(error - 0.05) < 1e-9
    assert reliability(np.array([1.0]), np.array([1]))[0][9]['count'] == 1      # 1.0 falls in the last bin
    assert brier([0.5, 0.5], [0, 1]) == 0.25


def test_temperature_recovers_overconfidence():
    rng = np.random.default_rng(0)
    true_logit = rng.normal(0, 1.5, 20000)
    outcome = (rng.random(20000) < 1 / (1 + np.exp(-true_logit))).astype(float)
    assert abs(fit_temperature(3 * true_logit, outcome) - 3) < 0.25           # logits 3x too large -> T close to 3
    assert abs(fit_temperature(true_logit, outcome) - 1) < 0.1


def test_predict_reports_disagreement_and_round_trips(tmp_path):
    torch.manual_seed(0)
    members = [ValueNet(8, inputs=4) for _ in range(3)]
    ensemble = ValueEnsemble(members, temperature=2.0)
    states = np.random.default_rng(1).normal(size=(5, 4)).astype(np.float32)
    probability, spread = ensemble.predict(states)
    assert probability.shape == spread.shape == (5,) and (spread > 0).all() and ((probability > 0) & (probability < 1)).all()
    same = ValueEnsemble([members[0]] * 3)
    assert np.allclose(same.predict(states)[1], 0)                             # identical members never disagree
    ensemble.save(tmp_path / 'e.pt')
    again = ValueEnsemble.load(tmp_path / 'e.pt')
    assert again.temperature == 2.0 and np.allclose(again.predict(states)[0], probability)


def snapshot():
    mon = lambda name, hp, status='': {'name': name, 'species': name, 'level': 80, 'hp': hp, 'maxhp': 100, 'status': status, 'boosts': {}, 'moves': {}, 'item': None, 'tera': ''}
    blank = {**mon('Gumshoos', None), 'maxhp': None}
    return {'own': 'p1', 'sides': {
        'p1': {'active': 'Pikachu', 'pokemon': {'Pikachu': mon('Pikachu', 50)}},
        'p2': {'active': 'Glaceon', 'pokemon': {'Gumshoos': blank, 'Glaceon': mon('Glaceon', 56)},
               'identity_history': [{'apparent_name': 'Gumshoos', 'observations': mon('Gumshoos', 0, 'fnt')},
                                    {'apparent_name': 'Glaceon', 'observations': mon('Glaceon', 100)}]}}}


@pytest.mark.skipif(not (Path(__file__).resolve().parents[1] / 'data/dex_gen9.json').exists(),
                    reason='needs generated data/dex_gen9.json; see docs/setup.md')
def test_switched_out_opponents_keep_their_last_observation():
    state = snapshot()
    theirs = resolved(state['sides']['p2'], own=False)
    assert [m['name'] for m in theirs] == ['Glaceon', 'Gumshoos']          # active first
    assert theirs[0]['hp'] == 56                                           # the active entry is current, history is not used
    assert theirs[1]['status'] == 'fnt'                                    # the benched one is known to have fainted
    numeric, species, _ = encode(state)
    assert numeric[6, 1] == 1 and abs(numeric[6, 3] - 0.56) < 1e-6 and numeric[6, 2] == 1
    assert numeric[7, 0] == 1 and numeric[7, 1] == 0 and numeric[7, 4] == 1  # seen, fainted, HP known
    assert numeric[8:, 0].sum() == 0 and numeric[0, 3] == 0.5


def test_slot_network_ignores_unseen_rows_and_round_trips(tmp_path):
    torch.manual_seed(0)
    net = ValueSlotNet(16)
    rng = np.random.default_rng(0)
    batch = {'field': rng.normal(size=(3, 27)).astype(np.float32), 'slots': np.zeros((3, 12, 47), np.float32),
             'species': np.zeros((3, 12), np.int64), 'moves': np.zeros((3, 12, 4), np.int64)}
    batch['slots'][:, 0, 0] = 1
    ensemble = ValueEnsemble([net])
    base = ensemble.predict(batch)[0]
    noisy = {**batch, 'slots': batch['slots'].copy(), 'species': batch['species'].copy()}
    noisy['slots'][:, 5, 1:] = 9.0; noisy['species'][:, 5] = 7             # row 5 is not marked as seen
    assert np.allclose(ensemble.predict(noisy)[0], base, atol=1e-6)
    ensemble.save(tmp_path / 's.pt')
    assert np.allclose(ValueEnsemble.load(tmp_path / 's.pt').predict(batch)[0], base)


def test_field_vector_reads_hazards_weather_and_tera():
    state = snapshot()
    state.update(turn=20, weather='RainDance', field={'trickroom': {}})
    state['sides']['p2'].update(conditions={'Spikes': 2, 'stealthrock': 1}, tera_used=True)
    field = encode_field(state)
    assert field.shape == (FIELD_DIM,) == (27,) and abs(field[0] - 0.2) < 1e-6 and field[1] == 1 and field[3] == 1 and field[8] == 1
    theirs = field[9 + 9:]
    assert theirs[0] == 1 and theirs[1] == 1 and abs(theirs[2] - 2 / 3) < 1e-6 and field[9:18].sum() == 0


def test_curve_repairs_shape_miscalibration_and_stays_monotone():
    rng = np.random.default_rng(3)
    truth = rng.random(40000)
    outcome = (rng.random(40000) < truth).astype(float)
    warped = truth ** 2                                   # not fixable by one temperature
    xs, ys = fit_curve(warped, outcome)
    fixed = np.interp(warped, xs, ys)
    assert reliability(fixed, outcome)[1] < 0.02 < reliability(warped, outcome)[1]
    assert all(b >= a for a, b in zip(ys, ys[1:])) and xs[0] == 0 and xs[-1] == 1
