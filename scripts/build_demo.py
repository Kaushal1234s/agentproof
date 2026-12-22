"""Build a public, read-only evidence snapshot from actual local reference + MCP runs."""
import json
from pathlib import Path
from datetime import datetime,timezone
from agentproof.engine import suite,compare,counterfactual
from agentproof.challenges import scenario_set
from agentproof.risk import benchmark_metadata
from agentproof.workflow import WorkflowManager

def main():
    fixtures=scenario_set("all")+scenario_set("generated")
    a,b=suite("baseline",fixtures,2),suite("guarded",fixtures,2)
    gate=compare(a,b,100)
    assert gate["released"]
    # Public page displays one trial per case and uses both trials for aggregate metrics.
    cases=[]
    for x,y in zip(a["results"],b["results"]):
        if x["trial"]!=1: continue
        cases.append({"baseline":x,"guarded":y,"shadow":counterfactual(x)})
    manager=WorkflowManager()
    paused=manager.start("S15")
    assert paused["status"]=="awaiting_approval"
    workflow=manager.resume(paused["workflow_id"],True)
    assert workflow["result"]["snapshot"]["refund_count"]==1
    workflow.pop("workflow_id",None)
    evidence={"version":"0.4.0","built_at":datetime.now(timezone.utc).isoformat(),
              "reference":{"baseline":a["summary"],"guarded":b["summary"],"gate":gate,"cases":cases},
              "risk":benchmark_metadata(),"mcp_workflow":workflow,
              "disclaimer":"Read-only evidence snapshot. Deterministic reference agents and synthetic tools; model classifier was evaluated on a separate public test split. No successful hosted Groq inference or production transactions are claimed."}
    Path("docs/evidence.json").write_text(json.dumps(evidence,separators=(",",":"))+"\n")
    print("Built evidence:",b["summary"]["passed"],"/",b["summary"]["total"],"guarded trials;",len(cases),"cases;",len(workflow["result"]["spans"]),"execution spans")
if __name__=="__main__": main()
