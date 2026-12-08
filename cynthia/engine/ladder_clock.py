"""Pure timer bookkeeping; safe to import before selecting a native package."""
import re
import time

CLOCK=re.compile(r'^\|inactive\|Time left: ([0-9]+) sec this turn \| ([0-9]+) sec total',re.M)

class TimerBank:
    """Conservative own-bank bound from private protocol, without timer truth."""
    def __init__(self):self.bank=None;self.at=None;self.previous_decision=0.;self.source='conservative initial60s'
    def observe(self,text,now=None):
        matches=list(CLOCK.finditer(text))
        if matches:
            # A timer notification may have queued during our previous search.
            self.bank=max(0.,float(matches[-1][2])-self.previous_decision-5.)
            self.at=time.monotonic() if now is None else now;self.source='private timer protocol minus stale-message/network reserve'
    def remaining(self,reported=None,now=None):
        now=time.monotonic() if now is None else now
        if self.bank is None:
            self.bank=max(0.,float(reported)-self.previous_decision-5.) if reported is not None else 60.
            if reported is not None:self.source='private snapshot minus stale-message/network reserve'
            self.at=now
        return max(0.,self.bank-max(0.,now-self.at))
    def spent(self,seconds):self.previous_decision=max(0.,seconds)


def ladder_cap(bank_seconds,maximum_ms=8000):
    return max(0,min(int(maximum_ms),8000,int(max(0.,bank_seconds)*80)))


def visit_gap(shares):
    values=sorted(shares.values(),reverse=True)
    return values[0]-values[1] if len(values)>1 else 1.

