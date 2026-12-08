"""Restore explicit public Tera return details without changing core Tracker.

A returned combatant's `tera:Type` switch detail describes its current body,
including when its displayed species is conditional. It does not prove identity.
Never let a bookkeeping marker turn an unrelated active Pokemon into a Tera.
"""
import re
from .bench_recovery_v9 import RecoveryTracker,RecoveryBayesFloor

TYPES={'Normal','Fire','Water','Electric','Grass','Ice','Fighting','Poison','Ground','Flying','Psychic','Bug','Rock','Ghost','Dragon','Dark','Steel','Fairy','Stellar'}


def detail_tera(details):
    match=re.search(r'(?:^|,\s*)tera:([A-Za-z]+)(?:,|$)',details)
    value=match.group(1) if match else ''
    return value if value in TYPES else ''


class TeraReturnTracker(RecoveryTracker):
    def line(self,line):
        super().line(line)
        parts=line.split('|')[1:] if line.startswith('|') else []
        if not parts:return
        event,args=parts[0],parts[1:]
        if len(args)<2 or args[0][:2] not in self.sides:return
        sid=args[0][:2];memo=self.public_mechanics.setdefault('current_tera',{})
        if event in {'switch','drag'}:
            value=detail_tera(args[1]);memo[sid]=value
            mon=self.inference.sides[sid].pokemon[self.inference.sides[sid].active]
            mon.tera=value
            if value:
                mon.tera_type=value;self.inference.sides[sid].tera_used=True
                self.public_mechanics['tera_detail_restorations']=self.public_mechanics.get('tera_detail_restorations',0)+1
        elif event=='-terastallize' and args[1] in TYPES:memo[sid]=args[1]
        elif event=='replace' and (detail_tera(args[1]) or memo.get(sid)):
            value=detail_tera(args[1]) or memo[sid];memo[sid]=value
            mon=self.inference.sides[sid].pokemon[self.inference.sides[sid].active];mon.tera=value;mon.tera_type=value


def correct_public_tera(world,tracker):
    memo=getattr(tracker,'public_mechanics',{}).get('current_tera')
    if memo is None:raise ValueError('Explicit current-body Tera memory is required')
    foe='p2' if tracker.own=='p1' else 'p1'
    for index,sid in enumerate((tracker.own,foe)):
        if sid not in memo:raise ValueError('Missing public active Tera entry')
        side=world.frame['sides'][index];active=side['pokemon'][side['active_index']];value=memo[sid]
        active['terastallized']=bool(value)
        if value:active['tera_type']=value
        if tracker.sides[sid].tera_used and not any(p.get('terastallized') for p in side['pokemon']):
            dead=next((p for p in side['pokemon'] if p['hp']==0 and p['id']!='none'),None)
            if dead is None:raise ValueError('Spent Tera holder absent from sampled world; refusing phantom active Tera')
            dead['terastallized']=True
    return world


class TeraReturnFloor(RecoveryBayesFloor):
    def build_world(self,tracker,request,seed):
        return correct_public_tera(super().build_world(tracker,request,seed),tracker)
