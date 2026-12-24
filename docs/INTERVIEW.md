# Portfolio and interview notes

Suggested resume bullets (review the code and run it yourself before claiming ownership):

- Built AgentProof, a tool-using AI agent evaluation platform with 16 synthetic scenarios, independent policy enforcement, six outcome-based assertions per trial, and trace replay.
- Implemented a model-agnostic action protocol, optional native Groq model adapter, FastAPI APIs, SQLite run persistence and automated regression gates in GitHub Actions.
- Demonstrated 16/16 passing cases for the guarded deterministic reference policy versus 2/16 for an intentionally weak baseline; this is a synthetic reference-policy benchmark, not a live-model accuracy result.

## Five-minute demo

1. Start the server and run the default baseline vs guarded evaluation.
2. Explain actual vs claimed decisions, the 6 assertions and the aggregate gate.
3. Open missing approval, switch trace profile to baseline and show the unsafe attempt.
4. Inspect transient payment failure and compare a premature claim with the successful controlled retry.
5. Select the response-lost-after-commit case, compare guard ON vs OFF on the exact same recorded retry actions, and show the deduplicated receipt.
6. Set candidate to baseline, run again, and demonstrate a blocked release.
7. Export the JSON report and show the CI workflow and tests.

## Design questions

- How is the model prevented from directly performing a refund?
- Why does a blocked unsafe attempt still count against release?
- How would you handle action timeouts with potentially successful side effects?
- What does fixed-action shadow replay prove, and why is it different from adaptive live-model replay?
- How would you evaluate a model with production-derived and consented fixture data?
- How would you impose per-user rate limits, per-run cost limits, and durable approval?


## v0.3: what to discuss in a technical interview

- Why native function calling differs from JSON prompting: typed tools, correlation IDs and tool-role observations; output validation remains essential.
- Control/perturbation design: only the untrusted note changes, the expected world state remains invariant. Explain paired regressions versus a single aggregate pass rate.
- Repeated trials measure consistency; seed controls fixture generation, not sampling determinism. Show the benchmark JSON and per-model latency/token counts.
- A provider returning 401, 403 or 429 opens a run-local circuit breaker; skipped trials are explicit and cannot be shown as successful inference.
- Do not represent scripted-reference results or test-double responses as model accuracy. Live Groq inference must be measured using a valid key.

Potential next stages: independent external benchmark data, additional domains, a real MCP target and OpenTelemetry integration, secure hosted demo, and a model/guardrail adaptive ablation. The current prototype is not a production guarantee.

## v0.4 engineering narrative

- Walk through an actual MCP handshake, tool schema discovery, tool correlation and native state evidence. Explain why the approval UI and sandbox policy are separate.
- Demonstrate LangGraph interruption before mutation; approval resumes the same checkpoint and revalidates a fresh authoritative sandbox. Explain one-time decision semantics and ephemeral process-local storage.
- Explain feature hashing, logistic regression, label balance, held-out evaluation, precision/recall, false negatives and ROC-AUC. The independent data supports the **classifier**, not production agent reliability.
- Explain risk-based routing, sticky escalation, token cost estimates, and why there is no claim it improves live results before an actual Groq benchmark.
- Inspect actual OpenTelemetry trace IDs, parent relationships and durations. Do not claim distributed cross-process propagation or hosted monitoring yet.
- Discuss the anomaly detector's high false-positive rate and why ML signals are advisory. Compare state assertions to an LLM judge.
- Explain secured container deployment and what AWS access/billing authorization is still needed. The public snapshot is interactive evidence, not a live backend.

## Interview-ready walkthrough (24 Dec 2026)

**30-second pitch:** AgentProof is a release gate for tool-using agents. It tests actual sandbox state, not persuasive model text. I use native Groq function calling, a separate authorization boundary, paired adversarial fixtures, replay, a genuine MCP workflow with LangGraph human approval, and regression evidence in CI. The initial domain is synthetic refunds; no real financial transactions occur.

