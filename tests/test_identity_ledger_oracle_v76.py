"""Separate simulator truth confirms episode binding; never fed to the ledger."""
import subprocess
import pytest
from cynthia.eval.simulator import Simulator,ROOT
from cynthia.diagnostics.identity_ledger_v75 import PublicIdentityLedger

class LedgerOracleSimulator(Simulator):
 def __enter__(self):
  self.proc=subprocess.Popen(['node',str(ROOT/'scripts/simulator_identity_ledger_v76.cjs')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True);return self

@pytest.mark.parametrize('caster_is_disguised',[False,True])
def test_actual_caster_episode_survives_same_public_name_return(caster_is_disguised):
 drednaw={'species':'Drednaw','ability':'Strong Jaw','moves':['splash'],'teraType':'Water'}
 zoroark={'species':'Zoroark-Hisui','ability':'Illusion','moves':['hypervoice'],'teraType':'Normal'}
 team=[zoroark,drednaw] if caster_is_disguised else [drednaw,zoroark]
 with LedgerOracleSimulator() as sim:
  state=sim.call(op='init',seed=[75,76,38,19],p1={'team':team},p2={'team':[{'species':'Mew','ability':'Synchronize','moves':['splash']}]})
  state=sim.call(op='choose',side='p1',choice='move 1 terastallize');state=sim.call(op='choose',side='p2',choice='move 1')
  state=sim.call(op='choose',side='p1',choice='switch 2');state=sim.call(op='choose',side='p2',choice='move 1')
  state=sim.call(op='choose',side='p1',choice='move 1');state=sim.call(op='choose',side='p2',choice='move 1')
  # The observer provides public text alone; oracle labels are separate.
  ledger=PublicIdentityLedger().feed(state['views'][1]['log']);casts=sim.call(op='tera_truth');entries=sim.call(op='episode_truth')
 assert len(casts)==1 and casts[0]['entry_serial']==1
 actual=casts[0];cast,=ledger.tera_history();ours=[f for f in ledger.facts if f.kind=='entry' and f.side=='p1']
 assert len(ours)==2 and ours[0].value==ours[1].value=='Drednaw'
 assert cast['episode']==ours[0].episode and cast['episode']!=ours[1].episode
 assert actual['original_species']==('Zoroark-Hisui' if caster_is_disguised else 'Drednaw')
 assert cast['tera_type']==actual['tera_type']==('Normal' if caster_is_disguised else 'Water')
 assert len([f for f in entries if f['side']=='p1'])==2
 assert not ledger.issues and cast['identity_claim'].startswith('Unresolved')
