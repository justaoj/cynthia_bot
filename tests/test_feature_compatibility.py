import hashlib
import json
from pathlib import Path
from cynthia.learn.inference import compatible_feature_change

ROOT=Path(__file__).resolve().parents[1]


def test_only_exact_proven_tracker_change_is_feature_compatible():
    record=json.loads((ROOT/'data/tracker_feature_compatibility.json').read_text())['changes'][0]
    assert compatible_feature_change(record['path'],record['from_sha256'],record['to_sha256'],'v2')==record
    assert compatible_feature_change(record['path'],'unrecognized',record['to_sha256'],'v2') is None
    assert compatible_feature_change('cynthia/learn/features_v2.py',record['from_sha256'],record['to_sha256'],'v2') is None
    assert compatible_feature_change(record['path'],record['from_sha256'],'unrecognized','v2') is None
