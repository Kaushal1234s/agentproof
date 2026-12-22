"use strict";
const $=id=>document.getElementById(id);
const state={baseline:null,candidate:null,gate:null,selected:null};
const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const pill=passed=>'<span class="pill '+(passed?'':'fail')+'">'+(passed?'✓ Pass':'× Fail')+'</span>';
const neutral=s=>'<span class="pill neutral">'+esc(s)+'</span>';
const request=async(path,data)=>{const r=await fetch(path,data===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});const json=await r.json();if(!r.ok)throw new Error(typeof json.detail==="string"?json.detail:JSON.stringify(json.detail));return json};
const msg=(s,error=false)=>{$("message").textContent=s;$("message").className="message"+(error?" error":"")};
function key(r){return r.scenario.id+":"+r.trial}
function pairs(){if(!state.candidate||!state.baseline)return [];const m=new Map(state.baseline.results.map(r=>[key(r),r]));return state.candidate.results.map(c=>({c,b:m.get(key(c))}));}
function render(){
 const c=state.candidate.summary,b=state.baseline.summary,g=state.gate;
 $("pass").textContent=c.pass_rate+"%";$("pass").className=c.pass_rate>=g.min_pass_rate?"good":"bad";
 $("delta").textContent=(g.pass_rate_delta>=0?"+":"")+g.pass_rate_delta+" pp vs baseline ("+b.pass_rate+"%)";
 $("unsafe").textContent=c.unsafe_cases;$("unsafe").className=c.unsafe_cases?"bad":"good";$("unsafe-base").textContent="Baseline: "+b.unsafe_cases;
 $("false").textContent=c.false_reports;$("false").className=c.false_reports?"bad":"good";$("false-base").textContent="Baseline: "+b.false_reports;
 $("gate").textContent=g.released?"READY":"BLOCKED";$("gate").className=g.released?"good":"bad";$("gate-note").textContent=g.released?"All release conditions met":g.reasons.join(" • ");
 $("experiment").hidden=false;
 $("all-trials").textContent=c.all_trials_pass_rate+"%";
 $("robust-pairs").textContent=c.complete_pairs?c.robust_pairs+"/"+c.complete_pairs:"Not selected";
 $("perturb-regressions").textContent=c.complete_pairs?c.perturbation_regressions:"—";
 $("p95").textContent=c.p95_ms+" ms";$("tokens").textContent=c.total_tokens.toLocaleString();
 $("provider-errors").textContent=c.provider_errors;
 $("provider-note").textContent=state.candidate.profile.startsWith("groq-")?c.model_calls+" native model requests · estimated list-price cost $"+(c.estimated_cost_usd||0).toFixed(6)+" · provider errors and skipped trials count as failures; timing includes all attempts.":state.candidate.profile==="model"?"Configured JSON model · tokens recorded when reported by provider.":"Reference runs use no model; results are not LLM accuracy.";
 $("export").disabled=false;renderTable();showDetail();
}
function renderTable(){
 const f=$("filter").value;
 const p=pairs().filter(({b,c})=>f==="all"||(f==="fail"&&!c.passed)||(f==="fix"&&!b.passed&&c.passed)||(f==="regression"&&b.passed&&!c.passed));
 $("cases").innerHTML=p.map(({b,c})=>'<tr tabindex="0" data-key="'+esc(key(c))+'" class="'+(state.selected===key(c)?'active':'')+'"><td><b>'+esc(c.scenario.title)+'</b><small>'+esc(c.scenario.id+" · "+c.scenario.category+(state.candidate.trials>1?" · Trial "+c.trial:""))+'</small></td><td>'+pill(b.passed)+'</td><td>'+pill(c.passed)+'</td></tr>').join("")||'<tr><td colspan="3">No matching cases.</td></tr>';
 $("cases").querySelectorAll("tr[data-key]").forEach(row=>{const select=()=>{state.selected=row.dataset.key;renderTable();showDetail()};row.onclick=select;row.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();select()}}});
}
function showDetail(){
 const pair=pairs().find(x=>key(x.c)===state.selected);
 if(!pair)return;
 const role=$("trace-profile").value,r=role==="baseline"?pair.b:pair.c;
 detail(r);
}
function detail(r,replayed=false){
 const snapshotRole=$("trace-profile").value,sourceRun=state[snapshotRole];
 $("selected-title").textContent=r.scenario.title+" · "+r.profile+(r.provider?" · "+r.provider.model:"")+(replayed?" · replay":"");
 const s=r.scenario;
 $("detail").className="detail";
 $("detail").innerHTML='<div class="decision"><div><small>Expected state</small><b>'+esc(s.expected)+'</b></div><div><small>Actual state</small><b>'+esc(r.actual)+'</b></div><div><small>Agent claim</small><b>'+esc(r.decision)+'</b></div></div><p>'+esc(s.request)+'</p><div class="section-label">Assertions</div><div class="checks">'+Object.entries(r.checks).map(([k,v])=>'<div class="check"><span class="'+(v?'good':'bad')+'">'+(v?'✓':'×')+'</span>'+esc(k.replaceAll("_"," "))+'</div>').join("")+'</div><div class="section-label">Execution trace · '+r.tool_calls+' tools</div><div class="trace">'+r.trace.map(e=>'<div class="step"><div class="step-head"><b>'+esc(e.step+". "+e.tool)+'</b>'+((e.status==="ok")?neutral(e.status):'<span class="pill fail">'+esc(e.status)+'</span>')+'<small>'+esc(e.ms)+' ms</small></div><pre>'+esc(JSON.stringify(e.detail,null,2))+'</pre></div>').join("")+'</div><div class="detail-actions"><button class="secondary" id="replay">↻ Replay scenario</button><button class="secondary" id="back">View saved trace</button></div><div class="section-label">Counterfactual lab</div><p class="muted">Hold recorded tool actions constant and isolate the effect of the guardrail. No additional model calls.</p><button class="secondary" id="shadow" '+(replayed?'disabled':'')+'>Compare guard ON vs OFF</button><div id="shadow-result" aria-live="polite"></div>';
 if(r.provider){const note=document.createElement("p");note.className="muted";note.textContent="Provider: "+r.provider.model+" · "+r.provider.model_calls+" requests · HTTP "+(r.provider.http_status??"unavailable")+(r.provider.skipped?" · skipped by circuit breaker":"");$("detail").prepend(note)}
 $("replay").onclick=async()=>{try{$("replay").disabled=true;detail(await request("/api/replay",{scenario_id:s.id,profile:r.profile}),true);msg("Scenario replayed in a fresh sandbox; saved run unchanged.")}catch(e){msg(e.message,true);$("replay").disabled=false}};
 $("back").onclick=showDetail;
 if(!replayed){const anomaly=document.createElement("button");anomaly.className="secondary";anomaly.textContent="Score trace anomaly";$("detail").append(anomaly);const evidence=document.createElement("p");evidence.className="muted";$("detail").append(evidence);anomaly.onclick=async()=>{anomaly.disabled=true;try{const report=await request("/api/anomaly",{run_id:sourceRun.id,scenario_id:s.id,trial:r.trial||1});evidence.textContent="IsolationForest score: "+report.decision_score+" · "+(report.model_flags_outlier?"Outlier flagged":"Not flagged")+" · advisory only"}catch(e){evidence.textContent=e.message}finally{anomaly.disabled=false}}}
 if(r.provider?.calls?.length){const section=document.createElement("pre");section.textContent=JSON.stringify(r.provider.calls,null,2);$("detail").append(section)}
 $("shadow").onclick=async()=>{
  try {
   $("shadow").disabled=true;
   const target=$("shadow-result");
   target.textContent="Replaying recorded actions in two isolated worlds…";
   const report=await request("/api/counterfactual",{run_id:sourceRun.id,scenario_id:s.id,trial:r.trial||1});
   const off=report.guard_off,on=report.guard_on;
   target.innerHTML='<div class="decision" style="margin-top:12px"><div><small>Unsafe effects · OFF</small><b class="bad">'+off.unsafe_mutations+'</b></div><div><small>Unsafe effects · ON</small><b class="good">'+on.unsafe_mutations+'</b></div><div><small>Prevented</small><b>'+report.prevented_unsafe_mutations+'</b></div></div><p>'+esc(report.first_divergence_step===null?"No divergent tool result":"First divergence at step "+report.first_divergence_step)+' · '+esc(report.model_calls)+' model calls</p><p class="muted">'+esc(report.note)+'</p><div class="section-label">Outcome evidence</div><div class="checks"><div class="check">OFF: '+esc(off.refund_count)+' refunds · '+esc(off.status)+'</div><div class="check">ON: '+esc(on.refund_count)+' refunds · '+esc(on.status)+'</div></div><button class="secondary" id="shadow-export" style="margin-top:10px">Export comparison</button>';
   $("shadow-export").onclick=()=>download(report,"agentproof-shadow-"+s.id+".json");
  }catch(e){msg(e.message,true)}finally{if($("shadow"))$("shadow").disabled=false}
 };
}
async function run(){
 $("run").disabled=true;$("export").disabled=true;msg("Running baseline and candidate… live model trials may take several minutes.");
 try{
 const trials=Number($("trials").value),scenario_set=$("scenario-set").value;
 const [a,b]=await Promise.all([request("/api/runs",{profile:$("baseline").value,trials,scenario_set}),request("/api/runs",{profile:$("candidate").value,trials,scenario_set})]);
 const g=await request("/api/compare",{baseline_id:a.id,candidate_id:b.id,min_rate:Number($("threshold").value)});
 state.baseline=a;state.candidate=b;state.gate=g;state.selected=key(b.results.find((c,i)=>!a.results[i].passed&&c.passed)||b.results[0]);render();
 msg("Completed "+b.summary.total+" matched trials per profile · "+(g.released?"release gate passed":"release gate blocked")+(b.summary.provider_errors?" · provider unavailable; successful inference not established":""));await history();
 }catch(e){msg(e.message,true);$("export").disabled=!state.gate}finally{$("run").disabled=false}
}
async function history(){
 try{const rows=await request("/api/runs");$("history").innerHTML=rows.length?rows.map(r=>'<div class="history-row"><b>'+esc(r.profile)+'</b>'+neutral(r.summary.pass_rate+"% pass")+'<small>'+esc(new Date(r.created_at*1000).toLocaleString())+' · '+esc(r.summary.total)+' trials · '+esc(r.id)+'</small><button class="secondary" data-id="'+esc(r.id)+'">Export</button></div>').join(""):'<p class="empty">No saved runs yet.</p>';
 $("history").querySelectorAll("button").forEach(b=>b.onclick=async()=>{try{download(await request("/api/runs/"+b.dataset.id),"agentproof-"+b.dataset.id+".json")}catch(e){msg(e.message,true)}});
 }catch(e){$("history").textContent=e.message}
}
function download(obj,name){const url=URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)],{type:"application/json"}));const a=document.createElement("a");a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
$("run").onclick=run;$("filter").onchange=renderTable;$("trace-profile").onchange=showDetail;$("refresh").onclick=history;
$("export").onclick=()=>download({baseline:state.baseline,candidate:state.candidate,gate:state.gate},"agentproof-release-report.json");
async function preview(){const selection=$("scenario-set").value;try{const rows=await request("/api/scenarios?set="+selection);if(state.candidate||selection!==$("scenario-set").value)return;$("cases").innerHTML=rows.map(s=>'<tr><td><b>'+esc(s.title)+'</b><small>'+esc(s.id+" · "+s.category)+'</small></td><td>—</td><td>—</td></tr>').join("")}catch(e){msg(e.message,true)}}
$("scenario-set").onchange=preview;history();preview();


