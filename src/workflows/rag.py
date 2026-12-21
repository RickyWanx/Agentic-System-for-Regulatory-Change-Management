import argparse
from pathlib import Path

from src.agents.summarise import summarise
from src.retrieval.index import build_index, retrieve


def main():
    # Force UTF-8 stdout/stderr so retrieved PDF text (which contains curly
    # quotes and other non-ASCII punctuation) renders correctly on Windows
    # consoles that default to GBK. Without this, characters like "HKMA's"
    # show as "HKMA\xef\xbf\xbd s" and a demo looks broken. No-op on UTF-8
    # consoles; ``errors="replace"`` keeps the CLI from crashing on any
    # oddity instead of raising UnicodeEncodeError.
    import sys
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Prototype regulatory PDF retrieval.")
    commands = parser.add_subparsers(dest="command", required=True)

    index = commands.add_parser("index", help="Build a new local index from PDFs.")
    index.add_argument("--documents", type=Path, default=Path("data"))
    index.add_argument("--index", type=Path, default=Path(".index"))

    search = commands.add_parser("search", help="Retrieve excerpts locally without an LLM.")
    search.add_argument("question")
    search.add_argument("--index", type=Path, default=Path(".index"))
    search.add_argument("--limit", type=int, default=5)
    search.add_argument("--source", help="Restrict retrieval to one source file (e.g. CG-5v2.pdf).")
    search.add_argument("--version", help="Restrict retrieval to one document version (e.g. V2).")
    search.add_argument("--min-score", type=float, default=None,
                        help="Drop results with a similarity score below this (0-1, higher is closer).")

    ask = commands.add_parser("ask", help="Retrieve excerpts and generate a cited answer.")
    ask.add_argument("question")
    ask.add_argument("--index", type=Path, default=Path(".index"))
    ask.add_argument("--limit", type=int, default=5)
    ask.add_argument("--source", help="Restrict retrieval to one source file (e.g. CG-5v2.pdf).")
    ask.add_argument("--version", help="Restrict retrieval to one document version (e.g. V2).")
    ask.add_argument("--min-score", type=float, default=None,
                     help="Drop results with a similarity score below this (0-1, higher is closer).")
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
    evidence = retrieve(
        args.index, args.question, args.limit,
        source=args.source, version=args.version, min_score=args.min_score,
    )
    print("\nRetrieved evidence:")
    for number, item in enumerate(evidence, start=1):
        pages = str(item["page"])
        if item.get("end_page", item["page"]) != item["page"]:
            pages += f"-{item['end_page']}"
        section = f", inferred section {item['section']}" if item.get("section") else ", section unknown"
        version = item.get("document_version")
        version_status = item.get("version_status")
        if version and version_status == "pdf_metadata_unverified":
            version_label = f", version {version} (unverified PDF metadata)"
        elif version and version_status == "banner_extracted":
            version_label = f", version {version} (banner, unverified)"
        elif version and version_status == "filename_inferred":
            version_label = f", version {version} (filename, unverified)"
        else:
            version_label = ", version unknown"
        score = item.get("score")
        score_label = f", score {score:.2f}" if score is not None else ""
        print(f"\n[{number}] {item['source']}, PDF page(s) {pages}{section}{version_label}{score_label}\n{item['text']}")
    if args.command == "ask":
        answer = summarise(args.question, evidence)
        print(f"\nAnswer:\n{answer}")


if __name__ == "__main__":
    main()
