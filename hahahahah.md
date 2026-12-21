# RAG Regulatory Change Management — Work Summary

Internal record of the RAG work on branch `daniel_rag_embed_vector_retri`.
Briefs collaborators on the project, the timeline, what changed, how to run it,
and the results. Not a substitute for the public `README.md`.

## Project, in one paragraph

A human-in-the-loop prototype to help reviewers track **regulatory change** for
HKMA supervisory documents. The RAG pipeline ingests text-based PDFs (e.g. CG-5
v1 and v2), chunks them section-aware, embeds with a local model, stores in a
local Qdrant vector DB, and retrieves cited passages via a CLI. It assists
reviewers; it does not make regulatory decisions. Source PDFs are
**confidential** and must never be committed (`data/` is gitignored).

## Timeline

| Date | Phase | Outcome |
|------|-------|---------|
| (earlier) | **Layout-aware ingestion** | Upgraded PDF parsing from flat-text regex to PyMuPDF font/position-based extraction; header/footer stripping; version banner extraction; version-scoped retrieval with scores. Committed/pushed. |
| 2026-12-18 | **Qdrant trial #1** (commit `c5ae33a`) | Added an opt-in Qdrant store alongside Chroma (MiniLM), `--store` flag. Later superseded. |
| 2026-12-19 | **Verification** | Layout-aware work verified end-to-end on real CG-5 PDFs: 20/20 tests, 133 chunks, 0 header leaks, filters working. |
| 2026-12-20 | **Embedding + single Qdrant store** | Switched embedding to `mxbai-embed-large-v1`; consolidated to a single Qdrant store (Chroma dropped). 18/18 tests. **Uncommitted — Daniel handles commit/push.** |

## What changed

### Phase 1 — Layout-aware ingestion (committed)

Upgraded the RAG ingestion pipeline from flat-text regex to **layout-aware**
PDF parsing so section detection and version extraction are more reliable for
HKMA documents. Three weaknesses drove it: empty heading-stub chunks ranked
above real content; repeating page headers/footers polluted every chunk; and
version was "unknown" because the V.1/V.2 label sits in the page-1 banner, not
PDF metadata. The fix reads font size, weight and position via PyMuPDF, strips
repeating headers at the source, extracts the version from the page-1 banner,
and adds version-scoped retrieval with similarity scores.

**Files:** `src/ingestion/pdf.py` (PyMuPDF, header/footer stripping, version
chain, PUA glyph cleanup), `src/ingestion/chunker.py` (font-based heading
detection + regex fallback, stub-merging), `src/retrieval/index.py` (version/
source/min_score filters, scores), `src/workflows/rag.py` (CLI flags),
`src/evaluations/test_rag.py` (`to_pages` adapter), `requirements.txt`
(`pymupdf`).

**Bugs fixed during verification:** `_page_spans` fusing adjacent lines (no
separator); `is_stub` threshold too aggressive (merged real short sections);
PyMuPDF hiding custom `/DocumentVersion` metadata (now read via xref); PUA
glyphs crashing the Windows GBK console (now stripped). All covered by tests.

### Phase 2 — Embedding model + single Qdrant store (2026-12-20, uncommitted)

Answered the two open questions (change embedding? change vector DB?). Both
must be free and local — confidential HKMA docs never leave the machine.

**Decisions:**
- **Embedding → `mxbai-embed-large-v1`** (sentence-transformers/torch, 1024-dim,
  512-token context), replacing `all-MiniLM-L6-v2` (ONNX, 384-dim). The mxbai
  **query-instruction prefix** is applied to queries only.
- **Vector store → Qdrant (local persisted mode)** as the **single** store.
  Chroma was dropped. At 133 chunks retrieval quality is a tie (both do cosine
  nearest-neighbour on the same embeddings); Qdrant was chosen for its **hybrid
  search** (dense + BM25, useful for exact regulatory terms) and clean
  local→server upgrade path.
- **Chunk size unchanged** (200 / 30) to isolate the trial variable.

