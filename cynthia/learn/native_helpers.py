"""Current experiments use corrected native search; old prototypes stay intact."""
from cynthia.learn.native_assistance import make_assistant

def make_helper(kind,checkpoint,budget_ms=500,worlds=4,seed=0):
 config=dict(budget_ms=budget_ms,worlds=worlds,seed=seed)
 if kind.startswith('fullresponse:'):
  from cynthia.learn.full_response import FullResponseFloor
  weight=float(kind.split(':')[1])
  if weight not in (0.,.25,.5):raise ValueError('Unscheduled response weight')
  return FullResponseFloor(checkpoint,weight=weight,**config)
 if kind=='expert-network':
  from cynthia.learn.expert_model import ExpertNetworkOnly
  return ExpertNetworkOnly(checkpoint,**config)
 if kind.startswith('expert-blend:'):
  from cynthia.learn.expert_model import ExpertRootBlend
  mu=float(kind.split(':')[1])
  if mu not in (.1,.2,.3):raise ValueError('Unscheduled expert blend')
  return ExpertRootBlend(checkpoint,mu=mu,**config)
 return make_assistant(kind,checkpoint,budget_ms,worlds,seed)
