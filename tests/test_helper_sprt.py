from scripts.evaluate_native_helpers import prefix,report

def row(seed,swap,score=1,crash=0):return {'seed':seed,'swap':swap,'score':score,'crashes':crash,'timeouts':0,'component_metrics':{}}

def test_stop_at_first_paired_bound_and_keep_completed_inflight_games():
 rows=[row(s,b) for s in range(34) for b in (False,True)]
 scored,pairs,decision=prefix(list(reversed(rows)),0)
 assert decision['decision']=='accept_h1' and len(scored)==64 and len(pairs)==32
 result=report(rows,{'candidate':'x','pair_offset':0,'source_hashes':{}},1,list(range(68)))
 assert result['games']==64 and result['attempts']==68 and len(result['surplus_results'])==4
 rows[-1]['crashes']=1
 assert not report(rows,{'candidate':'x','pair_offset':0,'source_hashes':{}},1,list(range(68)))['internal_gate_pass']

def test_out_of_order_completion_does_not_select_a_faster_winning_pair():
 rows=[row(0,False,0),row(1,False),row(1,True)]
 assert prefix(rows,0)[0]==[]
 rows.append(row(0,True,0));scored,pairs,sprt=prefix(rows,0)
 assert pairs==[0.,1.] and [(r['seed'],r['swap']) for r in scored]==[(0,False),(0,True),(1,False),(1,True)]
