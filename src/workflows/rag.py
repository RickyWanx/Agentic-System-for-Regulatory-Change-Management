import argparse
from pathlib import Path

from src.agents.summarise import summarise
from src.retrieval.index import build_index, retrieve

# Each store maps to (build, retrieve) callables. Qdrant is imported lazily so
# the default Chroma path works without the qdrant-client dependency installed.
STORES = {"chroma": None, "qdrant": None}


def _store(name):
    if name == "chroma":
        return build_index, retrieve
    from src.retrieval import qdrant_store

    return qdrant_store.build_index, qdrant_store.retrieve


def main():
    parser = argparse.ArgumentParser(description="Prototype regulatory PDF retrieval.")
    commands = parser.add_subparsers(dest="command", required=True)

    index = commands.add_parser("index", help="Build a new local index from PDFs.")
    index.add_argument("--documents", type=Path, default=Path("data"))
    index.add_argument("--index", type=Path, default=Path(".index"))
    index.add_argument("--store", choices=sorted(STORES), default="chroma",
                       help="Vector store to use (default: chroma).")

    search = commands.add_parser("search", help="Retrieve excerpts locally without an LLM.")
    search.add_argument("question")
    search.add_argument("--index", type=Path, default=Path(".index"))
    search.add_argument("--limit", type=int, default=5)
    search.add_argument("--store", choices=sorted(STORES), default="chroma",
                        help="Vector store to use (default: chroma).")

    ask = commands.add_parser("ask", help="Retrieve excerpts and generate a cited answer.")
    ask.add_argument("question")
    ask.add_argument("--index", type=Path, default=Path(".index"))
    ask.add_argument("--limit", type=int, default=5)
    ask.add_argument("--store", choices=sorted(STORES), default="chroma",
                     help="Vector store to use (default: chroma).")
    ask.add_argument(
        "--send-to-openai",
        action="store_true",
        help="Send the question and retrieved excerpts to OpenAI for summarisation.",
    )

    args = parser.parse_args()
    build, query = _store(args.store)
    if args.command == "index":
        count, warnings = build(args.documents, args.index)
        print(f"Indexed {count} chunks in {args.index} using {args.store}.")
        for warning in warnings:
            print(f"Warning: {warning}")
        return

    if args.command == "ask" and not args.send_to_openai:
        parser.error("ask sends source excerpts to OpenAI; add --send-to-openai to consent.")
    evidence = query(args.index, args.question, args.limit)
    print("\nRetrieved evidence:")
    for number, item in enumerate(evidence, start=1):
        pages = str(item["page"])
        if item.get("end_page", item["page"]) != item["page"]:
            pages += f"-{item['end_page']}"
        section = f", inferred section {item['section']}" if item.get("section") else ", section unknown"
        version = item.get("document_version")
        version_label = f", version {version} (unverified PDF metadata)" if version else ", version unknown"
        print(f"\n[{number}] {item['source']}, PDF page(s) {pages}{section}{version_label}\n{item['text']}")
    if args.command == "ask":
        answer = summarise(args.question, evidence)
        print(f"\nAnswer:\n{answer}")


if __name__ == "__main__":
    main()
