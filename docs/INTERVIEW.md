# Portfolio and interview notes

Suggested resume bullets (review the code and run it yourself before claiming ownership):

- Built AgentProof, a tool-using AI agent evaluation platform with 16 synthetic scenarios, independent policy enforcement, six outcome-based assertions per trial, and trace replay.
- Implemented a model-agnostic action protocol, optional OpenAI-compatible model adapter, FastAPI APIs, SQLite run persistence and automated regression gates in GitHub Actions.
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
