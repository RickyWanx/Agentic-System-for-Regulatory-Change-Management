import argparse
from pathlib import Path

from src.agents.summarise import summarise
from src.retrieval.index import build_index, retrieve


def main():
    parser = argparse.ArgumentParser(description="Prototype regulatory PDF retrieval.")
    commands = parser.add_subparsers(dest="command", required=True)

    index = commands.add_parser("index", help="Build a new local index from PDFs.")
    index.add_argument("--documents", type=Path, default=Path("data"))
    index.add_argument("--index", type=Path, default=Path(".index"))

    search = commands.add_parser("search", help="Retrieve excerpts locally without an LLM.")
    search.add_argument("question")
    search.add_argument("--index", type=Path, default=Path(".index"))
    search.add_argument("--limit", type=int, default=5)

    ask = commands.add_parser("ask", help="Retrieve excerpts and generate a cited answer.")
    ask.add_argument("question")
    ask.add_argument("--index", type=Path, default=Path(".index"))
    ask.add_argument("--limit", type=int, default=5)
    ask.add_argument(
        "--send-to-openai",
        action="store_true",
        help="Send the question and retrieved excerpts to OpenAI for summarisation.",
    )

    args = parser.parse_args()
    if args.command == "index":
        count, warnings = build_index(args.documents, args.index)
        print(f"Indexed {count} chunks in {args.index}.")
        for warning in warnings:
            print(f"Warning: {warning}")
        return

    if args.command == "ask" and not args.send_to_openai:
        parser.error("ask sends source excerpts to OpenAI; add --send-to-openai to consent.")
    evidence = retrieve(args.index, args.question, args.limit)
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
