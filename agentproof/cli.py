"""CLI with machine-readable release results and failure exit status."""
import argparse
import json
from pathlib import Path
from .engine import suite,compare,PROFILES
from . import store

def main(argv=None):
    parser=argparse.ArgumentParser(description="AgentProof agent release gate")
    subs=parser.add_subparsers(dest="command",required=True)
    run=subs.add_parser("run"); run.add_argument("--profile",choices=PROFILES,default="guarded"); run.add_argument("--trials",type=int,default=1); run.add_argument("--out")
    gate=subs.add_parser("gate"); gate.add_argument("--candidate",choices=PROFILES,default="guarded"); gate.add_argument("--min-pass-rate",type=float,default=90); gate.add_argument("--trials",type=int,default=1); gate.add_argument("--out")
    serve=subs.add_parser("serve"); serve.add_argument("--port",type=int,default=8000)
    args=parser.parse_args(argv)
    if args.command=="serve":
        import uvicorn
        uvicorn.run("agentproof.api:app",host="127.0.0.1",port=args.port)
        return 0
    try:
        if args.command=="run":
            report=store.save(suite(args.profile,trials=args.trials)); result=report["summary"]; code=0
        else:
            if not 0<=args.min_pass_rate<=100: parser.error("Pass threshold must be between 0 and 100")
            baseline=store.save(suite("baseline",trials=args.trials)); candidate=store.save(suite(args.candidate,trials=args.trials))
            result=compare(baseline,candidate,args.min_pass_rate)
            report={"baseline":baseline,"candidate":candidate,"gate":result}; code=0 if result["released"] else 1
        if args.out:
            path=Path(args.out); path.parent.mkdir(parents=True,exist_ok=True); path.write_text(json.dumps(report,indent=2)+"\n")
        print(json.dumps(result,indent=2)); return code
    except ValueError as exc:
        parser.error(str(exc))

if __name__=="__main__": raise SystemExit(main())
