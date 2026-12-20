"""The one gate for the playing code.

``runs/gates/default.json`` lists the sha256 of every file the default bot uses to choose a move:
the source files imported from ``cynthia.client.main`` / ``cynthia.client.ladder_main`` and the
generated data files they read. Play is allowed only while all of those files are unchanged.

The file is written by ``scripts/make_gate.py`` and by nothing else. It replaces the earlier chain
of per-experiment gates (borrowed v32 -> cached PP v41 -> ... -> snow v133, plus the ladder timer
gate and the neutral-identity extensions), which pinned every historical experiment file and so
made it impossible to delete any of them. Those gates and their reports are still at the git tag
``pre-simplify``; ``make_gate.py --from-base`` checks that they passed there before it writes the
first manifest.
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / 'runs/gates/default.json'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def status(root=ROOT, manifest=None):
    """Return ``(ok, reason, record)``. ``reason`` names the first problem found."""
    root = Path(root)
    path = Path(manifest) if manifest else root / MANIFEST.relative_to(ROOT)
    try:
        record = json.loads(path.read_text())
    except OSError:
        return False, f'{path} is missing; run scripts/make_gate.py', {}
    except ValueError:
        return False, f'{path} is not valid JSON', {}
    sources = record.get('sources')
    if record.get('kind') != 'default playing-code gate' or record.get('passed') is not True or not isinstance(sources, dict) or not sources:
        return False, 'gate file is incomplete or did not pass', record
    for name, expected in sorted(sources.items()):
        relative = Path(name)
        if relative.is_absolute() or '..' in relative.parts:
            return False, f'invalid path in gate file: {name}', record
        try:
            if digest(root / relative) != expected:
                return False, f'{name} changed since the gate was written', record
        except OSError:
            return False, f'{name} is missing', record
    return True, 'ok', record


def tracker_gate_passes():
    """The tracker and world-building code is the validated version."""
    ok, _, record = status()
    return ok and record.get('evidence', {}).get('tracker') is True


def approved():
    """The ladder time manager is the version that passed the 50-game real-timer check."""
    ok, _, record = status()
    return ok and record.get('evidence', {}).get('ladder_timer') is True
