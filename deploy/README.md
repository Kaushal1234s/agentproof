# Deployment (AWS ECS Express Mode)

The public GitHub Pages evidence explorer is read-only and needs no API key.
The full API can run locally or in a protected container. AWS deployment is an **opt-in plan**, not a provisioned account.

## Local container

```bash
docker build -t agentproof:0.4 .
docker run --rm -p 127.0.0.1:8000:8000 -v agentproof-data:/app/data agentproof:0.4
```

The server binds localhost through the port mapping. To use a live model locally, inject a revoked/replaced user's **new key** via a private environment variable; do not commit it or put it in a public demo.

## Protected AWS deployment

ECS Express Mode is the documented successor option for new App Runner customers. See [AWS instructions](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/express-service-getting-started.html) and [CLI reference](https://docs.aws.amazon.com/cli/latest/reference/ecs/create-express-gateway-service.html).

Prerequisites: AWS CLI v2 with Express Mode support, AWS account and billing authorization, ECR repository and image, existing task execution/IaC infrastructure roles, execution role permission to retrieve **only** the specific Secrets Manager token, valid VPC/Express service region, and a strong randomly generated access token of at least 24 characters stored in Secrets Manager. Use the managed AWS policies and narrowly scoped secret permissions described in the official guide. Do not commit account credentials.

```bash
export AWS_REGION=your-region
export AWS_IMAGE_URI=your-account.dkr.ecr.your-region.amazonaws.com/agentproof:0.4
export AWS_EXECUTION_ROLE_ARN=arn:aws:iam::your-account:role/ecsTaskExecutionRole
export AWS_INFRASTRUCTURE_ROLE_ARN=arn:aws:iam::your-account:role/ecsInfrastructureRoleForExpressServices
export AWS_ACCESS_SECRET_ARN=arn:aws:secretsmanager:your-region:your-account:secret:your-secret
# After logging into ECR using AWS's official procedure:
docker build -t "$AWS_IMAGE_URI" .
docker push "$AWS_IMAGE_URI"
python deploy/ecs_plan.py  # dry run, inspect command
python deploy/ecs_plan.py --apply  # BILLABLE; explicit DEPLOY confirmation
```

The app is fail-closed in cloud mode: only `/health` is public; all other routes require HTTP Basic username `agentproof` and the injected token. Use HTTPS. Live API spending is disabled by default. The script does not create an AWS account, IAM roles, credentials, or cloud service without the operator's explicit invocation. After testing, delete the service using AWS's documented cleanup workflow and review associated billing resources.

One ECS task is requested because SQLite and in-memory LangGraph checkpoints are process-local; restarts lose pending workflows and container-local SQLite data. This is **not** production multi-tenant infrastructure. A production version requires durable storage, per-user identity/authorization, distributed checkpointing, rate limits, network policies, secrets rotation and independent security review. No AWS deployment was attempted without credentials or billing authorization.
