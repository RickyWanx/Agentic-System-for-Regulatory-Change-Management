# Proposed system workflow

The workflow uses staged human review so proposed policy changes are based on the right documents, sections and interpretation.

```mermaid
flowchart TD
    A[Policy intent] --> B[Retrieve candidate documents]
    B --> C[Human approves document scope]
    C --> D[Identify affected sections]
    D --> E[Human approves section scope]
    E --> F[Interpret policy intent]
    F --> G[Human confirms interpretation]
    G --> H[Prepare proposed draft]
    H --> I[Human reviews and edits]
    I -->|Request revision| H
    I -->|Approve| J[Approved draft]
    F -. Unclear input or evidence .-> K[Ask targeted clarification]
    K --> F
```

The team will select implementation technologies as the workflow is developed. The repository's existing retrieval code is available as a reference and may be reused where suitable. See the [proposal](Proposal.md) for scope and milestones, and [technical decision records](decisions/) for decisions as they are confirmed.
