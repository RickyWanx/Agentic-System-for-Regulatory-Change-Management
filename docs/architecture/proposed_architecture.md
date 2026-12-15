# Annex A — Proposed System Architecture

The diagram presents the proposed workflow, not a claim that every stage has been implemented or validated. PDFs are an initial document format; other formats are intended.

```mermaid
flowchart LR
    DOC[PDFs in data folder<br/>initial input] --> EXT[Parse content]
    EXT --> CH[Section-aware chunks<br/>available metadata]
    CH --> EMB[Pretrained embedding model]
    EMB --> INDEX[Vector store]
    Q[Reviewer question] --> AGENT[LLM selects bounded tools]
    INDEX -. When appropriate .-> RET[Retrieve evidence]
    AGENT -. When appropriate .-> RET
    RET --> OUTPUT[Analysis or draft]
    AGENT --> OUTPUT
    OUTPUT --> HUMAN[Human reviews output]
    HUMAN -. Evaluation .-> EVAL[Evaluate evidence and failures]
```

Source, inferred section and page ranges are retained; PDF title and explicit document-version metadata are unverified when present, and missing versions are marked unknown. The current prototype uses heuristic section-aware chunks with page-based fallback, local pretrained MiniLM and Chroma, plus optional OpenAI QA. Its extraction and retrieval need real-corpus evaluation. Model-directed tool selection is planned, not implemented. Human approval of document scope is required before drafting; all outputs remain subject to human review.

An embedding model generates vectors; Chroma is a vector store that can use a pretrained embedding function. A local pretrained model may require a download but does not inherently send document contents to a remote API; hosted embedding APIs require appropriate authorization.