**Files:** `src/retrieval/index.py` (mxbai `local_model`, `embed_documents`/
`embed_query`, Qdrant `build_index`/`retrieve` with UUID IDs, filters, 0–1
score, completion marker), `src/workflows/rag.py` (single store, no `--store`
flag), `src/evaluations/test_rag.py` (store tests rewritten for Qdrant),
`requirements.txt` (`chromadb` removed; `qdrant-client` + `sentence-transformers`
added). `src/retrieval/qdrant_store.py` was folded into `index.py` and deleted.

**Bug fixed:** the old Chroma collection defaulted to L2 distance while the
score helper assumed cosine, so every score read `0.00`. Qdrant uses cosine
directly; scores are now correct.

## The version status model

Every chunk carries `document_version`, `version_date`, and `version_status`.
Banner- and filename-derived versions are heuristic and flagged for human review.

| `version_status` | Meaning | Reviewer action |
|------------------|---------|-----------------|
| `pdf_metadata_unverified` | Read from PDF `/DocumentVersion` metadata. | Verify the metadata is authoritative. |
| `banner_extracted` | Read from the page-1 banner (e.g. "V.1 - 19.03.10"). | Verify against the document. |
| `filename_inferred` | Inferred from the filename (e.g. `CG-5v1.pdf`). | Verify; weakest signal. |
| `unknown` | No version could be determined. | Establish version manually. |

## How to run

The CLI self-configures UTF-8 output, so no `PYTHONUTF8` env var is needed —
retrieved text (curly quotes, etc.) renders correctly on a default Windows GBK
console. (If you ever hit a `UnicodeEncodeError` from another tool, set
`PYTHONUTF8=1`, but the `rag` CLI itself does not need it.)

### 1. Setup (one-time)

```powershell
# Python 3.12 is required (torch/sentence-transformers need 3.12 wheels).
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
#    ^ first run downloads torch (~2 GB). First index build downloads the mxbai
#      model (~2.7 GB). Internet needed once; cached afterwards.
```

### 2. Add data