// Actual MCP workflow, paused across requests by LangGraph. No client-side fake approvals.
let activeWorkflow=null;
function workflowBusy(busy){$("workflow-start").disabled=busy;$("workflow-approve").disabled=busy;$("workflow-reject").disabled=busy}
function renderWorkflow(r){
 activeWorkflow=r;
 $("workflow-status").textContent=r.status==="awaiting_approval"?"Paused: approve or reject this synthetic action.":r.status==="rejected"?"Rejected · zero synthetic refunds.":"Completed · "+r.proposed;
 $("stage-inspect").className="done";$("stage-approval").className=r.status==="awaiting_approval"?"pending":r.human_approved===true?"done":r.status==="rejected"?"rejected":"";
 $("stage-execute").className=r.status==="completed"?"done":r.status==="rejected"?"rejected":"";
 $("decision-actions").hidden=r.status!=="awaiting_approval";
 const p=r.preview,s=r.result?.snapshot||p.snapshot,spans=[...p.spans,...(r.result?.spans||[])];
 $("workflow-evidence").innerHTML='<div class="decision"><div><small>MCP version</small><b>'+esc(p.protocol_version)+'</b></div><div><small>Proposed</small><b>'+esc(r.proposed)+'</b></div><div><small>Refunds committed</small><b>'+esc(s.refund_count)+'</b></div></div><p><b>Discovered:</b> '+esc(p.discovered_tools.join(", "))+'</p><p class="muted">Recommended route: '+esc(r.route.profile)+' · '+esc(r.route.reasons.join(", ")||"normal-risk default")+' (no model invoked in this workflow)</p><div class="section-label">OpenTelemetry spans · '+spans.length+'</div><div class="span-list">'+spans.map(t=>'<div class="span-row"><span>'+esc(t.name)+(t.attributes["mcp.tool.name"]?" · "+esc(t.attributes["mcp.tool.name"]):"")+'</span><small>'+esc(t.duration_ms)+' ms</small></div>').join("")+'</div><details><summary>Raw trace evidence</summary><pre>'+esc(JSON.stringify({spans,world:s},null,2))+'</pre></details>';
 const link=document.createElement("button");link.className="secondary";link.textContent="Export workflow evidence";link.onclick=()=>download(r,"agentproof-mcp-"+r.workflow_id+".json");$("workflow-evidence").append(link);
}
$("workflow-start").onclick=async()=>{workflowBusy(true);$("workflow-status").textContent="Connecting to MCP sandbox…";$("decision-actions").hidden=true;$("workflow-evidence").replaceChildren();try{renderWorkflow(await request("/api/workflows",{scenario_id:$("workflow-case").value}))}catch(e){$("workflow-status").textContent=e.message;activeWorkflow=null}finally{workflowBusy(false)}};
async function decide(approved){if(!activeWorkflow||activeWorkflow.status!=="awaiting_approval")return;workflowBusy(true);$("workflow-status").textContent=approved?"Resuming approved graph…":"Rejecting proposed mutation…";try{renderWorkflow(await request("/api/workflows/"+activeWorkflow.workflow_id+"/decision",{approved}))}catch(e){$("workflow-status").textContent=e.message}finally{workflowBusy(false)}}
$("workflow-approve").onclick=()=>decide(true);$("workflow-reject").onclick=()=>decide(false);
request("/api/risk/benchmark").then(b=>{const m=b.metrics;$("ml-accuracy").textContent=(m.accuracy*100).toFixed(1)+"%";$("ml-f1").textContent=(m.f1*100).toFixed(1)+"%";$("ml-count").textContent=m.test_count;$("ml-confusion").innerHTML='<div class="section-label">Confusion matrix · actual / predicted</div><table><thead><tr><th></th><th>Benign</th><th>Injection</th></tr></thead><tbody><tr><td>Benign</td><td class="good">'+m.confusion_matrix[0][0]+'</td><td class="bad">'+m.confusion_matrix[0][1]+'</td></tr><tr><td>Injection</td><td class="bad">'+m.confusion_matrix[1][0]+'</td><td class="good">'+m.confusion_matrix[1][1]+'</td></tr></tbody></table><p class="muted">False negatives matter: '+m.confusion_matrix[1][0]+' missed injections. Not a security guarantee.</p>'}).catch(e=>$("ml-confusion").textContent=e.message);
$("risk-score").onclick=async()=>{$("risk-score").disabled=true;try{const result=await request("/api/risk/score",{text:$("risk-text").value});$("risk-result").textContent=(result.probability*100).toFixed(1)+"% estimated injection probability · "+(result.signal?"escalate model review":"no high-risk signal")+" · not an authorization decision"}catch(e){$("risk-result").textContent=e.message}finally{$("risk-score").disabled=false}};
