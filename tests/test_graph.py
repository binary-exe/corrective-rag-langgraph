"""Routing tests: every path through the graph, using stand-ins for the LLM, the store and the web."""

import json

import numpy as np
import pytest

from crag.config import Settings
from crag.corpus import Chunk, Document
from crag.graph import NOT_FOUND, Deps, build_graph, run
from crag.vectorstore import IndexNotFoundError, load


class FakeStore:
    titles = {"Apache Spark", "Git"}

    def search(self, query, k=5):
        return [
            (Chunk("spark-0", "Apache Spark keeps working data in memory between steps.", "Apache Spark",
                   "Overview", "https://x/spark"), 0.8),
            (Chunk("git-0", "Git is a distributed version control system for code.", "Git",
                   "Introduction", "https://x/git"), 0.3),
        ]


class FakeLLM:
    """Answers each kind of prompt (grade / rewrite / generate) and remembers the order of the calls."""

    def __init__(self, scores):
        self.scores, self.calls, self.last_prompt, self.rewrite_prompt = scores, [], "", ""

    def chat(self, messages, temperature=0.0):
        system = messages[0]["content"]
        self.last_prompt = messages[-1]["content"]
        if "relevance grader" in system:
            self.calls.append("grade")
            return json.dumps({"scores": self.scores})
        if "search query" in system:
            self.calls.append("rewrite")
            self.rewrite_prompt = self.last_prompt
            return '"duckdb analytical database"'
        self.calls.append("generate")
        return "An answer with a citation [1]."


class FlatEmbedder:
    def encode(self, texts, normalize_embeddings=True, **_):
        return np.ones((len(texts), 3)) / np.sqrt(3)


class FakeSearch:
    def __init__(self, docs):
        self.docs, self.queries, self.excluded = docs, [], None

    def __call__(self, query, n=2, exclude_titles=frozenset()):
        self.queries.append(query)
        self.excluded = set(exclude_titles)
        return self.docs


DUCKDB = Document("DuckDB", "https://en.wikipedia.org/wiki/DuckDB",
                  "DuckDB is an in-process analytical database management system. It runs inside the host program.")


def run_graph(scores, web_docs=(DUCKDB,)):
    llm, search = FakeLLM(list(scores)), FakeSearch(list(web_docs))
    deps = Deps(store=FakeStore(), llm=llm, embedder=FlatEmbedder(), scorer=lambda q, c: [0.0] * len(c),
                search_fn=search, settings=Settings())
    return run(build_graph(deps), "What is it?"), llm, search


def test_graph_routes_correct():
    state, llm, search = run_graph([0.9, 0.1])
    assert state["verdict"] == "correct"
    assert state["trace"] == ["retrieve", "evaluate", "refine_local", "generate"]
    assert search.queries == []                      # no web search needed
    assert llm.calls == ["grade", "generate"]
    assert {s["origin"] for s in state["sources"]} == {"local"}
    assert [s["title"] for s in state["sources"]] == ["Apache Spark"]  # the Git chunk was graded irrelevant


def test_graph_routes_incorrect():
    state, llm, search = run_graph([0.1, 0.0])
    assert state["verdict"] == "incorrect"
    assert state["trace"] == ["retrieve", "evaluate", "rewrite_query", "web_search", "generate"]
    assert search.queries == ["duckdb analytical database"]  # surrounding quotes are stripped
    assert search.excluded == {"Apache Spark", "Git"}        # never re-fetch what is already local
    assert {s["origin"] for s in state["sources"]} == {"web"}
    assert "Apache Spark keeps" not in llm.last_prompt       # irrelevant local text is discarded


def test_graph_routes_ambiguous():
    state, llm, _ = run_graph([0.45, 0.1])
    assert state["verdict"] == "ambiguous"
    assert state["trace"] == ["retrieve", "evaluate", "refine_local", "rewrite_query", "web_search", "generate"]
    assert {s["origin"] for s in state["sources"]} == {"local", "web"}
    assert llm.calls == ["grade", "rewrite", "generate"]


def test_rewrite_is_told_what_is_already_covered():
    _, ambiguous_llm, _ = run_graph([0.45, 0.1])
    assert "Already covered by local documents: Apache Spark" in ambiguous_llm.rewrite_prompt
    assert "Git" not in ambiguous_llm.rewrite_prompt          # graded irrelevant, so not "covered"
    _, incorrect_llm, _ = run_graph([0.1, 0.0])
    assert "Already covered" not in incorrect_llm.rewrite_prompt


def test_graph_survives_web_failure():
    state, _, _ = run_graph([0.45, 0.1], web_docs=())
    assert state["answer"] == "An answer with a citation [1]."   # still answers from the local strips
    assert any("web search unavailable" in note for note in state["notes"])


def test_graph_says_not_found_when_nothing_is_left():
    state, llm, _ = run_graph([0.0, 0.0], web_docs=())
    assert state["answer"] == NOT_FOUND
    assert "generate" not in llm.calls                # no evidence, so the LLM isn't asked to guess


def test_missing_index_message(tmp_path):
    with pytest.raises(IndexNotFoundError) as err:
        load(Settings(index_dir=tmp_path / "missing"))
    assert "python -m crag.ingest" in str(err.value)
