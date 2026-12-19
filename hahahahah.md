# RAG Layout-Aware Ingestion — Work Summary

Internal summary of the layout-aware RAG ingestion work on branch
`daniel_rag_embed_vector_retri`. Intended to brief collaborators on what changed,
why, and how to run it. Not a substitute for the public `README.md`.

## Goal

Upgrade the RAG ingestion pipeline from flat-text regex heuristics to
**layout-aware** PDF parsing, so section detection and version extraction are
more reliable for HKMA supervisory documents (e.g. CG-5 v1 and v2). A trial run
on the two real CG-5 PDFs had exposed three weaknesses, all inside the four
areas of this work (chunking, embedding, vector DB, RAG):

1. **Empty heading-stub chunks** ranked above real content — the regex chunker
   emitted near-empty chunks when a heading was followed immediately by another
   heading or a page break.
2. **Repeating page headers/footers** ("Supervisory Policy Manual / CG-5 …")
   polluted every chunk's text and embedding.
3. **Version was "unknown"** for both PDFs — the V.1/V.2 label sits in the
   page-1 banner, not PDF metadata, so the system could not identify or scope by
   version.

The fix: read font size, weight and position (not just flat text) via PyMuPDF,
strip repeating headers at the source, extract the version from the page-1
banner, and add version-scoped retrieval with similarity scores.

## What changed, by file

| File | Change |
|------|--------|
| `src/ingestion/pdf.py` | Switched `pypdf` → **PyMuPDF (`fitz`)**. `read_pages()` now emits `(source, page, text, spans)` where each span carries `{text, size, bold, bbox, line_y}`. Added repeating-header/footer stripping by vertical position, Private-Use-Area glyph cleanup, and a version chain: PDF `/DocumentVersion` metadata → page-1 banner → filename → unknown. |
| `src/ingestion/chunker.py` | `section_chunks()` now consumes layout spans. Headings detected by font (bold + size ≥ 13) with the regex `heading()` kept as a fallback. Heading-only stubs (no body) are folded into the next section instead of emitting empty chunks. |
| `src/retrieval/index.py` | `retrieve()` gained `source`, `version`, `min_score` filters (Chroma `where` metadata filters). Cosine distance normalised to a 0–1 similarity score. `None` metadata values filtered (Chroma rejects them). |
| `src/workflows/rag.py` | `search` and `ask` subcommands gained `--source`, `--version`, `--min-score`. Output now shows the version-status label and similarity score per result. |
| `src/evaluations/test_rag.py` | Added a `to_pages()` helper that adapts the old 3-tuple test fixtures to the new 4-tuple spans contract. Existing test intent preserved. |
| `requirements.txt` | Added `pymupdf>=1.24,<2`. `pypdf` is retained as a test-only dependency (synthetic PDF fixtures use `PdfWriter`). |

## The version status model

Every chunk now carries `document_version`, `version_date`, and
`version_status`. As with section labels, banner- and filename-derived versions
are heuristic and flagged for human review.

| `version_status` | Meaning | Reviewer action |
|------------------|---------|-----------------|
| `pdf_metadata_unverified` | Read from PDF `/DocumentVersion` metadata. | Verify the metadata is authoritative. |
| `banner_extracted` | Read from the page-1 banner (e.g. "V.1 - 19.03.10"). | Verify against the document. |
| `filename_inferred` | Inferred from the filename (e.g. `CG-5v1.pdf`). | Verify; weakest signal. |
| `unknown` | No version could be determined. | Establish version manually. |

## Bugs found and fixed during verification

The original implementation had four latent defects, all fixed and covered by
the test suite:

