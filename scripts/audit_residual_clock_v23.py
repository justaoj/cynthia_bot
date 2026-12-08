"""Re-run the expanded independent audit with only the residual-clock fix."""
from scripts import audit_public_state_v23 as audit
from cynthia.engine.residual_clock_v23 import ResidualClockTracker,ResidualClockFloor

def main():
 audit.LivePressureMovesTracker=ResidualClockTracker;audit.LivePressureMovesFloor=ResidualClockFloor
 audit.SOURCES=audit.SOURCES+['cynthia/engine/residual_clock_v23.py','scripts/audit_residual_clock_v23.py']
 audit.main()

if __name__=='__main__':main()