Place approved, **text-based** (not scanned) PDFs in `data\` (gitignored; never
commit). Nested folders are searched. `CG-5v1.pdf` / `CG-5v2.pdf` filenames help
version inference; the page-1 banner is the primary version source.

### 3. Build the index

```powershell
.\.venv\Scripts\python.exe -m src.workflows.rag index
#    ^ persists in .index\ by default. Use --index <path> for a custom location.
```

### 4. Search (retrieval — fully local, no LLM, no API key)

```powershell
.\.venv\Scripts\python.exe -m src.workflows.rag search "disclosure requirements" --version V2 --limit 3
#    Flags: --source <file>  --version <V1|V2>  --min-score <0-1>  --limit <n>
```

### 5. Run the tests

```powershell
.\.venv\Scripts\python.exe -m unittest src.evaluations.test_rag
#    ^ pytest is not installed; use unittest. Expect 18/18 pass.
```

### Rebuild after code/data changes

An index does **not** auto-update when ingestion code or `data/` changes —
remove the index dir and rebuild (the build command refuses to overwrite):

```powershell
Remove-Item -Recurse -Force .index
.\.venv\Scripts\python.exe -m src.workflows.rag index
```

## Results

All checks on the two real CG-5 PDFs (v1, v2), Python 3.12.

| Check | Result |
|-------|--------|
| Unit tests | **18 / 18 pass** |
| Chunks indexed | 133 total (V1 = 61, V2 = 72) |
| Version status | All 133 chunks `banner_extracted` (zero "unknown") |
| Repeating-header pollution | 0 chunks contain "Supervisory Policy Manual" |
| `--version V1` / `--version V2` | Returns only that version's evidence |
| `--source <file>` | Returns only that source |
| `--min-score` cutoff | Enforced; weak matches dropped |
| Similarity score | Printed per result (0.68–0.73 for relevant passages) |

## What is gitignored

| Path | Why |
|------|-----|
| `.venv/` | Machine-specific binaries; each user builds their own. |
| `data/` | Confidential HKMA source PDFs; must not be committed. |
| `.index/`, `.qindex/` | Built index artefacts; each user rebuilds from their own `data/`. |

## Known minor issues (non-blocking)

- `import fitz` raises a `FutureWarning` (PyMuPDF deprecating the `fitz` alias
  in favour of `import pymupdf`). Functionality is unaffected.
- `onnxruntime` is no longer used (mxbai uses torch); the Python-3.12
  constraint is kept as a safety margin.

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

## Still open

- **Hybrid search** (dense + BM25) — Qdrant supports it; candidate once the
  baseline is judged. Exact regulatory terms ("section 52(ba)", "BDR") can get
  diluted in pure-semantic search.
- **Qdrant server mode** — if the team wants one shared index across members.
- **Chunk-size experiment** (200 vs ~400) as a separate measured change.
- **Chunking scope** — currently PDF-only; other formats (HTML, DOCX) would each
  need their own span extractor.
- **Optional cleanups**: `import fitz` → `import pymupdf`; relax the
  Python-3.12 constraint once `onnxruntime` is confirmed unused.

## Agent handoff — how to pick up this work

For a fresh AI agent (or new collaborator). Complements the persistent memory
files `rag-wip-handoff.md` and `rag-project-overview.md` in the user's `.claude`
memory directory.

**Branch and state (2026-12-20):** `daniel_rag_embed_vector_retri`. Phase 2
(embedding + single Qdrant store) is **implemented and tested (18/18 pass) but
uncommitted** — Daniel handles commit/push. Phase 1 is committed. `.index/` is
gitignored; a stale local `.index/` (old MiniLM/Chroma build) **must be
rebuilt** — it is incompatible with the new mxbai/Qdrant setup. `.venv/` is
Python 3.12 (required).

**Module map:**

| Path | Responsibility |
|------|----------------|
| `src/ingestion/pdf.py` | PyMuPDF layout-aware extraction → `(source, page, text, spans)`; header/footer stripping; version chain; PUA cleanup |
| `src/ingestion/chunker.py` | `section_chunks()` — font-based heading detection + regex fallback; stub-merging; 200/30 windows |
| `src/retrieval/index.py` | `local_model` (mxbai), `embed_documents`/`embed_query`, Qdrant `build_index`/`retrieve` (with `source`/`version`/`min_score`, 0–1 score, completion marker); constants |
| `src/agents/summarise.py` | OpenAI cited summary; requires `--send-to-openai` consent gate |
| `src/workflows/rag.py` | CLI: `index`, `search`, `ask` subcommands |
| `src/evaluations/test_rag.py` | Test suite (18 tests); `to_pages()` adapts fixtures to the spans contract |

**Provenance contract (must preserve):** every chunk carries `source`, `page`,
`end_page`, `section`, `section_status` (`inferred`/`fallback`),
`document_version`, `version_date`, `version_status`
(`pdf_metadata_unverified`/`banner_extracted`/`filename_inferred`/`unknown`).
Heuristic sections and versions are flagged **unverified** — this human-review
gate is a project requirement (per `AGENTS.md`) and must not be removed.

**Environment gotchas:** Git Bash has no `python`/`git`/`ls`/`grep`/`cat`/`rm`
on PATH — use `.venv/Scripts/python.exe` and `/c/Program Files/Git/cmd/git.exe`.
Windows console is GBK; set `PYTHONUTF8=1` on `UnicodeEncodeError`. Qdrant's
local client leaves a `.lock` on Windows — in tests use
`tempfile.TemporaryDirectory(ignore_cleanup_errors=True)`, and retry
`shutil.rmtree` with sleeps when cleaning real index dirs.

**Conventions:** keep changes small and complete; ask before creating new
files/folders; never commit secrets or confidential docs (`data/`, `.venv/`,
`.index/` are gitignored); preserve the human-review gates; treat the repo as
formal public documentation; run the test suite after any ingestion or retrieval
change.
