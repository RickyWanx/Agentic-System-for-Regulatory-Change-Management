# Meeting 01 — Project Kickoff and Supervisor Feedback

**Participants:** Project team and supervising professor

**Meeting date:** To be confirmed

**Project:** Agentic System for Regulatory Change Management

## Supervisor feedback

- The professor considered the overall project feasible and identified the team's domain knowledge as a strength. The proposed retrieval-augmented generation pipeline appeared workable.
- Human–computer interaction (HCI) and evaluation were the two main priorities. Evaluation should quantify the project's impact.
- The interface should make human review accessible to non-technical users, including compliance professionals and regulatory reviewers. The professor also stressed the importance of clear team responsibilities and asked the team to identify its hardest project challenge.

## Proposed human review workflow

The team proposed building HCI into the orchestration through three review points:

1. **Document scope.** Given a new policy intent or regulatory document, the agent retrieves potentially affected SPM documents from the vector index. A reviewer confirms the scope and can add or remove documents.
2. **Section scope.** For each in-scope document, the agent identifies potentially affected sections and presents the supporting evidence. A reviewer can adjust or approve the section list before drafting.
3. **Draft review.** The agent proposes wording for the approved sections. A reviewer can inspect the changes, edit them or request revisions, and approve the draft.

Possible interface elements include controls for adding, removing and approving items, a view of the affected sections and evidence, and a side-by-side view of proposed wording changes. These are design ideas for the team to explore.

## Proposed evaluation

Use a historical policy change with an available policy intent, the earlier versions of applicable documents, and the final published revisions. Give the system the policy intent and access to the earlier documents. Use the published revisions as the comparison reference.

- **Document retrieval.** Check whether the agent retrieves the documents known to be affected. Record missed documents and irrelevant suggestions.
- **Draft revisions.** Compare which sections the AI draft changes and how closely the proposed wording matches the published revision. Wording similarity is one signal. A domain reviewer should also assess whether the draft preserves the policy intent and uses appropriate terminology.

Evaluation metrics and case selection remain open.

## Main challenge raised

The team identified regulatory drafting fidelity as a candidate for the hardest challenge. The model needs to reflect the regulator's house style and preserve the meaning carried by specific terminology, drafting conventions, and implied distinctions. The team discussed exploring agent skills or memory configuration to capture these practices and will need to test whether they improve draft quality.

## Follow-up and logistics

| Item | Status |
| --- | --- |
| HCI and interface | Develop the three review points into an interaction design for non-technical reviewers. |
| Evaluation | Identify a suitable historical case and define how retrieval, section selection, and wording will be assessed. |
| Team responsibilities | The team resolved the split after the meeting. Role assignments will be documented separately when available. |
| First report draft | Due 31 December. The [initial proposal](../20261130%20Initial%20Proposal.MD) is a possible starting point. |
| Supervisor meetings | Meet approximately every two weeks and give the professor one week's notice. The professor is generally available except on Wednesday evenings. |
