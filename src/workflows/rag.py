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
        count, empty_pages = build_index(args.documents, args.index)
        print(f"Indexed {count} chunks in {args.index}.")
        if empty_pages:
            print("Warning: no text extracted from these pages; check for scans or blank pages:")
            for page in empty_pages:
                print(f"  {page}")
        return

    if args.command == "ask" and not args.send_to_openai:
        parser.error("ask sends source excerpts to OpenAI; add --send-to-openai to consent.")
    evidence = retrieve(args.index, args.question, args.limit)
    print("\nRetrieved evidence:")
    for number, item in enumerate(evidence, start=1):
        print(f"\n[{number}] {item['source']}, page {item['page']}\n{item['text']}")
    if args.command == "ask":
        answer = summarise(args.question, evidence)
        print(f"\nAnswer:\n{answer}")


if __name__ == "__main__":
    main()
