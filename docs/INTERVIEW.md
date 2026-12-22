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
