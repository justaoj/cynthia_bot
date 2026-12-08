"""Reproducible black-box root availability probes for unchanged native builds."""
import argparse,hashlib,json
from pathlib import Path
import poke_engine
from poke_engine import State,Side,Pokemon,Move,monte_carlo_tree_search


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);args=p.parse_args();rows=[]
    fixtures=[('choice','choicespecs',['tackle','splash'],[16,16],set(),'move:0'),('vest','assaultvest',['tackle','splash'],[16,16],set(),'move:none'),('hammer','none',['gigatonhammer','splash'],[16,16],set(),'move:0'),('throatchop','none',['boomburst','splash'],[16,16],{'throatchop'},'move:none'),('healblock','none',['recover','tackle'],[16,16],{'healblock'},'move:none'),('disable','none',['tackle','splash'],[16,16],{'disable'},'move:0'),('outrage_lock','none',['outrage','splash'],[16,16],{'lockedmove'},'move:0'),('exhausted_slot','none',['revivalblessing','splash'],[0,16],set(),'move:none')]
    for name,item,moves,pp,flags,last in fixtures:
        state=State(side_one=Side(pokemon=[Pokemon(id='eevee',hp=1000,maxhp=1000,item=item,moves=[Move(id=m,pp=n) for m,n in zip(moves,pp)])],volatile_statuses=flags,last_used_move=last),side_two=Side(pokemon=[Pokemon(id='eevee',hp=1000,maxhp=1000,moves=[Move(id='splash')])]))
        result=monte_carlo_tree_search(state,iterations=20,threads=1)
        rows.append({'fixture':name,'item':item,'moves':moves,'pp':pp,'volatiles':sorted(flags),'last_used_move':last,'native_options':[x.move_choice for x in result.side_one]})
    package=Path(poke_engine.__file__).parent;binary=next(package.glob('*.so'));record={'source':'Public API only; no opponent code or implementation details accessed','binary':str(binary),'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'probe_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'rows':rows};Path(args.output).write_text(json.dumps(record,indent=2)+'\n');print(json.dumps({r['fixture']:r['native_options'] for r in rows}))

if __name__=='__main__':main()
