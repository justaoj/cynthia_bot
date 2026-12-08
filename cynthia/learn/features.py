"""Stable public/private-own features; no opponent hidden truth is accepted."""
import hashlib
import numpy as np
from cynthia.battle.tracker import to_id, condition

STATE_DIM=128
ACTION_DIM=32
MAX_ACTIONS=20


def hashed(value,size):return int.from_bytes(hashlib.sha256(str(value).encode()).digest()[:4],'big')%size


def features(tracker,request,actions,dex):
    state=np.zeros(STATE_DIM,dtype=np.float32)
    state[0]=min(tracker.turn,200)/200
    state[1]=bool(tracker.weather);state[2]=bool(tracker.terrain);state[3]='trickroom' in tracker.field
    for sidx,sideid in enumerate((tracker.own,'p2' if tracker.own=='p1' else 'p1')):
        side=tracker.sides[sideid];base=4+sidx*48
        state[base]=len(side.pokemon)/6;state[base+1]=side.tera_used
        for key,n in side.conditions.items():state[base+2+hashed(key,6)]+=n/3
        mons=list(side.pokemon.values())
        if side.active in side.pokemon:mons=[side.pokemon[side.active]]+[m for m in mons if m.name!=side.active]
        for i,mon in enumerate(mons[:6]):
            state[base+8+i*4]=mon.hp/max(1,mon.maxhp or 100) if mon.hp is not None else -1
            state[base+9+i*4]=mon.level/100
            state[base+10+i*4]=bool(mon.status and mon.status!='fnt')
            state[base+11+i*4]=mon.name==side.active
            state[base+32+hashed(to_id(mon.species),16)]+=1/6
        active=side.pokemon.get(side.active)
        if active:
            for i,stat in enumerate(('atk','def','spa','spd','spe','accuracy','evasion')):
                state[100+sidx*7+i]=active.boosts.get(stat,0)/6
    for move in (request.get('active') or [{}])[0].get('moves',[]) if request.get('active') else []:
        state[114+hashed(move['id'],14)]+=min(move.get('pp',0),64)/64
    candidate=np.zeros((MAX_ACTIONS,ACTION_DIM),dtype=np.float32)
    mask=np.zeros(MAX_ACTIONS,dtype=bool)
    for i,a in enumerate(actions):
        if i>=MAX_ACTIONS:raise ValueError('Too many singles actions')
        mask[i]=True;v=candidate[i];parts=a.command.split();v[0]=parts[0]=='move';v[1]=parts[0]=='switch';v[2]='terastallize' in parts
        if a.move_id:
            move=dex['moves'].get(a.move_id,{})
            v[3]=(move.get('basePower',0) or 0)/200;v[4]=move.get('priority',0)/7;v[5]=move.get('category')=='Status'
            acc=move.get('accuracy',100);v[6]=1 if acc is True else (acc or 100)/100
            v[8+hashed(a.move_id,24)]=1
        elif parts[0]=='switch':
            pokemon=request['side']['pokemon'][int(parts[1])-1]
            hp,maxhp,_=condition(pokemon['condition'])
            v[7]=hp/max(1,maxhp)
            v[8+hashed(pokemon['details'].split(',')[0],24)]=1
    return state,candidate,mask


def chosen_index(action,actions,request):
    tokens=action.split()
    if not tokens:return None
    if tokens[0]=='move':
        move=tokens[1];tera='terastallize' in tokens
        moves=(request.get('active') or [{}])[0].get('moves',[])
        if move.isdigit():index=int(move)
        else:index=next((i+1 for i,m in enumerate(moves) if m['id']==to_id(move)),None)
        if index is None:return None
        command=f'move {index}'+(' terastallize' if tera else '')
    elif tokens[0]=='switch':command='switch '+tokens[1]
    else:command=action
    return next((i for i,a in enumerate(actions) if a.command==command),None)
