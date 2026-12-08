"""Compare native entry-hazard transitions with independent Showdown fixtures."""
import argparse,hashlib,json
from pathlib import Path
import poke_engine
from poke_engine import State,Side,Pokemon,Move,SideConditions,generate_instructions
from cynthia.eval.simulator import Simulator


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);a=p.parse_args();rows=[]
    for layers in [1,2,3]:
        with Simulator() as sim:
            team=[{'species':'Pikachu','moves':['splash'],'level':100,'ability':'Static'},{'species':'Eevee','moves':['splash'],'level':100,'ability':'Run Away','ivs':{'hp':20},'evs':{}}]
            state=sim.call(op='init',seed=[222,0,7,6],p1={'team':team},p2={'team':[{'species':'Skarmory','moves':['spikes','splash'],'level':100,'ability':'Sturdy'}]})
            for _ in range(layers):state=sim.call(op='choose',side='p1',choice='move 1');state=sim.call(op='choose',side='p2',choice='move 1')
            maximum=int(state['views'][0]['request']['side']['pokemon'][1]['condition'].split('/')[1]);state=sim.call(op='choose',side='p1',choice='switch 2');state=sim.call(op='choose',side='p2',choice='move 2')
            actual=next(mon for mon in state['views'][0]['request']['side']['pokemon'] if mon['active']);expected=int(actual['condition'].split('/')[0])
        native=State(side_one=Side(pokemon=[Pokemon(id='pikachu',moves=[Move(id='splash')]),Pokemon(id='eevee',hp=maximum,maxhp=maximum,moves=[Move(id='splash')])],side_conditions=SideConditions(spikes=layers)),side_two=Side(pokemon=[Pokemon(id='skarmory',moves=[Move(id='splash')])]))
        results={native.apply_instructions(branch).side_one.pokemon[1].hp for branch in generate_instructions(native,'eevee','splash')}
        rows.append({'spikes_layers':layers,'maxhp':maximum,'showdown_hp_after_switch':expected,'native_hp_after_switch':sorted(results),'pass':results=={expected}})
    binary=next(Path(poke_engine.__file__).parent.glob('*.so'));result={'binary':str(binary),'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'probe_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'fixtures':rows,'all_pass':all(r['pass'] for r in rows)};Path(a.output).write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))

if __name__=='__main__':main()
