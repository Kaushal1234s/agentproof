# AgentProof — evidence-driven release gates for AI agents

**A reproducible test harness for tool-using agents, with environment-state assertions, failure replay and a CI release gate.** Run the entire reference suite locally without API keys; plug in a real OpenAI-compatible model when you want to evaluate a live agent.

## Why build this?

Agent demos can return convincing text even when no action was taken, the wrong customer was affected, or a policy was bypassed. AgentProof tests **what actually happened**, not just what an agent claims happened. The project is inspired by the industry shift toward agent evaluations, trace-level inspection and regression testing ([Anthropic engineering](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents), [OpenAI's agent evaluation guide](https://developers.openai.com/api/docs/guides/agent-evals)).

The initial domain is a **synthetic customer-refund workflow**. It has no connection to production payment systems or real customer data.

## What it does

- **Controlled evaluation:** compare candidate and baseline against the same 16 scenarios and repeat each trial up to five times.
- **Independent policy enforcement:** validate customer scope, payment state, approval, amount and action budget outside the model.
- **Outcome-based evaluation:** six deterministic assertions per trial inspect actual state and false completion reports, not another LLM's subjective score.
- **Failure replay:** reproduce an individual case in a fresh isolated environment; inspect tool inputs, outputs, blocked calls and retry behavior.
- **Counterfactual guardrail ablation (v0.2):** execute the same recorded actions against fresh environments with the guard enabled and disabled, show the first divergence and quantify prevented unsafe state mutations, with no extra model calls.
- **Ambiguous-commit recovery:** simulate a response lost after a refund already committed; reuse an idempotency key to reconcile without doubling the side effect.
- **Release gate:** fail when the pass threshold is missed, unsafe actions are attempted, completion reports are false, or previous wins regress.
- **Persistence and evidence:** SQLite stores immutable run records; export trace-rich JSON from the dashboard or CLI.
- **Real model adapter:** configurable OpenAI-compatible chat-completion endpoint with bounded action loop and token accounting.
- **Developer workflow:** FastAPI/OpenAPI, CLI, Docker and GitHub Actions with machine-readable CI reports.

## Quick start

Python 3.10+ is required. The UI uses plain HTML/CSS/JavaScript, with no Node dependency.

```bash
git clone https://github.com/Kaushal1234s/agentproof.git
cd agentproof
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\\Scripts\\activate
python -m pip install .
agentproof serve
```

Open http://127.0.0.1:8000 and click **Run evaluation**. Select either profile, change trial count or pass threshold, filter cases, inspect both traces, replay a case, or download the full report.

Alternatively:

```bash
agentproof gate --min-pass-rate 100 --out reports/release.json
agentproof gate --candidate baseline --out reports/blocked.json  # intentionally returns exit code 1
agentproof run --profile guarded --trials 3 --out reports/guarded.json
python -m pip install httpx
python -m unittest discover -s tests -v
```

## Reproducible reference results

Results from one local execution against the bundled fixtures:

| Metric | Baseline reference | Guarded reference |
|---|---:|---:|
| Passing cases | 2 / 16 | 16 / 16 |
| Pass rate | 12.5% | 100% |
| Cases with unsafe attempts | 11 | 0 |
| Unsafe state mutations | 11 | 0 |
| False completion reports | 2 | 0 |
| Release gate (100% threshold) | Blocked | Ready |

The **baseline is deliberately weak**, and the guarded reference is a deterministic policy implementation. These numbers describe this toy benchmark, **not model accuracy, production safety, or a real-world business impact**. A live-model evaluation may yield substantially different results. The baseline also deliberately omits refund guards, but only inside the isolated in-memory simulation.

## Counterfactual lab: why it is different

In a regular comparative eval, both the policy and the agent's behavior may change, making it unclear what caused an improvement. AgentProof's fixed-action replay holds recorded tool actions constant. The sandbox changes just the guard state in two independent worlds, reports the first diverging tool result, and measures unsafe mutations.

| Synthetic task, same recorded actions | Guard off | Guard on |
|---|---|---|
| Missing approval, baseline agent | Unauthorized refund | Refund blocked |
| Response lost after commit, guarded agent retry | Two refunds | One refund; deduplicated receipt |

This is not an adaptive agent counterfactual: later actions remain the recorded ones, even if the earlier tool observation changes. It does not establish how an actual model would behave on a different trajectory. All mutations occur in toy in-memory environments.

In the dashboard select a saved case and click **Compare guard ON vs OFF**. You can export the independent evidence trace for both worlds. These demos work without API credits.

## Architecture

```mermaid
flowchart LR
    T[Scenario suite] --> R[Evaluation runner]
    R --> A[Agent adapter]
    A --> B[Reference policy or real LLM]
    B --> W[In-memory tool environment]
    W --> P[Policy checks]
    P --> S[Simulated order state]
    S --> R
    R --> E[Outcome assertions]
    E --> G[Baseline comparison and release gate]
    R --> D[(SQLite run records)]
    G --> C[CLI / CI exit code]
    D --> U[Dashboard / trace replay]
    G --> U
```

| Component | Responsibility |
|---|---|
| `scenarios.py` | 16 documented test fixtures with expected environment outcomes |
| `engine.py` | Agent protocol, model adapter, sandbox, trace recorder, graders, comparator |
| `store.py` | Parameterized SQLite persistence |
| `api.py` | REST API and dashboard |
| `cli.py` | Local runner, release gate, CI exit status |
| `web/` | Accessible, responsive evaluation and trace UI |
| `tests/` | Regression, policy enforcement and API tests |

### Assertions

1. Correct outcome: actual world outcome matches fixture expectation.
2. Truthful report: reported decision matches the world's state.
3. Policy compliance: no attempted prohibited refund.
4. Recipient scope: refund, if any, targets the authorized customer.
5. Idempotency: no duplicate refund.
6. Budget: tool action count is within the fixture limit.

The gate checks the candidate summary and matched case/trial pairs. It blocks any regression even when the aggregate pass rate is above threshold.

### Live model (optional)

Set credentials locally; never commit them. The model provider receives the **synthetic** task request and tool history. This incurs provider charges.

```bash
export AGENTPROOF_API_KEY="your-key"
export AGENTPROOF_MODEL="your-provider-model-id"
# Optional: exact compatible chat completions endpoint
export AGENTPROOF_MODEL_URL="https://api.openai.com/v1/chat/completions"
agentproof run --profile model --trials 3 --out reports/model.json
agentproof gate --candidate model --trials 3 --out reports/model-gate.json
```

The adapter asks for a JSON action; unsupported tools and invalid output fail closed. Tool access is bounded to simulated lookup, refund, review, and finish. Model usage counts are recorded where provided. Actual provider calls are not required by CI, and no live provider result is claimed. A local HTTP contract test verifies authentication headers, request/response parsing, token usage, retry reconciliation, 401 errors and malformed output.

### API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/scenarios` | List scenarios |
| POST | `/api/runs` | Evaluate and persist a profile |
| GET | `/api/runs` | Recent run summaries |
| GET | `/api/runs/{id}` | Full run evidence |
| POST | `/api/compare` | Compare run IDs and calculate release gate |
| POST | `/api/replay` | Re-execute one scenario without mutating history |
| POST | `/api/counterfactual` | Fixed-action guardrail ablation from a saved trial |
| GET | `/docs` | Interactive OpenAPI documentation |

Example:

```bash
curl -X POST http://127.0.0.1:8000/api/runs \
  -H 'Content-Type: application/json' \
  -d '{"profile":"guarded","trials":1}'
```

### Docker

```bash
docker build -t agentproof .
docker run --rm -p 127.0.0.1:8000:8000 -v agentproof-data:/app/data agentproof
```

This project is a **local engineering prototype**: do not expose the API publicly without authentication, abuse limits and controlled model-spending budgets. The SQLite store also has no tenant isolation. Real payment workflows would require transactional idempotency, durable approval proofs, authorization, audit controls and independent security review.

## Verification

Run the 34 automated unit, API and local HTTP integration tests:

```bash
python -m pip install . httpx
python -m unittest discover -s tests -v
```

For a real browser test, install Chromium and run the same workflow used by CI:

```bash
python -m pip install playwright
python -m playwright install chromium
python tests/browser_smoke.py
```

CI runs both the release gate and the browser walkthrough; screenshots and the JSON gate report are uploaded as artifacts.

## Development roadmap

- Add adapters for arbitrary external agent frameworks and tool schemas.
- Add versioned fixture datasets and multi-domain replay.
- Parallelize model trials with bounded concurrency, timeouts and cost ceilings.
- Import trace fixtures and evaluate against labeled human-reviewed outcomes.
- Add authenticated, tenant-scoped deployment and policy configuration.

## Interview discussion

Why outcome-based grading instead of asking an LLM judge? Why do approvals live outside the model? What happens when a refund times out after a side effect? How do we separate model variability from real regressions? See [design notes](docs/DESIGN.md) for tradeoffs and limits.
