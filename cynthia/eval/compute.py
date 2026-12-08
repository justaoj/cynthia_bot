"""Audit externally emitted search allocations without inspecting opponent code."""
import collections
import hashlib
import re
from pathlib import Path

ALLOCATION=re.compile(r'^INFO\s+Sampling (\d+) battles at (\d+)ms each\s*$',re.M)
SEARCH=re.compile(r'^INFO\s+Searching for a move using MCTS\.\.\.\s*$',re.M)


def allocation_report(paths, expected_total_ms):
    sources={};histogram=collections.Counter();allocations=searches=0;invalid=[]
    for path in paths:
        path=Path(path);raw=path.read_bytes();text=raw.decode(errors='replace')
        sources[str(path)]={'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)}
        searches+=len(SEARCH.findall(text))
        for match in ALLOCATION.finditer(text):
            worlds,ms=map(int,match.groups());total=worlds*ms;allocations+=1;histogram[total]+=1
            if not worlds or not ms or total!=expected_total_ms:
                invalid.append({'log':str(path),'worlds':worlds,'ms_per_world':ms,'total_ms':total})
    passed=expected_total_ms>0 and searches>0 and allocations==searches and not invalid
    return {'passed':passed,'expected_aggregate_native_ms':expected_total_ms,'search_announcements':searches,'allocation_announcements':allocations,'aggregate_native_ms_histogram':dict(histogram),'invalid_allocations':invalid,'runtime_log_hashes':sources,'scope':'All declared MCTS allocations in every captured attempt, including interrupted attempts. One serial worker/thread is independently enforced by CLI. Policy inputs and choices are not inspected. Pipeline overhead is reported separately.'}
