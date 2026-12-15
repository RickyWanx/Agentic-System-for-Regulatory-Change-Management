import os
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError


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
            reader = PdfReader(path)
            if reader.is_encrypted:
                raise ValueError(f"Encrypted PDF is not supported: {path}")
            source = path.relative_to(directory).as_posix()
            info = reader.metadata or {}
            metadata = {}
            for key, name in (("/Title", "document_title"), ("/DocumentVersion", "document_version")):
                value = info.get(key)
                if isinstance(value, str) and value.strip():
                    metadata[name] = value.strip()
            metadata["version_status"] = (
                "pdf_metadata_unverified" if "document_version" in metadata else "unknown"
            )
            document_metadata[source] = metadata
            for page_number, page in enumerate(reader.pages, start=1):
                text = (page.extract_text() or "").strip()
                if text:
                    pages.append((source, page_number, text))
                else:
                    empty_pages.append(f"{source}, page {page_number}")
        except (OSError, PdfReadError) as error:
            raise ValueError(f"Cannot read PDF {path}: {error}") from error

    if not pages:
        sources = ", ".join(document_metadata)
        raise ValueError(f"No text could be extracted from the PDFs ({sources}); scanned PDFs need OCR.")
    return pages, empty_pages, document_metadata
