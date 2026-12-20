import hashlib
import json
import sys
from pathlib import Path

import pytest
from scripts import run_ladder_smoke as smoke
from scripts.supervise_ladder import supervise


def completed_batch(tmp_path, monkeypatch, popup_exits=1):
    monkeypatch.setattr(smoke, 'ROOT', tmp_path)
    monkeypatch.delenv('CYNTHIA_PS_USERNAME', raising=False)
    monkeypatch.delenv('CYNTHIA_PS_PASSWORD', raising=False)
    out = tmp_path / 'runs/ladder/completed20'
    out.mkdir(parents=True)
    rows = []
    traces = []
    for i in range(20):
        result = 'win' if i < 9 else 'loss'
        rows.append(dict(battle_id=f'battle-unit-{i}', result=result, decision_count=1,
                         decision_timeouts=0, budget_overruns=0, choice_retries=0, policy_cpu_workers=1,
                         native_identity=dict(native_threads=1, decision_workers=1)))
        traces.append(dict(native_ms_requested=1, ladder_cap_ms=8000, timer_bank_bound_seconds=150))
        base = tmp_path / 'runs/replays' / result / f'unit-{i}'
        base.parent.mkdir(parents=True, exist_ok=True)
        for extension in ('.html', '.log', '.requests.jsonl'):
            base.with_suffix(extension).write_text('unit fixture')
    (out / 'client_1.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))
    (out / 'client_1.decisions.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in traces))
    report = dict(complete=not popup_exits, games=20, target=20, wins=9, losses=11, ties=0,
                  score=.45, popup_exit_count=popup_exits, missing_replays=[], source_unchanged=True,
                  decision_timeouts=0, budget_overruns=0, choice_retries=0)
    (out / 'report.json').write_text(json.dumps(report))
    return out


def test_finished_failed_batch_needs_no_credentials_and_preserves_original(tmp_path, monkeypatch):
    out = completed_batch(tmp_path, monkeypatch)
    original = (out / 'report.json').read_bytes()
    result = smoke.run(out.relative_to(tmp_path))
    assert result['complete'] and result['games_complete']
    assert result['passed'] is False and not result.get('skipped')
    assert result['games'] == 20 and result['score'] == .45
    assert result['verification']['verified']
    assert (out / 'report.json').read_bytes() == original
    review = json.loads((out / 'completion_review.json').read_text())
    assert review['historical_report_sha256'] == hashlib.sha256(original).hexdigest()


def test_finished_passed_batch_is_reviewed_without_starting_a_client(tmp_path, monkeypatch):
    out = completed_batch(tmp_path, monkeypatch, popup_exits=0)
    result = smoke.run(out.relative_to(tmp_path))
    assert result['complete'] and result['passed'] and not result.get('skipped')
    assert not (out / 'job.json').exists()


def test_completed_failed_batch_cli_exits_with_terminal_gate_code(monkeypatch):
    monkeypatch.setattr(smoke, 'run', lambda output: dict(complete=True, games_complete=True, passed=False))
    monkeypatch.setattr(sys, 'argv', ['run_ladder_smoke', '--output', 'runs/ladder/unit'])
    with pytest.raises(SystemExit) as error:
        smoke.main()
    assert error.value.code == 79


def test_supervisor_does_not_retry_a_completed_failed_batch(tmp_path):
    waits = []
    result = supervise([sys.executable, '-c', 'raise SystemExit(79)'], tmp_path,
                       max_restarts=2, wait=lambda delay: waits.append(delay) or False)
    assert result == 79 and waits == []
    events = [json.loads(line) for line in (tmp_path / 'supervisor.jsonl').read_text().splitlines()]
    assert sum(row['event'] == 'started' for row in events) == 1


def test_completed_batch_without_report_stops_for_review_not_more_games(tmp_path, monkeypatch):
    out = completed_batch(tmp_path, monkeypatch, popup_exits=0)
    (out / 'report.json').unlink()
    result = smoke.run(out.relative_to(tmp_path))
    assert result['complete'] and result['games_complete'] and result['passed'] is False
    assert not result.get('skipped') and not (out / 'job.json').exists()


def test_completed_review_checks_worker_allocation(tmp_path, monkeypatch):
    out = completed_batch(tmp_path, monkeypatch, popup_exits=0)
    path = out / 'client_1.jsonl'
    rows = [json.loads(x) for x in path.read_text().splitlines()]
    rows[0]['native_identity']['native_threads'] = 2
    path.write_text(''.join(json.dumps(r) + '\n' for r in rows))
    result = smoke.run(out.relative_to(tmp_path))
    assert not result['passed']
    assert not result['verification']['compute_allocation_verified']


def test_cached_pass_is_invalidated_when_a_replay_is_deleted(tmp_path, monkeypatch):
    out = completed_batch(tmp_path, monkeypatch, popup_exits=0)
    assert smoke.run(out.relative_to(tmp_path))['passed']
    (tmp_path / 'runs/replays/win/unit-0.log').unlink()
    result = smoke.run(out.relative_to(tmp_path))
    assert not result['passed'] and result['missing_replays'] == ['battle-unit-0']
