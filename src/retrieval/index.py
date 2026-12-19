from contextlib import closing
from pathlib import Path
import sqlite3

import chromadb
from chromadb.config import Settings
from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2
from tokenizers import Tokenizer

from src.ingestion.chunker import section_chunks
from src.ingestion.pdf import read_pages

COLLECTION = "regulatory_documents"
CHUNK_TOKENS = 200
OVERLAP_TOKENS = 30
CHROMA_TABLES = {
    "migrations", "tenants", "databases", "collections", "collection_metadata",
    "segments", "embeddings", "embedding_metadata", "embeddings_queue", "max_seq_id",
}


def local_model():
    model = ONNXMiniLM_L6_V2(preferred_providers=["CPUExecutionProvider"])
    model(["Initialize the local embedding model."])
    tokenizer = Tokenizer.from_str(model.tokenizer.to_str())
    tokenizer.no_truncation()
    tokenizer.no_padding()
    return model, tokenizer


def build_index(documents: Path, index_path: Path):
    if index_path.exists():
        raise ValueError(f"Index path already exists: {index_path}. Choose a new path.")

    pages, empty_pages, document_metadata = read_pages(documents)
    model, tokenizer = local_model()
    texts, metadata, ids = [], [], []
    for chunk, provenance in section_chunks(pages, tokenizer, CHUNK_TOKENS, OVERLAP_TOKENS):
        provenance.update(document_metadata[provenance["source"]])
        # Chroma rejects None metadata values; store only non-null fields.
        provenance = {key: value for key, value in provenance.items() if value is not None}
        ids.append(str(len(ids)))
        texts.append(chunk)
        metadata.append(provenance)
    if not texts:
        raise ValueError("The PDF text did not produce any indexable chunks.")

    index_path.mkdir(parents=True, exist_ok=False)
    client = chromadb.PersistentClient(
        path=str(index_path), settings=Settings(anonymized_telemetry=False)
    )
    collection = client.create_collection(
        name=COLLECTION,
        embedding_function=model,
        metadata={"complete": False},
    )
    for start in range(0, len(texts), 100):
        collection.add(
            ids=ids[start:start + 100],
            documents=texts[start:start + 100],
            metadatas=metadata[start:start + 100],
        )
    collection.modify(metadata={"complete": True})
    warnings = [f"No text extracted from {page}; check for scans or blank pages." for page in empty_pages]
    for source in document_metadata:
        source_chunks = [item for item in metadata if item["source"] == source]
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
    return len(texts), warnings


def validate_index(index_path: Path):
    database = index_path / "chroma.sqlite3"
    if not database.is_file():
        raise ValueError(f"Index not found: {index_path}. Run the index command first.")
    try:
        with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
            if connection.execute("PRAGMA quick_check(1)").fetchone()[0] != "ok":
                raise ValueError(f"Index database failed integrity check: {index_path}.")
            tables = {
                row[0] for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            if not CHROMA_TABLES.issubset(tables):
                raise ValueError(f"Invalid Chroma index database: {index_path}.")
            row = connection.execute(
                "SELECT m.bool_value FROM collections AS c "
                "LEFT JOIN collection_metadata AS m "
                "ON m.collection_id = c.id AND m.key = 'complete' "
                "WHERE c.name = ?",
                (COLLECTION,),
            ).fetchone()
    except sqlite3.Error as error:
        raise ValueError(f"Cannot read index {index_path}: {error}") from error
    if row is None:
        raise ValueError(f"Index collection not found: {index_path}.")
    if row[0] != 1:
        raise ValueError("The index is incomplete. Build a new index in another directory.")


def retrieve(index_path: Path, question: str, limit: int, *, source=None, version=None, min_score=None):
    if not index_path.is_dir():
        raise ValueError(f"Index not found: {index_path}. Run the index command first.")
    if not question.strip():
        raise ValueError("The question must not be empty.")
    if limit < 1:
        raise ValueError("The number of results must be at least 1.")

    validate_index(index_path)
    model, tokenizer = local_model()
    if len(tokenizer.encode(question).ids) > 256:
        raise ValueError("The question exceeds the local embedding model's 256-token limit.")
    client = chromadb.PersistentClient(
        path=str(index_path), settings=Settings(anonymized_telemetry=False)
    )
    collection = client.get_collection(name=COLLECTION, embedding_function=model)
    if not collection.metadata or not collection.metadata.get("complete"):
        raise ValueError("The index is incomplete. Build a new index in another directory.")

    where = _metadata_filter(source, version)
    # Over-fetch so a min_score cutoff can still return up to ``limit`` results.
    fetch = min(limit * 4, collection.count()) if min_score is not None else min(limit, collection.count())
    fetch = max(fetch, 1)
    result = collection.query(
        query_texts=[question], n_results=fetch, where=where or None
    )
    documents = result["documents"][0]
    metadatas = result["metadatas"][0]
    distances = result.get("distances", [[None] * len(documents)])[0]
    evidence = []
    for text, meta, distance in zip(documents, metadatas, distances):
        score = _to_score(distance)
        if min_score is not None and score is not None and score < min_score:
            continue
        evidence.append({"text": text, "score": score, **meta})
        if len(evidence) >= limit:
            break
    return evidence


def _metadata_filter(source, version):
    conditions = []
    if source is not None:
        conditions.append({"source": source})
    if version is not None:
        conditions.append({"document_version": version})
    if len(conditions) == 1:
        return conditions[0]
    if len(conditions) > 1:
        return {"$and": conditions}
    return None


def _to_score(distance):
    """Normalise Chroma's cosine distance into a 0-1 similarity score.

    Chroma returns cosine *distance* (0 = identical, 2 = opposite). Convert to a
    similarity score (1 = identical, 0 = unrelated). None if unavailable.
    """
    if distance is None:
        return None
    return max(0.0, 1.0 - distance / 2.0)

