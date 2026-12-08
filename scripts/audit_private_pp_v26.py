"""Expanded audit with native-schema base types and explicit hazard layers."""
import subprocess
from scripts import audit_public_state_v23 as audit
from cynthia.engine.private_pp_v24 import PrivatePPTracker,PrivatePPFloor
from cynthia.eval.simulator import Simulator,ROOT

class LayerSimulator(Simulator):
 def __enter__(self):
  self.proc=subprocess.Popen(['node',str(ROOT/'scripts/simulator_v26.cjs')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
  return self

def main():
 audit.LivePressureMovesTracker=PrivatePPTracker;audit.LivePressureMovesFloor=PrivatePPFloor;audit.Simulator=LayerSimulator
 audit.SOURCES=audit.SOURCES+['cynthia/engine/residual_clock_v23.py','cynthia/engine/private_pp_v24.py','scripts/audit_private_pp_v26.py','scripts/simulator_v26.cjs','scripts/audit_frame_v25.cjs','scripts/audit_frame_v26.cjs']
 audit.main()

if __name__=='__main__':main()
