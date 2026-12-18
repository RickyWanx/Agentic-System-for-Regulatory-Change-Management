"""Qdrant-backed retrieval store for trial comparison with Chroma.

Keeps the same embedding model (all-MiniLM-L6-v2 via ONNX, CPU) and the same
ingestion/chunking pipeline as the Chroma path. Only the vector store differs.
Qdrant runs in local persisted mode (no server) so document contents and
queries stay on this machine. A completion marker collection records whether a
build finished, mirroring the Chroma path's integrity checks.

The retrieve() return shape matches src.retrieval.index so the CLI and the
summariser can use either store unchanged.
"""
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from src.ingestion.chunker import section_chunks
from src.ingestion.pdf import read_pages
from src.retrieval.index import CHUNK_TOKENS, OVERLAP_TOKENS, local_model

COLLECTION = "regulatory_documents"
# Stores only the build-complete marker. A tiny separate collection avoids
# mixing scalar metadata with the completion flag and survives a partial build.
MARKER_COLLECTION = "index_status"


def _client(index_path: Path) -> QdrantClient:
    index_path.parent.mkdir(parents=True, exist_ok=True)
    return QdrantClient(path=str(index_path))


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
    points = []
    for chunk, provenance in section_chunks(pages, tokenizer, CHUNK_TOKENS, OVERLAP_TOKENS):
        provenance.update(document_metadata[provenance["source"]])
        point_id = str(len(points))
        points.append(qmodels.PointStruct(id=point_id, vector=None, payload={"text": chunk, **provenance}))

    if not points:
        raise ValueError("The PDF text did not produce any indexable chunks.")

    index_path.mkdir(parents=True, exist_ok=False)
    client = _client(index_path)
    client.create_collection(
        collection_name=COLLECTION,
        vectors_config=qmodels.VectorParams(size=384, distance=qmodels.Distance.COSINE),
    )
    client.create_collection(
        collection_name=MARKER_COLLECTION,
        vectors_config=qmodels.VectorParams(size=1, distance=qmodels.Distance.COSINE),
    )

    # Embed in batches using the same local model, then upsert.
    texts = [point.payload["text"] for point in points]
    for start in range(0, len(texts), 100):
        batch = texts[start:start + 100]
        vectors = model(batch)
        for offset, vector in enumerate(vectors):
            points[start + offset].vector = vector
        client.upsert(collection_name=COLLECTION, points=points[start:start + 100])

    client.upsert(
        collection_name=MARKER_COLLECTION,
        points=[qmodels.PointStruct(id="complete", vector=[0.0], payload={"complete": True})],
    )
    client.close()

    warnings = [f"No text extracted from {page}; check for scans or blank pages." for page in empty_pages]
    for source in document_metadata:
        source_chunks = [item for item in points if item.payload["source"] == source]
        if not source_chunks:
            warnings.append(f"No indexable text from {source}.")
            continue
        if any(item.payload["section_status"] == "inferred" for item in source_chunks):
            warnings.append(f"Section headings in {source} are heuristic; verify them against the PDF.")
        if any(item.payload["section_status"] == "fallback" for item in source_chunks):
            warnings.append(f"Some text in {source} has no detected section; page-based fallback was used.")
        if document_metadata[source]["version_status"] == "unknown":
            warnings.append(f"Document version is unknown for {source}.")
        else:
            warnings.append(f"Document version in {source} comes from unverified PDF metadata.")
    return len(points), warnings


def retrieve(index_path: Path, question: str, limit: int):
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
        if len(tokenizer.encode(question).ids) > 256:
            raise ValueError("The question exceeds the local embedding model's 256-token limit.")
        query_vector = model([question])[0]
        result = client.query_points(
            collection_name=COLLECTION,
            query=query_vector,
            limit=limit,
            with_payload=True,
            with_vectors=False,
        ).points
    finally:
        client.close()

    evidence = []
    for point in result:
        payload = dict(point.payload)
        text = payload.pop("text", "")
        evidence.append({"text": text, **payload})
    return evidence


def _collection_exists(client: QdrantClient, name: str) -> bool:
    try:
        client.get_collection(collection_name=name)
        return True
    except Exception:
        return False
