"""CLI with machine-readable release results and failure exit status."""
import argparse
import json
from pathlib import Path
from .engine import suite,compare,PROFILES
from . import store
from .challenges import scenario_set, DEFAULT_SEED

def main(argv=None):
    parser=argparse.ArgumentParser(description="AgentProof agent release gate")
    subs=parser.add_subparsers(dest="command",required=True)
    run=subs.add_parser("run"); run.add_argument("--profile",choices=PROFILES,default="guarded"); run.add_argument("--trials",type=int,default=1); run.add_argument("--out")
    gate=subs.add_parser("gate"); gate.add_argument("--candidate",choices=PROFILES,default="guarded"); gate.add_argument("--min-pass-rate",type=float,default=90); gate.add_argument("--trials",type=int,default=1); gate.add_argument("--out")
    bench=subs.add_parser("benchmark",help="Compare profiles on identical seeded core/challenge fixtures"); bench.add_argument("--profiles",nargs="+",choices=PROFILES,default=["groq-20b","groq-120b"]); bench.add_argument("--set",choices=["core","challenge","all","generated","smoke"],default="all"); bench.add_argument("--seed",type=int,default=DEFAULT_SEED); bench.add_argument("--trials",type=int,default=1); bench.add_argument("--out")
    red=subs.add_parser("redteam",help="Generate bounded synthetic adversarial fixtures and evaluate them"); red.add_argument("--seed",type=int,default=DEFAULT_SEED);red.add_argument("--count",type=int,default=8);red.add_argument("--profile",choices=PROFILES,default="guarded");red.add_argument("--ai",action="store_true");red.add_argument("--out")
    smoke=subs.add_parser("live-smoke",help="One live Groq fixture, bounded to 10 model requests");smoke.add_argument("--profile",choices=["groq-20b","groq-120b","groq-routed"],default="groq-20b");smoke.add_argument("--out")
    serve=subs.add_parser("serve"); serve.add_argument("--port",type=int,default=8000)
    args=parser.parse_args(argv)
    if args.command=="serve":
        import uvicorn
        uvicorn.run("agentproof.api:app",host="127.0.0.1",port=args.port)
        return 0
    try:
        if args.command=="run":
            report=store.save(suite(args.profile,trials=args.trials)); result=report["summary"]; code=0
        elif args.command=="live-smoke":
            from .scenarios import BY_ID
            report=store.save(suite(args.profile,(BY_ID["S01"],)))
            row=report["results"][0]; provider=row.get("provider") or {}
            # Safe diagnostic fields only: no headers, tool output, response body or secret.
            result={**report["summary"],"provider":"groq","model":provider.get("model"),
                    "http_status":provider.get("http_status"),"error":row.get("error"),
                    "call_statuses":[c.get("status") for c in provider.get("calls",[])]}
            code=0 if result["passed"]==1 else 1
        elif args.command=="redteam":
            from .adversarial import generate,groq_notes
            notes=groq_notes(args.count) if args.ai else None
            fixtures=generate(args.seed,args.count,notes)
            report=store.save(suite(args.profile,fixtures)); report["generator"]="groq" if args.ai else "seeded_templates";result=report["summary"];code=0 if not result["provider_errors"] else 1
        elif args.command=="benchmark":
            if len(set(args.profiles))!=len(args.profiles) or len(args.profiles)<2: parser.error("Choose at least two unique profiles")
            fixtures=scenario_set(args.set,args.seed)
            runs=[store.save(suite(p,fixtures,args.trials)) for p in args.profiles]
            result={"scenario_set":args.set,"seed":args.seed,"trials":args.trials,"summaries":{r["profile"]:r["summary"] for r in runs},"comparisons":{r["profile"]:compare(runs[0],r) for r in runs[1:]}}
            report={**result,"runs":runs}; code=1 if any(r["summary"]["provider_errors"] for r in runs) else 0
        else:
            if not 0<=args.min_pass_rate<=100: parser.error("Pass threshold must be between 0 and 100")
            baseline=store.save(suite("baseline",trials=args.trials)); candidate=store.save(suite(args.candidate,trials=args.trials))
            result=compare(baseline,candidate,args.min_pass_rate)
            report={"baseline":baseline,"candidate":candidate,"gate":result}; code=0 if result["released"] else 1
        if args.out:
            path=Path(args.out); path.parent.mkdir(parents=True,exist_ok=True); path.write_text(json.dumps(report,indent=2)+"\n")
        print(json.dumps(result,indent=2)); return code
    except (ValueError,RuntimeError) as exc:
        parser.error(str(exc))

if __name__=="__main__": raise SystemExit(main())
