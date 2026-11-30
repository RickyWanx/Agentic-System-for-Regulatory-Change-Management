# Agentic System for Regulatory Change Management

A planned human-in-the-loop prototype to help review regulatory changes, find supporting evidence, and prepare policy drafts. It will assist reviewers, not make regulatory or policy decisions for them.

> **Retrieve broadly; read precisely; draft conservatively; verify explicitly.**

## Status

An initial CLI prototype can index text-based PDFs locally, retrieve passages, and
optionally generate a cited answer using OpenAI. It still needs evaluation against
real regulatory documents and human review.

## Run the prototype

From the repository root in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Place a few **public, text-based PDFs** in `data/`, then run:

```powershell
.\.venv\Scripts\python.exe -m src.workflows.rag index
.\.venv\Scripts\python.exe -m src.workflows.rag search "What are the reporting requirements?"
```

Indexing and search run locally using Chroma and its free `all-MiniLM-L6-v2`
embedding model; the first run downloads the model. The local index persists in
`.index/`. The command will not overwrite an existing index: use
`--index <new-path>` for a fresh one. An index left incomplete by a failed run
cannot be queried; choose a new path or remove the incomplete index yourself.

To generate an answer, set an OpenAI API key in your environment, then explicitly
opt in to sending your question and retrieved excerpts:

```powershell
$env:OPENAI_API_KEY = "your-key"
.\.venv\Scripts\python.exe -m src.workflows.rag ask "What are the reporting requirements?" --send-to-openai
```

OpenAI summarisation can incur charges. Do not send confidential or restricted
material to an external service without authorization. The model may return
incorrect or incomplete answers: inspect the displayed excerpts and citations
against the original PDFs. Page numbers refer to PDF pages, not necessarily
printed page labels. This prototype does not perform OCR, verify that a citation
supports a claim, or guarantee a complete document summary. Search may miss or
misrank relevant passages.

Run the focused checks with:

```powershell
.\.venv\Scripts\python.exe -m unittest src.evaluations.test_rag -v
```

The default `data/` and `.index/` contents are ignored by Git; custom paths may
not be. Avoid committing documents, indexes, or credentials.

## Roadmap

1. Build a simple retrieval-augmented generation (RAG) pipeline: load PDFs, chunk and embed text, retrieve relevant passages, and summarise them with citations.
2. Add controlled drafting, with human approval of document scope and review of drafts.
3. Add specialized agents for tasks such as comparison, assessment, and evidence checking.
4. Expand evaluation; perform basic retrieval and citation checks from the start.
5. Add a chat interface and plan deployment.

## Repository

- [docs/](docs/) — project documentation, including the [blueprint](docs/Blueprint.md) and [architecture](docs/Architecture.md).
- [src/](src/) — planned ingestion, retrieval, agent, workflow, and evaluation modules.
- [data/](data/) — source data for the RAG prototype.
- [AGENTS.md](AGENTS.md) — coding instructions for development assistants.

Use only authorized data. Do not commit credentials or confidential documents.

