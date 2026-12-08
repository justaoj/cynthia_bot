"""Reproducible offline provenance evidence, not a fourth playing-model attempt."""
import hashlib,json,subprocess
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.diagnostics.identity_ledger_v75 import PublicIdentityLedger
from cynthia.eval.simulator import Simulator,ROOT

class OracleSimulator(Simulator):
 def __enter__(self):
  self.proc=subprocess.Popen(['node',str(ROOT/'scripts/simulator_identity_ledger_v76.cjs')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True);return self

def oracle_case(disguised):
 drednaw={'species':'Drednaw','ability':'Strong Jaw','moves':['splash'],'teraType':'Water'};zoroark={'species':'Zoroark-Hisui','ability':'Illusion','moves':['hypervoice'],'teraType':'Normal'}
 with OracleSimulator() as sim:
  state=sim.call(op='init',seed=[75,76,38,19],p1={'team':[zoroark,drednaw] if disguised else [drednaw,zoroark]},p2={'team':[{'species':'Mew','ability':'Synchronize','moves':['splash']}]})
  for own in ['move 1 terastallize','switch 2','move 1']:
   state=sim.call(op='choose',side='p1',choice=own);state=sim.call(op='choose',side='p2',choice='move 1')
  public=state['views'][1]['log'];ledger=PublicIdentityLedger().feed(public);truth=sim.call(op='tera_truth')
 cast,=ledger.tera_history();entries=[f for f in ledger.facts if f.kind=='entry' and f.side=='p1']
 assert len(truth)==1 and truth[0]['entry_serial']==1 and len(entries)==2 and entries[0].value==entries[1].value=='Drednaw'
 assert cast['episode']==entries[0].episode and cast['episode']!=entries[1].episode and cast['tera_type']==truth[0]['tera_type']
 assert truth[0]['original_species']==('Zoroark-Hisui' if disguised else 'Drednaw') and not ledger.issues
 return {'public_only_input':public,'public_ledger':cast,'separate_truth_label_never_fed_to_ledger':truth[0],'both_same_name_entries_distinct':True}

def main():
 fixture=ROOT/'runs/engine/clean_episodes_failure_v54/public_fixture.json';data=json.loads(fixture.read_text());public=data['public_log'];ledger=PublicIdentityLedger().feed(public);cast=next(x for x in ledger.tera_history() if x['side']=='p1');shadows=[f for f in ledger.facts if f.side=='p1' and f.kind=='move' and f.value=='Hyper Voice' and f.episode!=cast['episode']]
 assert cast['displayed_species_at_entry']=='Drednaw' and cast['tera_type']=='Water' and shadows and not ledger.issues
 assert {m['value'] for m in cast['moves_in_that_entry']}=={'Stone Edge','Shell Smash'}
 files=['cynthia/diagnostics/identity_ledger_v75.py','scripts/diagnose_identity_ledger_v76.py','scripts/tera_truth_v76.cjs','scripts/simulator_identity_ledger_v76.cjs','scripts/episode_truth_v31b.cjs','tests/test_identity_ledger_v75.py','tests/test_identity_ledger_oracle_v76.py','runs/identity_ledger_v76_oracle_tests.log']
 assert '8 passed' in (ROOT/files[-1]).read_text()
 proof={'diagnostic_representation_verified':True,'known_failed_prefix_sha256':hashlib.sha256(public.encode()).hexdigest(),'known_failed_fixture_sha256':hashlib.sha256(fixture.read_bytes()).hexdigest(),'old_failure_seed':620693,'original_public_tera_fact':cast,'later_separate_hyper_voice_episodes':[f.episode for f in shadows],'simulator_oracle_cases':[oracle_case(False),oracle_case(True)],'sources':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in files},'ledger_input':'Public protocol text only; no private requests, truth labels, old tracker or role model','eight_tests_pass':True,'no_identity_inference_or_native_world_repair':True,'no_policy_or_existing_source_changes':True,'family_still_deferred_after_three_attempts':True,'not_a_fourth_model_attempt':True,'no_gate_or_empirical_cap_relaxation':True,'native_damage_gate':'FAILED','not_a_correctness_or_strength_gate_for_any_playing_model':True}
 atomic(ROOT/'runs/engine/identity_ledger_v76/diagnosis.json',proof);print(json.dumps({k:proof[k] for k in ['diagnostic_representation_verified','old_failure_seed','eight_tests_pass','no_identity_inference_or_native_world_repair','family_still_deferred_after_three_attempts','not_a_fourth_model_attempt']},indent=2))
if __name__=='__main__':main()
