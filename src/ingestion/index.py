"""
Indexing
Indexing normally includes:

Taking each chunk’s text.
Generating an embedding vector.
Storing the vector, original text and metadata in a vector database.
text


Chunk text
→ embedding model
→ numerical vector
→ vector database
Your indexer.py coordinates this:

python


def index_chunks(chunks: list[Chunk]) -> None:
    for chunk in chunks:
        vector = embedding_model.embed(chunk.text)

        vector_store.add(
            id=chunk.chunk_id,
            vector=vector,
            text=chunk.text,
            metadata=chunk.metadata
        )
You do not normally implement the embedding mathematics or vector-database engine yourself.
"""