| # | Defect | Fix |
|---|--------|-----|
| 1 | `_page_spans` concatenated spans with no separator, fusing adjacent lines. Token counts were artificially low, so the stub-merging logic misclassified real sections as stubs. | Append a line break to the last span of each line in `_page_spans`. |
| 2 | `is_stub` used a total-token threshold of 8, so a section with real-but-short body (e.g. 5 tokens) was merged into the next section, losing its heading boundary. | `is_stub` now measures body tokens excluding the heading line; only near-zero body (< `MIN_SECTION_TOKENS`, now 2) is treated as a stub. A section with any real body keeps its heading. |
| 3 | PyMuPDF's `doc.metadata` exposes only the standard 14 info fields, so a custom `/DocumentVersion` key was invisible — version-from-metadata always failed. | `_version_from_metadata` now reads the trailer's `/Info` xref directly via `doc.xref_get_key` to recover custom keys. |
| 4 | CG-5 PDFs contain Private-Use-Area glyphs (U+F06C, U+F0D8) from custom fonts; these crashed the Windows GBK console and added embedding noise. | New `_clean_text` helper replaces U+E000–U+F8FF with spaces during span extraction. |

## Verification results

All checks run against the two real CG-5 PDFs (v1, v2), Python 3.12.

| Check | Result |
|-------|--------|
| Unit tests (`python -m unittest src.evaluations.test_rag`) | **20 / 20 pass** |
| Chunks indexed | 133 total (V1 = 61, V2 = 72) |
| Version status | All 133 chunks `banner_extracted` (zero "unknown") |
| Repeating-header pollution | 0 chunks contain "Supervisory Policy Manual" |
| `--version V1` filter | Returns only V1 evidence |
| `--version V2` filter | Returns only V2 evidence |
| `--source <file>` filter | Returns only that source |
| `--min-score` cutoff | Enforced; weak matches dropped |
| Similarity score | Printed per result |

## How to run (fresh environment)

A collaborator cloning the branch recreates their own environment. The `.venv/`,
`data/`, and `.index/` folders are gitignored and are **not** shared via Git.

```powershell
# 1. Create a virtual environment. Python 3.12 is required:
#    onnxruntime (used by Chroma's MiniLM embedding) has no wheel for 3.13/3.15.
py -3.12 -m venv .venv

# 2. Install dependencies (pymupdf is now declared, so this succeeds).
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 3. Place approved, text-based PDFs in data\ (nested folders are searched).
#    The real HKMA CG-5 PDFs are confidential and must NOT be pushed to GitHub.

# 4. Build the index.
.\.venv\Scripts\python.exe -m src.workflows.rag index

# 5. Search. Use --source / --version / --min-score to scope results.
.\.venv\Scripts\python.exe -m src.workflows.rag search "disclosure requirements" --version V2 --limit 3
```

If output hits a `UnicodeEncodeError` on Windows (GBK console), run with UTF-8
mode first: `set PYTHONUTF8=1` (cmd) or `$env:PYTHONUTF8=1` (PowerShell).

## What is intentionally not shared

| Path | Why it is gitignored |
|------|----------------------|
| `.venv/` | Machine-specific binaries and absolute paths; each user builds their own. |
| `data/` | Contains confidential HKMA source PDFs; must not be committed. |
| `.index/` | A built artefact; each user rebuilds it from their own `data/`. |

## Known minor issues (non-blocking)

- `import fitz` raises a `FutureWarning`: PyMuPDF is deprecating the `fitz`
  alias in favour of `import pymupdf`. Functionality is unaffected; a future
  cleanup can switch the import.
- Chroma emits `DeprecationWarning`s about `EmbeddingFunction` config methods.
  These are library-side and do not affect behaviour.

## Further discuss

- Do we need to change Embedding model?
- Do we need to change vector DB?
- For Chunking, are we only focus on PDF?

# Next Step, alternative method

## Embedding model

Current: `all-MiniLM-L6-v2` via ONNX on CPU — 384-dim, 256-token chunks, runs
fully local, no data leaves the machine. This matters because the source docs
are confidential HKMA material.

The real trade-off is **local-private vs. quality**:

| Option | Pros | Cons |
|--------|------|------|
| `all-MiniLM-L6-v2` (current) | Local, private, fast, tiny | 256-token cap clips long clauses; English-generic; weaker on legal phrasing |
| `bge-base-en-v1.5` / `gte-base` | Local, private, better retrieval scores than MiniLM | Larger (109M vs 22M params), slower on CPU, 512-token cap |
| `bge-m3` | Local, multilingual, 8192-token context (no clipping), strong on long docs | Heavy; slow on CPU without GPU |
| OpenAI `text-embedding-3-small` | Best quality, 8192 tokens, no local infra | Sends text to an external service — requires a consent gate (like the existing `ask --send-to-openai`) |

