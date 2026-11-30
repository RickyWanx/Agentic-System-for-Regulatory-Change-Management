from pathlib import Path

from pypdf import PdfReader


def read_pages(directory: Path):
    if not directory.is_dir():
        raise ValueError(f"PDF directory does not exist: {directory}")

    files = sorted(path for path in directory.rglob("*") if path.suffix.lower() == ".pdf")
    if not files:
        raise ValueError(f"No PDF files found in {directory}")

    pages = []
    empty_pages = []
    for path in files:
        reader = PdfReader(path)
        if reader.is_encrypted:
            raise ValueError(f"Encrypted PDF is not supported: {path}")
        source = path.relative_to(directory).as_posix()
        for page_number, page in enumerate(reader.pages, start=1):
            text = page.extract_text().strip()
            if text:
                pages.append((source, page_number, text))
            else:
                empty_pages.append(f"{source}, page {page_number}")

    if not pages:
        raise ValueError("No text could be extracted from the PDFs; scanned PDFs need OCR.")
    return pages, empty_pages
