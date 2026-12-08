"""Decision budgets capped by the public timer bank; no artificial pacing."""
from dataclasses import dataclass

@dataclass(frozen=True)
class TimeManager:
    budget_ms:int=100
    adaptive:bool=False

    def available(self,remaining_seconds=None):
        return max(0,min(self.budget_ms,int(remaining_seconds*200))) if remaining_seconds is not None else self.budget_ms

    def extend(self,shares):
        values=sorted(shares.values(),reverse=True)
        return len(values)>1 and values[0]-values[1]<.20