Two questions that drive the pick:

1. Is keeping data local a **hard requirement**, or is an API embedding acceptable
   with a consent gate (the same pattern already used for OpenAI summarisation)?
2. Is the 256-token limit actually hurting? Chunks are 200 tokens by design, so
   MiniLM's cap is not biting yet. The bigger quality lever may be the model's
   legal-domain weakness, not its size.

Lean: if local-only is the rule, `bge-base-en-v1.5` is the natural upgrade —
same local/private posture, measurable quality gain, 512-token headroom. If an
API is acceptable, `text-embedding-3-small` is a bigger jump but reintroduces
the "do not send confidential text out" gate.

## Vector DB

Current: Chroma (persistent, local SQLite-backed), with filtered `retrieve()`
using `where` clauses for `source`/`version` and cosine distance → similarity
score. Qdrant was trialed then removed to keep one clean path.

| Option | Best for | Trade-off |
|--------|----------|-----------|
| **Chroma** (current) | Small scale, zero-infra, single-machine | Metadata filtering is basic; weaker relevance tuning; less mature ops |
| **Qdrant** (local) | Richer filtering, hybrid search (vector + keyword), better scoring | Heavier; already removed once — re-adding is a deliberate decision |
| **Qdrant** (Docker/server) | Multi-user, shared index across groupmates | Needs a running server; more setup friction |
| **FAISS** (`faiss-cpu`) | Pure speed at scale, minimal footprint | All metadata handling is DIY; no built-in persistence/filtering |
| **LanceDB** | Local, file-based, good metadata + hybrid, lighter than Chroma | Smaller community; newer |

The deciding question: does the group need **hybrid search** (vector + keyword /
BM25)? Regulatory retrieval often benefits — exact terms like "section 52(ba)"
or "BDR" can get diluted in pure-semantic search. Chroma added hybrid support
recently but it is still rough; Qdrant and LanceDB do it more cleanly.

Lean: at this scale (133 chunks, not 133k), **Chroma is still the right
default**. The reason to switch would be a concrete need (hybrid search, shared
server, better filtering), not an abstract "Chroma is weak." Version/source
filtering already works; revisit Qdrant only if hybrid search is judged worth
the complexity.

## Agent handoff — how to pick up this work

This section is written for a fresh AI agent (or new collaborator) who has not
seen prior sessions. Read this first; it tells you where the work stands and
what to do next. It complements the persistent memory files
`rag-wip-handoff.md` and `rag-project-overview.md` in the user's `.claude`
memory directory.

### Project, in one paragraph

A human-in-the-loop prototype to help reviewers track **regulatory change** for
HKMA supervisory documents. The RAG pipeline ingests text-based PDFs (e.g. CG-5
v1 and v2), chunks them section-aware, embeds with a local model, stores in a
local vector DB, and retrieves cited passages via a CLI. It assists reviewers;
it does not make regulatory decisions. Source PDFs are **confidential** and must
never be committed (`data/` is gitignored).


### Branch and state (as of 2026-12-19)

- Branch: `daniel_rag_embed_vector_retri`. The layout-aware ingestion work is
  **implemented, tested (20/20 pass), and committed/pushed**.
- `.index/` is gitignored; each user rebuilds it locally from `data/` via
  `python -m src.workflows.rag index`. A stale index must be rebuilt to match
  the current code (see "Stale index" note below).
