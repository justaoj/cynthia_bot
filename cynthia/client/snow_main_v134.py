"""Immediate-choice Showdown client. Credentials never enter logs or configuration."""
import argparse
import asyncio
import csv
from concurrent.futures import ProcessPoolExecutor
import multiprocessing
import subprocess
import json
import os
import random
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from websockets.asyncio.client import connect
from cynthia.battle.actions import legal_actions
from cynthia.battle.tracker import Tracker
from cynthia.eval.policies import Policy

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = "wss://sim3.psim.us/showdown/websocket"


def userid(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def check_identity(uri, name):
    prohibited = userid(os.environ.get("CYNTHIA_PS_PROHIBITED_USERID", ""))
    if prohibited and userid(name) == prohibited:
        raise ValueError("This account is prohibited by the project instructions")
    host = urllib.parse.urlparse(uri).hostname
    local = host in {"localhost", "127.0.0.1", "::1"}
    if not local:
        if uri != PUBLIC:
            raise ValueError("Only loopback or the configured Showdown public endpoint is permitted")
        if not all(os.environ.get(k) for k in ("CYNTHIA_PS_USERNAME", "CYNTHIA_PS_PASSWORD")):
            raise ValueError("Public play requires both credential environment variables")
        if name != os.environ["CYNTHIA_PS_USERNAME"]:
            raise ValueError("Public username must come from CYNTHIA_PS_USERNAME")
    return local


def assertion(challstr):
    fields = urllib.parse.urlencode({"act": "login", "name": os.environ["CYNTHIA_PS_USERNAME"],
                                    "pass": os.environ["CYNTHIA_PS_PASSWORD"], "challstr": challstr}).encode()
    req = urllib.request.Request("https://play.pokemonshowdown.com/api/login", data=fields,
                                 headers={"User-Agent": "cynthia-bot/0.1 original Gen9 research client"})
    with urllib.request.urlopen(req, timeout=20) as response:
        raw = response.read().decode()
    data = json.loads(raw.lstrip("]"))
    if not data.get("actionsuccess") or not data.get("assertion"):
        raise RuntimeError("Showdown authentication failed")
    return data["assertion"]


class Client:
    def __init__(self, uri, username, mode="accept", opponent=None, games=1, seed=0, results=None, policy="supported", decision_budget_ms=10, processes=0, challenge_cooldown=0, checkpoint=None, search_ms=100, worlds=1, adaptive=False, choice="argmax", native_target=None):
        self.local = check_identity(uri, username)
        if policy=='supported':
            from cynthia.eval.gate import tracker_gate_passes
            if not tracker_gate_passes():raise RuntimeError('Corrected tracker validation is required before play')
        self.uri, self.username, self.mode, self.opponent = uri, username, mode, opponent
        self.games, self.completed = games, 0
        self.rng = random.Random(seed)
        self.checkpoint=str((ROOT/checkpoint).resolve()) if checkpoint else None
        self.search_config=dict(budget_ms=search_ms,worlds=worlds,adaptive=adaptive,choice=choice)
        self.native_target=str((ROOT/native_target).resolve()) if native_target else None
        if self.native_target and (not Path(self.native_target).is_relative_to(ROOT/'runs/engine/versions') or processes!=1):raise ValueError('An isolated native target requires one spawned worker and an allowed project build path')
        self.native_identity=None
        if policy in {'floor','mechanics','stratified','speed','bayes','contextbayes','choicebayes','expectedvalue','identity','supported'}:
            from cynthia.client.snow_initializer_v134 import package_identity
            if self.native_target:package=Path(self.native_target)/'poke_engine'
            else:
                import poke_engine
                package=Path(poke_engine.__file__).parent
            self.native_identity=package_identity(package)
        if policy=='supported':
            from cynthia.engine.snow_state_v130 import SnowAbilityDamageFloor
            self.policy=SnowAbilityDamageFloor(seed=seed,**self.search_config)
        elif policy=='identity':
            from cynthia.engine.identity_history_v7 import IdentityBayesFloor
            self.policy=IdentityBayesFloor(seed=seed,**self.search_config)
        elif policy=='choicebayes':
            from cynthia.engine.choice_context_v5 import ChoiceBayesFloor
            self.policy=ChoiceBayesFloor(seed=seed,**self.search_config)
        elif policy=='expectedvalue':
            from cynthia.engine.expected_value_v6 import ExpectedValueBayesFloor
            self.policy=ExpectedValueBayesFloor(seed=seed,**self.search_config)
        elif policy=='contextbayes':
            from cynthia.engine.context_v4 import ContextBayesFloor
            self.policy=ContextBayesFloor(seed=seed,**self.search_config)
        elif policy=='bayes':
            from cynthia.engine.bayes_evidence import BayesFloor
            self.policy=BayesFloor(seed=seed,**self.search_config)
        elif policy=='stratified':
            from cynthia.engine.stratified import StratifiedFloor
            self.policy=StratifiedFloor(seed=seed,**self.search_config)
        elif policy=='speed':
            from cynthia.engine.speed_evidence import SpeedFloor
            self.policy=SpeedFloor(seed=seed,**self.search_config)
        elif policy=='mechanics':
            from cynthia.engine.mechanics import MechanicsFloor
            self.policy=MechanicsFloor(seed=seed,**self.search_config)
        elif policy=='floor':
            from cynthia.engine.floor import FloorPolicy
            self.policy=FloorPolicy(seed=seed,**self.search_config)
        elif policy=='learned':
            if not self.checkpoint:raise ValueError('A learned policy requires its checkpoint')
            from cynthia.learn.inference import NeuralPolicy
            self.policy=NeuralPolicy(self.checkpoint,seed)
        else:self.policy=Policy(policy,seed)
        self.fallback=Policy('maxdamage' if policy in {'learned','floor','mechanics','stratified','speed','bayes','contextbayes','choicebayes','expectedvalue','identity','supported'} else policy,seed)
        self.policy_name = policy
        self.decision_budget_ms = decision_budget_ms
        self.processes=processes
        self.challenge_cooldown=challenge_cooldown
        self.pool=None
        self.seed=seed
        self.code_version=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
        self.rooms = {}
        self.results = Path(results or ROOT/"runs/ladder/results.csv")
        self.ready = asyncio.Event()
        self.rows = []

    async def send(self, text):
        await self.ws.send(text)

    async def queue(self):
        if self.completed >= self.games:
            return
        if self.mode == "ladder":
            await self.send("|/search gen9randombattle")
        elif self.mode == "challenge":
            if self.completed and self.challenge_cooldown:
                await asyncio.sleep(self.challenge_cooldown)
            await self.send(f"|/challenge {self.opponent}, gen9randombattle")

    def save(self, room, result):
        state = self.rooms[room]
        row = {"time": datetime.now(timezone.utc).isoformat(), "battle_id": room,
               "opponent": state.get("opponent", ""), "opponent_rating": state.get("opponent_rating", ""),
               "result": result, "rating_before": state.get("rating_before", ""),
               "rating_after": state.get("rating_after", ""), "turns": state.get("turn", 0),
               "replay_link": "" if self.local else "https://replay.pokemonshowdown.com/"+room.removeprefix("battle-"),
               "environment": "local" if self.local else "public", "policy": self.policy_name, "crashes": 0,
               "checkpoint_feature_compatibility":getattr(self.policy,"feature_compatibility",[]),"model_checkpoint":self.checkpoint or "","checkpoint_sha256":getattr(self.policy,"checkpoint_sha256", ""),
               "decision_count": len(state.get("decision_seconds", [])),
               "decision_seconds_sum": sum(state.get("decision_seconds", [])),
               "decision_seconds_max": max(state.get("decision_seconds", []), default=0),
               "search_retries":state.get("search_retries",0), "choice_retries": state.get("choice_retries", 0), "decision_timeouts":state.get("decision_timeouts",0),
               "budget_overruns":state.get("budget_overruns",0),"decision_budget_ms":self.decision_budget_ms,
               "search_config":self.search_config if self.policy_name in {"floor","mechanics","stratified","speed","bayes","contextbayes","choicebayes","expectedvalue","identity","supported"} else None,"search_diagnostics":state.get("search_diagnostics",{}),
               "native_target":self.native_target,"native_identity":self.native_identity,"policy_cpu_workers":self.processes or 1,"separate_worker_process":bool(self.processes),"code_version":self.code_version}
        self.results.parent.mkdir(parents=True, exist_ok=True)
        header = not self.results.exists() or self.results.stat().st_size == 0
        with self.results.open("a", newline="") as f:
            fields=list(row)
            if not header:
                with self.results.open(newline='') as previous:fields=next(csv.reader(previous))
            writer = csv.DictWriter(f, fieldnames=fields,extrasaction='ignore')
            if header: writer.writeheader()
            writer.writerow(row)
        with self.results.with_suffix('.jsonl').open('a') as complete:
            complete.write(json.dumps(row)+'\n')
        self.rows.append(row)

    async def handle(self, payload):
        lines = payload.split("\n")
        room = lines.pop(0)[1:] if lines and lines[0].startswith(">") else ""
        for line in lines:
            request_started=time.perf_counter() if line.startswith('|request|') else None
            if line.startswith("|challstr|"):
                token = "" if self.local else await asyncio.to_thread(assertion, line[len("|challstr|"):])
                await self.send(f"|/trn {self.username},0,{token}")
            elif line.startswith("|updateuser|"):
                p = line.split("|")
                if userid(p[2]) == userid(self.username) and p[3] == "1" and not self.ready.is_set():
                    self.ready.set()
                    await self.send("|/utm null")
                    await self.queue()
            elif line.startswith("|updatechallenges|") and self.mode == "accept":
                obj = json.loads(line.split("|",2)[2])
                for sender, fmt in obj.get("challengesFrom", {}).items():
                    if fmt == "gen9randombattle" and self.completed < self.games:
                        await self.send(f"|/accept {sender}")
            elif line.startswith("|pm|") and self.mode == "accept":
                pm = line.split("|", 4)
                if len(pm) == 5 and pm[4].startswith("/challenge gen9randombattle|") and userid(pm[3]) == userid(self.username):
                    await self.send(f"|/accept {pm[2].strip()}")
            elif line.startswith("|nametaken|"):
                raise RuntimeError("Requested username could not be used")
            elif room.startswith("battle-") and line.startswith("|error|[Unavailable choice]"):
                state = self.rooms[room]
                state["choice_retries"] = state.get("choice_retries", 0) + 1
                # The server sends a revised request when hidden trapping is revealed.
                # It may arrive before this error. Never send a second blind fallback.
                continue
            elif line.startswith("|popup|") or line.startswith("|error|"):
                # Server text is intentionally not logged: authentication and user data may occur in it.
                raise RuntimeError("Showdown rejected a client operation")
            if not room.startswith("battle-"):
                continue
            state = self.rooms.setdefault(room, {"turn": 0, "seen_requests": set(), "tracker": None, "decision_seconds": []})
            if state["tracker"] is None and line.startswith("|player|") and userid(line.split("|")[3]) == userid(self.username):
                if self.policy_name=="supported":
                    from cynthia.engine.ability_effects_v108 import AbilityMovesTracker
                    state["tracker"]=AbilityMovesTracker(line.split("|")[2])
                elif self.policy_name=="identity":
                    from cynthia.engine.identity_history_v7 import IdentityTracker
                    state["tracker"]=IdentityTracker(line.split("|")[2])
                elif self.policy_name in {"choicebayes","expectedvalue"}:
                    from cynthia.engine.choice_context_v5 import ChoiceTracker
                    state["tracker"]=ChoiceTracker(line.split("|")[2])
                elif self.policy_name=="contextbayes":
                    from cynthia.engine.context_v4 import ContextTracker
                    state["tracker"]=ContextTracker(line.split("|")[2])
                elif self.policy_name in {"mechanics","stratified","speed","bayes"}:
                    from cynthia.engine.mechanics import MechanicsTracker
                    state["tracker"]=MechanicsTracker(line.split("|")[2])
                else:state["tracker"] = Tracker(line.split("|")[2])
                if not self.processes and self.policy_name in {"mechanics","stratified","speed","bayes","contextbayes","choicebayes","expectedvalue","identity","supported"}:state["local_policy"]=type(self.policy)(seed=self.seed,**self.search_config)
            if state["tracker"] is not None:
                state["tracker"].line(line)
                tracker=state['tracker']
                if not line.startswith('|request|'):state['policy_public_delta']=state.get('policy_public_delta','')+line+'\n'
                if line.startswith('|turn|'):tracker.turn_moves=[]
                elif line.startswith('|move|') and '[from]' not in line:
                    tracker.turn_moves=getattr(tracker,'turn_moves',[])+[line.split('|')[2][:2]]
                elif line.startswith('|inactive|'):
                    timer=re.search(r'(\d+) sec total',line)
                    if timer:tracker.remaining_seconds=int(timer.group(1))
            if line == "|init|battle":
                await self.send(room+"|/timer on")
            elif line.startswith("|player|"):
                p = line.split("|")
                if userid(p[3]) == userid(self.username):
                    state["side"] = p[2]
                    state["rating_before"] = p[5] if len(p)>5 else ""
                else:
                    state["opponent"] = p[3]
                    state["opponent_rating"] = p[5] if len(p)>5 else ""
            elif line.startswith("|turn|"):
                state["turn"] = int(line.split("|")[2])
            elif line.startswith("|request|"):
                request = json.loads(line[len("|request|"):] or "null")
                if not request: continue
                state["request"] = request
                rqid = request.get("rqid")
                request_key = (rqid, json.dumps(request, sort_keys=True))
                if request_key in state["seen_requests"]: continue
                actions = legal_actions(request)
                if actions:
                    state["seen_requests"].add(request_key)
                    # Send immediately; no think-time sleeps or pacing.
                    start = request_started or time.perf_counter()
                    diagnostic={}
                    if state["tracker"] is None:
                        choice = self.rng.choice(actions).command
                    else:
                        state["tracker"].update_request(request)
                        if self.pool is None:
                            policy=state.get('local_policy',self.policy)
                            delta=state.pop('policy_public_delta','')
                            if delta and hasattr(policy,'observe_public'):policy.observe_public(delta,state['tracker'].own)
                            choice = policy.choose(state["tracker"], request).command
                            diagnostic=getattr(policy,'last_diagnostics',{})
                        else:
                            from cynthia.client.worker import choose_result as worker_choose,policy_snapshot
                            remaining=max(.0001,self.decision_budget_ms/1000-(time.perf_counter()-start))
                            try:
                                snapshot=policy_snapshot(state['tracker']);snapshot['policy_episode']=room;snapshot['policy_public_delta']=state.pop('policy_public_delta','')
                                outcome=await asyncio.wait_for(asyncio.get_running_loop().run_in_executor(self.pool,worker_choose,snapshot,request),remaining)
                                choice=outcome["command"];diagnostic=outcome["diagnostics"]
                                actual=diagnostic.get("native_identity")
                                if actual and self.native_identity and actual["binary_sha256"]!=self.native_identity["binary_sha256"]:raise RuntimeError("Worker native binary identity mismatch")
                            except asyncio.TimeoutError:
                                state['decision_timeouts']=state.get('decision_timeouts',0)+1
                                choice=self.fallback.choose(state["tracker"],request).command
                    if diagnostic:
                        summary=state.setdefault('search_diagnostics',{'decisions':0,'native_visits':0,'native_ms_requested':0,'worlds_completed':0,'world_errors':0,'fallbacks':0,'error_examples':[]})
                        summary['decisions']+=1
                        for key in ('native_visits','native_ms_requested','worlds_completed'):summary[key]+=diagnostic.get(key,0)
                        summary['world_errors']+=len(diagnostic.get('world_errors',[]))
                        summary['fallbacks']+=int(bool(diagnostic.get('fallback_reason')))
                        summary['error_examples']=(summary['error_examples']+diagnostic.get('world_errors',[]))[:10]
                    elapsed = time.perf_counter() - start
                    state["decision_seconds"].append(elapsed)
                    if elapsed > self.decision_budget_ms / 1000:
                        state["budget_overruns"] = state.get("budget_overruns", 0) + 1
                    state["decision_diagnostics"]=diagnostic
                    await self.send(f"{room}|/choose {choice}"+(f"|{rqid}" if rqid is not None else ""))
            elif line.startswith("|win|") or line == "|tie|":
                if state.get("done"): continue
                state["done"] = True
                result = "tie" if line=="|tie|" else "win" if userid(line[5:])==userid(self.username) else "loss"
                self.save(room, result)
                self.completed += 1
                await self.send(room+"|/leave")
                await self.queue()

    async def run(self):
        if self.processes:
            from cynthia.client.worker import initialize,ready
            if self.native_target or self.policy_name in {'stratified','speed','bayes','contextbayes','choicebayes','expectedvalue','identity','supported'}:
                from cynthia.client.snow_initializer_v134 import initialize as pinned_initialize
                initializer=pinned_initialize;initargs=(self.policy_name,self.seed,self.checkpoint,self.search_config,self.native_target)
            else:initializer=initialize;initargs=(self.policy_name,self.seed,self.checkpoint,self.search_config)
            self.pool=ProcessPoolExecutor(max_workers=self.processes,mp_context=multiprocessing.get_context('spawn'),initializer=initializer,initargs=initargs)
            await asyncio.get_running_loop().run_in_executor(self.pool,ready)
        try:
            async with connect(self.uri, max_size=8*1024*1024, open_timeout=20, ping_interval=20, proxy=None) as ws:
                self.ws = ws
                async for message in ws:
                    await self.handle(message)
                    if self.completed >= self.games:return self.rows
            raise RuntimeError("Connection closed before the requested game count")
        finally:
            if self.pool:self.pool.shutdown(wait=True,cancel_futures=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--uri", default="ws://127.0.0.1:8000/showdown/websocket")
    p.add_argument("--username", default=os.environ.get("CYNTHIA_PS_USERNAME", "cynthia_local"))
    p.add_argument("--mode", choices=["accept","challenge","ladder"], default="accept")
    p.add_argument("--opponent")
    p.add_argument("--games", type=int, default=1)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--results")
    p.add_argument("--policy", choices=["supported"], default="supported")
    p.add_argument("--checkpoint")
    p.add_argument("--native-target")
    p.add_argument('--search-ms',type=int,default=100)
    p.add_argument('--worlds',type=int,default=1)
    p.add_argument('--adaptive',action='store_true')
    p.add_argument('--choice',choices=['argmax','weighted'],default='argmax')
    p.add_argument("--decision-budget-ms", type=int, default=10)
    p.add_argument('--processes',type=int,choices=[0,1],default=0)
    p.add_argument('--challenge-cooldown',type=float,default=0)
    args=p.parse_args()
    if args.games < 1: p.error("--games must be positive")
    if args.mode=="challenge" and not args.opponent: p.error("--opponent is required")
    client=Client(args.uri,args.username,args.mode,args.opponent,args.games,args.seed,args.results,args.policy,args.decision_budget_ms,args.processes,args.challenge_cooldown,args.checkpoint,args.search_ms,args.worlds,args.adaptive,args.choice,args.native_target)
    asyncio.run(client.run())


if __name__ == "__main__": main()
