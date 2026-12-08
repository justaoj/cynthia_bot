"""Public-protocol battle tracker with private-request reconciliation.

No simulator truth is accepted by this module. Unknown opponent information stays unknown.
"""
from dataclasses import dataclass, field, asdict
import re
import copy
from collections import Counter
import json
from pathlib import Path
from functools import lru_cache
from .actions import legal_actions


@lru_cache(maxsize=1)
def move_catalog():
    path=Path(__file__).resolve().parents[2]/'data/dex_gen9.json'
    return json.loads(path.read_text())['moves'] if path.exists() else {}


def to_id(value):
    return re.sub(r"[^a-z0-9]", "", value.lower().removeprefix("move: ").removeprefix("ability: "))


def condition(value):
    fields = value.split()
    amount = fields[0] if fields else "0"
    hp, sep, maxhp = amount.partition("/")
    return int(hp), int(re.match(r"\d+",maxhp).group()) if sep else 100, fields[1] if len(fields)>1 else ""


@dataclass
class Pokemon:
    name: str
    species: str = ""
    level: int = 100
    hp: int | None = None
    maxhp: int | None = None
    base_maxhp: int | None = None
    status: str = ""
    boosts: dict = field(default_factory=dict)
    volatiles: dict = field(default_factory=dict)
    item: str | None = None
    last_item: str = ""
    ability: str | None = None
    base_ability: str | None = None
    temporary_ability: bool = False
    moves: dict = field(default_factory=dict)
    tera: str = ""
    tera_type: str = ""
    transformed: bool = False
    original_species: str = ""
    original_moves: dict = field(default_factory=dict)
    exact_hp: bool = False
    stats: dict = field(default_factory=dict)

    def details(self, details, preserve_level=False):
        parts = details.split(", ")
        self.species = parts[0]
        self.level = next((int(p[1:]) for p in parts[1:] if re.fullmatch(r"L\d+", p)), self.level if preserve_level else 100)

    def health(self, text, exact=False):
        old_maxhp=self.maxhp
        self.hp, self.maxhp, self.status = condition(text)
        if '/' not in text.split()[0]:self.maxhp=old_maxhp
        if exact and self.base_maxhp is None and self.maxhp is not None:self.base_maxhp=self.maxhp
        self.exact_hp = exact
        if self.hp == 0:self.tera=""


@dataclass
class Side:
    pokemon: dict = field(default_factory=dict)
    active: str | None = None
    conditions: dict = field(default_factory=dict)
    tera_used: bool = False
    identity_history: list = field(default_factory=list)
    condition_since: dict = field(default_factory=dict)


