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
 $("provider-note").textContent=state.candidate.profile.startsWith("groq-")?c.model_calls+" native model requests · provider errors and skipped trials count as failures; timing includes all attempts.":state.candidate.profile==="model"?"Configured JSON model · tokens recorded when reported by provider.":"Reference runs use no model; results are not LLM accuracy.";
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
