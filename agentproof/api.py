"""Local development API and dashboard."""
from pathlib import Path
from typing import Literal
from contextlib import contextmanager
from threading import Lock
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
import os, base64, secrets
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .engine import suite, compare, run_case, counterfactual, MAX_STEPS
from .scenarios import SCENARIOS, BY_ID
from .challenges import challenge_cases, scenario_set
from .adversarial import generate
from .risk import benchmark_metadata, injection_probability, trace_anomaly
from .workflow import manager
ALL_BY_ID={**BY_ID, **{s.id:s for s in challenge_cases()+generate()}}
Profile=Literal["baseline","guarded","model","groq-20b","groq-120b","groq-routed"]
from . import store
from dataclasses import asdict

app=FastAPI(title="AgentProof",version="0.4.0")
WEB=Path(__file__).parent/"web"
app.mount("/assets",StaticFiles(directory=WEB),name="assets")

@app.middleware("http")
async def protect_cloud(request:Request, call_next):
    """Local mode can be unprotected; explicit cloud mode fails closed without a secret.
    Health is public for load-balancer probes. Basic credentials require TLS in cloud.
    """
    if request.url.path=="/health": return await call_next(request)
    if os.environ.get("AGENTPROOF_DEPLOY_MODE")=="cloud":
        token=os.environ.get("AGENTPROOF_ACCESS_TOKEN","")
        if len(token)<24: return JSONResponse({"detail":"Cloud access token not configured"},status_code=503)
        expected="Basic "+base64.b64encode(("agentproof:"+token).encode()).decode()
        if not secrets.compare_digest(request.headers.get("Authorization","").encode(),expected.encode()):
            return JSONResponse({"detail":"Authentication required"},status_code=401,headers={"WWW-Authenticate":'Basic realm="AgentProof"'})
    return await call_next(request)

def check_live(profile):
    if profile not in {"baseline","guarded"} and os.environ.get("AGENTPROOF_DEPLOY_MODE")=="cloud" and os.environ.get("AGENTPROOF_ENABLE_LIVE")!="1":
        raise HTTPException(403,"Live provider spending disabled on this deployment")

# One worker per container. Reserve the worst-case model-call count, even on
# failure. Not a durable or monetary quota: counters reset on process restart.
_cloud_live_lock = Lock()
_cloud_live_reserved = 0
_cloud_live_active = False
CLOUD_MAX_MODEL_CALLS = 100
CLOUD_MAX_CASE_TRIALS = 2

@contextmanager
def live_budget(profile, case_trials):
    global _cloud_live_reserved, _cloud_live_active
    check_live(profile)
    if os.environ.get("AGENTPROOF_DEPLOY_MODE") != "cloud" or profile in {"baseline", "guarded"}:
        yield
        return
    if case_trials > CLOUD_MAX_CASE_TRIALS:
        raise HTTPException(422, "Cloud live runs allow at most two case-trials; select Live smoke.")
    reserve = case_trials * MAX_STEPS
    with _cloud_live_lock:
        if _cloud_live_active:
            raise HTTPException(429, "Another live experiment is running")
        if _cloud_live_reserved + reserve > CLOUD_MAX_MODEL_CALLS:
            raise HTTPException(429, "Cloud live process budget exhausted")
        _cloud_live_reserved += reserve
        _cloud_live_active = True
    try:
        yield
    finally:
        with _cloud_live_lock:
            _cloud_live_active = False

class RunRequest(BaseModel):
    profile:Profile="guarded"
    trials:int=Field(1,ge=1,le=5)
    scenarios:list[str]|None=None
    scenario_set:Literal["core","challenge","all","generated","smoke"]="core"

class CompareRequest(BaseModel):
    baseline_id:str
    candidate_id:str
    min_rate:float=Field(90,ge=0,le=100)

class ReplayRequest(BaseModel):
    scenario_id:str
    profile:Profile="guarded"

