"""The Corrective RAG workflow as a LangGraph state machine.

                                  ┌─ correct ───> refine_local ─────────────────────────────┐
    retrieve ─> evaluate (grade) ─┼─ ambiguous ─> refine_local ─> rewrite_query ─> web_search ┼─> generate
                                  └─ incorrect ────────────────> rewrite_query ─> web_search ┘
"""

from __future__ import annotations

import operator
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from .config import Settings
from .corpus import Chunk, Document
from .evaluator import classify, grade_documents
from .llm import LLMError
from .refine import Strip, decompose, select_strips

NOT_FOUND = "I couldn't find this in the provided sources."

REWRITE_PROMPT = (
    "Turn the user's question into a short search query for an encyclopedia.\n"
    "Keep only the key names and terms (1 to 6 words). If some subjects are already covered by local documents, "
    "leave them out and search only for the missing subject.\n"
    "Reply with the search query only, no explanation."
)
ANSWER_PROMPT = (
    "You are a careful assistant.\n"
    "Rules:\n"
    "1. Use ONLY the numbered sources in the user message. Do not use outside knowledge.\n"
    "2. Cite every claim with its source number in square brackets, e.g. [1] or [2][3].\n"
    f"3. If the sources do not contain the answer, reply exactly: {NOT_FOUND}\n"
    "4. Be concise: a short paragraph or a few bullet points."
)


class GraphState(TypedDict, total=False):
    question: str
    docs: list[tuple[Chunk, float]]        # retrieved chunks with cosine similarity
    scores: list[float]                    # relevance grade of each chunk (0-1)
    grade_method: str                      # "llm" or "cross-encoder" (fallback)
    verdict: str                           # correct | incorrect | ambiguous
    local_strips: list[Strip]
    search_query: str
    web_docs: list[Document]
    web_strips: list[Strip]
    sources: list[dict[str, Any]]          # numbered sources shown to the LLM
    answer: str
    trace: Annotated[list[str], operator.add]   # nodes visited, in order
    notes: Annotated[list[str], operator.add]   # anything worth telling the user


@dataclass
class Deps:
    """Everything the graph needs from outside, so tests can swap in stand-ins."""

    store: Any                                                    # .search(query, k), .titles
    llm: Any                                                      # .chat(messages, temperature)
    embedder: Any                                                 # .encode(texts, normalize_embeddings)
    scorer: Callable[[str, list[Chunk]], list[float]]             # fallback relevance scores
    search_fn: Callable[..., list[Document]]                      # search_fn(query, n=, exclude_titles=)
    settings: Settings


def build_graph(deps: Deps):
    s = deps.settings

    def retrieve(state: GraphState) -> dict:
        return {"docs": deps.store.search(state["question"], s.top_k), "trace": ["retrieve"]}

    def evaluate(state: GraphState) -> dict:
        result = grade_documents(state["question"], [c for c, _ in state["docs"]], deps.llm, deps.scorer)
        notes = []
        if result.method == "cross-encoder":
            notes.append("LLM grades unusable, so the local cross-encoder graded the chunks instead")
        return {"scores": result.scores, "grade_method": result.method, "notes": notes, "trace": ["evaluate"],
                "verdict": classify(result.scores, s.upper_threshold, s.lower_threshold)}

    def refine_local(state: GraphState) -> dict:
        relevant = [c for (c, _), score in zip(state["docs"], state["scores"]) if score >= s.lower_threshold]
        strips = [Strip(t, c.title, c.url, "local") for c in relevant for t in decompose(c.text)]
        return {"local_strips": select_strips(state["question"], strips, deps.embedder, s.strips_per_source),
                "trace": ["refine_local"]}

    def rewrite_query(state: GraphState) -> dict:
        user = state["question"]
        covered = list(dict.fromkeys(strip.title for strip in state.get("local_strips", [])))
        if covered:  # ambiguous route: search for the missing part, not for what we already have
            user += f"\n\nAlready covered by local documents: {', '.join(covered)}. Search for what is missing."
        messages = [{"role": "system", "content": REWRITE_PROMPT}, {"role": "user", "content": user}]
        try:
            reply = deps.llm.chat(messages, temperature=0.0)
            query = reply.strip().splitlines()[0].strip(" \"'`.")
            return {"search_query": query or state["question"], "trace": ["rewrite_query"]}
        except LLMError:
            return {"search_query": state["question"], "trace": ["rewrite_query"],
                    "notes": ["query rewrite failed, so the original question was used for the web search"]}

    def web_search(state: GraphState) -> dict:
        docs = deps.search_fn(state["search_query"], n=s.web_results, exclude_titles=deps.store.titles)
        strips = [Strip(t, d.title, d.url, "web") for d in docs for t in decompose(d.text)]
        notes = [] if docs else ["web search unavailable or returned nothing new"]
        return {"web_docs": docs, "notes": notes, "trace": ["web_search"],
                "web_strips": select_strips(state["question"], strips, deps.embedder, s.strips_per_source)}

    def generate(state: GraphState) -> dict:
        strips = state.get("local_strips", []) + state.get("web_strips", [])
        if not strips:
            return {"answer": NOT_FOUND, "sources": [], "trace": ["generate"]}
        sources: dict[tuple, dict] = {}
        for strip in strips:  # group strips by the article they came from
            entry = sources.setdefault((strip.origin, strip.title),
                                       {"n": len(sources) + 1, "title": strip.title, "url": strip.url,
                                        "origin": strip.origin, "strips": []})
            entry["strips"].append(strip.text)
        blocks = [f"[{e['n']}] ({e['origin']}) {e['title']}\n" + "\n".join(f"- {t}" for t in e["strips"])
                  for e in sources.values()]
        user = "Sources:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {state['question']}"
        answer = deps.llm.chat([{"role": "system", "content": ANSWER_PROMPT}, {"role": "user", "content": user}],
                               temperature=0.1)
        return {"answer": answer, "sources": list(sources.values()), "trace": ["generate"]}

    def after_evaluate(state: GraphState) -> str:
        return "rewrite_query" if state["verdict"] == "incorrect" else "refine_local"

    def after_refine(state: GraphState) -> str:
        return "generate" if state["verdict"] == "correct" else "rewrite_query"

    graph = StateGraph(GraphState)
    for name, node in [("retrieve", retrieve), ("evaluate", evaluate), ("refine_local", refine_local),
                       ("rewrite_query", rewrite_query), ("web_search", web_search), ("generate", generate)]:
        graph.add_node(name, node)
    graph.add_edge(START, "retrieve")
    graph.add_edge("retrieve", "evaluate")
    graph.add_conditional_edges("evaluate", after_evaluate, ["refine_local", "rewrite_query"])
    graph.add_conditional_edges("refine_local", after_refine, ["generate", "rewrite_query"])
    graph.add_edge("rewrite_query", "web_search")
    graph.add_edge("web_search", "generate")
    graph.add_edge("generate", END)
    return graph.compile()


def run(graph, question: str) -> GraphState:
    """Run the graph for one question and return the final state."""
    return graph.invoke({"question": question, "trace": [], "notes": []})
