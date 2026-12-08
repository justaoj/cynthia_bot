"""Run frozen conditional damage calibration on the exact selected native binary."""
import hashlib,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
TARGET=ROOT/'runs/engine/versions/struggle_pr29'
sys.path.insert(0,str(TARGET))
import poke_engine
package=Path(poke_engine.__file__).parent
assert package.resolve()==(TARGET/'poke_engine').resolve()
assert hashlib.sha256(next(package.glob('*.so')).read_bytes()).hexdigest()=='f510ddd916eafe1b54a13d8e8fcf2c95589312cf0267b7335cc185907b56fa1c'
from scripts import audit_conditional_damage_v22 as audit

def main():
 audit.PARENT_SOURCES=audit.PARENT_SOURCES+['scripts/audit_damage_pr29_v24.py']
 audit.main()

if __name__=='__main__':main()
