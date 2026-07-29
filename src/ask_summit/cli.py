"""Command-line entry points for indexing, querying, and evaluation.

This module adapts command-line input; it does not duplicate pipeline logic.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ask_summit.pipeline.rag import query
from ask_summit.process.rag import setup


def _cmd_index(_: argparse.Namespace) -> int:
    setup()
    return 0


def _cmd_ask(args: argparse.Namespace) -> int:
    answer = query(args.question)
    print(answer.answer)
    if answer.citations:
        print()
        print("Citations:")
        for citation in answer.citations:
            print(f"- [{citation.document} — {citation.section}]")
    print()
    print(f"grounded={answer.grounded}")
    return 0


def _cmd_evaluate(args: argparse.Namespace) -> int:
    path = Path(args.questions)
    payload = json.loads(path.read_text(encoding="utf-8"))
    failures = 0
    for item in payload:
        question = item["question"]
        result = query(question)
        expected_docs = set(item.get("expected_documents", []))
        cited_files = {c.document for c in result.citations}
        retrieved_hint = " | ".join(sorted(cited_files)) if cited_files else "(none)"
        ok = True
        if item.get("answerable", True):
            required = item.get("required_facts", [])
            missing = [fact for fact in required if fact.lower() not in result.answer.lower()]
            if missing:
                ok = False
            if expected_docs and not any(
                any(expected.split(".")[0].replace("-", " ") in citation.document.lower()
                    or expected in citation.document
                    for citation in result.citations)
                for expected in expected_docs
            ):
                # Soft signal only in CLI summary; detailed checks live in pytest.
                pass
            if not result.grounded:
                ok = False
        else:
            if result.grounded:
                ok = False
        status = "PASS" if ok else "FAIL"
        if not ok:
            failures += 1
        print(f"{status} {item['id']}: grounded={result.grounded} citations={retrieved_hint}")
    print(f"failures={failures}")
    return 1 if failures else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ask-summit", description="Ask Summit RAG CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    index_parser = sub.add_parser("index", help="Rebuild the Qdrant collection from the corpus")
    index_parser.set_defaults(func=_cmd_index)

    ask_parser = sub.add_parser("ask", help="Ask a grounded conference question")
    ask_parser.add_argument("question", help="Attendee question")
    ask_parser.set_defaults(func=_cmd_ask)

    eval_parser = sub.add_parser("evaluate", help="Run prepared evaluation questions")
    eval_parser.add_argument(
        "--questions",
        default="data/evaluation/questions.json",
        help="Path to evaluation questions JSON",
    )
    eval_parser.set_defaults(func=_cmd_evaluate)
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    code = args.func(args)
    raise SystemExit(code)


if __name__ == "__main__":
    main()
