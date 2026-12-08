"""Independent set-label audit of retained original-item evidence."""
import hashlib,json,sys
from pathlib import Path
from scripts import audit_speed_evidence as audit
from cynthia.engine.original_item_evidence import OriginalItemMemory,item_likelihood
from cynthia.data.collect import atomic
ROOT=Path(__file__).resolve().parents[1]


def main():
    paths=['scripts/audit_original_item_evidence.py','cynthia/engine/original_item_evidence.py'];hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in paths}
    directory=ROOT/sys.argv[sys.argv.index('--output')+1];directory.mkdir(parents=True,exist_ok=True);config=directory/'adapter.settings.json'
    if config.exists() and json.loads(config.read_text())!=hashes:raise RuntimeError('Original item evidence changed; new audit output required')
    atomic(config,hashes)
    audit.SpeedMemory=OriginalItemMemory;audit.constraint_likelihood=item_likelihood;audit.main()
    output=ROOT/sys.argv[sys.argv.index('--output')+1]/'report.json';result=json.loads(output.read_text());result['evidence_kind']='Retained original held item; current item remains separate';result['item_mean_ll']=result['speed_mean_ll'];result['adapter_source_hashes']=hashes
    result['source_unchanged'] &= all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items());result['gate_pass'] &= result['source_unchanged'];atomic(output,result)

if __name__=='__main__':main()
