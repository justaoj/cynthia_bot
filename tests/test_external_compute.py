from cynthia.eval.compute import allocation_report


def test_same_raw_cli_number_does_not_prove_equal_aggregate_budget(tmp_path):
    log=tmp_path/'runtime.log';log.write_text('INFO     Searching for a move using MCTS...\nINFO     Sampling 4 battles at 250ms each\n')
    result=allocation_report([log],500)
    assert not result['passed'] and result['invalid_allocations'][0]['total_ms']==1000


def test_every_search_allocation_must_match_common_budget(tmp_path):
    log=tmp_path/'runtime.log';log.write_text(''.join('INFO     Searching for a move using MCTS...\nINFO     Sampling '+str(k)+' battles at '+str(ms)+'ms each\n' for k,ms in [(4,125),(2,250),(1,500)]))
    result=allocation_report([log],500)
    assert result['passed'] and result['allocation_announcements']==3 and result['aggregate_native_ms_histogram']=={500:3}


def test_missing_or_incomplete_logging_cannot_clear_compute_gate(tmp_path):
    log=tmp_path/'runtime.log';log.write_text('INFO     Searching for a move using MCTS...\n')
    assert not allocation_report([log],500)['passed']
    assert not allocation_report([],500)['passed']
