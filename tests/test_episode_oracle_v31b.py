import subprocess
from cynthia.eval.simulator import Simulator,ROOT

class OracleSimulator(Simulator):
 def __enter__(self):
  self.proc=subprocess.Popen(['node',str(ROOT/'scripts/simulator_episodes_v31b.cjs')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True);return self


def test_switch_oracle_counts_once_per_entry_and_distinguishes_same_public_name():
 with OracleSimulator() as sim:
  s=sim.call(op='init',seed=[101,31,44,71],p1={'team':[{'species':'Zoroark','ability':'Illusion','moves':['uturn']},{'species':'Palafin','ability':'Zero to Hero','moves':['wavecrash']}]},p2={'team':[{'species':'Mew','ability':'Synchronize','moves':['splash']}]})
  labels=sim.call(op='episode_truth');assert len(labels)==2
  first=next(x for x in labels if x['side']=='p1');assert first['serial']==1 and first['set']['species']=='Zoroark' and first['shown_name']=='Palafin'
  s=sim.call(op='choose',side='p1',choice='move 1');s=sim.call(op='choose',side='p2',choice='move 1');s=sim.call(op='choose',side='p1',choice='switch 2');labels=sim.call(op='episode_truth');ours=[x for x in labels if x['side']=='p1'];assert len(ours)==2 and ours[1]['serial']==2 and ours[1]['set']['species']=='Palafin' and ours[1]['shown_name']=='Palafin'
