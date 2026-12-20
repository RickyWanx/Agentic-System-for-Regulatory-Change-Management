import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from io import StringIO

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from src.agents.summarise import summarise
from src.ingestion.chunker import heading, section_chunks
from src.ingestion.pdf import read_pages
from src.retrieval.index import build_index, retrieve
from src.workflows.rag import main


def make_pdf(path, page_texts):
    writer = PdfWriter()
    for text in page_texts:
        page = writer.add_blank_page(width=200, height=200)
        if text:
            font = DictionaryObject({
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            })
            page[NameObject("/Resources")] = DictionaryObject({
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})
            })
            stream = DecodedStreamObject()
            lines = [
                f"({line.replace(chr(92), chr(92) * 2).replace('(', chr(92) + '(').replace(')', chr(92) + ')')}) Tj T*"
                for line in text.splitlines()
            ]
            stream.set_data(("BT /F1 12 Tf 10 180 Td 15 TL " + " ".join(lines) + " ET").encode())
            page[NameObject("/Contents")] = writer._add_object(stream)
    with path.open("wb") as file:
        writer.write(file)


class Tokenizer:
    def encode(self, text, add_special_tokens=True):
        import re

        offsets = [match.span() for match in re.finditer(r"\S+", text)]
        return SimpleNamespace(offsets=offsets, ids=list(range(len(offsets))))


class LocalEmbedding:
    def __call__(self, input):
        return [[1.0, 0.0] if "report" in text.lower() else [0.0, 1.0] for text in input]


def to_pages(line_pages):
    """Convert old-style (source, page, text) tuples into the layout-aware
    (source, page, text, spans) contract the chunker now expects.

    Each input line becomes one span. Lines that match the heading regex are
    marked bold and size 14 so font-based detection applies; everything else is
    body size 12. This keeps the existing regex-focused tests meaningful while
    exercising the new contract.
    """
    from src.ingestion.chunker import heading as detect_heading

    out = []
    for source, page, text in line_pages:
        spans = []
        y = 100
        for line in text.splitlines(keepends=True):
            stripped = line.strip()
            is_heading = stripped and detect_heading(stripped) is not None
            spans.append({
                "text": line,
                "size": 14.0 if is_heading else 12.0,
                "bold": is_heading,
                "bbox": (10, y, 100, y + 12),
                "line_y": y,
            })
            y += 15
        out.append((source, page, text, spans))
    return out


def _tmp():
    """Qdrant's local client leaves a ``.lock`` held on Windows, so the default
    TemporaryDirectory teardown raises PermissionError. Tolerate leftover files;
    the OS temp dir is cleaned periodically anyway."""
    return tempfile.TemporaryDirectory(ignore_cleanup_errors=True)


@contextmanager
def _patches(collection="test_qdrant"):
    """Patch the store's model + collection names so tests are isolated.

    Each test uses a unique collection name (and marker name) so persisted local
    Qdrant state from one test cannot collide with another.
    """
    with (
        patch("src.retrieval.index.local_model", return_value=(LocalEmbedding(), Tokenizer())),
        patch("src.retrieval.index.COLLECTION", collection),
        patch("src.retrieval.index.MARKER_COLLECTION", collection + "_status"),
    ):
        yield


