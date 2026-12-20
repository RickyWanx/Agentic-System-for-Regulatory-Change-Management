"""Small authorized fixture and a read-only bridge to the existing excerpt search."""

from typing import Protocol

from src.workflows.state import Source


class Sources(Protocol):
    def search_corpus(self, query: str, limit: int) -> list[Source]: ...
    def search_documents(self, query: str, documents: set[str], limit: int) -> list[Source]: ...
    def fetch_provision(self, document: str, edition: str, provision: str) -> Source: ...


def _sample(code, title, section, page, text):
    return Source(document=f"{code}@1", edition="1", title=title, section=section, page=page,
                  source=f"synthetic://{code}/1", provision=f"{code}@1:{section}", text=text)


SAMPLES = (
    _sample("INC", "Incident reporting", "2.1", 3,
            "Institutions must report material incidents within 72 hours of discovery."),
    _sample("INC", "Incident reporting", "2.2", 3,
            "The initial report must include the date of discovery and the affected services."),
    _sample("OPS", "Operational response", "4.1", 6,
            "The response team must escalate a material incident to compliance within 48 hours of discovery."),
    _sample("DEF", "Reporting definitions", "1.3", 2,
            "A material incident is an event that substantially disrupts a core service."),
    _sample("REC", "Record retention", "3.1", 5,
            "Institutions must retain incident records for three years."),
)


class SyntheticSources:
    """Only the synthetic catalog has verified editions and exact text in this demo."""

    def search_corpus(self, query, limit=12):
        terms = set(query.lower().split())
        ranked = sorted(SAMPLES, key=lambda item: -len(terms & set(item.text.lower().split())))
        return [item.model_copy() for item in ranked[:limit]]

    def search_documents(self, query, documents, limit=12):
        return [item for item in self.search_corpus(query) if item.document in documents][:limit]

    def fetch_provision(self, document, edition, provision):
        for item in SAMPLES:
            if (item.document, item.edition, item.provision) == (document, edition, provision):
                return item.model_copy()
        raise ValueError("Unknown provision or edition. Check the approved source.")


def search_index(index_path, query, limit=5):
    """Discovery only. Never promote inferred PDF headings or chunks to original provisions."""
    from src.retrieval.index import retrieve

    if not 1 <= limit <= 12:
        raise ValueError("Choose a retrieval limit between 1 and 12.")
    return [{"source": hit["source"], "page": hit["page"], "end_page": hit.get("end_page", hit["page"]),
             "excerpt": hit["text"], "section": hit.get("section"),
             "version": hit.get("document_version"), "version_status": hit.get("version_status", "unknown"),
             "exact": False} for hit in retrieve(index_path, query, limit)]
