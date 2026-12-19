import re

# Body text in the target HKMA supervisory documents is size ~12; headings are
# bold and size ~14-15. A span is treated as a heading candidate when it is bold
# and at least this large.
HEADING_MIN_SIZE = 13.0
# A section whose body (excluding the heading line) has fewer than this many
# tokens is a heading-only stub with no usable body; it is folded into the next
# section instead of being emitted as a near-empty chunk. A section with any
# real body text keeps its heading and is emitted on its own.
MIN_SECTION_TOKENS = 2

# Regex fallback for documents whose font layout is unavailable or unreliable.
# Kept identical to the original heuristic so non-CG-5 PDFs degrade gracefully.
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


def _span_title(span, body_size):
    """Return a section title if ``span`` looks like a heading, else None.

    Layout-driven: a bold span at least ``HEADING_MIN_SIZE`` with a short title.
    Falls back to the regex ``heading`` for documents without usable font info.
    """
    text = span["text"].strip()
    if not text or len(text.split()) > 9:
        return None
    if span.get("bold") and span.get("size", 0) >= HEADING_MIN_SIZE:
        return text
    return heading(text)


def _token_count(text, tokenizer):
    return len(tokenizer.encode(text, add_special_tokens=False).ids)


def section_chunks(pages, tokenizer, chunk_tokens, overlap_tokens):
    """Split inferred sections without losing the PDF pages touched by each chunk.

    ``pages`` is a sequence of ``(source, page_number, text, spans)`` tuples.
    Sections are detected from layout spans (bold, larger font) rather than by
    regex on flat text; the regex ``heading`` is used as a fallback. A section
    whose body is too short to be useful is folded into the following section
    instead of being emitted as an empty stub chunk.
    """
    def new_section(source, title, status):
        return {"source": source, "title": title, "status": status, "parts": []}

    def emit(section):
        if section is None:
            return
        text = "".join(part for _, part in section["parts"])
        if not text.strip():
            return
        spans = []
        position = 0
        for page, part in section["parts"]:
            spans.append((position, position + len(part), page))
            position += len(part)
        offsets = tokenizer.encode(text, add_special_tokens=False).offsets
        start = 0
        while start < len(offsets):
            end = min(start + chunk_tokens, len(offsets))
            first, last = offsets[start][0], offsets[end - 1][1]
            chunk_pages = [page for left, right, page in spans if left < last and right > first]
            metadata = {
                "source": section["source"],
                "page": chunk_pages[0],
                "end_page": chunk_pages[-1],
                "section_status": section["status"],
            }
            if section["title"]:
                metadata["section"] = section["title"]
            yield text[first:last], metadata
            if end == len(offsets):
                break
            start = end - overlap_tokens

    def is_stub(section):
        """True if the section is a heading with no real body to emit.

        Only heading-only sections — a heading followed by no body text at all
        (just whitespace, or immediately another heading / page break) — are
        held back for merger into the next section. A section with any real
        body text keeps its heading and is emitted on its own, even when the
        body is short, so genuine section boundaries are preserved.
        """
        if section is None or not section["parts"]:
            return True
        parts = [part for _, part in section["parts"]]
        if section["title"] is not None and parts:
            # Drop the first part when it is the heading line, so the body is
            # measured without the heading inflating the count.
            first = parts[0].strip()
            if first == section["title"].strip():
                parts = parts[1:]
        body = "".join(parts)
        return _token_count(body, tokenizer) < MIN_SECTION_TOKENS

    def has_body(section):
        """True if the section has any text beyond its heading line.

        A stub with real (if short) body text is emitted as fallback when there
        is no following section to merge it into; only heading-only sections
        with no body at all are dropped.
        """
        if section is None or not section["parts"]:
            return False
        body = "".join(part for _, part in section["parts"])
        return _token_count(body, tokenizer) > 0

    def body_size(spans):
        sizes = [s.get("size", 0) for s in spans if s.get("text", "").strip()]
        if not sizes:
            return 12.0
        return max(set(sizes), key=sizes.count)

    current = None
    previous_source = None
    previous_page = None
    held = None  # a heading-only stub awaiting merger into the next section

    def flush_current():
        """Emit ``current``; if it is a heading-only stub, hold it back to merge
        into the next section instead. Never discards real text."""
        nonlocal current, held
        if current is None:
            return
        if current["title"] is not None and is_stub(current):
            held = current
            current = None
            return
        result = list(emit(current))
        current = None
        for item in result:
            yield item

    def start_section(source, title, status):
        nonlocal current, held
        current = new_section(source, title, status)
        # Only merge a held heading-only stub into a following real (inferred)
        # section on the same source. Merging it into a fallback section would
        # silently demote the stub's own heading; instead it is emitted below.
        if held is not None and held["source"] == source and status == "inferred":
            current["parts"] = held["parts"] + current["parts"]
            held = None
        elif held is not None and has_body(held):
            # No following heading to merge into: emit the held stub as-is.
            for item in emit(held):
                yield item
            held = None
        else:
            held = None

    for source, page, _text, spans in pages:
        size = body_size(spans)
        if source != previous_source or (previous_page is not None and page != previous_page + 1):
            # Boundary: a held stub from the previous document cannot merge into
            # this one. Emit it (keeping its title) if it has real text, else drop.
            if held is not None and has_body(held):
                for item in emit(held):
                    yield item
            held = None
            yield from flush_current()
        elif current is not None and current["status"] == "fallback":
            yield from flush_current()

        for span in spans:
            title = _span_title(span, size)
            if title:
                yield from flush_current()
                yield from start_section(source, title, "inferred")
            if current is None:
                yield from start_section(source, None, "fallback")
            current["parts"].append((page, span["text"]))
        if current is not None:
            current["parts"].append((page, "\n"))
        previous_source, previous_page = source, page

    yield from flush_current()
    if held is not None:
        # Trailing heading-only stub: emit it (keeping its inferred title) if it
        # has real text, otherwise drop it (a bare heading with no body).
        if has_body(held):
            for item in emit(held):
                yield item
        held = None
