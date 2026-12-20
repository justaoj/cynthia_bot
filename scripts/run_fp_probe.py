"""Play local games against unmodified Foul Play and record what each side predicted and did.

  python3 scripts/run_fp_probe.py --games 40 --output runs/eval/fp_probe_v1

Starts a local Showdown server (this machine only), Foul Play, and the default Cynthia client with
decision recording. Teams are paired and side-swapped by the existing server hook. Same budgets as
the accepted 400-game benchmark: Cynthia 500 ms search, Foul Play --search-time-ms 250.
Nothing here changes how either bot plays. Analyse afterwards with scripts/analyse_fp_probe.py.

Compute audit: every decision record (decisions.jsonl.gz) carries Cynthia's native MCTS iterations
(native_visits, summed over sampled worlds), and at the end compute.json gives the mean iterations per
decision for the run (also reported by scripts/compare_fp_runs.py). Foul Play's compute is fixed by
--search-time-ms and is not measured.
"""
import gzip
import json
import argparse
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOUL_PLAY = Path.home() / 'Desktop/foul-play-bridge'


def stop(process):
    if process and process.poll() is None:
        process.send_signal(signal.SIGTERM)
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()


def wait_for(text, path, process, seconds, what):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(what + ' exited during startup; see ' + str(path))
        if path.exists() and text in path.read_text(errors='ignore'):
            return
        time.sleep(0.3)
    raise TimeoutError(what + ' did not become ready; see ' + str(path))


