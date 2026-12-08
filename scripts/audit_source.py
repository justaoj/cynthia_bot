"""Independent request-versus-reconstruction consistency audit (read only)."""
import collections
import gzip
import json
from pathlib import Path
from cynthia.battle.tracker import condition
from cynthia.data.collect import atomic

ROOT=Path(__file__).resolve().parents[1]
SOURCE=Path.home()/'Downloads/data/replays/reconstructed'
counts=collections.Counter();examples=[];battles=decisions=0
for path in sorted(SOURCE.glob('*.json.gz')):
    data=json.loads(gzip.decompress(path.read_bytes()))
    for d in data['decisions']:
        decisions+=1;side=next(s for s in d['fullState']['sides'] if s['id']==d['player'])
        true={m.get('name',m['set']['name']):m for m in side['pokemon']}
        for entry in d['request'].get('side',{}).get('pokemon',[]):
            name=entry['ident'].split(': ',1)[-1];mon=true.get(name)
            if mon is None:counts['missing_name']+=1;continue
            hp,maxhp,status=condition(entry['condition'])
            observations={'hp':(hp,mon['hp']),'maxhp':(maxhp,mon['maxhp']),
                'status':('fnt' if hp==0 else status,'fnt' if mon['hp']==0 else mon.get('status','')),
                'item':(entry.get('item',''),mon.get('item','')),
                'ability':(entry.get('ability',entry.get('baseAbility','')),mon.get('ability',''))}
            for field,(actual,expected) in observations.items():
                if actual!=expected:
                    counts[field]+=1
                    if sum(e['field']==field for e in examples)<10:examples.append({'battle':data['id'],'turn':d['turn'],'player':d['player'],'name':name,'field':field,'request':actual,'truth':expected})
    battles+=1
    if battles%100==0:atomic(ROOT/'runs/tracker/source_consistency.json',{'battles':battles,'decisions':decisions,'counts':dict(counts),'examples':examples,'finished':False})
atomic(ROOT/'runs/tracker/source_consistency.json',{'battles':battles,'decisions':decisions,'counts':dict(counts),'examples':examples,'finished':True})
print(dict(counts))
