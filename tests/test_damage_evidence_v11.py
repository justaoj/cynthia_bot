import copy
from scripts import audit_speed_evidence as audit
from cynthia.engine.damage_evidence_v11 import TeraSafeDamageMemory,damage_likelihood
from cynthia.engine.tera_return_v11 import TeraReturnTracker
from cynthia.engine.worlds import priors
from cynthia.engine.damage_evidence_v10 import candidate_key


def test_failed_true_band_case_is_not_penalized_with_correct_tera_state(monkeypatch):
    pending=[];observations=[]
    class Probe(TeraSafeDamageMemory):
        def _finish(self):
            p=copy.deepcopy(self.pending);before=len(self.history.get('chienpao',[]));super()._finish()
            if p and p.get('species')=='chienpao' and p.get('turn')==22 and len(self.history.get('chienpao',[]))>before:pending.append(p);observations.append(self.history['chienpao'][-1])
    monkeypatch.setattr(audit,'SpeedMemory',Probe);monkeypatch.setattr(audit,'constraint_likelihood',damage_likelihood);monkeypatch.setattr(audit,'MechanicsTracker',TeraReturnTracker)
    result=audit.game(95478)
    assert result['supported']>=1 and result['contradictions']==0
    assert len(pending)==len(observations)==1
    side=pending[0]['frame']['sides'][1];assert not side['pokemon'][side['active_index']]['terastallized']
    assert next(p for p in side['pokemon'] if p['id']=='regirock')['terastallized']
    true=next(c for c in priors().data['species']['chienpao']['sets'] if c['item']=='choiceband' and set(c['moves'])=={'iceshard','iciclecrash','sacredsword','throatchop'} and c['tera_type']=='Fighting')
    obs=observations[0];assert damage_likelihood(true,[obs])==1. and obs['damage']==112
    assert obs['predicted_normal_maxima'][candidate_key(true)]<130
