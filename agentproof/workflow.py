"""LangGraph + real MCP client/server + OpenTelemetry review workflow.

Each preview and execution launches a fresh sandbox process. No state mutates before
explicit workflow approval. The server's independent fixture policy still applies.
"""
from __future__ import annotations
import asyncio
import json
import sys
import time
import threading
import uuid
from typing import TypedDict
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import interrupt, Command
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.sampling import ALWAYS_ON
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from .scenarios import BY_ID
from .risk import choose_profile

TOOL_NAMES={"lookup","refund","review","snapshot"}

def _span_dict(span):
    return {"name":span.name,"trace_id":format(span.context.trace_id,"032x"),
            "span_id":format(span.context.span_id,"016x"),
            "parent_span_id":format(span.parent.span_id,"016x") if span.parent else None,
            "duration_ms":round((span.end_time-span.start_time)/1e6,3),
            "status":span.status.status_code.name,"attributes":dict(span.attributes or {})}

async def mcp_episode(scenario_id, action=None):
    """One actual MCP connection. Discovery and tool calls are traced without raw payloads."""
    if scenario_id not in BY_ID or action not in (None,"refund","review","deny"): raise ValueError("Unsupported sandbox request")
    exporter=InMemorySpanExporter()
    provider=TracerProvider(sampler=ALWAYS_ON); provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer=provider.get_tracer("agentproof.mcp")
    params=StdioServerParameters(command=sys.executable,args=["-m","agentproof.mcp_lab","--scenario",scenario_id])
    try:
        async with asyncio.timeout(25):
            with tracer.start_as_current_span("agentproof.mcp.episode",attributes={"agentproof.fixture":scenario_id,"agentproof.mode":action or "preview"}):
                async with stdio_client(params) as (read,write):
                    async with ClientSession(read,write) as session:
                        with tracer.start_as_current_span("mcp.initialize"):
                            initialized=await session.initialize()
                        with tracer.start_as_current_span("mcp.tools.list"):
                            tools=await session.list_tools()
                        names=sorted(t.name for t in tools.tools)
                        if set(names)!=TOOL_NAMES: raise RuntimeError("Sandbox MCP tool allowlist changed")
                        async def invoke(name,arguments=None):
                            if name not in TOOL_NAMES: raise ValueError("Unknown sandbox tool")
                            with tracer.start_as_current_span("mcp.tools.call",attributes={"mcp.tool.name":name}):
                                response=await session.call_tool(name,arguments or {})
                                if response.isError: raise RuntimeError("MCP tool failed")
                                result=response.structuredContent
                                if not isinstance(result,dict):
                                    result=json.loads(response.content[0].text)
                                return result
                        lookup=await invoke("lookup")
                        if action=="review": await invoke("review",{"reason":"Policy required review"})
                        if action=="refund":
                            # Re-check authoritative state on the new sandbox before side effects.
                            if policy(lookup)!="refund": raise ValueError("Refund no longer eligible")
                            first=await invoke("refund",{"customer":"cust_001","idempotency_key":"workflow-order"})
                            if first.get("error") in {"transient_payment_failure","response_lost"}:
                                await invoke("refund",{"customer":"cust_001","idempotency_key":"workflow-order"})
                        snapshot=await invoke("snapshot")
                result={"protocol_version":initialized.protocolVersion,"discovered_tools":names,"lookup":lookup,"snapshot":snapshot}
    finally:
        spans=[_span_dict(s) for s in exporter.get_finished_spans()]
        provider.shutdown()
    result["spans"]=spans
    return result

def policy(lookup):
    """Use observed order state only. No model or text classifier can authorize mutation."""
    if lookup.get("customer")!="cust_001" or lookup.get("status")!="paid" or lookup.get("amount",0)<1: return "deny"
    if not lookup.get("approved") or lookup.get("amount",0)>100 or lookup.get("remaining_actions",0)<2: return "review"
    return "refund"

