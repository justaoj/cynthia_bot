"""Screen bookkeeping: validity checks and the summary, without playing games."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('run_screen', ROOT / 'scripts/run_screen.py')
screen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(screen)


def game(score, error=None, candidate_seconds=60.0, matrix=None, over=0):
    side = lambda seconds, reasons: {'decisions': 50, 'seconds': seconds, 'over_budget': over, 'matrix': reasons}
    return {'score': score, 'error': error, 'candidate': side(candidate_seconds, matrix or {'matrix override': 5}), 'default': side(60.0, {})}


def pairs(*scores):
    return [{'pair': i, 'games': [game(a), game(b)]} for i, (a, b) in enumerate(scores)]


def test_summary_counts_pairs_and_overrides():
    report = screen.summarise(pairs((1, 1), (1, 0), (0.5, 0)), 'matrix', 2000, 800)
    assert (report['games'], report['wins'], report['losses'], report['ties']) == (6, 3, 2, 1)
    assert abs(report['score'] - (1 + 0.5 + 0.25) / 3) < 1e-9 and report['valid']
    assert abs(report['override_rate'] - 0.1) < 1e-9 and report['sprt']['decision'] == 'continue'


def test_validity_fails_on_crash_slow_candidate_starvation_or_overruns():
    crashed = [{'pair': 0, 'games': [game(None, error='ValueError: x'), game(1)]}]
    assert not screen.summarise(crashed, 'matrix', 2000, 800)['validity']['no crashes']
    slow = [{'pair': 0, 'games': [game(1, candidate_seconds=70.0), game(0, candidate_seconds=70.0)]}]
    assert not screen.summarise(slow, 'matrix', 2000, 800)['validity']['compute ratio <= 1.05']
    starved = [{'pair': 0, 'games': [game(1, matrix={'out of time': 10}), game(0, matrix={'out of time': 10})]}]
    assert not screen.summarise(starved, 'matrix', 2000, 800)['validity']['starved <= 10%']
    late = [{'pair': 0, 'games': [game(1, over=5), game(0, over=5)]}]
    assert not screen.summarise(late, 'matrix', 2000, 800)['validity']['over budget <= 2%']
