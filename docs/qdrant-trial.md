# Vector store & embedding model

**Date:** 20 December 2026
**Branch:** `daniel_rag_embed_vector_retri`
**Area:** RAG / retrieval (Daniel)

## Decision

The RAG pipeline uses a single local vector store and embedding model:

- **Vector store: Qdrant**, local persisted mode (`QdrantClient(path=...)`). No
  server, no egress — confidential HKMA documents never leave the machine.
- **Embedding model: `mixedbread-ai/mxbai-embed-large-v1`** via
  sentence-transformers (torch). Free, local, 1024-dim, 512-token context.

Chroma was evaluated alongside Qdrant during the trial and then dropped. At this
scale (133 chunks) retrieval quality is a tie — both do pure cosine
nearest-neighbour on the same embeddings, so the ranking is identical. Qdrant was
chosen as the single store because it offers **hybrid search (dense + BM25)** —
useful for regulatory text where exact terms like "section 52(ba)" or "BDR" get
dilated in pure-semantic search — and a clean **local → server** upgrade path if
the team later shares one index across members.

## What changed

| File | Change |
|------|--------|
| `src/retrieval/index.py` | `local_model()` loads mxbai via sentence-transformers; `embed_documents`/`embed_query` (mxbai query-instruction prefix on queries only); `build_index`/`retrieve` use Qdrant local mode, UUID point IDs, `source`/`version`/`min_score` filters, 0–1 cosine score, completion marker. |
| `src/workflows/rag.py` | Single store — no `--store` flag; imports `build_index`/`retrieve` from `index`. |
| `src/evaluations/test_rag.py` | Store tests rewritten for Qdrant (fake embedding + real local Qdrant in temp dirs). **18/18 pass.** |
| `requirements.txt` | `chromadb` removed; `qdrant-client` + `sentence-transformers` added. |

Chunking is unchanged (200 tokens / 30 overlap) — it isolates the
embedding/store variable. The summariser and provenance/human-review gates are
untouched.

## Bug fixed along the way

The previous Chroma collection defaulted to **L2 (Euclidean)** distance while
the score helper assumed cosine, so every similarity score read `0.00`. Qdrant
uses cosine directly, so scores are now correct (0.68–0.73 for relevant CG-5
passages).

## How to run

The CLI self-configures UTF-8 output, so no `PYTHONUTF8` env var is needed —
retrieved text renders correctly on a default Windows GBK console.

```powershell
# 1. Setup (one-time). Python 3.12 required.
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
#    ^ downloads torch (~2 GB); first index build downloads mxbai (~2.7 GB).
#      Internet needed once; cached afterwards.

# 2. Place approved, text-based PDFs in data\ (gitignored; never commit).

# 3. Build the index (persists in .index\ by default).
.\.venv\Scripts\python.exe -m src.workflows.rag index

# 4. Search (fully local, no LLM, no API key).
.\.venv\Scripts\python.exe -m src.workflows.rag search "disclosure requirements" --version V2 --limit 3

# 5. Run tests (expect 18/18 pass).
.\.venv\Scripts\python.exe -m unittest src.evaluations.test_rag
```

An index does not auto-update when ingestion code or `data/` changes — remove
the index dir and rebuild (the build command refuses to overwrite).

## Verification (real CG-5v1 + CG-5v2)

- 18/18 unit tests pass.
- 133 chunks (V1 = 61, V2 = 72); all `banner_extracted` versions; 0 header leaks.
- `--version V1/V2`, `--source`, `--min-score` all enforced.

## Discussion items for next meeting

- **Data scope — latest version only.** Retrieval will likely target the latest
  version of a given document (currently `CG-5v2.pdf` in `data/`). Decide
  whether to index only the latest version going forward, or keep prior versions
  for change-diff retrieval. Affects what goes in `data/` and the `--version`
  filter's role.
- **Environment auto-deploy script.** Daniel proposes a `.sh` script to automate
  venv creation + `pip install` (+ optionally the first index build). Needs
  discussion with groupmates on target OS/shell and whether to include the
  one-time model download step.

## Open

- Hybrid search (dense + BM25) — Qdrant supports it; candidate once the baseline
  is judged.
- Qdrant server mode — if the team wants one shared index across members.
- Chunk-size experiment (200 vs ~400) as a separate measured change.