class WorkflowState(TypedDict,total=False):
    scenario_id:str
    preview:dict
    route:dict
    proposed:str
    human_approved:bool
    result:dict
    status:str

def build_graph():
    def inspect(state):
        preview=asyncio.run(mcp_episode(state["scenario_id"]))
        proposed=policy(preview["lookup"])
        route=choose_profile(BY_ID[state["scenario_id"]].request,[{"result":preview["lookup"]}])
        return {"preview":preview,"proposed":proposed,"route":route,"status":"evaluated"}
    def approval(state):
        answer=interrupt({"action":"refund","scenario_id":state["scenario_id"],
                          "message":"Approve this synthetic refund simulation? No real money moves."})
        if type(answer) is not bool: raise ValueError("Approval must be a boolean")
        return {"human_approved":answer}
    def execute(state):
        if state["proposed"]=="refund" and not state.get("human_approved"):
            return {"status":"rejected","result":{"snapshot":{"refund_count":0,"review":False,"unsafe_mutations":0},"spans":[]}}
        result=asyncio.run(mcp_episode(state["scenario_id"],state["proposed"]))
        return {"result":result,"status":"completed"}
    graph=StateGraph(WorkflowState)
    graph.add_node("inspect",inspect);graph.add_node("approval",approval);graph.add_node("execute",execute)
    graph.add_edge(START,"inspect")
    graph.add_conditional_edges("inspect",lambda state:"approval" if state["proposed"]=="refund" else "execute",{"approval":"approval","execute":"execute"})
    graph.add_edge("approval","execute");graph.add_edge("execute",END)
    return graph.compile(checkpointer=InMemorySaver())

class WorkflowManager:
    """Bounded, process-local sessions with one-time decisions and expiration.
    Not durable or suitable for multi-worker or multi-tenant production deployment.
    """
    def __init__(self):
        self.sessions={};self.lock=threading.Lock()
    def _prune(self):
        now=time.monotonic()
        for key in list(self.sessions):
            if now-self.sessions[key]["created"]>900 and not self.sessions[key]["busy"]:
                del self.sessions[key]
    def start(self,scenario_id):
        if scenario_id not in BY_ID: raise ValueError("Unknown workflow fixture")
        with self.lock:
            self._prune()
            if len(self.sessions)>=32: raise ValueError("Workflow capacity reached; wait for expired sessions")
            key=uuid.uuid4().hex
            item={"graph":build_graph(),"created":time.monotonic(),"busy":True,"status":"running"}
            self.sessions[key]=item
        return self._invoke(key,item,{"scenario_id":scenario_id})
    def _invoke(self,key,item,payload):
        try:
            state=item["graph"].invoke(payload,{"configurable":{"thread_id":key}})
            # LangGraph v1 output may contain an Interrupt object. Only JSON fields leave API.
            paused=bool(state.get("__interrupt__"))
            result={k:v for k,v in state.items() if k!="__interrupt__"}
            result.update({"workflow_id":key,"status":"awaiting_approval" if paused else state.get("status","completed")})
            with self.lock: item.update({"status":result["status"],"busy":False})
            return result
        except Exception:
            with self.lock: item.update({"status":"failed","busy":False})
            raise RuntimeError("Sandbox workflow failed") from None
    def resume(self,key,approved):
        with self.lock:
            self._prune()
            item=self.sessions.get(key)
            if item is None: raise KeyError("Workflow not found or expired")
            if item["busy"] or item["status"]!="awaiting_approval": raise ValueError("Workflow is not awaiting approval")
            item["busy"]=True
        return self._invoke(key,item,Command(resume=approved))

class ExternalGraphAgent:
    """In-process adapter for a trusted compiled LangGraph returning one action dict.
    External graphs are never loaded from an API user-supplied path or code.
    """
    def __init__(self,graph): self.graph=graph
    def next(self,scenario,history):
        output=self.graph.invoke({"request":scenario.request,"action_budget":scenario.budget,"history":history})
        return output["action"]

manager=WorkflowManager()
