from scripts import supervise_live_pressure_benchmark as supervisor


def test_controller_lookup_ignores_unrelated_malformed_process_commands(monkeypatch):
    output=supervisor.ROOT/'runs/eval/controller_lookup_fixture/partition_00'
    table="\n".join(["101 /bin/bash -lc 'unfinished", "102 /opt/homebrew/bin/python3 -c 'unfinished", "junk 'unfinished", f"123 /opt/homebrew/bin/python3 -u scripts/benchmark_live_pressure_child.py --output {output}", f"124 /opt/homebrew/bin/python3 -u scripts/benchmark_live_pressure_child.py --output {output.parent/'other'}"])
    monkeypatch.setattr(supervisor.subprocess,'check_output',lambda *a,**k:table)
    assert supervisor.controllers('scripts/benchmark_live_pressure_child.py',output)==[123]
