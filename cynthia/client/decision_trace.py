"""Measured native decision evidence; unavailable values are never fabricated."""
import collections
import json
import time
from pathlib import Path


def merge_phases(phases):
    totals=collections.defaultdict(lambda:{'visits':0,'total_score':0.})
    opponent=collections.Counter();worlds={}
    weights=[max(1,p.get('native_ms_requested',0)) for p in phases]
    for weight,p in zip(weights,phases):
        for action,value in p.get('root_action_totals',{}).items():
            totals[action]['visits']+=value['visits'];totals[action]['total_score']+=value['total_score']
        for action,value in p.get('opponent_root_distribution',{}).items():
            opponent[action]+=weight*value/sum(weights)
        for world in p.get('sampled_worlds',[]):worlds[world['seed']]=world
    return {'root_action_totals':dict(totals),'opponent_root_distribution':dict(opponent),'sampled_worlds':list(worlds.values())}


def details(diag,chosen):
    top=[]
    for action,share in sorted(diag.get('shares',{}).items(),key=lambda x:(-x[1],x[0]))[:5]:
        stats=diag.get('root_action_totals',{}).get(action,{})
        visits=stats.get('visits',0)
        top.append({'action':action,'visit_share':share,'native_visits':visits,
                    'mean_value':stats.get('total_score',0)/visits if visits else None})
    opponent=diag.get('opponent_root_distribution',{})
    top_opponent=[{'action':a,'probability':p} for a,p in sorted(opponent.items(),key=lambda x:(-x[1],x[0]))[:5]]
    return {'chosen_action':chosen,'top_actions':top,'predicted_opponent_action_distribution':top_opponent,
            'opponent_other_probability':max(0.,1-sum(x['probability'] for x in top_opponent)) if opponent else None,
            'opponent_distribution_kind':'native MCTS root visit policy over sampled belief worlds',
            'explicit_learned_opponent_model':False,'mean_value_kind':'sum native total_score / sum native visits',
            'worlds_sampled':len(diag.get('sampled_worlds',[])),'worlds_completed':diag.get('worlds_completed',0),
            'sampled_worlds':diag.get('sampled_worlds',[]),
            'no_search_reason':diag.get('no_search') or diag.get('fallback_reason') or (None if top else 'Search diagnostics unavailable')}


def append(path,room,turn,rqid,chosen,diag):
    started=time.perf_counter()
    keys=['timer_bank_bound_seconds','timer_bank_source','ladder_cap_ms','ladder_probe_ms','ladder_gap',
          'ladder_extended','ladder_forced','ladder_total_ms','ladder_safety_ms','ladder_deadline_remaining_ms',
          'ladder_phase_native_ms','native_ms_requested','native_visits','fallback_reason']
    row={'at':time.time(),'room':room,'turn':turn,'rqid':rqid,**{k:diag[k] for k in keys if k in diag},**details(diag,chosen)}
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a') as stream:stream.write(json.dumps(row,separators=(',',':'))+'\n')
    return (time.perf_counter()-started)*1000
