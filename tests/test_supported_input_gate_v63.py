import hashlib,json
from cynthia.eval import supported_input_gate_v63 as gate


def test_gate_stays_closed_until_actual_class_and_all_current_proofs(tmp_path,monkeypatch):
 monkeypatch.setattr(gate,'ROOT',tmp_path);assert gate.tracker_gate_passes() is False
 p=tmp_path/'runs/tracker/supported_input_gate_v63.json';p.parent.mkdir(parents=True);source=tmp_path/'policy';source.write_text('frozen');proof=tmp_path/'proof';proof.write_text('verified');r={'passed':True,'runtime_tracker':'cynthia.battle.no_target_v45.NoTargetMovesTracker','battles':31653,'accepted_native_support_calibration_and_holdouts_verified':True,'source_hashes':{'policy':hashlib.sha256(source.read_bytes()).hexdigest()},'report_hashes':{'proof':hashlib.sha256(proof.read_bytes()).hexdigest()}};p.write_text(json.dumps(r));assert gate.tracker_gate_passes()
 proof.write_text('changed');assert gate.tracker_gate_passes() is False;proof.write_text('verified');source.write_text('changed');assert gate.tracker_gate_passes() is False


def test_wrong_actual_class_or_incomplete_corpus_cannot_reuse_gate(tmp_path,monkeypatch):
 monkeypatch.setattr(gate,'ROOT',tmp_path);p=tmp_path/'runs/tracker/supported_input_gate_v63.json';p.parent.mkdir(parents=True)
 for klass,n in [('cynthia.battle.borrowed_items_v32.BorrowedMovesTracker',31653),('cynthia.battle.no_target_v45.NoTargetMovesTracker',31652)]:
  p.write_text(json.dumps({'passed':True,'runtime_tracker':klass,'battles':n,'accepted_native_support_calibration_and_holdouts_verified':True,'source_hashes':{'x':'fake'},'report_hashes':{'y':'fake'}}));assert gate.tracker_gate_passes() is False
