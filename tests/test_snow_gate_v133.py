import hashlib,json
from pathlib import Path
import pytest
from cynthia.eval import snow_gate_v133 as gate

def test_snow_gate_fails_for_missing_partial_and_modified_proof(tmp_path,monkeypatch):
 monkeypatch.setattr(gate,'ROOT',tmp_path);monkeypatch.setattr(gate,'ability_gate',lambda:True)
 assert not gate.tracker_gate_passes()
 p=tmp_path/'runs/tracker/snow_input_gate_v133.json';p.parent.mkdir(parents=True);source=tmp_path/'source';source.write_text('fixed');report=tmp_path/'report';report.write_text('10000 constructor comparisons')
 sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
 r={'passed':True,'runtime_policy':'cynthia.engine.snow_state_v130.SnowAbilityDamageFloor','positions':10000,'nonweather_differences':0,'source_hashes':{'source':sha(source)},'report_hashes':{'report':sha(report)}}
 p.write_text(json.dumps(r));assert gate.tracker_gate_passes()
 r['positions']=9999;p.write_text(json.dumps(r));assert not gate.tracker_gate_passes()
 r['positions']=10000;p.write_text(json.dumps(r));source.write_text('changed');assert not gate.tracker_gate_passes()

def test_worker_cannot_skip_snow_input_gate(monkeypatch):
 from cynthia.client import snow_initializer_v134 as init
 monkeypatch.setattr(gate,'tracker_gate_passes',lambda:False)
 with pytest.raises(RuntimeError,match='gate'):init.initialize('supported',0,None,{'budget_ms':500,'worlds':4})