- `.venv/` is Python 3.12 — **3.12 is required** because `onnxruntime` (used by
  Chroma's MiniLM embedding) has no wheel for 3.13/3.15.

### Module map

| Path | Responsibility |
|------|----------------|
| `src/ingestion/pdf.py` | PyMuPDF layout-aware extraction → `(source, page, text, spans)`; header/footer stripping; version chain; PUA cleanup |
| `src/ingestion/chunker.py` | `section_chunks()` — font-based heading detection + regex fallback; stub-merging; 200-token/30-overlap windows |
| `src/retrieval/index.py` | `build_index` (Chroma), `retrieve` (with `source`/`version`/`min_score`), `validate_index`, `local_model` |
| `src/agents/summarise.py` | OpenAI cited summary; requires `--send-to-openai` consent gate |
| `src/workflows/rag.py` | CLI: `index`, `search`, `ask` subcommands |
| `src/evaluations/test_rag.py` | Test suite (20 tests); `to_pages()` adapts fixtures to the spans contract |

### Provenance contract (must preserve)

Every chunk carries: `source`, `page`, `end_page`, `section`, `section_status`
(`inferred`/`fallback`), `document_version`, `version_date`, `version_status`
(`pdf_metadata_unverified`/`banner_extracted`/`filename_inferred`/`unknown`).
Heuristic sections and versions are flagged **unverified** — this human-review
gate is a project requirement (per `AGENTS.md`) and must not be removed.

### Environment gotchas

- Git Bash on this machine has **no `python`/`git`/`ls`/`grep`/`cat`/`rm` on
  PATH**. Use `.venv/Scripts/python.exe` for Python and
  `/c/Program Files/Git/cmd/git.exe` for git (or run commands in PowerShell).
- `pytest` is not installed; run tests with
  `python -m unittest src.evaluations.test_rag`.
- Windows console is GBK by default; if output raises `UnicodeEncodeError`, set
  `PYTHONUTF8=1` first. PUA glyphs are stripped at ingestion, so most queries
  are fine.
- `import fitz` raises a harmless `FutureWarning` (PyMuPDF deprecating the
  alias); a future cleanup can switch to `import pymupdf`.

### What is done (do not redo)

- Layout-aware PyMuPDF ingestion with header/footer stripping and version
  banner extraction.
- Stub-merging chunker (heading-only sections fold into the next).
- `retrieve()` with `source`/`version`/`min_score` filters and similarity score.
- CLI `--source`/`--version`/`--min-score` flags with version-status + score
  labels.
- `pymupdf` declared in `requirements.txt`.
- Verified end-to-end: 133 chunks, all `banner_extracted`, 0 header leaks,
  filters/scores working.

### What is open / next (pick up here)

1. **Embedding model** — decide local-only (`bge-base-en-v1.5` is the natural
   upgrade) vs. API-with-consent (`text-embedding-3-small`). See the
   "Embedding model" section above. The deciding question is whether keeping
   data local is a hard requirement.
2. **Vector DB** — Chroma is the current default and is adequate at this scale.
   Revisit Qdrant/LanceDB only if hybrid search (vector + keyword) is wanted.
   See the "Vector DB" section above.
3. **Chunking scope** — currently PDF-only. Consider whether other input
   formats (HTML notices, DOCX consultation drafts, plain text) are in scope;
   the layout-aware approach generalises but each format needs its own span
   extractor.
4. **Optional cleanups** (non-blocking): switch `import fitz` → `import pymupdf`
   to clear the FutureWarning; add a font/size-based heading test (current tests
   lean on the regex fallback via `to_pages`).

### Stale index note

`.index/` is a one-time build from the PDFs; it does **not** auto-update when
ingestion code changes. If `pdf.py`/`chunker.py` are modified, rebuild before
testing retrieval or the index will mismatch the code:

```powershell
Remove-Item -Recurse -Force .index   # the build command refuses to overwrite
.\.venv\Scripts\python.exe -m src.workflows.rag index
```

### Conventions to follow

- Keep changes small and complete; ask before creating new files/folders.
- Never commit secrets or confidential source documents (`data/`, `.venv/`,
  `.index/` are gitignored).
- Preserve the human-review gates: heuristic sections/versions stay flagged
  unverified.
- Treat the repo as formal public documentation.
- Run `python -m unittest src.evaluations.test_rag` after any ingestion or
  retrieval change; report any checks that could not run.