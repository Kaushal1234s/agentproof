"""Local development API and dashboard."""
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .engine import suite, compare, run_case, counterfactual
from .scenarios import SCENARIOS, BY_ID
from .challenges import challenge_cases, scenario_set
ALL_BY_ID={**BY_ID, **{s.id:s for s in challenge_cases()}}
Profile=Literal["baseline","guarded","model","groq-20b","groq-120b"]
from . import store
from dataclasses import asdict

app=FastAPI(title="AgentProof",version="0.3.0")
WEB=Path(__file__).parent/"web"
app.mount("/assets",StaticFiles(directory=WEB),name="assets")

class RunRequest(BaseModel):
    profile:Profile="guarded"
    trials:int=Field(1,ge=1,le=5)
    scenarios:list[str]|None=None
    scenario_set:Literal["core","challenge","all"]="core"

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
def scenarios(set:Literal["core","challenge","all"]="core"): return [asdict(s) for s in scenario_set(set)]
@app.get("/api/runs")
def runs(): return store.listing()
@app.post("/api/runs")
def create_run(body:RunRequest):
    selected=scenario_set(body.scenario_set)
    if body.scenarios is not None:
        if not body.scenarios or len(set(body.scenarios))!=len(body.scenarios) or not set(body.scenarios)<={s.id for s in selected}:
            raise HTTPException(422,"Select valid, unique scenario IDs")
        selected=tuple(ALL_BY_ID[x] for x in body.scenarios)
    try: return store.save(suite(body.profile,selected,body.trials))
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
    if body.scenario_id not in ALL_BY_ID: raise HTTPException(404,"Scenario not found")
    try: return run_case(ALL_BY_ID[body.scenario_id],body.profile)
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
