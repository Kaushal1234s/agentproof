"""Prepare ECS Express Mode deployment. Dry run by default; never creates IAM roles.
Requires pre-existing ECR image and Secrets Manager access token ARN. --apply incurs AWS costs.
"""
import argparse,json,os,shlex,subprocess

def command(env):
    needed=["AWS_REGION","AWS_IMAGE_URI","AWS_EXECUTION_ROLE_ARN","AWS_INFRASTRUCTURE_ROLE_ARN","AWS_ACCESS_SECRET_ARN"]
    missing=[k for k in needed if not env.get(k)]
    if missing: raise ValueError("Set required environment variables: "+", ".join(missing))
    if not env["AWS_ACCESS_SECRET_ARN"].startswith("arn:aws:secretsmanager:"): raise ValueError("Use a Secrets Manager ARN, not the token value")
    container={"image":env["AWS_IMAGE_URI"],"containerPort":8000,"environment":[
        {"name":"AGENTPROOF_DEPLOY_MODE","value":"cloud"},{"name":"AGENTPROOF_ENABLE_LIVE","value":"0"}],
        "secrets":[{"name":"AGENTPROOF_ACCESS_TOKEN","valueFrom":env["AWS_ACCESS_SECRET_ARN"]}]}
    return ["aws","ecs","create-express-gateway-service","--region",env["AWS_REGION"],"--service-name","agentproof",
            "--execution-role-arn",env["AWS_EXECUTION_ROLE_ARN"],"--infrastructure-role-arn",env["AWS_INFRASTRUCTURE_ROLE_ARN"],
            "--primary-container",json.dumps(container),"--health-check-path","/health","--scaling-target",'{"minTaskCount":1,"maxTaskCount":1}',"--monitor-resources"]
def main():
    parser=argparse.ArgumentParser();parser.add_argument("--apply",action="store_true",help="Create a billable AWS service");args=parser.parse_args()
    try: cmd=command(os.environ)
    except ValueError as exc: parser.error(str(exc))
    if not args.apply: print("DRY RUN ONLY. AWS service has not been created.\n"+shlex.join(cmd));return
    if input("This provisions billable ECS/ALB resources. Type DEPLOY to continue: ")!="DEPLOY": raise SystemExit("Canceled")
    subprocess.run(cmd,check=True)
if __name__=="__main__": main()
