import hashlib
import pytest
from scripts import prepare_native_candidates_v90 as build


def test_build_operation_cannot_start_while_internal_or_external_queue_active(monkeypatch):
 monkeypatch.setattr(build,'read',lambda p:{'finished':False,'stage':'running_qualified_external_400'})
 monkeypatch.setattr(build.subprocess,'Popen',lambda *a,**k:pytest.fail('Build interfered with frozen benchmark'))
 with pytest.raises(RuntimeError,match='still active'):build.build_all({})


def test_existing_partial_install_is_preserved_not_overwritten(tmp_path,monkeypatch):
 monkeypatch.setattr(build,'ROOT',tmp_path);monkeypatch.setattr(build,'require_quiet_queue',lambda:None);monkeypatch.setattr(build,'assert_frozen',lambda pre:None)
 target=tmp_path/'partial';target.mkdir();(target/'valuable').write_text('keep')
 monkeypatch.setattr(build.subprocess,'Popen',lambda *a,**k:pytest.fail('Existing install overwritten'))
 with pytest.raises(RuntimeError,match='never overwrite'):build.install({'target':'partial'},{},{},tmp_path/'status.json')
 assert (target/'valuable').read_text()=='keep'


def test_changed_original_binary_stops_candidate_work(tmp_path,monkeypatch):
 monkeypatch.setattr(build,'ROOT',tmp_path);p=tmp_path/'original.so';p.write_bytes(b'original');sha=hashlib.sha256(p.read_bytes()).hexdigest();pre={'source_hashes':{},'unchanged_original_binaries':{'original.so':sha}};build.assert_frozen(pre);p.write_bytes(b'changed')
 with pytest.raises(RuntimeError,match='Pinned file changed'):build.assert_frozen(pre)
