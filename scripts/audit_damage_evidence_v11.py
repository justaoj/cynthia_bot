"""Independent calibration of public Tera-safe, soft damage likelihoods."""
import hashlib,json,sys
from pathlib import Path
import poke_engine
from scripts import audit_speed_evidence as audit
from cynthia.engine.damage_evidence_v11 import TeraSafeDamageMemory,damage_likelihood
from cynthia.engine.tera_return_v11 import TeraReturnTracker
from scripts.audit_tera_return_v11 import SOURCES as TERA_SOURCES
from cynthia.data.collect import atomic


def main():
    output=audit.ROOT/sys.argv[sys.argv.index('--output')+1];output.mkdir(parents=True,exist_ok=True);package=Path(poke_engine.__file__).parent
    paths=TERA_SOURCES+['scripts/audit_damage_evidence_v11.py','cynthia/engine/damage_evidence_v11.py','cynthia/engine/damage_evidence_v10.py','cynthia/engine/convert.py',str(package/'__init__.py'),str(next(package.glob('*.so')))];hashes={p:hashlib.sha256((audit.ROOT/p).read_bytes()).hexdigest() for p in paths}
    config=output/'damage_sources.json'
    if config.exists() and json.loads(config.read_text())!=hashes:raise RuntimeError('Damage audit source changed; use a new output')
    atomic(config,hashes);audit.SpeedMemory=TeraSafeDamageMemory;audit.constraint_likelihood=damage_likelihood;audit.MechanicsTracker=TeraReturnTracker;audit.main()
    path=output/'report.json';record=json.loads(path.read_text());record['damage_mean_ll']=record['speed_mean_ll'];record['source_hashes'].update(hashes);record['source_unchanged'] &= all(hashlib.sha256((audit.ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items());record['gate_pass'] &= record['source_unchanged'];record['metric_note']='speed_* aliases mean soft damage likelihood; does not clear failed native exact-damage gate';atomic(path,record)

if __name__=='__main__':main()
