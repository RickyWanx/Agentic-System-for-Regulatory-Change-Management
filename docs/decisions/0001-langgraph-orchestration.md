# 0001 — Use LangGraph for the orchestration proof of concept

**Status:** Working choice for the December 2026 proof of concept

**Owner:** Ricky

## Context

The regulatory drafting workflow needs three review points. A reviewer must be able to change the document scope, change the section scope and return a draft for revision. A review may resume after a delay, using the same case and the decisions already made.

## Decision and rationale

Use LangGraph to coordinate the proof of concept. Represent retrieval, section selection and drafting as explicit stages. Model approvals and requests for revision as transitions, with an interrupt for each review point and checkpointed state so the workflow can resume after receiving a reviewer decision.

The graph should carry source references, approved scope and draft versions between stages. Keep retrieval, drafting guidance and the UI separate from the workflow so their owners can develop and test them independently. A linear Python workflow would be simpler for a single uninterrupted run. Supporting durable pauses, scoped approvals and revision loops in that approach would require custom persistence and routing. These trade-offs are the rationale for the POC and should be revisited after integration.

## Proof-of-concept checks

- Pause for document and section review. Confirm that drafting starts only after both approvals.
- Resume a paused case with its existing state and apply reviewer edits to the appropriate scope.
- Return a draft for revision and retain the approved scope. Require renewed approval if a revision changes that scope.
- Capture source references, review decisions and draft versions for later evaluation.

The embedding model, model/API provider, checkpoint storage and production UI are open decisions. Record each selection here in a separate Markdown decision record once the team has the relevant evidence.

## Basis for this record

The choice and HCI emphasis come from Ricky’s post-call summary. The reasoning above is an implementation rationale for review. Reconcile it with the separate ChatGPT discussion when that discussion is available.
