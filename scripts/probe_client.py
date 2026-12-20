"""The normal local client, plus a record of every decision for later analysis. Plays exactly like the default.

Used by scripts/run_fp_probe.py. For each move it sends, it appends one line to $CYNTHIA_PROBE_OUT with what
the search predicted the opponent would do, and the snapshot and request needed to re-run predictors offline.
"""
import gzip
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import cynthia.client.snow_main_v134 as base  # noqa: E402
from cynthia.client.worker import policy_snapshot  # noqa: E402


class ProbeClient(base.Client):
    public_lines = None

    async def handle(self, payload):
        """Keep each battle room's public protocol lines (everything except our private requests)."""
        out = os.environ.get('CYNTHIA_PROBE_OUT')
        lines = payload.split('\n')
        if out and lines and lines[0].startswith('>battle-'):
            if self.public_lines is None:
                self.public_lines = {}
            kept = [line for line in lines[1:] if line and not line.startswith('|request|')]
            if kept:
                self.public_lines.setdefault(lines[0][1:], []).extend(kept)
                folder = Path(out).parent / 'logs'
                folder.mkdir(exist_ok=True)
                with (folder / (lines[0][1:] + '.log')).open('a') as stream:
                    stream.write('\n'.join(kept) + '\n')
        await super().handle(payload)

    async def send(self, text):
        if '|/choose ' in text and os.environ.get('CYNTHIA_PROBE_OUT'):
            try:
                room, rest = text.split('|/choose ', 1)
                state = self.rooms[room]
                tracker, diagnostics = state['tracker'], state.get('decision_diagnostics') or {}
                record = {'room': room, 'turn': tracker.turn, 'own': tracker.own, 'choice': rest.split('|', 1)[0],
                          'forced_switch': bool((state.get('request') or {}).get('forceSwitch')),
                          'public_lines': len((self.public_lines or {}).get(room, [])),
                          'shares': diagnostics.get('shares'), 'opponent_prediction': diagnostics.get('opponent_root_distribution'),
                          'sampled_worlds': diagnostics.get('sampled_worlds'),
                          'native_visits': diagnostics.get('native_visits', 0), 'worlds_completed': diagnostics.get('worlds_completed'),
                          'native_ms_requested': diagnostics.get('native_ms_requested'),
                          'snapshot': policy_snapshot(tracker), 'request': state.get('request')}
                with gzip.open(os.environ['CYNTHIA_PROBE_OUT'], 'at') as stream:
                    stream.write(json.dumps(record, default=lambda value: sorted(value) if isinstance(value, (set, frozenset)) else str(value)) + '\n')
            except Exception as error:                      # recording must never affect play
                print('probe record failed:', type(error).__name__, error, flush=True)
        await super().send(text)


if __name__ == '__main__':
    base.Client = ProbeClient
    base.main()
