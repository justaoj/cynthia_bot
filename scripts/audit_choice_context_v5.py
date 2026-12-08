"""Audit Choice-root inference separately from the frozen V4 strength trial."""
import collections,json,sys
from scripts import audit_context_v4 as context
from cynthia.engine.choice_context_v5 import ChoiceTracker,correct_choice,CHOICE_ITEMS
from cynthia.data.collect import atomic

BaseSimulator=context.AuditSimulator
base_correct=context.correct_context
base_checked=context.checked_world
views=None
counts=collections.Counter()


class AuditSimulator(BaseSimulator):
    def call(self,**query):
        global views
        result=super().call(**query)
        if 'views' in result:views=result['views']
        return result


def correct(world,tracker):return correct_choice(base_correct(world,tracker),tracker)


def checked(tracker,request,seed):
    world=base_checked(tracker,request,seed)
    foe_index=1 if tracker.own=='p1' else 0
    side=world.frame['sides'][1];mon=side['pokemon'][side['active_index']]
    marker=mon.get('choice_lock_projected')
    if marker:
        counts['conditional_choice_projections']+=1
        actual_side=context.truth['sides'][foe_index];actual=actual_side['pokemon'][actual_side['active_index']]
        active=(views[foe_index]['request'] or {}).get('active')
        if actual['name']==mon.get('name') and actual['item']==mon['item'] and active and set(actual['volatiles'])<={'choicelock'}:
            allowed={m['id'] for m in active[0]['moves'] if not m.get('disabled') and m.get('pp',1)>0}
            if allowed and allowed!={'struggle'}:
                counts['oracle_checked_choice_locks']+=1
                if marker['move'] not in allowed or len(allowed)!=1:
                    raise AssertionError('Choice projection differs from private oracle legal moves: '+str(allowed))
    return world


def main():
    context.ContextTracker=ChoiceTracker;context.AuditSimulator=AuditSimulator
    context.correct_context=correct;context.audit.build_world=checked
    # context.main sets build_world through audit only in its imported module;
    # preserve the checked wrapper after it installs the generic context audit.
    original_main=context.audit.main
    def run():
        context.audit.build_world=checked
        return original_main()
    context.audit.main=run
    context.audit.SOURCES.extend(['scripts/audit_choice_context_v5.py','cynthia/engine/choice_context_v5.py'])
    context.main()
    path=context.audit.ROOT/sys.argv[sys.argv.index('--output')+1]/'report.json'
    result=json.loads(path.read_text());result['choice_checks_this_attempt']=dict(counts);result['choice_fixture_log']='runs/choice_context_v5_unit_tests.log';atomic(path,result)

if __name__=='__main__':main()
