"""The probe client (normal local client + decision record) running a candidate engine. Local benchmarks only.

  CYNTHIA_CANDIDATE=pivot CYNTHIA_CANDIDATE_PARAMS='{"exploration": 0.7}' \\
    python3 scripts/candidate_client.py --native-target runs/engine/versions/tunable_v1 --processes 1 ...

Everything except the worker's engine is the normal client. Used by scripts/run_fp_probe.py --candidate.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
import cynthia.client.snow_initializer_v134 as pinned  # noqa: E402
import cynthia.client.snow_main_v134 as base  # noqa: E402
from cynthia.client.candidate_initializer import initialize  # noqa: E402
from probe_client import ProbeClient  # noqa: E402

if __name__ == '__main__':
    if '--processes' not in sys.argv:
        raise SystemExit('candidate_client needs --processes 1 (the candidate engine lives in the worker process)')
    pinned.initialize = initialize          # the client looks this up when it starts its worker
    base.Client = ProbeClient
    base.main()
