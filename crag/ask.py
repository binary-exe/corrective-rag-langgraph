"""Ask a question:  python -m crag.ask "What is DuckDB?" --trace"""

from __future__ import annotations

import argparse
import sys
import textwrap

from .config import Settings
from .graph import Deps, GraphState, build_graph, run
from .llm import LLMClient, LLMError
from .models import cross_encoder_scorer, get_embedder
from .vectorstore import IndexNotFoundError, load
from .web_search import search_wikipedia


def make_deps(settings: Settings) -> Deps:
    return Deps(
        store=load(settings),
        llm=LLMClient(settings),
        embedder=get_embedder(settings.embedding_model),
        scorer=cross_encoder_scorer(settings.reranker_model),
        search_fn=search_wikipedia,
        settings=settings,
    )


def describe(state: GraphState) -> list[str]:
    """The decisions the agent made, as readable lines."""
    lines = [f"Path: {' -> '.join(state['trace'])}", f"Retrieved chunks, graded by {state['grade_method']}:"]
    for (chunk, similarity), score in zip(state["docs"], state["scores"]):
        lines.append(f"  relevance {score:.2f} | similarity {similarity:.2f} | {chunk.title} > {chunk.section}")
    lines.append(f"Verdict: {state['verdict'].upper()}")
    if state.get("search_query"):
        lines.append(f"Web search query: {state['search_query']}")
        lines.append(f"Web articles: {', '.join(d.title for d in state.get('web_docs', [])) or 'none'}")
    lines.append(f"Knowledge strips kept: {len(state.get('local_strips', []))} local, "
                 f"{len(state.get('web_strips', []))} web")
    lines += [f"Note: {note}" for note in state.get("notes", [])]
    return lines


def wrap(text: str, width: int = 100) -> str:
    """Wrap long lines but keep the line breaks (bullet lists) the LLM wrote."""
    return "\n".join(textwrap.fill(line, width) for line in text.splitlines())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Answer a question with Corrective RAG.")
    parser.add_argument("question")
    parser.add_argument("--trace", action="store_true", help="show every decision the agent made")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    try:
        state = run(build_graph(make_deps(settings)), args.question)
    except IndexNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 1
    except LLMError as exc:
        print(f"LLM error: {exc}", file=sys.stderr)
        return 2

    if args.trace:
        print("\n=== Trace ===\n" + "\n".join(describe(state)))
    print(f"\n=== Answer ({settings.llm_provider}: {settings.llm_model}) ===")
    print(wrap(state["answer"]))
    if state["sources"]:
        print("\nSources:")
        for s in state["sources"]:
            print(f"[{s['n']}] ({s['origin']}) {s['title']}: {s['url']}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252
    raise SystemExit(main())