class Tracker:
    def __init__(self, side):
        if side not in ("p1","p2"): raise ValueError("Expected p1 or p2")
        self.own = side
        self.sides = {"p1":Side(), "p2":Side()}
        self.turn=0
        self.weather=""
        self.weather_since=0
        self.terrain=""
        self.field={}
        self.winner=None
        self.request={}
        self.unknown_events={}
        self.aliases={}
        self.last_move={}
        self.events=[]
        self.appearance_before={}
        self.appearance_reveals={}
        self.appearance_moves={}
        self.appearance_confirmed={}
        self.move_data=move_catalog()

    def mon(self, ident):
        side=ident[:2]
        name=ident.split(": ",1)[-1]
        name=self.aliases.get((side,name),name)
        roster=self.sides[side].pokemon
        return roster.setdefault(name,Pokemon(name))

    def pressure_active(self, mon, side):
        # A historical Pressure holder can now be an unrevealed disguise.
        # Native Pressure announces itself on entry; copied abilities are explicit.
        return bool(mon and mon.ability=='pressure'
                    and not {'abilitysuppressed','gastroacid'}.intersection(mon.volatiles)
                    and (side==self.own or self.appearance_confirmed.get(side,False)
                         or mon.temporary_ability or mon.transformed))

    def feed(self, text):
        for line in text.splitlines():
            self.line(line)

    def line(self, line):
        if not line.startswith("|"): return
        p=line.split("|")[1:]
        event=p[0]; a=p[1:]
        if event in {"switch","drag","replace"}:
            side=self.sides[a[0][:2]]
            if event in {"switch","drag"}:
                self.aliases={k:v for k,v in self.aliases.items() if k[0]!=a[0][:2]}
            sid=a[0][:2]
            outgoing=side.pokemon.get(side.active)
            if event in {"switch","drag"} and outgoing is not None and sid!=self.own and not self.appearance_confirmed.get(sid,False):
                side.identity_history.append({'apparent_name':outgoing.name,'observations':asdict(outgoing),'until_turn':self.turn,'identity':'unresolved; may be Illusion'})
                before=self.appearance_before.get(sid)
                if before and before[0]==outgoing.name:
                    restored=copy.deepcopy(before[1])
                    if not restored.species:
                        restored.species=outgoing.original_species or outgoing.species
                        restored.level=outgoing.level
                    if restored.item!=outgoing.item:restored.item=None
                    # Health/status after an unresolved appearance belong to a latent identity.
                    restored.hp=None;restored.status=''
                    if restored.tera!=outgoing.tera:restored.tera=''
                    side.pokemon[outgoing.name]=restored
            if event=="replace" and side.active:
                old=side.pokemon[side.active]
                revealed=self.mon(a[0])
                if old is not revealed:
                    revealed.hp, revealed.maxhp, revealed.status=old.hp,old.maxhp,old.status
                    revealed.boosts, revealed.volatiles=copy.deepcopy(old.boosts),copy.deepcopy(old.volatiles)
                    for move,count in self.appearance_moves.get(sid,{}).items():
                        entry=revealed.moves.setdefault(move,{})
                        entry['used']=entry.get('used',0)+count
                    for field in self.appearance_reveals.get(sid,set()):
                        setattr(revealed,field,copy.deepcopy(getattr(old,field)))
                    before=self.appearance_before.get(sid)
                    if before and before[0]==old.name:side.pokemon[old.name]=before[1]
                self.appearance_confirmed[sid]=True
            mon=self.mon(a[0])
            if event in {"switch","drag"}:
                self.appearance_before[sid]=(mon.name,copy.deepcopy(mon))
                self.appearance_reveals[sid]=set()
                self.appearance_moves[sid]=Counter()
                self.appearance_confirmed[sid]=sid==self.own
            mon.details(a[1])
            if len(a)>2 and re.match(r"^\d+(?:/\d+[a-z]?)?(?: |$)",a[2]):mon.health(a[2],a[0][:2]==self.own)
            if event!="replace":
                previous=outgoing
                baton=event=="switch" and to_id(self.last_move.get(a[0][:2],""))=="batonpass"
                boosts=dict(previous.boosts) if previous and baton else {}
                volatiles={k:v for k,v in previous.volatiles.items() if k in {"substitute","confusion","leechseed"}} if previous and baton else {}
                if previous:
                    previous.boosts={}; previous.volatiles={}
                    for entry in previous.moves.values():entry['disabled']=False
                    self.reset_transform(previous)
                    if previous.temporary_ability:
                        previous.ability=previous.base_ability;previous.temporary_ability=False
                mon.boosts=boosts;mon.volatiles=volatiles;mon.transformed=False
            side.active=mon.name
            if event in {'switch','drag'}:self.last_move[sid]=''
        elif event=="turn": self.turn=int(a[0])
        elif event in {"-damage","-heal","-sethp"}:
            for i in range(0, len(a)-1, 2):
                if not a[i].startswith(("p1","p2")): break
                self.mon(a[i]).health(a[i+1],a[i][:2]==self.own)
        elif event=="faint":
            mon=self.mon(a[0]);mon.hp=0;mon.status="fnt";mon.tera="";mon.boosts={};mon.volatiles={}
            self.reset_transform(mon)
            if to_id(mon.species).startswith('terapagos'):mon.maxhp=None
        elif event=="-status": self.mon(a[0]).status=a[1]
        elif event=="-curestatus": self.mon(a[0]).status=""
        elif event=="-cureteam":
            for mon in self.sides[a[0][:2]].pokemon.values(): mon.status=""
        elif event in {"-boost","-unboost","-setboost"}:
            mon=self.mon(a[0]);stat=a[1];v=int(a[2])
            mon.boosts[stat]=max(-6,min(6,v if event=="-setboost" else mon.boosts.get(stat,0)+(v if event=="-boost" else -v)))
        elif event in {"-clearboost","-clearnegativeboost","-clearpositiveboost"}:
            mon=self.mon(a[0])
            mon.boosts={k:(0 if event=="-clearboost" or (v<0 if event=="-clearnegativeboost" else v>0) else v) for k,v in mon.boosts.items()}
        elif event=="-clearallboost":
            for side in self.sides.values():
                if side.active: side.pokemon[side.active].boosts={}
        elif event=="-invertboost":
            mon=self.mon(a[0]);mon.boosts={k:-v for k,v in mon.boosts.items()}
        elif event in {"-copyboost","-swapboost"}:
            one,two=self.mon(a[0]),self.mon(a[1])
            stats=a[2].split(", ") if len(a)>2 and not a[2].startswith("[") else set(one.boosts)|set(two.boosts)
            for stat in stats:
                left,right=one.boosts.get(stat,0),two.boosts.get(stat,0)
                one.boosts[stat]=right
                if event=="-swapboost":two.boosts[stat]=left
        elif event in {"-item","-enditem"}:
            mon=self.mon(a[0])
            if event=="-enditem":mon.last_item=to_id(a[1]);mon.item=""
            else:
                mon.item=to_id(a[1])
                source=next((v[5:] for v in a[2:] if v.startswith('[of] ')),None)
                transfer=next((v[7:] for v in a[2:] if v.startswith('[from] ')),None)
                if source and transfer in {'ability: Magician','ability: Pickpocket','ability: Symbiosis','move: Thief','move: Covet','move: Bestow'}:
                    donor=self.mon(source);donor.last_item=mon.item;donor.item=''
                    self.appearance_reveals.setdefault(source[:2],set()).add('item')
                    if transfer.startswith('ability:'):
                        bearer=donor if transfer=='ability: Symbiosis' else mon
                        bearer.ability=to_id(transfer.split(': ',1)[1])
                        if not bearer.temporary_ability and not bearer.transformed:
                            bearer.base_ability=bearer.base_ability or bearer.ability
                            self.appearance_confirmed[source[:2] if bearer is donor else a[0][:2]]=True
        elif event=="-ability":
            mon=self.mon(a[0]);ability=to_id(a[1])
            if any(x.startswith('[from]') for x in a[2:]):
                if '[from] ability: Trace' in a[2:]:mon.base_ability='trace'
                elif mon.base_ability is None:mon.base_ability=mon.ability
                mon.temporary_ability=True
            else:
                if mon.base_ability is None:mon.base_ability=ability
            mon.ability=self.normalize_ability(mon,ability)
            if (not mon.temporary_ability and not mon.transformed and ability!='illusion') or '[from] ability: Trace' in a[2:]:self.appearance_confirmed[a[0][:2]]=True
        elif event=="-endability": self.mon(a[0]).volatiles['abilitysuppressed']={'since':self.turn}
        elif event=="-terastallize":
            mon=self.mon(a[0]);mon.tera=a[1];mon.tera_type=a[1];self.sides[a[0][:2]].tera_used=True
        elif event=="move":
            mon=self.mon(a[0]);move=to_id(a[1]);self.last_move[a[0][:2]]=move
            called=next((to_id(v[13:]) for v in a[3:] if v.startswith('[from] move: ')),None)
            annotated=any(v.startswith('[from]') for v in a[3:])
            if not annotated or called in mon.moves:
                info=self.move_data.get(move,{})
                charged_move=called if annotated else move
                entry=mon.moves.setdefault(charged_move,{})
                extra=0;foe_id='p2' if a[0][:2]=='p1' else 'p1'
                target_ident=a[2] if len(a)>2 and a[2].startswith(('p1','p2')) else None
                if info.get('mustpressure') or info.get('target') in {'all','allAdjacent','allAdjacentFoes'}:
                    target=self.sides[foe_id].pokemon.get(self.sides[foe_id].active)
                    extra=int(self.pressure_active(target,foe_id))
                elif info.get('target') in {'normal','adjacentFoe','any','randomNormal','scripted'}:
                    target=self.mon(target_ident) if target_ident else self.sides[foe_id].pokemon.get(self.sides[foe_id].active)
                    extra=int((not target_ident or target_ident[:2]!=a[0][:2]) and self.pressure_active(target,target_ident[:2] if target_ident else foe_id))
                if mon.ability=='neutralizinggas':extra=0
                cost=extra+(0 if annotated else 1)
                if 'pp' not in entry and charged_move in self.move_data:entry['pp']=int(self.move_data[charged_move]['pp']*8/5)
                if entry.get('pp') is not None:entry['pp']=max(0,entry['pp']-cost)
                entry['used']=entry.get('used',0)+cost
                self.appearance_moves.setdefault(a[0][:2],Counter())[charged_move]+=cost
        elif event=='-activate' and len(a)>2 and a[1]=='item: Leppa Berry':
            mon=self.mon(a[0]);move=to_id(a[2]);entry=mon.moves.setdefault(move,{})
            maximum=entry.get('maxpp') or int(self.move_data.get(move,{}).get('pp',1)*8/5)
            if entry.get('pp') is not None:entry['pp']=min(maximum,entry['pp']+10)
        elif event in {"detailschange","-formechange"}: self.mon(a[0]).details(a[1],preserve_level=True)
        elif event=="-transform":
            one,two=self.mon(a[0]),self.mon(a[1])
            one.original_species=one.species;one.original_moves=copy.deepcopy(one.moves)
            one.moves={k:{'pp':5,'used':0} for k in two.moves}
            one.species=two.species;one.boosts=dict(two.boosts);one.ability=two.ability;one.transformed=True;one.temporary_ability=True
            if '[from] ability: Imposter' in a[2:]:
                one.base_ability='imposter';self.appearance_confirmed[a[0][:2]]=True
        elif event in {"-start","-end"}:
            mon=self.mon(a[0]);key=to_id(a[1])
            if event=="-start":mon.volatiles[key]={"since":self.turn,"details":a[2:]}
            else:mon.volatiles.pop(key,None)
        elif event=="-weather":
            self.weather="" if a[0]=="none" else to_id(a[0])
            if "[upkeep]" not in a:self.weather_since=self.turn
        elif event in {"-fieldstart","-fieldend"}:
            key=to_id(a[0])
            if event=="-fieldstart":self.field[key]={"since":self.turn}
            else:self.field.pop(key,None)
            if key.endswith("terrain"):self.terrain=key if event=="-fieldstart" else ""
        elif event in {"-sidestart","-sideend"}:
            side=self.sides[a[0][:2]];key=to_id(a[1])
            if event=="-sidestart":
                side.condition_since.setdefault(key,self.turn)
                side.conditions[key]=min(3 if key=="spikes" else 2 if key=="toxicspikes" else 1,side.conditions.get(key,0)+1)
            else:side.conditions.pop(key,None);side.condition_since.pop(key,None)
        elif event=="-swapsideconditions":
            self.sides['p1'].conditions,self.sides['p2'].conditions=self.sides['p2'].conditions,self.sides['p1'].conditions
            self.sides['p1'].condition_since,self.sides['p2'].condition_since=self.sides['p2'].condition_since,self.sides['p1'].condition_since
        elif event=="request":self.update_request(__import__('json').loads(a[0] or '{}'))
        elif event=="win":self.winner=a[0]
        elif event=="tie":self.winner=""
        elif event not in {"","upkeep","t:","player","teamsize","start","gametype","gen","tier","rated","rule","j","l","c","c:","html","uhtml","uhtmlchange","raw","badge","message","-message","-crit","-supereffective","-resisted","-immune","-miss","-fail","-notarget","cant","-activate","-singleturn","-singlemove","-anim","-hint","hint","debug","-prepare","-waiting","-mustrecharge","-center","-combine","-ohko","-hitcount","-nothing","-zbroken","-burst","-mega","-primal","-zpower","-candynamax","-dynamax","-enddynamax","-block"}:
            self.unknown_events[event]=self.unknown_events.get(event,0)+1
        touched={'-item':'item','-enditem':'item','-ability':'ability','-terastallize':'tera'}
        if event in touched and a:
            self.appearance_reveals.setdefault(a[0][:2],set()).add(touched[event])
        # Reveal [from] abilities/items only when the protocol names a bearer.
        for index,value in enumerate(a):
            if event not in {"-ability","-item","-enditem","-transform"} and value.startswith(("[from] ability: ","[from] item: ")):
                bearer=(a[0] if event=="-heal" else next((x[5:] for x in a if x.startswith("[of] ")), a[0] if a and a[0].startswith(("p1","p2")) else ""))
                if bearer:
                    if value.startswith("[from] ability: "):
                        mon=self.mon(bearer);mon.ability=self.normalize_ability(mon,to_id(value[len('[from] ability: '):]))
                        if not mon.temporary_ability and not mon.transformed and mon.ability!='illusion':self.appearance_confirmed[bearer[:2]]=True
                    else:
                        mon=self.mon(bearer);item=to_id(value[len('[from] item: '):])
                        if not (mon.item=='' and mon.last_item==item):mon.item=item
                    self.appearance_reveals.setdefault(bearer[:2],set()).add('ability' if value.startswith('[from] ability: ') else 'item')

    @staticmethod
    def reset_transform(mon):
        if mon.transformed:
            mon.species=mon.original_species or mon.species
            mon.moves=mon.original_moves
            mon.transformed=False
            mon.ability=mon.base_ability
            mon.temporary_ability=False

    @staticmethod
    def normalize_ability(mon,ability):
        species=to_id(mon.species)
        if species=='calyrexshadow' and ability in {'asone','unnerve','grimneigh','asonespectrier'}:return 'asonespectrier'
        if species=='calyrexice' and ability in {'asone','unnerve','chillingneigh','asoneglastrier'}:return 'asoneglastrier'
        return ability

    def update_request(self, request):
        self.request=request or {}
        for data in self.request.get("side",{}).get("pokemon",[]):
            name=data["ident"].split(": ",1)[-1]
            mon=self.sides[self.own].pokemon.setdefault(name,Pokemon(name))
            if not data.get('active') or not mon.species:mon.details(data['details'])
            else:
                level=re.search(r'(?:^|, )L(\d+)',data['details'])
                if level:mon.level=int(level.group(1))
            mon.health(data["condition"],True)
            mon.item=data.get("item",mon.item);mon.ability=data.get("ability",data.get("baseAbility",mon.ability))
            mon.base_ability=data.get('baseAbility',mon.base_ability)
            mon.stats=dict(data.get("stats",{}));mon.tera_type=data.get("teraType",mon.tera_type)
            mon.tera=data.get("terastallized","") or ""
            for move in data.get("moves",[]):mon.moves.setdefault(to_id(move),{})
            if data.get("active"):
                side=self.sides[self.own]
                apparent=side.pokemon.get(side.active)
                if apparent is not None and apparent is not mon:
                    mon.boosts,mon.volatiles=apparent.boosts,apparent.volatiles
                    apparent.boosts={};apparent.volatiles={}
                    self.aliases[(self.own,apparent.name)]=mon.name
                self.sides[self.own].active=mon.name
                active=(request.get("active") or [{}])[0] or {}
                for move in active.get("moves",[]):mon.moves.setdefault(move["id"],{}).update(pp=move.get("pp"),maxpp=move.get("maxpp"),disabled=move.get("disabled",False))

    def actions(self):return legal_actions(self.request)

    def snapshot(self):
        return {"own":self.own,"turn":self.turn,"weather":self.weather,"weather_turns_elapsed":max(0,self.turn-max(1,self.weather_since)) if self.weather else 0,"terrain":self.terrain,
                "field":self.field,"sides":{k:asdict(v) for k,v in self.sides.items()}}
