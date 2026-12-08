"""Screen original assistants against frozen10000ms native-floor choices."""
import argparse,fcntl,gzip,json,subprocess,time
from concurrent.futures import ProcessPoolExecutor,as_completed
from cynthia.data.collect import atomic
from cynthia.client.worker import restore
from cynthia.eval.assistance_protocol import ROOT,CHECKPOINT,core_limit,digest,NATIVE_SHA
from cynthia.eval.position_corpus import load_position
from cynthia.learn.native_assistance import make_assistant,blend_scores
from cynthia.eval.statistics import wilson

POLICY=None;KINDS=None

def initialize(kinds):
    global POLICY,KINDS
    import poke_engine
    from pathlib import Path
    assert digest(next(Path(poke_engine.__file__).parent.glob('*.so')))==NATIVE_SHA
    KINDS=kinds;POLICY=make_assistant(kinds[0],ROOT/CHECKPOINT,500,4,0)

def score(row):
    if hasattr(POLICY,'damage_memory'):tracker,request=load_position(POLICY,row)
    else:tracker,request=restore(row['snapshot']),row['request']
    if hasattr(POLICY,'rng'):POLICY.rng.seed(row['search_seed'])
    if hasattr(POLICY,'public'):POLICY.public=restore(row['public_snapshot'])
    command=POLICY.choose(tracker,request).command;d=POLICY.last_diagnostics
    commands={KINDS[0]:command}
    if len(KINDS)>1:
        for kind in KINDS:
            if d.get('shares'):
                values=blend_scores(d['shares'],d['network_prior'],float(kind.split(':')[1]));commands[kind]=max(values,key=values.get)
            else:commands[kind]=command
    return dict(index=row['index'],id=row['id'],commands=commands,native_ms_requested=d.get('native_ms_requested',0),network_ms=d.get('network_ms',0),world_errors=d.get('world_errors',[]),fallback_reason=d.get('fallback_reason'),pruned_rows=d.get('pruned_rows',0),worlds_completed=d.get('worlds_completed',0),native_visits=d.get('native_visits',0))

def run(kinds,directory='runs/positions/native_assistance'):
    out=ROOT/directory;family='blends' if len(kinds)>1 else kinds[0].replace(':','_');reportpath=out/(family+'.json')
    if reportpath.exists():return json.loads(reportpath.read_text())
    assert (out/'labels.verification.json').exists()
    cores,limit=core_limit();lock=(out/(family+'.lock')).open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    sources={str(p.relative_to(ROOT)):digest(p) for p in [ROOT/'cynthia/learn/native_assistance.py',ROOT/'scripts/score_assistance_positions.py',ROOT/CHECKPOINT]}
    config=dict(kinds=kinds,budget_ms=500,worlds=4,threads=1,workers=limit,performance_cores=cores,source_hashes=sources,positions_sha256=digest(out/'positions.jsonl.gz'),labels_sha256=digest(out/'labels.jsonl'),code_version=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip())
    settings=out/(family+'.settings.json')
    if settings.exists():
        prior=json.loads(settings.read_text());config['code_version']=prior['code_version'];assert prior==config
    else:atomic(settings,config)
    with gzip.open(out/'positions.jsonl.gz','rt') as stream:positions=[json.loads(x) for x in stream]
    journal=out/(family+'.choices.jsonl');rows=[json.loads(x) for x in journal.read_text().splitlines()] if journal.exists() else [];done={r['index'] for r in rows};started=time.time()
    with ProcessPoolExecutor(max_workers=limit,initializer=initialize,initargs=(kinds,)) as pool,journal.open('a') as log:
        for future in as_completed([pool.submit(score,r) for r in positions if r['index'] not in done]):
            r=future.result();log.write(json.dumps(r)+'\n');log.flush();rows.append(r)
            atomic(out/(family+'.progress.json'),dict(completed=len(rows),total=2000,finished=False))
    labels={r['index']:r for r in map(json.loads,(out/'labels.jsonl').read_text().splitlines())};base=sum(r['agreement'] for r in labels.values());results={}
    assert len(rows)==2000 and len({r['index'] for r in rows})==2000
    for kind in kinds:
        count=sum(r['commands'][kind]==labels[r['index']]['label'] for r in rows)
        results[kind]=dict(candidate=kind,agreement_count=count,agreement=count/2000,agreement_ci95_wilson=wilson(count,2000-count),baseline_agreement_count=base,baseline_agreement=base/2000,baseline_ci95_wilson=wilson(base,2000-base),passes_position_gate=count>base)
    report=dict(finished=True,settings=config,positions=2000,results=results,world_errors=sum(len(r['world_errors']) for r in rows),fallbacks=sum(bool(r['fallback_reason']) for r in rows),pruned_rows=sum(r['pruned_rows'] for r in rows),seconds=time.time()-started,journal_sha256=digest(journal))
    atomic(reportpath,report)
    # Independent raw choices/labels/compute recompute once for this family.
    raw=[json.loads(x) for x in journal.read_text().splitlines()];truth={r['index']:r for r in map(json.loads,(out/'labels.jsonl').read_text().splitlines())}
    assert all(r['native_ms_requested']+r['network_ms']<=501 for r in raw)
    from cynthia.battle.actions import legal_actions
    for r in raw:
        legal={a.command for a in legal_actions(positions[r['index']]['request'])};assert all(v in legal for v in r['commands'].values())
    for kind in kinds:
        agree=sum(r['commands'][kind]==truth[r['index']]['label'] for r in raw);baseline=sum(v['label']==v['baseline'] for v in truth.values());assert agree==results[kind]['agreement_count'] and baseline==base
        assert wilson(agree,2000-agree)==results[kind]['agreement_ci95_wilson']
        proof=dict(verified=True,**results[kind],positions=2000,compute_verified=True,report=str(reportpath.relative_to(ROOT)),report_sha256=digest(reportpath),choices_sha256=digest(journal),source_hashes=sources)
        atomic(out/(kind.replace(':','_')+'.verification.json'),proof)
    return report

def main():
    p=argparse.ArgumentParser();p.add_argument('--kinds',nargs='+',required=True);a=p.parse_args();print(json.dumps(run(a.kinds)),flush=True)
if __name__=='__main__':main()
