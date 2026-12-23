# Protected Render demo (optional)

Use a single **Free** Docker web service; review the account's billing and free
usage limits first. Do not add paid resources or disks. Free instances have
limited memory, may sleep, and use ephemeral storage. This is a portfolio
deployment, not production multi-tenant infrastructure.

1. In the Render dashboard create a Blueprint from this GitHub repository and
   inspect `render.yaml`. Make sure the instance is Free and the service binds
   to port 8000, with `/health` as its health check.
2. Enter the Groq credential only in Render's protected environment configuration;
   never commit it, paste it into workflow logs, or expose it in frontend code.
   Rotate previously shared keys when possible.
3. Keep `AGENTPROOF_ENABLE_LIVE=0` for initial deployment. After the service is healthy,
   open its HTTPS URL: Basic auth username is `agentproof`, password is the
   auto-generated `AGENTPROOF_ACCESS_TOKEN` visible to the service owner.
4. Test reference comparison and MCP approval lab. Only then set
   `AGENTPROOF_ENABLE_LIVE=1` and redeploy. Choose **Live smoke · 1**, baseline
   **Reference / baseline**, candidate **Groq · GPT-OSS 20B**, one trial.
   Look for a real HTTP 200, positive token and model-call counts, and inspect
   the trace and gate verdict. HTTP 401/403/429 and zero tokens are not a pass.
5. Disable live mode when not actively demonstrating it. Cloud mode reserves
   up to ten calls per case-trial; one live request at a time, at most two
   case-trials per request and a 100-call worst-case reservation per process.
   Limits reset on restarts; they are not a persistent monetary or account quota.
   Keep the service password private and use provider-side account limits too.

The public GitHub Pages evidence viewer remains accessible without credentials.
The Docker deployment requires verification in the actual hosting account;
this configuration is not proof of a successful cloud deployment.
See [Render Free services](https://render.com/docs/free) and
[Blueprint spec](https://render.com/docs/blueprint-spec).
