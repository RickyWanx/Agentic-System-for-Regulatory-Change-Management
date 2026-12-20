"""Embed, index and retrieve source evidence with a local Qdrant vector store.

The embedding model is ``mxbai-embed-large-v1`` via sentence-transformers (torch)
— free, local, 1024-dim, 512-token context. Document contents and queries never
leave this machine. Qdrant runs in **local persisted mode**
(``QdrantClient(path=...)``): no server, no egress. A separate marker collection
records whether a build finished, so a half-built index cannot be queried.

``build_index`` and ``retrieve`` are the public surface consumed by the CLI
(``src.workflows.rag``) and the summariser (``src.agents.summarise``).
"""
from pathlib import Path
import uuid

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels
from sentence_transformers import SentenceTransformer

from src.ingestion.chunker import section_chunks
from src.ingestion.pdf import read_pages

COLLECTION = "regulatory_documents"
# Stores only the build-complete marker. A tiny separate collection avoids
# mixing scalar metadata with the completion flag and survives a partial build.
MARKER_COLLECTION = "index_status"
CHUNK_TOKENS = 200
OVERLAP_TOKENS = 30
# mxbai-embed-large-v1 maximum sequence length (was 256 for MiniLM). Kept as a
# named constant so the query-length gate is explicit.
MAX_QUERY_TOKENS = 512
# mxbai-embed-large-v1 is trained with this prefix on queries (not documents).
# Applying it to the question only — never to indexed passages — measurably
# improves retrieval quality. See the model card.
QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "
EMBEDDING_MODEL = "mixedbread-ai/mxbai-embed-large-v1"


class LocalEmbeddingFunction:
    """Callable wrapper around the sentence-transformers model.

    ``model(texts)`` returns a list of embedding vectors. mxbai needs a query
    prefix on queries only; documents are embedded through this adapter (no
    prefix) and queries are pre-embedded via :func:`embed_query`. The plain
    callable contract also serves the test fakes.
    """

    def __init__(self, model):
        self._model = model

    def __call__(self, input):
        return self._model.encode(input, convert_to_numpy=True).tolist()


def local_model():
    """Load the shared local embedding model and its fast tokenizer.

    Returns ``(model, tokenizer)`` where ``model`` is a callable
    (``model(texts)`` → list of embedding vectors) and ``tokenizer`` is a
    ``tokenizers.Tokenizer`` (no truncation/padding) used by the chunker for
    offset-based tokenisation.

    The first call downloads the model (~2.7 GB) and caches it locally; it
    needs internet once. Documents and queries stay on this machine.
    """
    st = SentenceTransformer(EMBEDDING_MODEL)
    # Warm the model so the first real embedding isn't paying load cost inside a
    # timing-sensitive path, and surface any load failure early.
    st.encode(["Initialize the local embedding model."])
    # sentence_transformers wraps a HF fast tokenizer; expose the underlying
    # tokenizers.Tokenizer so the chunker can read offsets. mxbai (BERT-family)
    # ships a fast tokenizer, so this is present.
    tokenizer = st.tokenizer.backend_tokenizer
    tokenizer.no_truncation()
    tokenizer.no_padding()
    return LocalEmbeddingFunction(st), tokenizer


def embed_documents(model, texts):
    """Embed indexed passages. mxbai documents take no query-instruction prefix."""
    return model(texts)


def embed_query(model, question):
    """Embed a search question with mxbai's query-instruction prefix applied."""
    return model([QUERY_INSTRUCTION + question])[0]


def _client(index_path: Path) -> QdrantClient:
    index_path.parent.mkdir(parents=True, exist_ok=True)
    return QdrantClient(path=str(index_path))


def _collection_exists(client: QdrantClient, name: str) -> bool:
    try:
        client.get_collection(collection_name=name)
        return True
    except Exception:
        return False


def _is_complete(client: QdrantClient) -> bool:
    try:
        record, _ = client.scroll(
            collection_name=MARKER_COLLECTION,
            limit=1,
            with_payload=True,
            with_vectors=False,
        )
    except Exception:
        return False
    return bool(record) and record[0].payload.get("complete") is True


