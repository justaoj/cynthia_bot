"""Independent expanded audit of clocks plus retained exact own PP."""
from scripts import audit_public_state_v23 as audit
from cynthia.engine.private_pp_v24 import PrivatePPTracker,PrivatePPFloor

def main():
 audit.LivePressureMovesTracker=PrivatePPTracker;audit.LivePressureMovesFloor=PrivatePPFloor
 audit.SOURCES=audit.SOURCES+['cynthia/engine/residual_clock_v23.py','cynthia/engine/private_pp_v24.py','scripts/audit_private_pp_v24.py']
 audit.main()

if __name__=='__main__':main()
