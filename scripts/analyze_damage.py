"""Quantify exact and absolute-error distributions without changing the gate."""
import collections
import gzip
import json
from pathlib import Path
from poke_engine import calculate_damage
from cynthia.engine.convert import convert
from cynthia.eval.simulator import ROOT

hist=collections.Counter();positions=collections.Counter();normals=criticals=total=0;large=[]
for path in sorted((ROOT/'runs/engine/positions_v2').glob('game_*.json.gz')):
    d=json.loads(gzip.decompress(path.read_bytes()))
    for case in d['positions']:
        if total>=10000:break
        total+=1
        try:
            result=calculate_damage(convert(case['frame']),*case['moves'],case['side_one_moves_first'])
            differences=[]
            for i in range(2):
                for k in range(2):
                    if result[i] is None or case['showdown_damage'][i][k] is None:
                        differences.append(1000000);continue
                    delta=abs(result[i][k]-case['showdown_damage'][i][k]);differences.append(delta);hist[delta]+=1
                    if k==0:normals+=delta==0
                    else:criticals+=delta==0
            maximum=max(differences);positions[maximum]+=1
            if maximum>5 and len(large)<20:large.append({'seed':d['seed'],'turn':case['turn'],'moves':case['moves'],'engine':result,'showdown':case['showdown_damage'],'max_error':maximum})
        except BaseException:positions['conversion_error']+=1
    if total>=10000:break
fixtures=json.loads((ROOT/'runs/engine/rounding_fixtures.json').read_text());controls=collections.defaultdict(lambda:{'fixtures':0,'exact':0,'maximum_error':0})
for case in fixtures:
    result=calculate_damage(convert(case['frame']),*case['moves'],case['side_one_moves_first'])
    delta=max(abs(result[i][k]-case['showdown_damage'][i][k]) for i in range(2) for k in range(2));entry=controls[case['setting']]
    entry['fixtures']+=1;entry['exact']+=delta==0;entry['maximum_error']=max(delta,entry['maximum_error'])
report={'positions':total,'normal_values_exact':normals,'critical_values_exact':criticals,'value_error_histogram':dict(hist),'position_max_error_histogram':dict(positions),
        'positions_within_1hp':sum(v for k,v in positions.items() if isinstance(k,int) and k<=1),
        'positions_within_2hp':sum(v for k,v in positions.items() if isinstance(k,int) and k<=2),
        'positions_within_5hp':sum(v for k,v in positions.items() if isinstance(k,int) and k<=5),'large_error_examples':large,'controlled_fixtures':dict(controls),
        'gate_changed':False,'note':'Exact parity gate remains in force. Tolerances are diagnostic only.'}
(ROOT/'runs/engine/damage_error_analysis.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({k:v for k,v in report.items() if k not in ('large_error_examples','value_error_histogram','position_max_error_histogram')},indent=2))