def build_index(documents: Path, index_path: Path):
    if index_path.exists():
        raise ValueError(f"Index path already exists: {index_path}. Choose a new path.")

    pages, empty_pages, document_metadata = read_pages(documents)
    model, tokenizer = local_model()
    texts, payloads = [], []
    for chunk, provenance in section_chunks(pages, tokenizer, CHUNK_TOKENS, OVERLAP_TOKENS):
        provenance.update(document_metadata[provenance["source"]])
        # Strip None metadata values so provenance is uniform.
        provenance = {key: value for key, value in provenance.items() if value is not None}
        texts.append(chunk)
        payloads.append({"text": chunk, **provenance})

    if not texts:
        raise ValueError("The PDF text did not produce any indexable chunks.")

    index_path.mkdir(parents=True, exist_ok=False)
    client = _client(index_path)
    # Derive dimensionality from the model so this works for mxbai (1024) or a
    # test fake without hard-coding.
    dim = len(embed_documents(model, [texts[0]])[0])
    client.create_collection(
        collection_name=COLLECTION,
        vectors_config=qmodels.VectorParams(size=dim, distance=qmodels.Distance.COSINE),
    )
    client.create_collection(
        collection_name=MARKER_COLLECTION,
        vectors_config=qmodels.VectorParams(size=1, distance=qmodels.Distance.COSINE),
    )

    # Embed in batches, then upsert. Points are built with their real vector
    # (qdrant-client validates and rejects null vectors), so a partial failure
    # leaves no half-built points.
    for start in range(0, len(texts), 100):
        batch_texts = texts[start:start + 100]
        batch_payloads = payloads[start:start + 100]
        vectors = embed_documents(model, batch_texts)
        points = [
            qmodels.PointStruct(id=str(uuid.uuid4()), vector=vector, payload=batch_payloads[offset])
            for offset, vector in enumerate(vectors)
        ]
        client.upsert(collection_name=COLLECTION, points=points)

    client.upsert(
        collection_name=MARKER_COLLECTION,
        points=[qmodels.PointStruct(id=str(uuid.uuid4()), vector=[0.0], payload={"complete": True})],
    )
    client.close()

    warnings = [f"No text extracted from {page}; check for scans or blank pages." for page in empty_pages]
    for source in document_metadata:
        source_chunks = [item for item in payloads if item["source"] == source]
        if not source_chunks:
            warnings.append(f"No indexable text from {source}.")
            continue
        if any(item["section_status"] == "inferred" for item in source_chunks):
            warnings.append(f"Section headings in {source} are heuristic; verify them against the PDF.")
        if any(item["section_status"] == "fallback" for item in source_chunks):
            warnings.append(f"Some text in {source} has no detected section; page-based fallback was used.")
        version_status = document_metadata[source]["version_status"]
        if version_status == "unknown":
            warnings.append(f"Document version is unknown for {source}.")
        elif version_status == "filename_inferred":
            warnings.append(f"Document version for {source} is inferred from the filename; verify it.")
        elif version_status == "banner_extracted":
            warnings.append(f"Document version for {source} is read from the page banner; verify it.")
        else:
            warnings.append(f"Document version in {source} comes from unverified PDF metadata.")
    return len(payloads), warnings


def retrieve(index_path: Path, question: str, limit: int, *, source=None, version=None, min_score=None):
    if not index_path.is_dir():
        raise ValueError(f"Index not found: {index_path}. Run the index command first.")
    if not question.strip():
        raise ValueError("The question must not be empty.")
    if limit < 1:
        raise ValueError("The number of results must be at least 1.")

    client = _client(index_path)
    try:
        if not _collection_exists(client, COLLECTION) or not _is_complete(client):
            raise ValueError("The index is incomplete or missing. Build a new index in another directory.")
        model, tokenizer = local_model()
        if len(tokenizer.encode(question).ids) > MAX_QUERY_TOKENS:
            raise ValueError(
                f"The question exceeds the local embedding model's {MAX_QUERY_TOKENS}-token limit."
            )
        count = client.count(collection_name=COLLECTION, exact=True).count
        # Over-fetch so a min_score cutoff can still return up to ``limit`` results.
        fetch = min(limit * 4, count) if min_score is not None else min(limit, count)
        fetch = max(fetch, 1)
        query_vector = embed_query(model, question)
        result = client.query_points(
            collection_name=COLLECTION,
            query=query_vector,
            limit=fetch,
            query_filter=_metadata_filter(source, version),
            with_payload=True,
            with_vectors=False,
        ).points
    finally:
        client.close()

    evidence = []
    for point in result:
        payload = dict(point.payload)
        text = payload.pop("text", "")
        score = _to_score(point.score)
        if min_score is not None and score is not None and score < min_score:
            continue
        evidence.append({"text": text, "score": score, **payload})
        if len(evidence) >= limit:
            break
    return evidence


def _metadata_filter(source, version):
    """Build a Qdrant ``Filter`` from source/version scoping, or None."""
    conditions = []
    if source is not None:
        conditions.append(qmodels.FieldCondition(
            key="source", match=qmodels.MatchValue(value=source)
        ))
    if version is not None:
        conditions.append(qmodels.FieldCondition(
            key="document_version", match=qmodels.MatchValue(value=version)
        ))
    if not conditions:
        return None
    return qmodels.Filter(must=conditions)


def _to_score(score):
    """Normalise Qdrant's cosine score into a 0-1 similarity score.

    With ``Distance.COSINE`` Qdrant returns a similarity-like score (higher is
    closer, ~1 = identical). Clamp into [0, 1]. None if unavailable.
    """
    if score is None:
        return None
    return max(0.0, min(1.0, float(score)))
