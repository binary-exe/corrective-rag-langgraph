"""Knowledge refinement: "decompose-then-recompose".

A retrieved chunk usually mixes one useful sentence with several useless ones. Each document is split into
sentence-sized "strips", every strip is compared with the question, and only the closest ones are kept.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

MIN_STRIP_CHARS = 25


@dataclass(frozen=True)
class Strip:
    text: str
    title: str
    url: str
    origin: Literal["local", "web"]


def decompose(text: str) -> list[str]:
    """Split text into sentences, dropping headings and fragments too short to carry knowledge."""
    strips = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("=="):
            continue
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])", line):
            if len(sentence.strip()) >= MIN_STRIP_CHARS:
                strips.append(sentence.strip())
    return strips


def select_strips(question: str, strips: list[Strip], embedder, top_n: int = 8) -> list[Strip]:
    """Keep the `top_n` strips most similar to the question, most similar first."""
    unique = list(dict.fromkeys(strips))  # overlapping chunks repeat sentences
    if not unique:
        return []
    vectors = embedder.encode([f"{s.title}: {s.text}" for s in unique], normalize_embeddings=True)
    question_vector = embedder.encode([question], normalize_embeddings=True)[0]
    similarities = vectors @ question_vector
    best = sorted(range(len(unique)), key=lambda i: float(similarities[i]), reverse=True)[:top_n]
    return [unique[i] for i in best]
