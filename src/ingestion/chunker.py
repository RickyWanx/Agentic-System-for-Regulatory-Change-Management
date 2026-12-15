import re


HEADING = re.compile(r"^\s*(\d{1,2}(?:\.\d{1,2}){0,3}\.?)\s+([A-Z][^\n]{1,100}?)\s*$")
PROSE = re.compile(
    r"\b(?:must|shall|should|may|will|can|could|would|is|are|was|were|has|have|had)\b",
    re.IGNORECASE,
)


def heading(line):
    match = HEADING.match(line)
    if not match:
        return None
    title = match.group(2)
    if (
        title.endswith(("!", "?", ";"))
        or re.search(r"\.{2,}\s*\d+\s*$", title)
        or re.match(r"^(?:The|An?|the|an?)\s", title)
        or PROSE.search(title)
        or len(title.split()) > 9
    ):
        return None
    return f"{match.group(1)} {title}"


def section_chunks(pages, tokenizer, chunk_tokens, overlap_tokens):
    """Split inferred sections without losing the PDF pages touched by each chunk."""
    section = None

    def emit(current):
        if current is None:
            return
        text = "".join(part for _, part in current["parts"])
        spans = []
        position = 0
        for page, part in current["parts"]:
            spans.append((position, position + len(part), page))
            position += len(part)
        offsets = tokenizer.encode(text, add_special_tokens=False).offsets
        start = 0
        while start < len(offsets):
            end = min(start + chunk_tokens, len(offsets))
            first, last = offsets[start][0], offsets[end - 1][1]
            chunk_pages = [page for left, right, page in spans if left < last and right > first]
            metadata = {
                "source": current["source"],
                "page": chunk_pages[0],
                "end_page": chunk_pages[-1],
                "section_status": current["status"],
            }
            if current["title"]:
                metadata["section"] = current["title"]
            yield text[first:last], metadata
            if end == len(offsets):
                break
            start = end - overlap_tokens

    previous_source = None
    previous_page = None
    for source, page, text in pages:
        if source != previous_source or (previous_page is not None and page != previous_page + 1):
            yield from emit(section)
            section = None
        elif section and section["status"] == "fallback":
            yield from emit(section)
            section = None
        for line in text.splitlines(keepends=True):
            title = heading(line)
            if title:
                yield from emit(section)
                section = {"source": source, "title": title, "status": "inferred", "parts": []}
            if section is None:
                section = {"source": source, "title": None, "status": "fallback", "parts": []}
            section["parts"].append((page, line))
        if section:
            section["parts"].append((page, "\n"))
        previous_source, previous_page = source, page
    yield from emit(section)