def compute_summary(out):
    """Cynthia's native iterations per decision: from the client's per-game totals and the per-decision record."""
    visits = decisions = 0
    if (out / 'client.jsonl').exists():
        for line in (out / 'client.jsonl').open():
            diag = json.loads(line).get('search_diagnostics') or {}
            visits += diag.get('native_visits', 0)
            decisions += diag.get('decisions', 0)
    per_decision = []
    if (out / 'decisions.jsonl.gz').exists():
        with gzip.open(out / 'decisions.jsonl.gz', 'rt') as stream:
            for line in stream:
                try:
                    per_decision.append(json.loads(line).get('native_visits', 0) or 0)
                except json.JSONDecodeError:
                    pass
    searched = [n for n in per_decision if n > 0]
    return {'search_decisions': decisions, 'native_iterations': visits,
            'native_iterations_per_decision': visits / decisions if decisions else None,
            'recorded_decisions': len(per_decision), 'searched_decisions': len(searched),
            'native_iterations_per_searched_decision': sum(searched) / len(searched) if searched else None}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--games', type=int, default=40)
    p.add_argument('--budget-ms', type=int, default=500)
    p.add_argument('--opponent-search-ms', type=int, default=250)
    p.add_argument('--port', type=int, default=8340)
    p.add_argument('--pair-offset', type=int, default=850000)
    p.add_argument('--output', default='runs/eval/fp_probe_v1')
    p.add_argument('--candidate', choices=['default', 'pivot'], default=None,
                   help='play a candidate engine instead of the live default (see scripts/candidate_client.py)')
    p.add_argument('--candidate-params', default=None, help='JSON of engine numbers for the candidate; needs --native-target with a tunable build')
    p.add_argument('--native-target', default=None, help='engine build folder under runs/engine/versions/ for Cynthia (Foul Play is unaffected)')
    a = p.parse_args()
    if a.games % 2:
        p.error('use an even number of games (side-swapped pairs)')
    out = ROOT / a.output
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f'{out} already has files; use a new --output and a new --pair-offset.')
    out.mkdir(parents=True, exist_ok=True)
    uri = f'ws://127.0.0.1:{a.port}/showdown/websocket'
    env = {k: v for k, v in os.environ.items() if 'PASSWORD' not in k.upper() and k not in {'PS_USERNAME', 'SHOWDOWN_USERNAME', 'CYNTHIA_PS_USERNAME'}}
    env.update(PYTHONPATH=str(ROOT), CYNTHIA_EVAL_PAIR_OFFSET=str(a.pair_offset), CYNTHIA_EVAL_DIR=str(out),
               CYNTHIA_EVAL_GAME_LIMIT=str(a.games), CYNTHIA_EVAL_ATTEMPT='1', CYNTHIA_PROBE_OUT=str(out / 'decisions.jsonl.gz'),
               CYNTHIA_SIMULATOR_COMMIT=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT / 'vendor/pokemon-showdown', text=True).strip())
    script = 'probe_client.py'
    extra = []
    if a.candidate or a.candidate_params or a.native_target:
        script = 'candidate_client.py'
        env.update(CYNTHIA_CANDIDATE=a.candidate or 'default', CYNTHIA_CANDIDATE_PARAMS=a.candidate_params or '')
        if a.native_target:
            extra = ['--native-target', a.native_target]
        (out / 'candidate.json').write_text(json.dumps({'candidate': a.candidate or 'default', 'candidate_params': a.candidate_params,
                                                                     'native_target': a.native_target, 'budget_ms': a.budget_ms,
                                                                     'opponent_search_ms': a.opponent_search_ms, 'pair_offset': a.pair_offset}) + '\n')
    logs = {name: (out / f'{name}.log').open('w') for name in ('server', 'foulplay', 'client')}
    server = opponent = client = None
    try:
        server = subprocess.Popen(['node', 'pokemon-showdown', 'start', '--skip-build', '--no-security', str(a.port)],
                                  cwd=ROOT / 'vendor/pokemon-showdown', stdout=logs['server'], stderr=subprocess.STDOUT,
                                  env={**env, 'NODE_OPTIONS': '--require ' + str(ROOT / 'scripts/register_offset_hook.cjs')})
        wait_for('Cynthia paired evaluation fixture enabled', out / 'server.log', server, 40, 'local server')
        for _ in range(50):
            try:
                with socket.create_connection(('127.0.0.1', a.port), timeout=0.5):
                    break
            except OSError:
                time.sleep(0.2)
        opponent = subprocess.Popen([str(FOUL_PLAY / '.venv/bin/python3'), 'run.py', '--websocket-uri', uri, '--ps-username', 'fp_opponent',
                                     '--bot-mode', 'accept_challenge', '--pokemon-format', 'gen9randombattle',
                                     '--search-time-ms', str(a.opponent_search_ms), '--search-parallelism', '1', '--search-threads', '1',
                                     '--team-preview-search-time-ms', str(a.opponent_search_ms), '--team-preview-search-parallelism', '1',
                                     '--run-count', str(a.games), '--save-replay', 'never', '--log-level', 'INFO'],
                                    cwd=FOUL_PLAY, env=env, stdout=logs['foulplay'], stderr=subprocess.STDOUT)
        wait_for('Waiting for a gen9randombattle challenge', out / 'foulplay.log', opponent, 60, 'Foul Play')
        client = subprocess.Popen([sys.executable, '-u', str(ROOT / 'scripts' / script), '--uri', uri, '--username', 'cynthia_demo',
                                   '--mode', 'challenge', '--opponent', 'fp_opponent', '--games', str(a.games), '--policy', 'supported',
                                   '--decision-budget-ms', str(2 * a.budget_ms), '--processes', '1', '--challenge-cooldown', '2.0',
                                   '--results', str(out / 'client.csv'), '--search-ms', str(a.budget_ms), '--worlds', '4', '--choice', 'argmax'] + extra,
                                  cwd=ROOT, env=env, stdout=logs['client'], stderr=subprocess.STDOUT)
        started = time.monotonic()
        while client.poll() is None:
            if opponent.poll() is not None:
                raise RuntimeError('Foul Play exited early; see foulplay.log')
            if server.poll() is not None:
                raise RuntimeError('local server exited early; see server.log')
            done = sum(1 for _ in (out / 'client.jsonl').open()) if (out / 'client.jsonl').exists() else 0
            print(f'\r{done}/{a.games} games, {int(time.monotonic() - started)} s', end='', flush=True)
            time.sleep(5)
        print(f'\nclient finished with exit code {client.returncode}')
    finally:
        for process in (client, opponent, server):
            stop(process)
        for stream in logs.values():
            stream.close()
        try:
            summary = compute_summary(out)
            (out / 'compute.json').write_text(json.dumps(summary, indent=1) + '\n')
            print('Cynthia native iterations per decision:', summary['native_iterations_per_decision'],
                  '| per searched decision:', summary['native_iterations_per_searched_decision'])
        except Exception as error:                      # the audit must never hide the run's own outcome
            print('compute summary failed:', type(error).__name__, error)


if __name__ == '__main__':
    main()
