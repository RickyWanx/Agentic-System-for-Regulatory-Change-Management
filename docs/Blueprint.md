# Project Blueprint: Multi-Agent RAG for Regulatory Policy Change Management

> **Overarching principle: Retrieve broadly; read precisely; draft conservatively; verify explicitly.**


## 1. Project summary

### Working title

**Multi-Agent RAG System for Regulatory Policy Change Management**

### Problem statement

Organizations must keep up with regulatory publications and understand what has changed, which policies or obligations may be affected, and where the supporting evidence appears. Reviewing lengthy documents manually is time-consuming. A language model used without reliable source retrieval can also produce unsupported or difficult-to-verify claims.

### Aim

Design and prototype a human-in-the-loop retrieval-augmented workflow that compares regulatory versions, finds relevant evidence, and presents reviewable potential policy impacts (including benchmarking, assessing, rewriting, educating).

### Proposed objectives

1. Ingest a controlled set of regulatory PDFs.
2. Retrieve relevant passages for a user question and generate an answer grounded in those passages.
3. Show citations that let a user verify each answer against the source document.
4. Compare selected regulatory document versions reproducibly and preserve the resulting change evidence.
5. Require a reviewer to confirm or supplement the affected-document scope before drafting is considered.
6. Extend the controlled workflow into specialized change, obligation, impact-mapping, drafting, and evidence-checking stages.
7. Document the system's boundaries, assumptions, and limitations.


## 2. Scope

### Current state

An initial CLI prototype contains PDF indexing, local retrieval, and optional
OpenAI-backed cited answers. It infers simple numbered headings, splits long
sections into 200-token windows with 30-token overlap, and records source,
page ranges and available unverified PDF metadata. It falls back to page-based
chunks where a section cannot be inferred. It has not been evaluated against a
real regulatory corpus; the agentic workflow below is not implemented.

### First: ingestion and indexing foundation

The CLI reads a small, permitted PDF corpus from a folder such as `data/`,
infers simple numbered headings, and indexes chunks with available provenance.
It reports fallback chunks, empty pages and unknown versions; PDF title and
explicit document-version metadata are unverified. It uses a pretrained local
embedding model and persistent vector store. Section detection is heuristic,
not guaranteed; review extraction and document versions against the source.
PDFs are an initial input, not a permanent format restriction. See the README
for supported headings, commands and limitations.

Chroma is a vector store and can use a pretrained embedding function; OpenAI offers hosted embedding models. Local pretrained models may require a download but need not send document contents to an external API. Compare quality, privacy, compute and actual costs; training an embedding model is not required.

### Next: bounded agentic workflow

When a user asks a question, a proposed language-model workflow chooses among defined tools, including retrieval when appropriate, then prepares a task-suitable output such as an analysis or draft text; a Word document is one possible later output. Prompts give instructions, while executable tools carry out defined actions. Tool choices, inputs and outputs must be bounded and auditable; missing evidence must be surfaced. This is not implemented.

Improve governing-context selection as needed. Identify candidate internal documents, but require a reviewer to confirm, exclude, or supplement the scope before drafting. Generate evidence-linked options for human review, not automatic policy amendments or compliance decisions.

### Later: specialized multi-stage workflow

Add specialized stages only where their different tools, retrieval scopes, evidence standards, and outputs provide a control benefit:

1. source/version validation;
2. deterministic change extraction;
3. obligation analysis;
4. policy-impact mapping;
5. reviewer scope approval;
6. drafting options or controlled redlines;
7. evidence and consistency checking; and
8. human approval.

These stages should start as a sequential workflow with evidence-carrying hand-offs. They are not a justification for unbounded autonomous agents.

### Evaluation and interface

Start with small development checks, including retrieval and citation checks, in the first phase. Defer systematic evaluation and LLMOps until after the initial agent workflows. A chat interface and deployment follow once the backend workflow works.

## 3. Core architecture

```text
First phase (implemented prototype, awaiting real-corpus evaluation):
PDFs in data/ → parse → section-aware chunks + available metadata
→ pretrained embedding model → vector store
Proposed second phase:
Question → bounded LLM tool selection → retrieval if appropriate
→ analysis or draft output → human review
Final phase:
Original document
→ extract text, tables and metadata
→ clean and normalise content
→ divide content into chunks
→ generate an embedding for each chunk
→ store chunks, embeddings and metadata in an index

Later controlled drafting:
Version comparison and candidate documents → human scope approval
    → retrieve governing context → evidence-linked draft → human review
Final phase:
User question
→ generate query embedding
→ search vector and metadata indexes
→ retrieve relevant chunks
→ optionally rerank the chunks
→ assemble context
→ send question and context to LLM
→ generate an answer with source references
```

