"""The single playing-code gate: unchanged files pass, any change or missing evidence blocks play."""
import importlib.util
import json
from pathlib import Path

from cynthia.eval import gate

ROOT = Path(__file__).resolve().parents[1]


def make_gate_module():
    spec = importlib.util.spec_from_file_location('make_gate', ROOT / 'scripts/make_gate.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def project(tmp_path, evidence=None, passed=True):
    source = tmp_path / 'cynthia/a.py'
    source.parent.mkdir(parents=True)
    source.write_text('x = 1\n')
    record = {'kind': 'default playing-code gate', 'passed': passed,
              'evidence': evidence or {'tracker': True, 'ladder_timer': True},
              'sources': {'cynthia/a.py': gate.digest(source)}}
    manifest = tmp_path / 'runs/gates/default.json'
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps(record))
    return source, manifest


def test_unchanged_sources_pass_and_any_edit_fails(tmp_path):
    source, _ = project(tmp_path)
    assert gate.status(tmp_path)[0]
    source.write_text('x = 2\n')
    ok, reason, _ = gate.status(tmp_path)
    assert not ok and 'cynthia/a.py changed' in reason
    source.unlink()
    assert 'missing' in gate.status(tmp_path)[1]


def test_missing_invalid_or_failed_manifest_blocks(tmp_path):
    assert not gate.status(tmp_path)[0]
    _, manifest = project(tmp_path, passed=False)
    assert not gate.status(tmp_path)[0]
    manifest.write_text('{')
    assert not gate.status(tmp_path)[0]
    manifest.write_text(json.dumps({'kind': 'default playing-code gate', 'passed': True, 'sources': {'../x': 'a'}}))
    assert 'invalid path' in gate.status(tmp_path)[1]


def test_play_needs_recorded_evidence_not_just_matching_hashes(tmp_path, monkeypatch):
    _, manifest = project(tmp_path, evidence={'tracker': True, 'ladder_timer': False})
    monkeypatch.setattr(gate, 'ROOT', tmp_path)
    monkeypatch.setattr(gate, 'MANIFEST', manifest)
    monkeypatch.setattr(gate.status, '__defaults__', (tmp_path, None))
    assert gate.tracker_gate_passes() is True
    assert gate.approved() is False


def test_only_gate_import_lines_may_differ_from_the_base():
    tool = make_gate_module()
    old = 'a = 1\nfrom cynthia.eval.snow_gate_v133 import tracker_gate_passes\nb = 2\n'
    assert tool.only_gate_lines_changed(old, old.replace('snow_gate_v133', 'gate'))
    assert not tool.only_gate_lines_changed(old, old.replace('b = 2', 'b = 3'))
    assert not tool.only_gate_lines_changed(old, old.replace('snow_gate_v133', 'gate').replace('a = 1', 'a = 0'))


def test_playing_files_follow_imports_inside_functions(tmp_path):
    tool = make_gate_module()
    for name, text in {'cynthia/__init__.py': '', 'cynthia/client/main.py': 'def f():\n from cynthia.engine import floor\n',
                       'cynthia/client/ladder_main.py': 'from .main import f\n', 'cynthia/engine/floor.py': 'from . import worlds\n',
                       'cynthia/engine/worlds.py': '', 'cynthia/engine/unused.py': ''}.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    files = tool.playing_files(tmp_path)
    assert {'cynthia/client/main.py', 'cynthia/client/ladder_main.py', 'cynthia/engine/floor.py', 'cynthia/engine/worlds.py'} <= files
    assert 'cynthia/engine/unused.py' not in files
