"""Run the independent, truth-separated set-likelihood audit for hazard evidence."""
import hashlib,json,sys
from pathlib import Path
from scripts import audit_speed_evidence as audit
from cynthia.engine.hazard_evidence import HazardMemory,hazard_likelihood
from cynthia.data.collect import atomic


def main():
    output=audit.ROOT/sys.argv[sys.argv.index('--output')+1];output.mkdir(parents=True,exist_ok=True)
    paths=['scripts/audit_hazard_evidence.py','cynthia/engine/hazard_evidence.py'];hashes={p:hashlib.sha256((audit.ROOT/p).read_bytes()).hexdigest() for p in paths}
    config=output/'hazard_sources.json'
    if config.exists() and json.loads(config.read_text())!=hashes:raise RuntimeError('Hazard audit source changed; use a new output')
    atomic(config,hashes);audit.SpeedMemory=HazardMemory;audit.constraint_likelihood=hazard_likelihood;audit.main()
    path=output/'report.json';record=json.loads(path.read_text());record['hazard_mean_ll']=record['speed_mean_ll'];record['source_hashes'].update(hashes);record['source_unchanged'] &= all(hashlib.sha256((audit.ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items());record['gate_pass'] &= record['source_unchanged'];record['metric_note']='speed_* fields are inherited audit schema aliases for hazard-evidence likelihood';atomic(path,record)

if __name__=='__main__':main()
