"""Read-only reconstruction audit. Simulator truth is used only by this evaluator."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import collections
import gzip
import hashlib
import json
import math
import subprocess
import time
from pathlib import Path
from cynthia.battle.tracker import Tracker, to_id, condition

ROOT=Path(__file__).resolve().parents[1]
SOURCE=Path.home()/"Downloads/data/replays"


def compare(t, truth, projection=None):
    projected={s["id"]:{m["name"]:m["health"] for m in s["pokemon"]} for s in (projection or [])}
    failures=[];checks=0;exceptions=collections.Counter()
    def check(field, actual, expected):
        nonlocal checks
        checks+=1
        if actual!=expected:failures.append([field,actual,expected])
    check('turn',t.turn,truth['turn'])
    check('weather',t.weather,truth['field'].get('weather',''))
    check('terrain',t.terrain,truth['field'].get('terrain',''))
    check('trickroom','trickroom' in t.field,'trickroom' in truth['field'].get('pseudoWeather',{}))
    for side in truth['sides']:
        tracked=t.sides[side['id']]
        own=side['id']==t.own
        for k,v in tracked.conditions.items():
            check(side['id']+'.conditions.'+k, v, side.get('sideConditions',{}).get(k,{}).get('layers',1) if k in side.get('sideConditions',{}) else 0)
        for mon in side['pokemon']:
            name=mon.get('name',mon['set']['name'])
            observed=tracked.pokemon.get(name)
            if not observed:continue
            illusion=bool(mon.get('illusion'))
            if illusion:
                exceptions['illusion_unresolved_identity']+=1
                continue
            prefix=side['id']+'.'+name+'.'
            active=mon.get('isActive',False)
            if own or active:
                if observed.hp is not None:
                    if own:check(prefix+'hp',observed.hp,mon['hp'])
                    else:
                        expected=0 if not mon['hp'] else (100 if mon['hp']==mon['maxhp'] else min(99,max(1,math.ceil(mon['hp']*100/mon['maxhp']))))
                        if name in projected.get(side['id'],{}):
                            hp,maximum,_=condition(projected[side['id']][name])
                            check(prefix+'hp_projected',observed.hp*maximum,hp*(observed.maxhp or 100))
                        elif expected < 99 and abs(100*mon['hp']/mon['maxhp']-round(100*mon['hp']/mon['maxhp']))<1e-9 and observed.hp==expected+1:
                            exceptions['historical_float_percentage_boundary']+=1
                        else:check(prefix+'hp_percent',observed.hp,expected)
                check(prefix+'status',('fnt' if observed.hp==0 else observed.status),('fnt' if mon['hp']==0 else mon.get('status','')))
            else:
                exceptions['inactive_opponent_hidden_health']+=1
            if own:
                if observed.maxhp is not None:check(prefix+'maxhp',observed.maxhp,mon['maxhp'])
                elif mon['hp']==0:exceptions['fainted_form_maxhp_not_in_request']+=1
                true_moves={m['id']:m for m in mon.get('moveSlots',[])}
                for move,info in observed.moves.items():
                    if move in true_moves and info.get('pp') is not None:check(prefix+'pp.'+move,info['pp'],true_moves[move]['pp'])
            if active:
                check(prefix+'level',observed.level,mon.get('level',mon['set'].get('level',100)))
                species=str(mon.get('species','')).removeprefix('[Species:').removesuffix(']')
                if observed.species:
                    if species=='greninjabond' and to_id(observed.species)=='greninja':exceptions['hidden_greninja_bond_display_alias']+=1
                    else:check(prefix+'species',to_id(observed.species),species)
                for stat in ('atk','def','spa','spd','spe','accuracy','evasion'):
                    check(prefix+'boost.'+stat,observed.boosts.get(stat,0),mon.get('boosts',{}).get(stat,0))
            # Known items/abilities may change silently off-field (e.g. Neutralizing Gas),
            # but persistent revealed information should match at decision boundaries.
            if observed.item is not None and (own or active):check(prefix+'item',observed.item,mon.get('item',''))
            if observed.ability is not None and (own or active):check(prefix+'ability',observed.ability,mon.get('ability',''))
            if observed.tera and (own or active):check(prefix+'tera',observed.tera,mon.get('terastallized',''))
    return checks,failures,exceptions


def audit_file(path):
    data=json.loads(gzip.decompress(path.read_bytes()))
    trackers={s:Tracker(s) for s in ('p1','p2')};lengths={'p1':0,'p2':0};previous={'p1':'','p2':''}
    report={'file':path.name,'decisions':0,'checks':0,'mismatches':0,'examples':[]}
    fields=collections.Counter();exceptions=collections.Counter();unknown=collections.Counter()
    for d in data['decisions']:
        side=d['player'];t=trackers[side];log=d['publicLog']
        if not log.startswith(previous[side]):raise RuntimeError('Non-prefix replay log: '+path.name)
        t.feed(log[lengths[side]:]);lengths[side]=len(log);previous[side]=log;t.update_request(d['request'])
        checks,failures,exc=compare(t,d['fullState'],d.get('publicTruth'));exceptions.update(exc)
        report['decisions']+=1;report['checks']+=checks;report['mismatches']+=len(failures)
        for field,actual,expected in failures:
            fields[field.split('.')[-1]]+=1
            if len(report['examples'])<250 and sum(e['field'].split('.')[-1]==field.split('.')[-1] for e in report['examples'])<2:
                report['examples'].append({'battle':data['id'],'turn':d['turn'],'player':side,'field':field,'actual':actual,'expected':expected})
    for t in trackers.values():unknown.update(t.unknown_events)
    report.update(mismatch_fields=dict(fields),documented_exceptions=dict(exceptions),unknown_events=dict(unknown))
    return report


def main():
    p=argparse.ArgumentParser();p.add_argument('--limit',type=int,default=0);p.add_argument('--output',default='runs/tracker/report.json');p.add_argument('--resume',action='store_true');p.add_argument('--reconstructed',default=str(SOURCE/'reconstructed'));p.add_argument('--expected-battles',type=int);p.add_argument('--workers',type=int,default=1)
    args=p.parse_args();out=ROOT/args.output;out.parent.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((SOURCE/'accepted-manifest.json').read_text())
    paths=sorted(Path(args.reconstructed).glob('*.json.gz'))
    if args.limit:paths=paths[:args.limit]
    expected=len(paths) if args.expected_battles==0 else args.expected_battles or manifest['acceptedBattles']
    source_hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in ['cynthia/battle/tracker.py','cynthia/battle/actions.py','data/dex_gen9.json']}
    lock=out.with_suffix('.settings.json');settings={'sources':source_hashes,'reconstructed':str(Path(args.reconstructed).resolve())}
    if lock.exists() and json.loads(lock.read_text())!=settings:raise RuntimeError('Tracker audit provenance changed: use a new output file')
    if args.resume and out.exists() and not lock.exists():raise RuntimeError('Legacy report lacks provenance: use a new output file')
    lock.write_text(json.dumps(settings,indent=2)+'\n')
    started=time.monotonic();report={'code_version':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'battles':0,'decisions':0,'checks':0,'mismatches':0,'mismatch_fields':{},'examples':[],
        'documented_exceptions':{},'unknown_events':{},'source_accepted_count':manifest['acceptedBattles'],'completed_files':[]}
    if args.resume and out.exists():report=json.loads(out.read_text())
    report.update(audit_cohort_expected=expected,source_hashes=source_hashes,reconstructed_directory=str(Path(args.reconstructed).resolve()))
    done=set(report['completed_files']);fields=collections.Counter(report['mismatch_fields']);exceptions=collections.Counter(report['documented_exceptions']);unknown=collections.Counter(report['unknown_events'])
    def save(finished=False):
        report.update(mismatch_fields=dict(fields),documented_exceptions=dict(exceptions),unknown_events=dict(unknown),
                      seconds=time.monotonic()-started,finished=finished,passed=finished and report['mismatches']==0 and report['battles']==expected)
        tmp=out.with_suffix('.tmp');tmp.write_text(json.dumps(report,indent=2)+'\n');tmp.replace(out)
    pending=[path for path in paths if path.name not in done]
    pool=ProcessPoolExecutor(max_workers=args.workers) if args.workers>1 else None
    results=pool.map(audit_file,pending) if pool else map(audit_file,pending)
    try:
        for result in results:
            for key in ('decisions','checks','mismatches'):report[key]+=result[key]
            fields.update(result['mismatch_fields']);exceptions.update(result['documented_exceptions']);unknown.update(result['unknown_events'])
            report['examples'].extend(result['examples'][:max(0,250-len(report['examples']))])
            report['battles']+=1;report['completed_files'].append(result['file'])
            if report['battles']%10==0:save()
    finally:
        if pool:pool.shutdown(cancel_futures=True)
    save(True)
    print(json.dumps({k:v for k,v in report.items() if k not in ('completed_files','examples')},indent=2))


if __name__=='__main__':main()