class RagTests(unittest.TestCase):
    def test_pdf_pages_and_missing_text_are_identified(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            (directory / "nested").mkdir()
            make_pdf(directory / "nested" / "rules.pdf", ["Report incidents promptly.", ""])
            pages, empty, metadata = read_pages(directory)
            # Each page is now (source, page, text, spans); check the core fields.
            self.assertEqual(len(pages), 1)
            self.assertEqual((pages[0][0], pages[0][1], pages[0][2]),
                             ("nested/rules.pdf", 1, "Report incidents promptly."))
            self.assertTrue(pages[0][3])  # layout spans present
            self.assertEqual(empty, ["nested/rules.pdf, page 2"])
            self.assertEqual(metadata["nested/rules.pdf"]["version_status"], "unknown")

    def test_sections_span_pages_and_split_long_sections_with_overlap(self):
        pages = to_pages([
            ("rules.pdf", 1, "1. Introduction\n" + " ".join(f"word{i}" for i in range(210))),
            ("rules.pdf", 2, "Continuation of introduction.\n2. Reporting\nReport incidents."),
        ])
        parts = list(section_chunks(pages, Tokenizer(), 200, 30))
        self.assertEqual(len(parts), 3)
        self.assertEqual(parts[0][0].split()[-30:], parts[1][0].split()[:30])
        self.assertEqual((parts[1][1]["page"], parts[1][1]["end_page"]), (1, 2))
        self.assertEqual(parts[1][1]["section"], "1. Introduction")
        self.assertEqual(parts[2][1]["section"], "2. Reporting")
        self.assertEqual((parts[2][1]["page"], parts[2][1]["end_page"]), (2, 2))
        self.assertNotIn("2. Reporting", parts[1][0])

    def test_ambiguous_text_and_missing_pages_fall_back_without_fabricated_sections(self):
        pages = to_pages([
            ("first.pdf", 1, "Preface without a heading."),
            ("first.pdf", 2, "1. Introduction\nFirst page."),
            ("first.pdf", 4, "1.1.1 A numbered clause, not a heading.\nRemaining text."),
            ("second.pdf", 1, "No numbered headings here."),
        ])
        parts = list(section_chunks(pages, Tokenizer(), 200, 30))
        self.assertEqual([meta["section_status"] for _, meta in parts],
                         ["fallback", "inferred", "fallback", "fallback"])
        self.assertEqual(parts[1][1]["section"], "1. Introduction")
        self.assertEqual(parts[2][1]["page"], 4)
        self.assertNotIn("section", parts[2][1])
        self.assertEqual(parts[3][1]["source"], "second.pdf")

    def test_table_of_contents_leaders_do_not_create_sections(self):
        pages = to_pages([("toc.pdf", 1, "1. Introduction ........ 5\nText without a heading.")])
        parts = list(section_chunks(pages, Tokenizer(), 200, 30))
        self.assertEqual(parts[0][1]["section_status"], "fallback")

    def test_headings_support_deeper_numbers_and_punctuation_but_reject_prose(self):
        examples = {
            "1.1.1 Detailed Requirement": "1.1.1 Detailed Requirement",
            "1.1.1.2 Reporting:": "1.1.1.2 Reporting:",
            "2. Reporting.": "2. Reporting.",
            "1.1 The institution must retain records": None,
            "1.1 Institutions should retain records.": None,
            "1.1 Institutions are required to keep records.": None,
            "1.1.1 The institution retains its records": None,
            "1.1.1.1.1 Too Deep": None,
        }
        for line, expected in examples.items():
            with self.subTest(line=line):
                self.assertEqual(heading(line), expected)

    def test_numbered_prose_does_not_create_new_section(self):
        pages = to_pages([("rules.pdf", 1, "1. Introduction\n1.1 The institution must retain records\n"
                  "1.1.1 Retention Period.\nRetain records.")])
        parts = list(section_chunks(pages, Tokenizer(), 200, 30))
        self.assertEqual([meta["section"] for _, meta in parts],
                         ["1. Introduction", "1.1.1 Retention Period."])
        self.assertIn("The institution must retain records", parts[0][0])

    def test_missing_and_image_only_documents_fail(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            with self.assertRaisesRegex(ValueError, "No PDF"):
                read_pages(directory)
            make_pdf(directory / "scan.pdf", [""])
            with self.assertRaisesRegex(ValueError, "OCR"):
                read_pages(directory)

    def test_ask_requires_explicit_consent(self):
        with (
            patch("sys.argv", ["rag", "ask", "What changed?"]),
            patch("src.workflows.rag.retrieve") as retrieve_mock,
            redirect_stderr(StringIO()),
            self.assertRaises(SystemExit),
        ):
            main()
        retrieve_mock.assert_not_called()

    def test_local_index_retrieves_page_and_refuses_overwrite(self):
        with _tmp() as temp:
            root = Path(temp)
            documents = root / "pdfs"
            documents.mkdir()
            make_pdf(documents / "rules.pdf", ["Report incidents promptly.", "Keep records."])
            index = root / "index"
            with _patches("test_pages"):
                count, warnings = build_index(documents, index)
                self.assertEqual(count, 2)
                self.assertTrue(any("fallback" in w for w in warnings))
                self.assertTrue(any("version is unknown" in w for w in warnings))
                result = retrieve(index, "report incidents", 1)
                self.assertEqual(result[0]["page"], 1)
                self.assertEqual(result[0]["end_page"], 1)
                self.assertEqual(result[0]["source"], "rules.pdf")
                self.assertIn("Report incidents", result[0]["text"])
                with self.assertRaisesRegex(ValueError, "already exists"):
                    build_index(documents, index)

    def test_index_preserves_cross_page_section_and_explicit_pdf_metadata(self):
        with _tmp() as temp:
            root = Path(temp)
            documents = root / "pdfs"
            documents.mkdir()
            make_pdf(documents / "rules.pdf", [
                "1. Introduction\nReport incidents.", "Continue report guidance.\n2. Records\nKeep records."
            ])
            make_pdf(documents / "other.pdf", ["Other material."])
            writer = PdfWriter(clone_from=documents / "rules.pdf")
            writer.add_metadata({"/Title": "Sample Rules", "/DocumentVersion": "draft 2"})
            with (documents / "rules.pdf").open("wb") as file:
                writer.write(file)
            with _patches("test_sections"):
                count, warnings = build_index(documents, root / "index")
                self.assertEqual(count, 3)
                self.assertTrue(any("unverified PDF metadata" in w for w in warnings))
                result = retrieve(root / "index", "report", 3)
                item = next(item for item in result if item.get("section") == "1. Introduction")
                self.assertEqual((item["page"], item["end_page"]), (1, 2))
                self.assertEqual(item["document_title"], "Sample Rules")
                self.assertEqual(item["document_version"], "draft 2")
                self.assertEqual(item["version_status"], "pdf_metadata_unverified")
                self.assertTrue(any(item["source"] == "other.pdf" for item in result))

    def test_corrupt_and_encrypted_pdfs_fail_before_index_creation(self):
        with _tmp() as temp:
            root = Path(temp)
            pdf = root / "bad.pdf"
            pdf.write_bytes(b"not a PDF")
            with self.assertRaisesRegex(ValueError, "Cannot read PDF"):
                read_pages(root)
            writer = PdfWriter()
            writer.add_blank_page(width=200, height=200)
            writer.encrypt("password")
            with pdf.open("wb") as file:
                writer.write(file)
            with _patches("test_corrupt"):
                with self.assertRaisesRegex(ValueError, "Encrypted PDF"):
                    build_index(root, root / "index")
            self.assertFalse((root / "index").exists())

    def test_cli_shows_section_range_and_unknown_version(self):
        evidence = [{"source": "rules.pdf", "page": 2, "end_page": 3,
                     "section": "1. Introduction", "text": "Evidence."}]
        output = StringIO()
        with (
            patch("sys.argv", ["rag", "search", "question"]),
            patch("src.workflows.rag.retrieve", return_value=evidence),
            redirect_stdout(output),
        ):
            main()
        self.assertIn("PDF page(s) 2-3, inferred section 1. Introduction, version unknown", output.getvalue())

    def test_old_index_metadata_is_still_supported_by_cli(self):
        output = StringIO()
        with (
            patch("sys.argv", ["rag", "search", "question"]),
            patch("src.workflows.rag.retrieve", return_value=[
                {"source": "old.pdf", "page": 1, "text": "Existing evidence."}
            ]),
            redirect_stdout(output),
        ):
            main()
        self.assertIn("page(s) 1, section unknown, version unknown", output.getvalue())

    def test_retrieval_supports_source_version_and_min_score_filters(self):
        with _tmp() as temp:
            root = Path(temp)
            documents = root / "pdfs"
            documents.mkdir()
            make_pdf(documents / "first.pdf", ["Report incidents from first."])
            make_pdf(documents / "second.pdf", ["Report incidents from second."])
            index = root / "index"
            with _patches("test_filters"):
                build_index(documents, index)
                only_first = retrieve(index, "report", 5, source="first.pdf")
                only_second = retrieve(index, "report", 5, source="second.pdf")
                all_hits = retrieve(index, "report", 5)
                high_bar = retrieve(index, "report", 5, min_score=0.99)
            self.assertTrue(all(r["source"] == "first.pdf" for r in only_first))
            self.assertTrue(all(r["source"] == "second.pdf" for r in only_second))
            self.assertIsNotNone(all_hits[0]["score"])
            self.assertGreaterEqual(len(all_hits), len(high_bar))

    def test_incomplete_or_missing_index_cannot_be_queried(self):
        with _tmp() as temp:
            root = Path(temp)
            with self.assertRaisesRegex(ValueError, "Index not found"):
                retrieve(root / "nope", "question", 1)
            (root / "empty").mkdir()
            with _patches("test_incomplete"):
                with self.assertRaisesRegex(ValueError, "incomplete or missing"):
                    retrieve(root / "empty", "question", 1)

    def test_retrieval_rejects_empty_question_and_zero_limit(self):
        with _tmp() as temp:
            root = Path(temp)
            documents = root / "pdfs"
            documents.mkdir()
            make_pdf(documents / "rules.pdf", ["Report incidents."])
            index = root / "index"
            with _patches("test_empty_question"):
                build_index(documents, index)
                with self.assertRaisesRegex(ValueError, "must not be empty"):
                    retrieve(index, "   ", 1)
                with self.assertRaisesRegex(ValueError, "at least 1"):
                    retrieve(index, "report", 0)

    def test_mixed_empty_and_text_pdfs_report_missing_content(self):
        with _tmp() as temp:
            root = Path(temp)
            make_pdf(root / "empty.pdf", [""])
            make_pdf(root / "text.pdf", ["Available text."])
            with _patches("test_mixed"):
                _, warnings = build_index(root, root / "index")
            self.assertTrue(any("empty.pdf, page 1" in w for w in warnings))
            self.assertTrue(any("No indexable text from empty.pdf" in w for w in warnings))

    @patch("src.agents.summarise.OpenAI")
    def test_rejects_missing_or_invented_citations(self, client):
        evidence = [{"source": "rules.pdf", "page": 1, "text": "Report incidents."}]
        response = client.return_value.responses.create.return_value
        response.output_text = "Report incidents [1]."
        self.assertEqual(summarise("What must be reported?", evidence), "Report incidents [1].")
        self.assertIn("rules.pdf, PDF page(s) 1", client.return_value.responses.create.call_args.kwargs["input"])
        for answer in ["Report incidents.", "Report incidents [2]."]:
            response.output_text = answer
            with self.assertRaises(ValueError):
                summarise("What must be reported?", evidence)


if __name__ == "__main__":
    unittest.main()
