"""Layout-aware PDF ingestion.

Reads each text-based PDF with PyMuPDF so the chunker can see font size, weight
and position rather than guessing structure from flat text. For every page we
emit a tuple ``(source, page_number, text, spans)`` where ``spans`` is a list of
``{text, size, bold, bbox, line_y}`` dicts in reading order, with running
headers and footers already stripped.

Repeating page headers/footers (text that recurs at the same vertical position
across pages, such as "Supervisory Policy Manual / CG-5 ...") are detected and
removed so they do not pollute every chunk's text and embedding.

Document version is read from PDF ``/DocumentVersion`` metadata when present,
otherwise from the page-1 banner line (e.g. "V.1 - 19.03.10"), otherwise
inferred from the filename, otherwise marked unknown. Every source records
``document_version``, ``version_date`` and ``version_status`` so retrieved
evidence can be scoped and compared by version. As with section labels, banner-
and filename-derived versions are heuristic and unverified.
"""
import os
import re
from pathlib import Path

import fitz  # PyMuPDF


# Version banner, e.g. "V.1 - 19.03.10" or "V.2 - 12.03.15". The separator is
# often a Windows-1252 em/en dash that decodes oddly, so accept any non-digit
# run between the label and the date.
VERSION_RE = re.compile(r"\bV\.?\s*(\d+(?:\.\d+)?)\b.*?(\d{1,2}\.\d{1,2}\.\d{2,4})")
# Filename hint, e.g. "CG-5v1.pdf" -> "v1".
FILENAME_VERSION_RE = re.compile(r"v(\d+(?:\.\d+)?)\b", re.IGNORECASE)


def read_pages(directory: Path):
    if not directory.is_dir():
        raise ValueError(f"PDF directory does not exist: {directory}")

    def fail_on_walk_error(error):
        raise ValueError(f"Cannot scan PDF directory: {error}") from error

    files = sorted(
        Path(root) / name
        for root, _, names in os.walk(directory, onerror=fail_on_walk_error)
        for name in names
        if Path(name).suffix.lower() == ".pdf"
    )
    if not files:
        raise ValueError(f"No PDF files found in {directory}")

    pages = []
    empty_pages = []
    document_metadata = {}
    for path in files:
        try:
            doc = fitz.open(path)
        except Exception as error:
            raise ValueError(f"Cannot read PDF {path}: {error}") from error
        if doc.is_encrypted:
            doc.close()
            raise ValueError(f"Encrypted PDF is not supported: {path}")

        source = path.relative_to(directory).as_posix()
        info = doc.metadata or {}
        title = (info.get("title") or "").strip()
        metadata = {}
        if title:
            metadata["document_title"] = title

        version, version_date, version_status = _version_from_metadata(doc, info)
        if version_status == "unknown":
            version, version_date, version_status = _version_from_banner(doc)
        if version_status == "unknown":
            version, version_date, version_status = _version_from_filename(source)
        metadata["document_version"] = version
        metadata["version_date"] = version_date
        metadata["version_status"] = version_status

        # First pass: collect raw spans per page so repeating headers/footers
        # can be detected by vertical position before the chunker sees them.
        raw_pages = []
        for page_number, page in enumerate(doc, start=1):
            spans = _page_spans(page)
            raw_pages.append((page_number, spans))

        repeating = _repeating_spans(raw_pages)

        for page_number, spans in raw_pages:
            kept = [s for s in spans if (s["size"], s["text"].strip(), round(s["line_y"])) not in repeating]
            text = "".join(s["text"] for s in kept).strip()
            if text:
                pages.append((source, page_number, text, kept))
            else:
                empty_pages.append(f"{source}, page {page_number}")
        doc.close()
        document_metadata[source] = metadata

    if not pages:
        sources = ", ".join(document_metadata)
        raise ValueError(f"No text could be extracted from the PDFs ({sources}); scanned PDFs need OCR.")
    return pages, empty_pages, document_metadata


def _clean_text(text):
    """Strip font-specific Private Use Area glyphs from extracted text.

    PDFs such as the HKMA CG-5 guideline embed custom fonts whose unmapped
    glyphs (bullets, ligatures) decode into the Unicode Private Use Area
    (U+E000–U+F8FF). These are not real characters: they add noise to
    embeddings, corrupt token boundaries, and crash non-UTF-8 consoles (e.g.
    the Windows GBK codepage). Replace each with a space so adjacent words do
    not fuse, then collapse any resulting double spaces.
    """
    if not text:
        return text
    cleaned = "".join(" " if 0xE000 <= ord(ch) <= 0xF8FF else ch for ch in text)
    if "  " in cleaned:
        cleaned = re.sub(r" {2,}", " ", cleaned)
    return cleaned


