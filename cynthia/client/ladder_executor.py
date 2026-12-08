"""Carry the client's existing hard deadline across the process boundary."""
from concurrent.futures import ProcessPoolExecutor

class LadderExecutor(ProcessPoolExecutor):
    decision_deadline_monotonic=None
    def submit(self,fn,/,*args,**kwargs):
        if fn.__module__=='cynthia.client.worker' and fn.__name__=='choose_result':
            snapshot,request=args
            snapshot={**snapshot,'policy_deadline_monotonic':self.decision_deadline_monotonic}
            args=(snapshot,request)
        return super().submit(fn,*args,**kwargs)
