# Agentic System for Regulatory Change Management

A planned human-in-the-loop prototype to help review regulatory changes, find supporting evidence, and prepare policy drafts. It will assist reviewers, not make regulatory or policy decisions for them.

> **Retrieve broadly; read precisely; draft conservatively; verify explicitly.**

## Status

An initial CLI prototype can index text-based PDFs locally with heuristic
section-aware chunks, retrieve passages with source and page references, and
optionally generate a cited answer using OpenAI. The ingestion and retrieval
pipeline still needs evaluation against real regulatory documents.

## Run the prototype

From the repository root in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Place a few **approved, text-based PDFs** in `data/` (nested folders are
searched), then run:

```powershell
.\.venv\Scripts\python.exe -m src.workflows.rag index
.\.venv\Scripts\python.exe -m src.workflows.rag search "What are the reporting requirements?"
```

Specify different folders and result counts if needed:

```powershell
.\.venv\Scripts\python.exe -m src.workflows.rag index --documents .\data --index .\my-index
.\.venv\Scripts\python.exe -m src.workflows.rag search "What are the reporting requirements?" --index .\my-index --limit 5
```

Indexing and search run locally using Chroma and its pretrained
`all-MiniLM-L6-v2` embedding model on CPU. The model may be downloaded on first
use; document contents are not sent to an embedding API. The index persists in
`.index/` by default. Indexing never overwrites an existing path and does not
modify input PDFs. Use `--index <new-path>` for a fresh index, including when
documents change. If a build fails after index creation, the incomplete index
cannot be queried; choose a new path or remove it yourself after checking it.
Existing indexes remain searchable but must be rebuilt at a new path to gain the
new section and page-range metadata. Search checks the existing Chroma database
structure, a SQLite quick integrity check and completion marker read-only before opening it;
empty folders and databases failing those checks are not initialized as indexes.
These checks do not prove every index file is intact, and depend on the
installed Chroma version's database schema.

### Ingestion and provenance

- The parser reads text from each PDF page; it does not perform OCR. Empty or
  scanned pages and documents with no indexable content are reported. Missing,
  unreadable, corrupt or encrypted PDFs stop the build rather than being
  silently skipped; if no text is extractable, the build fails.
- Section detection is a **heuristic**, not legal-structure recognition: it
  looks for standalone numeric headings with up to four levels, such as
  `1. Introduction`, `1.1 Background` or `1.1.1 Reporting:`, with a short
  capitalized title. To reduce false positives, it rejects titles starting
  with an article or containing common sentence verbs such as `must` or `are`.
  This also misses some genuine headings and cannot identify every numbered
  sentence. Page headers, tables of contents and wrapped headings may also be
  missed or misidentified. Section labels are marked *inferred*; inspect the
  original PDF and warnings. Text before a detected heading, text without a
  detected heading, and text after a missing page use page-based fallback with
  an unknown section.
- Sections may span adjacent pages; each chunk records the first and last PDF
  pages it actually touches. Longer sections use 200-token windows with
  30-token overlap, without crossing detected section boundaries. PDF page
  numbers are not necessarily printed page labels. Layout, tables, reading
  order and cross-references may be extracted incorrectly.
- Each chunk retains its relative source path and section status. PDF `/Title`
  and explicit `/DocumentVersion` metadata are preserved when present; their
  contents are **unverified**, and a missing version is marked unknown. PDF
  modification dates or filenames are not treated as regulatory versions.
  A reviewer must establish document identity, version and applicability.

To generate an answer, set an OpenAI API key in your environment, then explicitly
opt in to sending your question and retrieved excerpts:

```powershell
$env:OPENAI_API_KEY = "your-key"
.\.venv\Scripts\python.exe -m src.workflows.rag ask "What are the reporting requirements?" --send-to-openai
```

OpenAI summarisation can incur charges. Do not send confidential or restricted
material to an external service without authorization. The model may return
incorrect or incomplete answers: inspect the displayed excerpts and citations
against the original PDFs. This prototype does not verify that a citation
supports a claim, or guarantee a complete document summary. Search may miss or
misrank relevant passages.

Run the focused checks with:

```powershell
.\.venv\Scripts\python.exe -m unittest src.evaluations.test_rag -v
```

The default `data/` and `.index/` contents are ignored by Git; custom paths may
not be. Avoid committing documents, indexes, or credentials.

## Roadmap

1. **Ingestion foundation:** The CLI indexes permitted text-based PDFs with heuristic section-aware chunks, source/page ranges, available unverified PDF metadata, local pretrained embeddings and a persistent vector store. Review limitations and evaluate on an authorized corpus.
2. **Proposed agentic workflow:** A language model selects among bounded, auditable tools and uses retrieval when appropriate, then helps prepare an analysis or draft. Prompts guide a model; executable tools carry out actions. A human must approve document scope before drafting and review outputs.
3. Perform basic extraction, retrieval and citation checks from the start; expand evaluation and consider further capabilities, such as version comparison, interface and deployment, when justified.

Pretrained embeddings can run locally or through an authorized hosted API. Chroma is a vector store that can use a pretrained embedding function; it is not itself an embedding model. Cost, quality and data-handling choices need evaluation. The agentic workflow remains proposed, not implemented.

## Repository

- [docs/](docs/) — project documentation, including the [blueprint](docs/Blueprint.md) and [architecture](docs/Architecture.md).
- [src/](src/) — planned ingestion, retrieval, agent, workflow, and evaluation modules.
- [data/](data/) — source data for the RAG prototype.
- [AGENTS.md](AGENTS.md) — coding instructions for development assistants.

Use only authorized data. Do not commit credentials or confidential documents.

