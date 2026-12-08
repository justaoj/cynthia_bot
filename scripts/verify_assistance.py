"""Exactly one independent journal, score/CI and compute-allocation review."""
import argparse,gzip,json,math
from cynthia.data.collect import atomic
from cynthia.eval.assistance_protocol import ROOT,NATIVE_SHA,digest
from cynthia.eval.statistics import paired_interval,wilson

def verify_sprt(report_path,proof_path):
    report_path=ROOT/report_path;proof_path=ROOT/proof_path
    if proof_path.exists():
        proof=json.loads(proof_path.read_text());assert proof['report_sha256']==digest(report_path);return proof
    d=json.loads(report_path.read_text());c=d['settings'];journal=report_path.with_suffix('.games.jsonl');rows=[json.loads(x) for x in journal.read_text().splitlines()];assert rows==d['results']
    assert len(rows)%2==0 and 0<len(rows)<=800
    expected=[(s,swap) for s in range(c['pair_offset'],c['pair_offset']+len(rows)//2) for swap in (False,True)]
    assert [(r['seed'],r['swap']) for r in rows]==expected
    valid=[r for r in rows if r['score'] is not None];wins=sum(r['score']==1 for r in valid);losses=sum(r['score']==0 for r in valid);ties=sum(r['score']==.5 for r in valid)
    assert (wins,losses,ties,len(valid))==(d['wins'],d['losses'],d['ties'],d['games'])
    score=(wins+.5*ties)/len(valid) if valid else None;assert score==d['score'];pairs=[];llr=0.;first=None
    lower=math.log(.05);upper=math.log(20)
    for i in range(0,len(rows),2):
        a,b=rows[i:i+2];fa,fb=a['fixture'],b['fixture']
        if fa and fb:
            assert fa['team_hashes']==fb['team_hashes'] and fa['battle_seed']==fb['battle_seed'] and fa['team_seeds']==fb['team_seeds'] and {fa['candidate_side'],fb['candidate_side']}=={'p1','p2'}
        if a['score'] is not None and b['score'] is not None:
            value=(a['score']+b['score'])/2;pairs.append(value);llr+=value*math.log(1.1)+(1-value)*math.log(.9)
            if first is None and (llr>=upper or llr<=lower):first=i+2
    assert paired_interval(pairs)==d['ci95_paired'] and wilson(wins,losses,ties)==d['ci95_wilson']
    assert abs(llr-d['sprt']['log_likelihood_ratio'])<1e-10 and lower==d['sprt']['lower_bound'] and upper==d['sprt']['upper_bound']
    if first is not None:assert first==len(rows),'Did not stop at first bound'
    ops=dict(crashes=sum(r['crashes'] for r in rows),timeouts=sum(r['timeouts'] for r in rows),budget_overruns=sum(m['budget_overruns'] for r in rows for m in r['component_metrics'].values()));assert ops==d['operations']
    assert c['parallel_games']<=c['parallel_game_limit']==c['performance_cores']//2
    for row in rows:
        for kind,identity in row['policy_native_identities'].items():
            assert identity['component']==kind and identity['budget_ms']==c['budget_ms'] and identity['worlds']==4 and identity['binary_sha256']==NATIVE_SHA
            assert identity['native_threads']==identity['decision_workers']==1 and identity['checkpoint_sha256']==c['source_hashes'][c['checkpoint']]
            metrics=row['component_metrics'][kind]
            assert metrics['native_ms_requested']+metrics['network_ms']<=(c['budget_ms']+1)*metrics['decisions']
    assert all(digest(ROOT/p)==h for p,h in c['source_hashes'].items())
    passed=d['sprt']['decision']=='accept_h1' and not any(ops.values()) and d['source_unchanged'];assert passed==d['internal_gate_pass']
    proof=dict(verified=True,report=str(report_path.relative_to(ROOT)),report_sha256=digest(report_path),journal_sha256=digest(journal),games=len(valid),score=score,ci95_paired=d['ci95_paired'],sprt=d['sprt'],operations=ops,compute_verified=True,paired_fixtures_verified=True,internal_gate_pass=passed)
    atomic(proof_path,proof);return proof

def verify_labels(directory):
    out=ROOT/directory;proofpath=out/'labels.verification.json'
    if proofpath.exists():
        old=json.loads(proofpath.read_text());assert old['report_sha256']==digest(out/'labels.json');return old
    from cynthia.eval.snow_gate_v133 import tracker_gate_passes
    assert tracker_gate_passes()
    d=json.loads((out/'labels.json').read_text());c=d['settings']
    with gzip.open(out/'positions.jsonl.gz','rt') as stream:positions=[json.loads(x) for x in stream]
    rows=[json.loads(x) for x in (out/'labels.jsonl').read_text().splitlines()]
    assert len(rows)==len(positions)==2000 and {r['index'] for r in rows}==set(range(2000))
    by={r['index']:r for r in positions};n=0
    from cynthia.battle.actions import legal_actions
    for row in rows:
        position=by[row['index']];assert position['id']==row['id'];legal={a.command for a in legal_actions(position['request'])}
        assert row['label'] in legal and row['baseline'] in legal and row['agreement']==(row['label']==row['baseline'])
        n+=row['label']==row['baseline']
        assert row['teacher'].get('native_ms_requested',0)<=10000 and row['baseline_diagnostics'].get('native_ms_requested',0)<=500
    assert n==d['agreement_count'] and n/2000==d['baseline_agreement']
    assert c['workers']<=c['performance_cores']//2 and c['native_sha256']==NATIVE_SHA and digest(out/'positions.jsonl.gz')==c['positions_sha256']
    assert all(digest(ROOT/p)==h for p,h in c['source_hashes'].items())
    proof=dict(verified=True,positions=2000,baseline_agreement=n/2000,baseline_ci95_wilson=wilson(n,2000-n),agreement_count=n,report_sha256=digest(out/'labels.json'),labels_sha256=digest(out/'labels.jsonl'),positions_sha256=c['positions_sha256'],compute_verified=True)
    atomic(proofpath,proof);return proof

def main():
    p=argparse.ArgumentParser();p.add_argument('--report');p.add_argument('--proof');p.add_argument('--labels');a=p.parse_args()
    result=verify_labels(a.labels) if a.labels else verify_sprt(a.report,a.proof);print(json.dumps(result),flush=True)
if __name__=='__main__':main()
