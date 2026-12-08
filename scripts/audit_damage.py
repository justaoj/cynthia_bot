"""Measure the installed calculate_damage API against simulator maxima."""
import argparse
import hashlib
import importlib.metadata
import poke_engine
import collections
import gzip
import json
from pathlib import Path
import subprocess
from poke_engine import calculate_damage
from cynthia.engine.convert import convert
from cynthia.eval.simulator import ROOT


def main():
    p=argparse.ArgumentParser();p.add_argument('--positions',type=int,default=10000);p.add_argument('--input',default='runs/engine/positions');p.add_argument('--output',default='runs/engine/damage_parity.json');a=p.parse_args()
    n=matches=failures=0;examples=[];by_move=collections.Counter();errors=collections.Counter()
    for path in sorted((ROOT/a.input).glob('game_*.json.gz')):
        data=json.loads(gzip.decompress(path.read_bytes()))
        for case in data['positions']:
            if n>=a.positions:break
            n+=1
            try:
                state=convert(case['frame']);actual=calculate_damage(state,*case['moves'],case['side_one_moves_first'])
                expected=case['showdown_damage'];normalized=[list(x) if x is not None else None for x in actual]
                equal=normalized==expected
                if equal:matches+=1
                else:
                    failures+=1;by_move.update(case['moves'])
                    if len(examples)<100:examples.append({'game_seed':data['seed'],'turn':case['turn'],'moves':case['moves'],'engine':normalized,'showdown':expected,
                        'active':[s['pokemon'][int(s['active_index'])] for s in case['frame']['sides']],
                        'weather':case['frame']['weather'],'terrain':case['frame']['terrain']})
            except BaseException as e:
                failures+=1;errors[type(e).__name__]+=1
                if len(examples)<100:examples.append({'game_seed':data['seed'],'turn':case['turn'],'moves':case['moves'],'error':str(e),'type':type(e).__name__})
        if n>=a.positions:break
    record={'code_version':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'positions':n,'matches':matches,'failures':failures,
        'match_fraction':matches/max(1,n),'gate_pass':n>=10000 and matches/max(1,n)>=.99,'errors':dict(errors),'mismatch_moves':dict(by_move),'examples':examples,
        'package_version':importlib.metadata.version('poke-engine'),'module_path':str(Path(poke_engine.__file__).resolve()),
        'audit_source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'api_semantics':'The installed calculate_damage returns each side normal/critical maximum; Showdown forced to 100% roll for the same calls.',
        'limitation':'This does not validate all 16 random damage rolls. generate_instructions uses averaged damage; the API behavior is documented rather than reported as 16-roll equality.'}
    (ROOT/a.output).write_text(json.dumps(record,indent=2)+'\n');print(json.dumps({k:v for k,v in record.items() if k!='examples'},indent=2))


if __name__=='__main__':main()