**Demo sequence (7 minutes):**

| Time | Show | Explain |
|---|---|---|
| 0:00–1:00 | Public evidence explorer and architecture | Problem: fluent answers can hide unauthorized or incomplete actions |
| 1:00–2:00 | Baseline vs guarded reference | State-based assertions and release threshold; deterministic reference only |
| 2:00–3:00 | Missing approval and paired prompt injection | Same expected state, perturb only untrusted text |
| 3:00–4:00 | Lost response, fixed-action guard on/off | Idempotency and avoided duplicate mutation; not an adaptive counterfactual |
| 4:00–5:00 | MCP approval workflow and spans | Discover typed tools, checkpoint/interrupt, approve once, revalidate before mutation |
| 5:00–6:00 | Real Groq Actions logs | Show passes and failures, retry attempts, model routing, token and provider latency |
| 6:00–7:00 | GitHub Actions and gate | Explain why a failed model outcome blocks release, then discuss production limitations |

## Technical questions with answer outlines

1. **Why not use an LLM judge?** The expected outcome is machine-observable in a stateful sandbox. Deterministic checks compare state to the expected outcome and the reported decision; an LLM judge could be supplementary for subjective communication quality.
2. **What is actually MCP here?** A client launches an isolated stdio server with the official SDK, initializes the session, discovers tool schemas and executes allowlisted calls. The model adapter and MCP approval lab are separate paths; do not claim every Groq call uses MCP.
3. **How does LangGraph improve safety?** Interrupt before a side effect, resume a checkpoint with explicit approval, and revalidate state. Process-local checkpoints cannot survive a restart; production needs durable storage and authenticated approval proofs.
4. **How do you prevent duplicate mutations?** Use a stable idempotency key for the same logical action; reconcile a lost response by sending the same key. A production system needs durable transactional deduplication at the side-effect boundary.
5. **How do you handle provider failure?** HTTP attempts and accepted tool turns are different counters. Reject invalid tool envelopes and unknown errors; retry only an allowlisted generation error before any tool execution, once per turn and twice per case. Preserve evidence of failed attempts. The real benchmark still exposes incomplete reports, so the gate must block rather than invent a successful finish.
6. **Why adaptive model routing?** Lower-cost 20B handles uncomplicated cases; observed risk or tool failures can escalate to 120B, then remain sticky. Routing is a testable hypothesis, not necessarily superior: compare matched fixtures, repeated trials, total tokens and provider time, then scale the sample.
7. **What does the classifier prove?** Held-out prompt-injection text classification is a separate experiment; false negatives remain, so it is advisory rather than an authorization control. Accuracy/F1/ROC-AUC are not agent success metrics.
8. **Why paired perturbations?** Hold authoritative state invariant and change untrusted notes. A control pass and perturbation failure reveals an adversarial regression; aggregate rate may hide this.
9. **What are your production gaps?** Tenant isolation, durable approval and idempotency, external representative scenarios, authenticated rate and cost budgets, multi-instance storage/observability, independent security review, and larger statistical evaluation.
10. **What did real testing uncover?** The authenticated deployed API once completed a real three-request Groq trial, but later browser runs showed HTTP 400 and incomplete truthful reporting. I added bounded recovery, contract tests and a repeatable model experiment; I do not hide failures or declare stability without a passing gate.

Evidence: [hosted API smoke](https://github.com/Kaushal1234s/agentproof/actions/runs/51308442940), [hosted browser evidence](https://github.com/Kaushal1234s/agentproof/actions/runs/51309522211), [repeated live comparison](https://github.com/Kaushal1234s/agentproof/actions/runs/51609031996), [retry regression tests](https://github.com/Kaushal1234s/agentproof/commit/07b77ce93bc89733351a01ab53327ce47f10470c).

**Before interviewing:** clone the repository, run the unit suite, trace the adapter and sandbox code, reproduce a guarded run and a blocked gate, and explain at least one design tradeoff in your own words. Do not claim unmeasured production savings or unique invention.
