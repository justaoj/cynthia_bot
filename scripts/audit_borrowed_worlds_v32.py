"""Fresh conditional damage-world regression check with corrected public input."""
from scripts import audit_damage_worlds_v28c as audit
from cynthia.battle.borrowed_items_v32 import BorrowedMovesTracker

def main():
 audit.LivePressureMovesTracker=BorrowedMovesTracker;audit.PARENT_SOURCES=audit.PARENT_SOURCES+['cynthia/battle/borrowed_items_v32.py','scripts/audit_borrowed_worlds_v32.py'];audit.main()

if __name__=='__main__':main()
