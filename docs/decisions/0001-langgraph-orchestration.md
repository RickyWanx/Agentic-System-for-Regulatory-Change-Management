# 0001 — Use LangGraph for the orchestration proof of concept

**Status:** Working choice for the December 2026 proof of concept

**Owner:** Ricky

## Context

The original orchestration proposal described three review points. A reviewer must be able to change the document scope, change the section scope and return a draft for revision. A review may resume after a delay, using the same case and the decisions already made.

## Decision and rationale

Use LangGraph to coordinate the proof of concept. Represent retrieval, section selection and drafting as explicit stages. Model approvals and requests for revision as transitions, with an interrupt for each review point and checkpointed state so the workflow can resume after receiving a reviewer decision.

The graph should carry source references, approved scope and draft versions between stages. Keep retrieval, drafting guidance and the UI separate from the workflow so their owners can develop and test them independently. A linear Python workflow would be simpler for a single uninterrupted run. Supporting durable pauses, scoped approvals and revision loops in that approach would require custom persistence and routing. These trade-offs are the rationale for the POC and should be revisited after integration.

## Coordinator refinement, 20 December 2026

[ADR 0002](0002-four-review-gates.md) updates the earlier review sequence. Confirm policy direction before discovery, then review document roles, the provision plan and the validated draft. A free-form model supervisor could route dynamically but would make authority harder to constrain. Use code-controlled transitions. This is a POC design choice, with no comparative performance claim.

## Proof-of-concept checks

- Require explicit policy approval before discovery and approval of the exact validated draft before export.
- Pause for document and section review. Confirm that drafting starts only after both approvals.
- Resume a paused case with its existing state and apply reviewer edits to the appropriate scope.
- Return a draft for revision and retain the approved scope. Require renewed approval if a revision changes that scope.
- Capture source references, review decisions and draft versions for later evaluation.

The embedding model, model/API provider and production UI remain open team choices. [ADR 0004](0004-case-state-and-persistence.md) proposes SQLite for local recovery.
