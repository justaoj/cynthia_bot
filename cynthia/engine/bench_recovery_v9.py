"""Conditional Regenerator recovery for a confirmed outgoing public identity.

The public tracker keeps last observed HP. Only a sampled bench state receives
healing, conditioned on its current ability being Regenerator. No oracle state
is accepted and no core tracker HP or identity field is modified.
"""
from .identity_history_v7 import IdentityTracker,IdentityBayesFloor

BLOCKERS={'abilitysuppressed','gastroacid','healblock'}


class RecoveryTracker(IdentityTracker):
    def line(self,line):
        parts=line.split('|')[1:] if line.startswith('|') else []
        event=parts[0] if parts else '';args=parts[1:]
        sid=args[0][:2] if args else None
        outgoing=None
        if event in {'switch','drag'} and sid in self.sides and sid!=self.own and not self.identity_disabled:
            side=self.inference.sides[sid];mon=side.pokemon.get(side.active)
            gas=any((s.pokemon.get(s.active) and s.pokemon[s.active].ability=='neutralizinggas') for s in self.inference.sides.values())
            if (mon and self.inference.appearance_confirmed.get(sid,False) and mon.hp and mon.maxhp
                and not mon.transformed and not mon.temporary_ability and not gas
                and not BLOCKERS.intersection(mon.volatiles)):
                outgoing={'name':mon.name,'hp':mon.hp,'maxhp':mon.maxhp,'turn':self.turn,
                          'ability_at_exit':mon.ability,'basis':'Confirmed public identity; ability-conditioned switch-out recovery'}
        super().line(line)
        memory=self.public_mechanics.setdefault('bench_recovery',{})
        if outgoing:memory[sid+':'+outgoing['name']]=outgoing
        if event in {'switch','drag','replace'} and sid in self.sides:
            incoming=self.inference.sides[sid].active
            memory.pop(sid+':'+str(incoming),None)


def correct_bench_recovery(world,tracker):
    memo=getattr(tracker,'public_mechanics',{})
    if getattr(tracker,'identity_disabled',memo.get('identity_inference_disabled',False)):return world
    foe='p2' if tracker.own=='p1' else 'p1';side=world.frame['sides'][1]
    for index,mon in enumerate(side['pokemon']):
        if index==side['active_index'] or mon.get('ability')!='regenerator' or mon['hp']<=0:continue
        fact=memo.get('bench_recovery',{}).get(foe+':'+str(mon.get('name')))
        if not fact or fact['ability_at_exit'] not in {None,'regenerator'}:continue
        maximum=mon['maxhp'];low=(max(0,fact['hp']-1)*maximum)//fact['maxhp']+1;high=(fact['hp']*maximum)//fact['maxhp']
        low=min(maximum,low+maximum//3);high=min(maximum,high+maximum//3)
        mon['hp']=(low+high)//2;mon['hp_interval']=[low,high]
        mon['bench_recovery_projected']={'ability':'regenerator','exit_turn':fact['turn'],'conditional_on_sampled_ability':True}
    return world


class RecoveryBayesFloor(IdentityBayesFloor):
    def build_world(self,tracker,request,seed):
        return correct_bench_recovery(super().build_world(tracker,request,seed),tracker)
