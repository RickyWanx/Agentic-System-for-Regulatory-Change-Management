# Repository Architecture

This document describes where project material belongs.

## Repository layout

```text
README.md                   # Project overview
AGENTS.md                   # Coding instructions for development assistants
data/                       # RAG source data
docs/
  Architecture.md           # Folder responsibilities
  Blueprint.md              # Scope, decisions, roadmap, and progress
  Blueprint.drawio          # High-level visualised workflow
  meetings/                # Dated folders (YYYY-MM-DD) with agenda.pdf and minutes.pdf
  decisions/                # Markdown records for technical choices and their rationale
  roadmap/                  # Milestones, report drafts, and workstream tracking
  20261130 Initial Proposal.MD
src/
  ingestion/                # Read source documents and preserve provenance
  retrieval/                # Index, search, and return source evidence
  agents/                   # Focused AI tasks
  workflows/                # Coordinate steps and human-review gates
  evaluations/              # Check system quality against examples
```

## Folder responsibilities

| Location | Responsibility | Keep out |
|---|---|---|
| `data/` | Hold the source data selected for the RAG prototype. | Secrets and confidential or restricted documents that are not approved for storage or use. |
| `docs/` | Explain the project, its architecture, and design decisions. | Application code and generated evaluation data. |
| `src/ingestion/` | Read PDF text, infer section boundaries and prepare chunks with source and page details. | Search, answer generation, or policy conclusions. |
| `src/retrieval/` | Embed and index chunks, find relevant passages, and return them with provenance. | Document loading and final regulatory decisions. |
| `src/agents/` | Perform a focused AI task using explicit inputs and outputs. | Workflow-wide control or unreviewed consequential decisions. |
| `src/workflows/` | Connect component steps, pass their results along, and enforce required human review. | Low-level PDF parsing, embedding, or vector database operations. |
| `src/evaluations/` | Hold small evaluation cases and tools for checking retrieval and generated outputs. | Production query behavior or confidential source documents. |

The first milestone connects ingestion of approved text-based PDFs to heuristic
section-aware chunks, source/page provenance, available unverified PDF metadata,
local pretrained embeddings and a persistent vector store. Inferred sections and
missing information are flagged; detection and extraction require review and
have not been evaluated on a regulatory corpus. The second milestone proposes
bounded model-directed tool selection, optional retrieval and reviewable analysis
or drafting. Prompts guide model behavior;
executable tools perform actions. Human scope approval before drafting and human
review remain required. These are responsibilities and proposals, not evidence
that agentic orchestration is implemented.

The root `README.md` is the short entry point. `docs/Blueprint.md` is the changeable project plan and progress record. The Draw.io file communicates the high-level concept; it does not prescribe the Python module design.

`AGENTS.md` and the shared Ponytail skill guide development assistants; they are not runtime instructions for the application's agents. Application agent behavior and tools must be implemented and configured separately.

