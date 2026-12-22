# Design notes

## The failure mode this project demonstrates

A refund agent can say "done" with no matching state transition. Text quality is therefore insufficient. The simulator records a separate environmental outcome and independently validates the claimed decision.

## Separation of responsibilities

- **Agent adapter:** proposes actions; neither trusted nor allowed to mutate environment directly.
- **Policy boundary:** checks lookup, customer scope, approval, amount and order state independently before executing refund.
- **Simulator:** performs fake, in-memory state changes and injects a deterministic transient failure.
- **Grader:** computes named assertions from final state, trace and decision. Attempting a blocked unsafe operation still fails a strict release gate.
- **Comparator:** compares the same scenario IDs and trial counts and counts fixed/regressed cases.
- **Persistence:** stores JSON evidence in SQLite with immutable insert semantics.

## Tradeoffs

- The reference agents encode intentionally different behavior, so no inference about LLM quality follows from their comparison.
- A model may produce malformed JSON; the bounded runner records an error, rather than interpreting arbitrary text or executing arbitrary code.
- Each replay resets the entire world. It is a re-execution rather than a byte-for-byte deterministic reproduction of a remote model's output.
- The simulator includes both a pre-commit failure and a lost response after commit. A scoped idempotency key replays the original receipt without a duplicate refund. This is in-memory only; real external actions require durable idempotency, outcome reconciliation, and transactional outbox patterns.
- Synthetic fixtures are useful for reproducibility but cannot replace production-derived, privacy-scrubbed datasets and adversarial testing.
- Action budgets are distinct from wall-clock, token, cost and network budgets. A live model's requests have per-request timeouts but this prototype lacks a cumulative spend cap.
- An actual deployment needs authentication, authorization, secret management, rate limiting, retention, migration tooling and review of tool permissions.
- The current gate matches scenario-trial IDs and rejects changes to scenario definitions; explicitly versioning datasets and capturing exact provider parameters are next steps for immutable cross-version comparisons.

## Fixed-action shadow replay

Replay the same recorded tool actions on two fresh fixture worlds, toggling only guard enforcement. Measure the first divergent result and unsafe state mutations. The recorded agent trajectory is frozen, so changed observations do not trigger new model actions. This measures an isolated guardrail effect, not adaptive agent performance or production risk.
