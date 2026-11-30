from pathlib import Path

import chromadb
from chromadb.config import Settings
from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2
from tokenizers import Tokenizer

from src.ingestion.pdf import read_pages

COLLECTION = "regulatory_documents"
CHUNK_TOKENS = 200
OVERLAP_TOKENS = 30


def local_model():
    model = ONNXMiniLM_L6_V2(preferred_providers=["CPUExecutionProvider"])
    model(["Initialize the local embedding model."])
    tokenizer = Tokenizer.from_str(model.tokenizer.to_str())
    tokenizer.no_truncation()
    tokenizer.no_padding()
    return model, tokenizer


def chunks(text, tokenizer):
    offsets = tokenizer.encode(text, add_special_tokens=False).offsets
    start = 0
    while start < len(offsets):
        end = min(start + CHUNK_TOKENS, len(offsets))
        yield text[offsets[start][0]:offsets[end - 1][1]]
        if end == len(offsets):
            break
        start = end - OVERLAP_TOKENS


def build_index(documents: Path, index_path: Path):
    if index_path.exists():
        raise ValueError(f"Index path already exists: {index_path}. Choose a new path.")

    pages, empty_pages = read_pages(documents)
    model, tokenizer = local_model()
    client = chromadb.PersistentClient(
        path=str(index_path), settings=Settings(anonymized_telemetry=False)
    )
    collection = client.create_collection(
        name=COLLECTION,
        embedding_function=model,
        metadata={"complete": False},
    )
    texts, metadata, ids = [], [], []
    for source, page_number, text in pages:
        for chunk in chunks(text, tokenizer):
            ids.append(str(len(ids)))
            texts.append(chunk)
            metadata.append({"source": source, "page": page_number})
    if not texts:
        raise ValueError("The PDF text did not produce any indexable chunks.")

    for start in range(0, len(texts), 100):
        collection.add(
            ids=ids[start:start + 100],
            documents=texts[start:start + 100],
            metadatas=metadata[start:start + 100],
        )
    collection.modify(metadata={"complete": True})
    return len(texts), empty_pages


def retrieve(index_path: Path, question: str, limit: int):
    if not index_path.is_dir():
        raise ValueError(f"Index not found: {index_path}. Run the index command first.")
    if not question.strip():
        raise ValueError("The question must not be empty.")
    if limit < 1:
        raise ValueError("The number of results must be at least 1.")

    model, tokenizer = local_model()
    if len(tokenizer.encode(question).ids) > 256:
        raise ValueError("The question exceeds the local embedding model's 256-token limit.")
    client = chromadb.PersistentClient(
        path=str(index_path), settings=Settings(anonymized_telemetry=False)
    )
    collection = client.get_collection(name=COLLECTION, embedding_function=model)
    if not collection.metadata or not collection.metadata.get("complete"):
        raise ValueError("The index is incomplete. Build a new index in another directory.")
    result = collection.query(
        query_texts=[question], n_results=min(limit, collection.count())
    )
    return [
        {"text": text, "source": meta["source"], "page": meta["page"]}
        for text, meta in zip(result["documents"][0], result["metadatas"][0])
    ]
