# Qdrant vector store trial

**Date:** 18 December 2026
**Branch:** `daniel_rag_embed_vector_retri`
**Area:** RAG / retrieval (Daniel)

## Goal

Trial an alternative vector database against the existing Chroma store so the
team can compare retrieval behaviour before committing to one. The embedding
model and chunking strategy are intentionally unchanged for this trial so that
only the vector store varies.

## What changed

### 1. New dependency — `requirements.txt`

Added `qdrant-client>=1.9,<2` alongside the existing `chromadb` dependency.
Chroma remains the default store; Qdrant is opt-in.

### 2. New store module — `src/retrieval/qdrant_store.py`

A Qdrant-backed store that mirrors the responsibilities of the Chroma path in
`src/retrieval/index.py` (`build_index` and `retrieve`).

- Runs Qdrant in **local persisted mode** (`QdrantClient(path=...)`). No server
  is required and document contents and queries stay on this machine, matching
  the no-egress guarantee of the Chroma path.
- **Reuses the same embedding model** (`all-MiniLM-L6-v2` via ONNX on CPU) and
  the **same chunker** (`src.ingestion.chunker.section_chunks`) imported from the
  existing modules. The trial therefore compares vector stores only, not
  embeddings or chunking.
- `build_index` preserves the same provenance metadata as the Chroma path
  (`source`, `page`, `end_page`, `section`, `section_status`, `document_title`,
  `document_version`, `version_status`), emits the same build warnings, refuses
  to overwrite an existing index path, embeds in batches of 100, and writes a
  completion marker so a half-built index cannot be queried.
- `retrieve` returns the same evidence shape (`{"text", "source", "page", ...}`)
  consumed by the CLI and by `src.agents.summarise`, so callers work unchanged.
- Uses 384-dimensional cosine vectors to match the MiniLM model's dimensionality.

### 3. CLI store selector — `src/workflows/rag.py`

Added a `--store {chroma,qdrant}` option to the `index`, `search`, and `ask`
commands. It **defaults to `chroma`**, so existing behaviour and the test suite
are unchanged. The Qdrant import is lazy, so the default Chroma path does not
require `qdrant-client` to be installed.

## What was deliberately not changed

- **Embedding model** — unchanged (`all-MiniLM-L6-v2`), per the current focus.
- **Chunking** — unchanged; the same `section_chunks` pipeline feeds both stores.
- **`src/agents/summarise.py`** and the existing Chroma module — untouched.
- No dependencies were installed and no index/search was run; the trial run is
  the next step.

## How to run the trial

After installing dependencies (`pip install -r requirements.txt`), from the
repository root:

```powershell
# Build a fresh index with Qdrant
.\.venv\Scripts\python.exe -m src.workflows.rag index --store qdrant --index .qindex

# Search the Qdrant index
.\.venv\Scripts\python.exe -m src.workflows.rag search "What are the reporting requirements?" --store qdrant --index .qindex
```

The existing Chroma commands are unchanged:

```powershell
.\.venv\Scripts\python.exe -m src.workflows.rag index
.\.venv\Scripts\python.exe -m src.workflows.rag search "What are the reporting requirements?"
```

## Notes and follow-ups

- The local development environment used to prepare this change did not have
  the project dependencies installed, so the existing test suite
  (`python -m unittest src.evaluations.test_rag -v`) was not run here. It should
  be run in a configured venv before the trial to confirm the default Chroma
  path has no regressions.
- A focused unit test for the Qdrant store (mirroring the Chroma tests with a
  fake embedding model) is a candidate follow-up so the trial has a regression
  net.
- Hybrid search (dense + sparse/BM25) and metadata filtering are available in
  Qdrant but not yet wired up; they are candidates for a later iteration once
  the baseline trial is complete.
