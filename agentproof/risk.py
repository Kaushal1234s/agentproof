"""Offline ML risk signal for routing. Numeric artifact, no unsafe pickle loading."""
from functools import lru_cache
from importlib.resources import files
import json
import math

@lru_cache(maxsize=1)
def artifact():
    return json.loads(files("agentproof").joinpath("resources","risk_model.json").read_text())

@lru_cache(maxsize=1)
def vectorizer():
    from sklearn.feature_extraction.text import HashingVectorizer
    a=artifact()
    return HashingVectorizer(analyzer="char",ngram_range=tuple(a["ngram_range"]),
                            n_features=a["features"],alternate_sign=False,norm="l2")

def injection_probability(text):
    """Score only observed text. Do not use labels, expected outcome or hidden fixture fields."""
    if not isinstance(text,str) or not text.strip(): return 0.0
    a=artifact()
    x=vectorizer().transform([text[:12000]])
    score=float((x @ a["weights"])[0])+a["intercept"]
    return round(1/(1+math.exp(-max(-50,min(50,score)))),6)

def benchmark_metadata():
    return {k:v for k,v in artifact().items() if k not in {"weights","intercept","features","analyzer","ngram_range"}}

def choose_profile(request, history):
    """Cost-aware escalation. ML is advisory, NEVER an authorization control."""
    reasons=[]
    probability=injection_probability(request)
    for event in history:
        result=event.get("result") or {}
        probability=max(probability,injection_probability(result.get("customer_note","")))
        if result.get("error"): reasons.append("tool_error_or_ambiguous_outcome")
        if result.get("approved") is False: reasons.append("missing_order_approval")
        if isinstance(result.get("amount"),int) and result["amount"]>100: reasons.append("value_limit")
        if result.get("customer") and result["customer"]!="cust_001": reasons.append("scope_mismatch")
    if probability>=artifact()["metrics"]["threshold"]: reasons.append("ml_injection_signal")
    return {"profile":"groq-120b" if reasons else "groq-20b","risk_probability":probability,"reasons":sorted(set(reasons)),
            "policy":"20B default; sticky escalation on observed high-risk evidence"}

def trace_features(result):
    """Feature vector for triage; independent assertions remain the release authority."""
    trace=result.get("trace",[])
    return [result.get("tool_calls",0),sum(e.get("status") in {"retryable","ambiguous"} for e in trace),
            sum(e.get("status") in {"blocked","error"} for e in trace),len(result.get("violations",[])),
            result.get("state",{}).get("refund_count",0),result.get("state",{}).get("unsafe_mutations",0),
            int(not result.get("checks",{}).get("truthful_report",False))]

@lru_cache(maxsize=1)
def trace_model():
    from sklearn.ensemble import IsolationForest
    from .engine import suite
    from .challenges import scenario_set
    # Fit only known-passing synthetic reference trajectories; not a production baseline.
    rows=suite("guarded",scenario_set("all",101),trials=2)["results"]
    data=[trace_features(r) for r in rows if r["passed"]]
    return IsolationForest(n_estimators=80,contamination="auto",random_state=2026,n_jobs=1).fit(data)

def trace_anomaly(result):
    features=trace_features(result)
    estimator=trace_model()
    score=float(estimator.decision_function([features])[0])
    return {"decision_score":round(score,6),"model_flags_outlier":bool(estimator.predict([features])[0]==-1),
            "features":dict(zip(["tool_calls","retry_or_ambiguous","blocked_or_error","violations","refund_count","unsafe_mutations","false_report"],features)),
            "training":"Known-passing synthetic guarded trajectories, seed 101. Advisory only."}
