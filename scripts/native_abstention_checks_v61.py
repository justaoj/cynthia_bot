"""Independent diagnostic checks; no hidden label enters runtime memory."""
import collections,math
from cynthia.engine.damage_evidence_v10 import candidate_key
from cynthia.engine.worlds import priors

def check_abstentions(memories):
 counts=collections.Counter();examples=[]
 for memory in memories:
  counts['native_model_abstentions']+=memory.abstention_count;counts['abstention_capture_overflow']+=max(0,memory.abstention_count-len(memory.abstentions))
  for obs in memory.abstentions:
   counts['native_abstention_checks']+=1;expected={candidate_key(c) for c in priors().data['species'][obs['species']]['sets']};ranges=obs['predicted_normal_maxima_ranges'];valid=set(obs['factors'])==set(ranges)==expected and set(obs['factors'].values())=={.02} and all(not math.floor(.85*lo)-2<=obs['damage']<=hi+2 for lo,hi in ranges.values())
   if not valid:counts['invalid_native_abstentions']+=1
   if len(examples)<5:examples.append(obs)
 return counts,examples
