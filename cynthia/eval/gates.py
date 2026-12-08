"""Explicit current-source tracker prerequisite for experimental search jobs."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]


def tracker_gate_passes():
    path=ROOT/'runs/tracker/current_gate.json'
    if not path.exists():return False
    record=json.loads(path.read_text())
    return record.get('passed') is True and record.get('tracker_sha256')==hashlib.sha256((ROOT/'cynthia/battle/tracker.py').read_bytes()).hexdigest()
