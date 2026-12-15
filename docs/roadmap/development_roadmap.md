# Annex B — Development Roadmap

Proposed sequence for discussion; scope and timing depend on supervisor agreement and source access.

| Phase | Focus | Review / outcome |
|---|---|---|
| 1. Ingestion foundation | Parse permitted PDFs; infer numbered sections, chunk and retain source/page ranges and available unverified PDF metadata; use local pretrained embeddings and a persistent vector store. | Implemented prototype; inspect heuristic sections, fallback warnings and unknown versions, then evaluate on an authorized corpus. |
| 2. Agentic functionality | The LLM selects bounded, auditable tools, including retrieval when appropriate, and prepares analysis or draft outputs. Prompts guide model behavior; tools perform executable actions. | Proposed workflow with human approval of document scope before drafting and review of outputs. |
| 3. Evaluation and validation | Evaluate retrieval, grounded responses, agent outputs and failure cases. | Document findings and limitations for the preceding workflow. |
| 4. Expanded deliverables | Extend the validated foundation with additional capabilities such as version comparison. | Review new outputs and supporting evidence; refine as feasible. |

Later phases are planned, not claims that all capabilities have been implemented. Chroma is a vector store that can use a pretrained embedding function; hosted embedding APIs and local pretrained models have different privacy, resource and cost tradeoffs. Check extraction, retrieval and citations from the start; systematic evaluation remains important.