def _page_spans(page):
    """Flatten a page's text into reading-order span dicts with layout info."""
    spans = []
    data = page.get_text("dict")
    for block in data.get("blocks", []):
        if block.get("type") != 0:  # skip image blocks
            continue
        for line in block.get("lines", []):
            line_y = line.get("bbox", (0, 0, 0, 0))[1]
            line_spans = []
            for span in line.get("spans", []):
                text = _clean_text(span.get("text", ""))
                if not text:
                    continue
                font = span.get("font", "").lower()
                line_spans.append({
                    "text": text,
                    "size": span.get("size", 0.0),
                    "bold": bool(span.get("flags", 0) & 16) or "bold" in font,
                    "bbox": span.get("bbox", (0, 0, 0, 0)),
                    "line_y": line_y,
                })
            if line_spans:
                # Preserve the line break so consecutive lines do not run
                # together when the chunker concatenates span text; without it
                # a heading and the body below it fuse into one token-poor
                # string that the stub-merging logic misclassifies.
                line_spans[-1]["text"] += "\n"
                spans.extend(line_spans)
    return spans


def _repeating_spans(raw_pages):
    """Identify (size, text, rounded-y) tuples that recur on most pages.

    These are running headers/footers; the chunker should not see them. A span
    is treated as repeating if the same text appears at roughly the same height
    on at least 3 pages (or more than half the pages for short documents).
    """
    from collections import defaultdict

    counts = defaultdict(set)
    for page_number, spans in raw_pages:
        seen_on_page = set()
        for span in spans:
            key = (span["size"], span["text"].strip(), round(span["line_y"]))
            seen_on_page.add(key)
        for key in seen_on_page:
            counts[key].add(page_number)

    threshold = max(3, (len(raw_pages) + 1) // 2)
    return {key for key, hits in counts.items() if len(hits) >= threshold}


def _version_from_metadata(doc, info):
    """Read a non-standard ``/DocumentVersion`` info key if present.

    PyMuPDF's ``doc.metadata`` only exposes the standard 14 info fields, so a
    custom ``/DocumentVersion`` entry is invisible there. It is reachable via
    the trailer's ``/Info`` xref, which we locate and read at the raw level.
    """
    raw = info.get("DocumentVersion")
    if not (isinstance(raw, str) and raw.strip()):
        raw = _info_key(doc, "DocumentVersion")
    if isinstance(raw, str) and raw.strip():
        return raw.strip(), None, "pdf_metadata_unverified"
    return None, None, "unknown"


def _info_key(doc, key):
    """Return the string value of a custom ``/Info`` key, or None.

    The trailer's ``/Info`` points at a dictionary xref (``/Info 5 0 R``); read
    that xref's keys directly because PyMuPDF does not surface custom ones.
    """
    import re

    trailer = doc.pdf_trailer() or ""
    match = re.search(r"/Info\s+(\d+)\s+\d+\s+R", trailer)
    if not match:
        return None
    info_xref = int(match.group(1))
    try:
        if key not in doc.xref_get_keys(info_xref):
            return None
        kind, value = doc.xref_get_key(info_xref, key)
    except Exception:
        return None
    if kind != "string":
        return None
    # PyMuPDF returns the raw PDF string literal including the surrounding
    # parentheses; strip them so callers see the plain value.
    if len(value) >= 2 and value[0] == "(" and value[-1] == ")":
        value = value[1:-1]
    return value


def _version_from_banner(doc):
    """Read the version label and date from the first page's text."""
    if not doc.page_count:
        return None, None, "unknown"
    text = doc[0].get_text()
    match = VERSION_RE.search(text)
    if not match:
        return None, None, "unknown"
    return f"V{match.group(1)}", match.group(2), "banner_extracted"


def _version_from_filename(source):
    match = FILENAME_VERSION_RE.search(Path(source).stem)
    if not match:
        return None, None, "unknown"
    return f"V{match.group(1)}", None, "filename_inferred"
