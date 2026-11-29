"""The retrieval evaluator: how relevant is each retrieved chunk, and what should happen next?

The LLM grades all chunks in ONE call (cheap on free API tiers). If its reply can't be used (not valid
JSON, wrong number of scores, API error) a local cross-encoder grades them instead, so a bad
reply never breaks the pipeline.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from .corpus import Chunk
from .llm import LLMError

Verdict = Literal["correct", "incorrect", "ambiguous"]

GRADER_PROMPT = (
    "You are a strict relevance grader for a retrieval system.\n"
    "For each numbered document, judge how well it answers the WHOLE question. Use this scale:\n"
    "  1.0  contains the complete answer\n"
    "  0.8  contains most of the answer\n"
    "  0.5  answers only part of the question (for example, it covers one side of a comparison)\n"
    "  0.2  same topic, but does not help answer the question\n"
    "  0.0  unrelated\n"
    "If the question asks about two or more things, a document about only one of them scores at most 0.5.\n"
    'Reply with JSON only, one score per document in order, e.g. {"scores": [0.9, 0.1, 0.4]}'
)


@dataclass
class GradeResult:
    scores: list[float]
    method: Literal["llm", "cross-encoder"]


def _parse_scores(reply: str, expected: int) -> list[float] | None:
    match = re.search(r"\{.*?\}", reply, flags=re.DOTALL)
    if not match:
        return None
    try:
        scores = [float(s) for s in json.loads(match.group(0))["scores"]]
    except (ValueError, KeyError, TypeError):
        return None
    if len(scores) != expected:
        return None
    return [min(1.0, max(0.0, s)) for s in scores]


def grade_documents(question: str, chunks: list[Chunk], llm,
                    fallback_scorer: Callable[[str, list[Chunk]], list[float]]) -> GradeResult:
    if not chunks:
        return GradeResult([], "llm")
    documents = "\n\n".join(f"Document {i}: {c.context_text}" for i, c in enumerate(chunks, start=1))
    messages = [
        {"role": "system", "content": GRADER_PROMPT},
        {"role": "user", "content": f"Question: {question}\n\n{documents}\n\nScores for {len(chunks)} documents:"},
    ]
    try:
        scores = _parse_scores(llm.chat(messages, temperature=0.0), len(chunks))
    except LLMError:
        scores = None
    if scores is None:
        return GradeResult(fallback_scorer(question, chunks), "cross-encoder")
    return GradeResult(scores, "llm")


def classify(scores: list[float], upper: float = 0.6, lower: float = 0.3) -> Verdict:
    """The CRAG decision rule (Yan et al., 2024)."""
    if any(s >= upper for s in scores):
        return "correct"
    if all(s < lower for s in scores):  # also true when nothing was retrieved
        return "incorrect"
    return "ambiguous"
