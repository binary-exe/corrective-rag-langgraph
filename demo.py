"""End-to-end demonstration:  python demo.py

Asks one question for each route through the graph, then saves the full transcript to
outputs/demo_run.md and the workflow diagram to docs/graph.mmd (Mermaid).

The LLM grades the chunks, so a different model can take a different route than the one named
here. The transcript always records the route that was actually taken.
"""

from __future__ import annotations

import sys

from crag.ask import describe, make_deps
from crag.config import ROOT, Settings
from crag.corpus import chunk_documents, load_corpus
from crag.graph import build_graph, run
from crag.llm import LLMError
from crag.vectorstore import IndexNotFoundError

QUESTIONS = [
    ("correct", "Why is Apache Spark usually faster than Hadoop MapReduce?"),
    ("ambiguous", "How does Apache Flink compare with Apache Spark for stream processing?"),
    ("incorrect", "What is XGBoost and why is it popular in machine learning competitions?"),
]


def main() -> int:
    settings = Settings.from_env()
    try:
        deps = make_deps(settings)
    except IndexNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 1
    graph = build_graph(deps)

    diagram = ROOT / "docs" / "graph.mmd"
    diagram.parent.mkdir(exist_ok=True)
    diagram.write_text(graph.get_graph().draw_mermaid(), encoding="utf-8")

    lines: list[str] = []

    def emit(text: str = "") -> None:
        print(text)
        lines.append(text)

    emit("# Demo run: Corrective RAG\n")
    emit(f"LLM: `{settings.llm_provider}` / `{settings.llm_model}` | "
         f"thresholds: upper {settings.upper_threshold}, lower {settings.lower_threshold}\n")

    chunks = chunk_documents(load_corpus(settings.corpus_dir), settings.chunk_size, settings.chunk_overlap)
    emit("## 1. Processing and indexing\n")
    emit(f"- {len(deps.store.titles)} Wikipedia articles -> cleaned -> {len(chunks)} chunks "
         f"(max {settings.chunk_size} chars, {settings.chunk_overlap} overlap)")
    emit(f"- {deps.store.collection.count()} `{settings.embedding_model}` vectors in ChromaDB (cosine)\n")

    emit("## 2. Questions\n")
    for number, (expected, question) in enumerate(QUESTIONS, start=1):
        emit(f"### 2.{number} {question}\n")
        try:
            state = run(graph, question)
        except LLMError as exc:
            emit(f"**Generation failed:** {exc}\n")
            continue
        emit(f"Expected route: **{expected}**. Actual route: **{state['verdict']}**\n")
        emit("```text\n" + "\n".join(describe(state)) + "\n```\n")
        emit(f"**Answer**\n\n{state['answer']}\n")
        emit("Sources:\n")
        for s in state["sources"]:
            emit(f"- [{s['n']}] ({s['origin']}) {s['title']}: {s['url']}")
        emit()

    out = ROOT / "outputs" / "demo_run.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Saved {out.relative_to(ROOT)} and {diagram.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252
    raise SystemExit(main())