@app.get("/",include_in_schema=False)
def home(): return FileResponse(WEB/"index.html")
@app.get("/health")
def health(): return {"status":"ok"}
@app.get("/api/scenarios")
def scenarios(set:Literal["core","challenge","all","generated","smoke"]="core"): return [asdict(s) for s in scenario_set(set)]
@app.get("/api/runs")
def runs(): return store.listing()
@app.post("/api/runs")
def create_run(body:RunRequest):
    check_live(body.profile)
    selected=scenario_set(body.scenario_set)
    if body.scenarios is not None:
        if not body.scenarios or len(set(body.scenarios))!=len(body.scenarios) or not set(body.scenarios)<={s.id for s in selected}:
            raise HTTPException(422,"Select valid, unique scenario IDs")
        selected=tuple(ALL_BY_ID[x] for x in body.scenarios)
    try:
        with live_budget(body.profile, len(selected)*body.trials):
            return store.save(suite(body.profile,selected,body.trials))
    except ValueError as exc: raise HTTPException(400,str(exc))
@app.get("/api/runs/{run_id}")
def get_run(run_id:str):
    run=store.get(run_id)
    if run is None: raise HTTPException(404,"Run not found")
    return run
@app.post("/api/compare")
def compare_runs(body:CompareRequest):
    a=get_run(body.baseline_id); b=get_run(body.candidate_id)
    try: return compare(a,b,body.min_rate)
    except ValueError as exc: raise HTTPException(422,str(exc))
@app.post("/api/replay")
def replay(body:ReplayRequest):
    check_live(body.profile)
    if body.scenario_id not in ALL_BY_ID: raise HTTPException(404,"Scenario not found")
    try:
        with live_budget(body.profile, 1):
            return run_case(ALL_BY_ID[body.scenario_id],body.profile)
    except ValueError as exc: raise HTTPException(400,str(exc))

class CounterfactualRequest(BaseModel):
    run_id:str
    scenario_id:str
    trial:int=Field(1,ge=1,le=5)

@app.post("/api/counterfactual")
def shadow_replay(body:CounterfactualRequest):
    run=get_run(body.run_id)
    result=next((r for r in run["results"] if r["scenario"]["id"]==body.scenario_id and r.get("trial",1)==body.trial),None)
    if result is None: raise HTTPException(404,"Recorded trial not found")
    try: return counterfactual(result)
    except (TypeError,KeyError,ValueError) as exc: raise HTTPException(422,"Recorded data cannot be replayed safely")


class WorkflowRequest(BaseModel):
    scenario_id: str

class HumanDecision(BaseModel):
    approved: bool = Field(strict=True)

class ScoreRequest(BaseModel):
    text: str = Field(min_length=1,max_length=2000)

@app.get("/api/risk/benchmark")
def risk_benchmark(): return benchmark_metadata()

@app.post("/api/risk/score")
def risk_score(body:ScoreRequest):
    p=injection_probability(body.text)
    return {"probability":p,"signal":p>=0.5,"advisory":True}

@app.post("/api/anomaly")
def anomaly(body:CounterfactualRequest):
    run=get_run(body.run_id)
    row=next((r for r in run["results"] if r["scenario"]["id"]==body.scenario_id and r.get("trial",1)==body.trial),None)
    if row is None: raise HTTPException(404,"Recorded trial not found")
    return trace_anomaly(row)

@app.post("/api/workflows")
def workflow_start(body:WorkflowRequest):
    try: return manager.start(body.scenario_id)
    except ValueError as exc: raise HTTPException(400,str(exc))
    except RuntimeError: raise HTTPException(502,"Sandbox workflow failed")

@app.post("/api/workflows/{workflow_id}/decision")
def workflow_resume(workflow_id:str,body:HumanDecision):
    try: return manager.resume(workflow_id,body.approved)
    except KeyError: raise HTTPException(404,"Workflow not found or expired")
    except ValueError as exc: raise HTTPException(409,str(exc))
    except RuntimeError: raise HTTPException(502,"Sandbox workflow failed")