The current prototype uses local Chroma storage and a local pretrained MiniLM
embedding function, with OpenAI for optional answer generation. Its section
detection is heuristic; model-directed tool selection is not implemented.
Hybrid retrieval and context expansion are possible later improvements.

## 4. Component outline

| Component | Responsibility | Initial implementation |
|---|---|---|
| Document source | Hold the PDFs selected for the prototype | `data/` |
| Ingestion | Load PDF pages and prepare section-aware chunks with provenance | `src/ingestion/` |
| Retrieval | Embed, index, and retrieve source evidence | `src/retrieval/` |
| Focused AI tasks | Summarise evidence; later perform specialized analysis and drafting | `src/agents/` |
| Workflow | Connect components and enforce future human-review gates | `src/workflows/` |
| Evaluation | Check retrieval and generated outputs | `src/evaluations/` |
| User interface | Start with a simple CLI; later provide a chat interface | To be designed |

PDF and DOCX reading	Use an existing library
OCR	Use an existing OCR component or service
Basic text splitting	Start with a framework splitter
Clause-aware regulatory chunking	Simple heading heuristic; validate and improve later
Embedding generation	Use an existing model or API
Vector storage and search	Use an existing vector database
Retrieval plumbing	Start with framework functions
Retrieval strategy	Own and evaluate it
Document/version metadata	Design and own it
Citations and evidence	Design and validate them
Access control	Enforce in your application
Answer structure	Design for your use case
Evaluation dataset	Build and own it
Regulatory workflow	Build and own it



## 5. Initial functional requirements

- **Ingestion:** Process PDFs in the configured directory, including nested folders; fail clearly if the directory or documents are missing.
- **Provenance:** Associate each chunk with its source and page so retrieved evidence can be cited.
- **Indexing:** Persist embeddings locally so queries can reuse an ingested collection.
- **Retrieval:** Return a configurable number of relevant text chunks for a question.
- **Grounded response:** Instruct the model to answer from retrieved excerpts and say when evidence is insufficient.
- **Citations:** Display source filenames and human-readable page numbers alongside numbered citations.
- **Configuration:** Keep API credentials outside source control and allow paths and model settings to be configured.
- **Later source metadata:** Validate document identity, authority, and version information for version-sensitive analysis.
- **Later version comparison:** Persist a deterministic report for two explicitly selected source PDFs.
- **Later human review:** Record the documents selected by a reviewer before a drafting task may use them.

Provision-aware hierarchical chunks and parent-section expansion are planned before drafting or high-precision policy impact claims.

## 6. Suggested implementation roadmap

1. **Ingestion foundation:** Use the implemented PDF parsing, heuristic section chunking and local indexing; check extraction and retrieval on permitted sources and improve where needed.
2. **Agentic workflow:** Add bounded model-directed tool selection and conditional retrieval, with evidence-linked analysis or drafts and a human scope/approval gate.
3. **Systematic evaluation:** Expand reviewed test cases and assess retrieval, citations, agentic outputs and failure modes.
4. **Extensions:** Consider version comparison, focused additional stages, a chat interface and deployment only when justified and feasible.

## 7. Risks and design principles

- A citation is useful only if it points to the actual supporting passage; preserve page provenance and inspect citations during development.
- PDF extraction can omit tables, footnotes, or scanned content. Record corpus limitations and decide later whether OCR or table extraction is needed.
- Similarity search may miss relevant passages or retrieve adjacent but irrelevant material. Treat generated impact suggestions as candidates, not legal conclusions.
- Regulatory wording, effective dates, and document versions matter. Avoid comparing documents without establishing which versions and dates are being used.
- A page-level PDF diff is an extraction aid, not a reliable interpretation of tables, images, footnotes, or legal drafting intent.
- Long model context complements retrieval only after source versions and the full governing context have been selected.
- Do not allow a system to draft an amendment until a human has approved the internal-document scope.
- Do not place confidential or restricted documents in an external API unless their use is authorized.
- Keep a human reviewer in the loop for compliance or policy-impact decisions.
