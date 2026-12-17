# System architecture

See the [proposal](Proposal.md) for product scope, milestones, evaluation and team responsibilities. See the [technical decision records](decisions/) for design rationale.

## Current prototype

The [CLI](../README.md) extracts text from approved PDFs, infers numbered sections and falls back to page-based chunks when needed. It records sources and page ranges. PDF title and version metadata are unverified when present, and missing versions are flagged. Chroma stores the index and uses the local pretrained MiniLM embedding model. OpenAI is optional for cited answers. Extraction and retrieval still need evaluation on a regulatory corpus.

## Proposed drafting workflow

```mermaid
flowchart TD
    A["Approved PDFs → text, sections and source metadata"] --> B["Embed and index"]
    C["Policy intent"] --> D["Retrieve candidate documents"]
    B --> D
    D --> E["Reviewer confirms document scope"]
    E --> F["Identify affected sections and supporting evidence"]
    F --> G["Reviewer confirms section scope"]
    G --> H["Prepare evidence-linked draft"]
    H --> I["Reviewer inspects and edits proposed changes"]
    I -->|Request revision| H
    I -->|Approve| J["Approved draft"]
```

The review interface should show the supporting passages and let reviewers correct scope. The workflow should record approvals and require renewed review when the approved scope changes. LangGraph is the working choice for the proof of concept. See the [decision record](decisions/0001-langgraph-orchestration.md).

## Code layout

| Path | Responsibility |
| --- | --- |
| `data/` | Approved source documents for the prototype. |
| `src/ingestion/` | Extract text and keep source and page provenance. |
| `src/retrieval/` | Embed, index and retrieve source evidence. |
| `src/agents/` | Run focused AI tasks with defined inputs and outputs. |
| `src/workflows/` | Connect stages and enforce human review. |
| `src/evaluations/` | Evaluate retrieval and generated drafts against examples. |

## Design constraints

- Cite the passage that supports each proposed change. Surface missing evidence and verify source authority, version and effective date where they matter.
- Treat extraction and similarity search as fallible. Scans, tables and footnotes may need additional handling. A text diff can help locate changes, while interpreting regulatory effect requires domain review.
- Keep tool calls bounded and auditable. Keep credentials outside source control and use hosted APIs only with authorization for the source material.
- Consider version comparison, specialized obligation or impact analysis, and richer retrieval after validating the drafting workflow.
