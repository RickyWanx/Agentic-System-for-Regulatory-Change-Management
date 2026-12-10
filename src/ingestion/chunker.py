Chunking
You can use an existing chunking library, write your own logic, or combine both.

For regulatory documents, I would use structure-aware chunking:

Identify headings or sections.
Group related paragraphs under each heading.
If a section is too large, split it into smaller chunks.
Preserve section and page metadata.
Optionally include a small overlap between adjacent chunks.
Do not assume that one complete section should always equal one chunk. A section could be several pages long and exceed the model’s practical context.

A sensible approach is:

text


Split by section
→ group paragraphs
→ apply maximum chunk size
→ add limited overlap
→ retain section and page metadata
For example:

python


{
    "chunk_id": "doc-001-section-4.2-chunk-1",
    "text": "The institution must report...",
    "document_id": "doc-001",
    "document_version": "2026-01",
    "section": "4.2 Incident reporting",
    "start_page": 12,
    "end_page": 13
}
Existing frameworks provide:

Character-based splitters
Token-based splitters
Recursive splitters
Markdown heading splitters
Semantic splitters
You can start with one of these and wrap it in chunker.py. Later, add custom clause or section logic if generic chunking produces poor retrieval.

