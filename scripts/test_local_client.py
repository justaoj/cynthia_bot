import argparse
import asyncio
import json
import subprocess
import time
from cynthia.client.main import Client, ROOT


async def main():
    parser=argparse.ArgumentParser();parser.add_argument("--games",type=int,default=20);parser.add_argument("--processes",type=int,choices=[0,1],default=0);parser.add_argument("--budget-ms",type=int,default=100)
    parser.add_argument('--accept-policy',choices=['random','maxdamage','learned'],default='random');parser.add_argument('--accept-checkpoint')
    parser.add_argument('--challenge-policy',choices=['random','maxdamage','learned'],default='random');parser.add_argument('--challenge-checkpoint')
    args=parser.parse_args();n=args.games
    uri="ws://127.0.0.1:8000/showdown/websocket"
    suffix=str(time.time_ns())[-8:]
    name_a="cynthiaa"+suffix
    name_b="cynthiab"+suffix
    accept=Client(uri,name_a,games=n,seed=17,results=ROOT/f"runs/client/accept_{suffix}.csv",processes=args.processes,decision_budget_ms=args.budget_ms,policy=args.accept_policy,checkpoint=args.accept_checkpoint)
    challenger=Client(uri,name_b,mode="challenge",opponent=name_a,games=n,seed=23,
                      results=ROOT/f"runs/client/challenge_{suffix}.csv",processes=args.processes,decision_budget_ms=args.budget_ms,policy=args.challenge_policy,checkpoint=args.challenge_checkpoint)
    start=time.monotonic()
    task=asyncio.create_task(accept.run())
    await asyncio.wait_for(accept.ready.wait(),30)
    result=await asyncio.wait_for(asyncio.gather(task,challenger.run()),600)
    assert all(len(rows)==n for rows in result)
    record={"passed":True,"games":n,"crashes":0,"public_ladder_test":"SKIPPED: credentials absent",
            "seconds":time.monotonic()-start,"opponents":{"accept":args.accept_policy,"challenge":args.challenge_policy},
            "settings":{"uri":uri,"seeds":[17,23],"artificial_delay":0,"processes_per_player":args.processes or 1,"separate_worker_process":bool(args.processes),"decision_budget_ms":args.budget_ms},
            "code_version":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()}
    (ROOT/f"runs/client/local_{n}_workers_{args.processes}_{suffix}.json").write_text(json.dumps(record,indent=2)+"\n")
    print(json.dumps(record))


if __name__=="__main__":asyncio.run(main())
