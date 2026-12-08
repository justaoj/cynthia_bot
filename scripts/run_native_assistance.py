"""Checkpointed ordered user protocol, without standalone Python search.

External work is handed back as a concrete qualified queue; the primary agent
must execute it before reporting the whole requested sequence finished.
"""
import fcntl,json,os,re,subprocess,sys,time
from pathlib import Path
from cynthia.data.collect import atomic
from cynthia.eval.assistance_protocol import ROOT,NATIVE,CHECKPOINT,digest
STATE=ROOT/'runs/pipeline/native_assistance.json'
DIR='runs/positions/native_assistance'
PYTHON=str(__import__('pathlib').Path(__file__).resolve().parents[1]/'.venv/bin/python3')

class Pipeline:
    def __init__(self):
        self.state=json.loads(STATE.read_text()) if STATE.exists() else dict(finished=False,phases={},events=[],qualified_external=[],reported_event_count=0)
        self.env={**os.environ,'PYTHONPATH':str(ROOT/NATIVE)+os.pathsep+str(ROOT),'OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1'}
    def save(self,stage,active=None):
        self.state.update(stage=stage,updated=time.time(),active=active);atomic(STATE,self.state)
        rows=[]
        for key,phase in self.state['phases'].items():rows.append(f"- {key}: **{phase['verdict']}** — {phase['summary']}")
        current=f"\nActive: `{stage}`. "+(json.dumps(active,separators=(',',':')) if active else '')
        block='''<!-- CYNTHIA_CURRENT_START -->
# Current status — native search assistance

Corrected Snow/ability floor stays the default. Standalone Python learning search is stopped. Target>=55% versus Foul Play with paired95%lower>50%. All new rules are in DECISIONS.md.

Fixed corpus:2000 positions,1000 new completed self-play and1000 held-out replay positions, maximum25 per battle. Teacher10000ms; floor and candidate agreement500ms. Native engine bytes unchanged. Hard limit3 concurrent games/search jobs (6 performance cores). Internal paired SPRT H0=.50/H1=.55,alpha=beta=.05,max800games:100ms screen then500ms confirmation. Independent side-swapped pairs are the test unit; no speculative games after a stop. Two games of one pair run together, below the3-game ceiling.

'''+ '\n'.join(rows)+current+'''

Evidence/checkpoints: `runs/pipeline/native_assistance.json`, `runs/positions/native_assistance/`, `runs/eval/native_assistance/`. Each test gets one independent score/CI/compute recompute. No transport smoke games, copied checkouts or alternative native builds. Hidden truth stays audit-only. Public ladder credentials are absent; no public/account action is taken. README user contents preserved.
<!-- CYNTHIA_CURRENT_END -->'''
        path=ROOT/'STATUS.md';text=path.read_text();text=re.sub(r'<!-- CYNTHIA_CURRENT_START -->.*?<!-- CYNTHIA_CURRENT_END -->',lambda _:block,text,count=1,flags=re.S);path.write_text(text)
    def call(self,module,args,logname,progress=None,original_native=False):
        folder=ROOT/'runs/pipeline/native_assistance_logs';folder.mkdir(parents=True,exist_ok=True)
        env={**self.env}
        if original_native:env['PYTHONPATH']=str(ROOT)
        command=[PYTHON,'-u','-m',module,*args]
        with (folder/logname).open('a') as log:
            proc=subprocess.Popen(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
            self.save(module,dict(pid=proc.pid,command=command,log=str((folder/logname).relative_to(ROOT))))
            last=0
            while proc.poll() is None:
                if time.time()-last>25:
                    active=dict(pid=proc.pid,log=str((folder/logname).relative_to(ROOT)))
                    if progress and (ROOT/progress).exists():active['progress']=json.loads((ROOT/progress).read_text())
                    self.save(module,active);last=time.time()
                time.sleep(5)
            if proc.returncode:raise RuntimeError(f'{module} failed with code{proc.returncode}; see{folder/logname}')
    def phase(self,key,verdict,summary,evidence,next_step):
        if key in self.state['phases']:return
        item=dict(verdict=verdict,summary=summary,evidence=evidence,next=next_step)
        self.state['phases'][key]=item;self.state['events'].append(dict(index=len(self.state['events']),phase=key,**item));self.save(key)
        print(json.dumps(self.state['events'][-1]),flush=True)
    def positions(self,kinds):
        family='blends' if len(kinds)>1 else kinds[0].replace(':','_');path=f'{DIR}/{family}.json'
        if not (ROOT/path).exists():self.call('scripts.score_assistance_positions',['--kinds',*kinds],family+'.log',f'{DIR}/{family}.progress.json')
        report=json.loads((ROOT/path).read_text())
        for kind in kinds:
            proof=ROOT/DIR/(kind.replace(':','_')+'.verification.json');assert proof.exists() and json.loads(proof.read_text())['verified']
        return report
    def game_tests(self,kind,index,opponent='floor'):
        proof=f"{DIR}/{kind.replace(':','_')}.verification.json";position=json.loads((ROOT/proof).read_text())
        if not position['passes_position_gate']:return [dict(verdict='SKIPPED position gate',candidate=kind,opponent=opponent,agreement=position['agreement'],floor_agreement=position['baseline_agreement'])]
        trials=[]
        for budget,offset in [(100,20000+index*1000),(500,20400+index*1000)]:
            name=f"{kind.replace(':','_')}_vs_{opponent}_{budget}ms";path=f'runs/eval/native_assistance/{name}.json';verification=f'runs/eval/native_assistance/{name}.verification.json'
            if not (ROOT/path).exists():self.call('scripts.evaluate_assistance_sprt',['--candidate',kind,'--opponent',opponent,'--budget-ms',str(budget),'--pair-offset',str(offset),'--output',path,'--position-proof',proof],name+'.log',str(Path(path).with_suffix('.progress.json')))
            if not (ROOT/verification).exists():self.call('scripts.verify_assistance',['--report',path,'--proof',verification],name+'.verification.log')
            d=json.loads((ROOT/path).read_text());v=json.loads((ROOT/verification).read_text());assert v['verified'];trial={k:d[k] for k in ('candidate','opponent','games','wins','losses','ties','score','ci95_paired','sprt','operations','internal_gate_pass')};trial.update(budget_ms=budget,report=path,verification=verification);trials.append(trial)
            if not d['internal_gate_pass']:break
            if budget==500 and opponent=='floor' and kind not in self.state['qualified_external']:
                self.state['qualified_external'].append(kind);self.save('qualified_for_external')
        return trials
    def describe(self,report,trials):
        result=[]
        for kind,score in report['results'].items():
            text=f"{kind}: agreement{score['agreement_count']}/2000 ({score['agreement']:.2%}), floor{score['baseline_agreement_count']}/2000 ({score['baseline_agreement']:.2%})"
            games=[r for r in trials if r['candidate']==kind]
            for r in games:
                if 'sprt' in r:text+=f"; vs{r['opponent']} {r['budget_ms']}ms {r['wins']}-{r['losses']}-{r['ties']}/{r['games']},score{r['score']:.2%},paired95%CI{r['ci95_paired']},SPRT{r['sprt']['decision']},stop{r['sprt']['stopping_game']}"
                else:text+='; games skipped by position gate'
            result.append(text)
        return ' | '.join(result)
    def run(self):
        if self.state.get('finished'):return
        labels=ROOT/DIR/'labels.json'
        while not labels.exists():
            progress=ROOT/DIR/'progress.json';self.save('waiting_for_fixed_teacher_labels',json.loads(progress.read_text()) if progress.exists() else None);time.sleep(20)
        if not (ROOT/DIR/'labels.verification.json').exists():self.call('scripts.verify_assistance',['--labels',DIR],'labels_verification.log')
        if not self.state.get('regressions_passed'):
            self.call('pytest',['-q'],'regressions.log');self.state['regressions_passed']=True;self.save('regressions_passed')
        if '1_network_baseline' not in self.state['phases']:
            if not (ROOT/'runs/eval/network_value_calibration.json').exists():self.call('scripts.calibrate_value',[],'calibration.log')
            r=self.positions(['network']);trials=self.game_tests('network',0,'maxdamage')+self.game_tests('network',1,'floor');self.state['network_trials']=trials
            c=json.loads((ROOT/'runs/eval/network_value_calibration.json').read_text());text=self.describe(r,trials)+f". Held-out value Brier{c['value_brier']:.6f},accuracy{c['value_accuracy']:.4%},n={c['positions']}."
            self.phase('1_network_baseline','COMPLETED',text,[f'{DIR}/network.json','runs/eval/network_value_calibration.json'],'root blending')
        if '2_root_blending' not in self.state['phases']:
            kinds=['blend:0.05','blend:0.1','blend:0.2'];r=self.positions(kinds);trials=[]
            for index,kind in enumerate(kinds,2):trials.extend(self.game_tests(kind,index))
            self.state['root_trials']=trials;self.phase('2_root_blending','COMPLETED',self.describe(r,trials),[f'{DIR}/blends.json'],'predicted-opponent response')
        if '3_predicted_response' not in self.state['phases']:
            results={};trials=[]
            for index,kind in enumerate(['response:0','response:0.25','response:0.5'],5):
                r=self.positions([kind]);results.update(r['results']);trials.extend(self.game_tests(kind,index))
            self.state['response_trials']=trials;self.phase('3_predicted_response','COMPLETED',self.describe(dict(results=results),trials),[f'{DIR}/response_0.json',f'{DIR}/response_0.25.json',f'{DIR}/response_0.5.json'],'offline belief diagnosis')
        if '4_belief_diagnosis' not in self.state['phases']:
            path='runs/eval/action_belief_offline.json'
            if not (ROOT/path).exists():self.call('scripts.diagnose_action_beliefs',[],'belief_offline.log')
            d=json.loads((ROOT/path).read_text());self.phase('4_belief_diagnosis','PASSED offline' if d['offline_gate_pass'] else 'FAILED offline',f"{d['observations']} held-out observations; mean true-set log likelihood{d['baseline_mean_log_likelihood']:.6f} without versus{d['weighted_mean_log_likelihood']:.6f} with weighting;delta{d['mean_log_likelihood_delta']:.6f};coverage{d['covered']}/{d['observations']}. Offline-only diagnosis as requested; no belief games.",[path],'Foul Play confirmations for qualified variants')
        if self.state['qualified_external']:
            self.save('qualified_external_ready',dict(candidates=self.state['qualified_external'],instruction='Primary must run400paired500ms equal-compute confirmations; sequence not finished'))
            return
        self.phase('5_foulplay_confirmations','SKIPPED','No assistant passed both position gate and100ms/500ms internal SPRTs. Do not spend an external cohort on an unqualified candidate.',[],'conditional public ladder')
        if not all(os.environ.get(k) for k in ('CYNTHIA_PS_USERNAME','CYNTHIA_PS_PASSWORD')):
            self.phase('6_public_ladder','SKIPPED','Both dedicated credential variables are required and absent. No public account accessed; prohibited account untouched.',[],'retain corrected floor and report')
        else:
            self.save('public_ladder_ready',dict(instruction='Primary must run authorized100+floor/best-variant ladder games'));return
        self.state['finished']=True;self.save('finished_no_assistant_qualified')

def main():
    STATE.parent.mkdir(parents=True,exist_ok=True);lock=STATE.with_suffix('.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);pipeline=Pipeline()
    try:pipeline.run()
    except BaseException as error:
        pipeline.state['error']=repr(error);pipeline.save('failed');raise
if __name__=='__main__':main()
