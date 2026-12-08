"""Independent simulator-truth audit of the public context V4 projection.

Oracle frames are confined to this script. Runtime policies receive only the
same public log and own request used by the original conversion audit.
"""
import collections,json
from scripts import audit_runtime_conversion as audit
from cynthia.engine.context_v4 import ContextTracker,correct_context,convert_context
from cynthia.engine.mechanics import build_world
from cynthia.data.collect import atomic

OracleSimulator=audit.Simulator
truth=None
counts=collections.Counter()


class AuditSimulator(OracleSimulator):
    def call(self,**query):
        global truth
        result=super().call(**query)
        if query.get('op')=='frame':truth=result
        return result


def checked_world(tracker,request,seed):
    world=correct_context(build_world(tracker,request,seed),tracker)
    own=world.frame['sides'][0];active=own['pokemon'][own['active_index']]
    side=truth['sides'][int(tracker.own[-1])-1];actual=side['pokemon'][side['active_index']]
    native=convert_context(world.frame);projected=native.side_one.volatile_statuses
    for key in ('unburden','truant','mustrecharge'):
        expected=key in actual['volatiles']
        if key=='unburden':expected &= not actual['item'] and actual['ability']=='unburden' and 'gastroacid' not in actual['volatiles']
        counts[key+'_comparisons']+=1
        if expected:counts[key+'_active']+=1
        if (key in projected)!=expected:
            raise AssertionError('context '+key+' actual='+str(expected)+' projected='+str(key in projected)+' turn='+str(tracker.turn))
    return world


def main():
    audit.MechanicsTracker=ContextTracker;audit.Simulator=AuditSimulator
    audit.build_world=checked_world;audit.convert_mechanics=convert_context
    audit.SOURCES.extend(['scripts/audit_context_v4.py','cynthia/engine/context_v4.py','cynthia/engine/bayes_evidence.py','cynthia/engine/speed_evidence.py','cynthia/engine/original_item_evidence.py'])
    audit.main()
    import sys
    output=audit.ROOT/sys.argv[sys.argv.index('--output')+1]/'report.json'
    result=json.loads(output.read_text());result['context_checks_this_attempt']=dict(counts)
    result['targeted_context_fixture_log']='runs/context_v4_unit_tests.log';atomic(output,result)

if __name__=='__main__':main()
