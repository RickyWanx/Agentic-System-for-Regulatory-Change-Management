import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from contextlib import redirect_stderr
from io import StringIO

import chromadb
from chromadb.api.types import EmbeddingFunction
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from src.agents.summarise import summarise
from src.ingestion.pdf import read_pages
from src.retrieval.index import build_index, chunks, retrieve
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
            stream.set_data(f"BT /F1 12 Tf 10 100 Td ({text}) Tj ET".encode())
            page[NameObject("/Contents")] = writer._add_object(stream)
    with path.open("wb") as file:
        writer.write(file)


class Tokenizer:
    def encode(self, text, add_special_tokens=True):
        import re

        offsets = [match.span() for match in re.finditer(r"\S+", text)]
        return SimpleNamespace(offsets=offsets, ids=list(range(len(offsets))))


class LocalEmbedding(EmbeddingFunction):
    def __call__(self, input):
        return [[1.0, 0.0] if "report" in text.lower() else [0.0, 1.0] for text in input]

    @staticmethod
    def name():
        return "test_embedding"

    def get_config(self):
        return {}


class RagTests(unittest.TestCase):
    def test_pdf_pages_and_missing_text_are_identified(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            (directory / "nested").mkdir()
            make_pdf(directory / "nested" / "rules.pdf", ["Report incidents promptly.", ""])
            pages, empty = read_pages(directory)
            self.assertEqual(pages, [("nested/rules.pdf", 1, "Report incidents promptly.")])
            self.assertEqual(empty, ["nested/rules.pdf, page 2"])

    def test_chunks_preserve_all_words_with_overlap(self):
        text = " ".join(f"word{i}" for i in range(250))
        parts = list(chunks(text, Tokenizer()))
        self.assertEqual(len(parts), 2)
        self.assertEqual(parts[0].split()[-30:], parts[1].split()[:30])
        self.assertEqual(parts[1].split()[-1], "word249")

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
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            documents = root / "pdfs"
            documents.mkdir()
            make_pdf(documents / "rules.pdf", ["Report incidents promptly.", "Keep records."])
            index = root / "index"
            client = chromadb.EphemeralClient()

            def open_index(path, settings):
                Path(path).mkdir(exist_ok=True)
                return client

            with (
                patch("src.retrieval.index.local_model", return_value=(LocalEmbedding(), Tokenizer())),
                patch("src.retrieval.index.chromadb.PersistentClient", side_effect=open_index),
            ):
                self.assertEqual(build_index(documents, index), (2, []))
                result = retrieve(index, "report incidents", 1)
                self.assertEqual(result[0]["page"], 1)
                self.assertEqual(result[0]["source"], "rules.pdf")
                self.assertIn("Report incidents", result[0]["text"])
                with self.assertRaisesRegex(ValueError, "already exists"):
                    build_index(documents, index)

    @patch("src.agents.summarise.OpenAI")
    def test_rejects_missing_or_invented_citations(self, client):
        evidence = [{"source": "rules.pdf", "page": 1, "text": "Report incidents."}]
        response = client.return_value.responses.create.return_value
        response.output_text = "Report incidents [1]."
        self.assertEqual(summarise("What must be reported?", evidence), "Report incidents [1].")
        for answer in ["Report incidents.", "Report incidents [2]."]:
            response.output_text = answer
            with self.assertRaises(ValueError):
                summarise("What must be reported?", evidence)


if __name__ == "__main__":
    unittest.main()
