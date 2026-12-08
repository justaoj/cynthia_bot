"""Black-box public-API regression fixtures for an unchanged engine binary."""
import argparse,hashlib,json
from pathlib import Path
import poke_engine
from poke_engine import State,Side,Pokemon,Move,monte_carlo_tree_search


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);a=p.parse_args();rows=[]
    for name,ours,theirs in [('own_exhausted',0,16),('foe_exhausted',16,0),('both_exhausted',0,0),('gen9_tera_control',16,16)]:
        state=State(side_one=Side(pokemon=[Pokemon(id='pikachu',hp=1000,maxhp=1000,moves=[Move(id='tackle',pp=ours)])]),side_two=Side(pokemon=[Pokemon(id='eevee',hp=1000,maxhp=1000,moves=[Move(id='splash',pp=theirs)])]))
        try:
            r=monte_carlo_tree_search(state,iterations=100,threads=1);one=[m.move_choice for m in r.side_one];two=[m.move_choice for m in r.side_two]
            passed=(('struggle' in one) if ours==0 else bool(one)) and (('struggle' in two) if theirs==0 else bool(two))
            if name=='gen9_tera_control':passed &= any(m.endswith('-tera') for m in one)
            rows.append({'fixture':name,'pass':passed,'side_one':one,'side_two':two,'visits':r.total_visits})
        except BaseException as error:
            if isinstance(error,(KeyboardInterrupt,SystemExit)):raise
            rows.append({'fixture':name,'pass':False,'error':type(error).__name__+': '+str(error)})
    binary=next(Path(poke_engine.__file__).parent.glob('*.so'));d={'binary':str(binary),'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'fixtures':rows,'all_pass':all(r['pass'] for r in rows)};Path(a.output).write_text(json.dumps(d,indent=2)+'\n');print(json.dumps(d,indent=2))

if __name__=='__main__':main()
